"""
Commodity, currency, and volatility data ingestion via Yahoo Finance.

Stores data in the market_indices table using country_code='GLB' (global)
so it integrates with existing market infrastructure.
"""

import logging
from datetime import datetime, timezone

from sqlalchemy import text

from backend.database import SessionLocal

logger = logging.getLogger("vantage.fred_data")

# Yahoo Finance tickers for key commodities, currencies, and volatility
COMMODITY_TICKERS = {
    "CL=F": "WTI Crude Oil",
    "BZ=F": "Brent Crude Oil",
    "GC=F": "Gold",
    "SI=F": "Silver",
    "ZW=F": "Wheat",
    "ZC=F": "Corn",
    "NG=F": "Natural Gas",
    "HG=F": "Copper",
}

CURRENCY_TICKERS = {
    "EURUSD=X": "EUR/USD",
    "GBPUSD=X": "GBP/USD",
    "USDJPY=X": "USD/JPY",
    "USDCNY=X": "USD/CNY",
    "USDRUB=X": "USD/RUB",
    "USDINR=X": "USD/INR",
    "USDBRL=X": "USD/BRL",
    "USDTRY=X": "USD/TRY",
}

VOLATILITY_TICKERS = {
    "^VIX": "VIX",
}


def _ingest_tickers(tickers: dict[str, str], period: str = "30d",
                    country_code: str = "GLB") -> int:
    """Fetch and store data for a set of Yahoo Finance tickers."""
    try:
        import yfinance as yf
    except ImportError:
        logger.error("yfinance not installed")
        return 0

    db = SessionLocal()
    total = 0

    try:
        for ticker_symbol, name in tickers.items():
            try:
                ticker = yf.Ticker(ticker_symbol)
                hist = ticker.history(period=period)

                if hist.empty:
                    logger.warning("No data for %s (%s)", ticker_symbol, name)
                    continue

                for date_idx, row in hist.iterrows():
                    dt = date_idx.to_pydatetime()
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)

                    prev_close = None
                    if len(hist) > 1:
                        idx_pos = hist.index.get_loc(date_idx)
                        if idx_pos > 0:
                            prev_close = hist.iloc[idx_pos - 1]["Close"]

                    daily_ret = None
                    if prev_close and prev_close > 0:
                        daily_ret = float(round(
                            (row["Close"] - prev_close) / prev_close * 100, 4
                        ))

                    def _f(v):
                        try:
                            f = float(v)
                            if f != f:  # NaN check
                                return None
                            return f
                        except (TypeError, ValueError):
                            return None

                    db.execute(text("""
                        INSERT INTO market_indices
                            (country_code, index_name, date, open_price,
                             close_price, high, low, volume, daily_return_pct)
                        VALUES (:cc, :name, :dt, :open, :close, :high, :low,
                                :vol, :ret)
                        ON CONFLICT (country_code, index_name, date) DO UPDATE
                        SET close_price = EXCLUDED.close_price,
                            high = EXCLUDED.high,
                            low = EXCLUDED.low,
                            volume = EXCLUDED.volume,
                            daily_return_pct = EXCLUDED.daily_return_pct,
                            open_price = EXCLUDED.open_price
                    """), {
                        "cc": country_code, "name": name, "dt": dt,
                        "open": _f(row.get("Open")),
                        "close": _f(row.get("Close")),
                        "high": _f(row.get("High")),
                        "low": _f(row.get("Low")),
                        "vol": _f(row.get("Volume")),
                        "ret": daily_ret,
                    })
                    total += 1

                logger.info("Ingested %d rows for %s", len(hist), name)

                db.commit()
            except Exception as e:
                db.rollback()
                logger.warning("Failed to fetch %s: %s", ticker_symbol, e)

    except Exception:
        logger.exception("Commodity ingestion failed")
        db.rollback()
    finally:
        db.close()

    return total


def ingest_commodity_prices(period: str = "90d") -> int:
    """Fetch and store commodity futures prices (oil, gold, wheat, etc.)."""
    logger.info("Ingesting commodity prices (%s)", period)
    count = _ingest_tickers(COMMODITY_TICKERS, period=period)
    logger.info("Commodity ingestion complete: %d data points", count)
    return count


def ingest_currency_rates(period: str = "90d") -> int:
    """Fetch and store major currency exchange rates."""
    logger.info("Ingesting currency rates (%s)", period)
    count = _ingest_tickers(CURRENCY_TICKERS, period=period)
    logger.info("Currency ingestion complete: %d data points", count)
    return count


def ingest_volatility(period: str = "90d") -> int:
    """Fetch and store VIX and other volatility measures."""
    logger.info("Ingesting volatility data (%s)", period)
    count = _ingest_tickers(VOLATILITY_TICKERS, period=period)
    logger.info("Volatility ingestion complete: %d data points", count)
    return count


async def run_commodity_ingestion():
    """Main entry point for commodity/currency/volatility ingestion."""
    import asyncio
    logger.info("Starting commodity data ingestion")
    total = 0
    total += await asyncio.to_thread(ingest_commodity_prices)
    total += await asyncio.to_thread(ingest_currency_rates)
    total += await asyncio.to_thread(ingest_volatility)
    logger.info("All commodity data ingestion complete: %d total points", total)
    return total


def get_commodity_correlations(commodity: str = "WTI Crude Oil",
                               days: int = 30) -> list[dict]:
    """
    Correlate commodity price movements with geopolitical events
    in relevant countries.
    """
    db = SessionLocal()
    results: list[dict] = []

    try:
        # Get commodity price data
        prices = db.execute(text("""
            SELECT date, close_price, daily_return_pct
            FROM market_indices
            WHERE index_name = :name
              AND date >= NOW() - INTERVAL :days
            ORDER BY date
        """), {"name": commodity, "days": f"{days} days"}).fetchall()

        if not prices:
            return results

        # Find days with significant moves (>2% absolute)
        big_moves = [
            {"date": p[0], "price": p[1], "return_pct": p[2]}
            for p in prices if p[2] is not None and abs(p[2]) > 2.0
        ]

        # Map commodities to relevant countries
        commodity_countries = {
            "WTI Crude Oil": ["USA", "SAU", "RUS", "IRN", "IRQ", "ARE", "VEN", "NGA", "LBY", "KWT"],
            "Brent Crude Oil": ["GBR", "SAU", "RUS", "IRN", "NGA", "NOR"],
            "Gold": ["USA", "CHN", "RUS", "AUS", "ZAF"],
            "Natural Gas": ["RUS", "USA", "QAT", "IRN", "NOR", "AUS"],
            "Wheat": ["RUS", "UKR", "USA", "CAN", "FRA", "AUS", "ARG"],
            "Corn": ["USA", "BRA", "ARG", "UKR", "CHN"],
            "Copper": ["CHL", "PER", "COD", "CHN", "AUS"],
        }
        relevant_countries = commodity_countries.get(commodity, [])

        # For each big move, find geopolitical events on that day
        from backend.models.news import NewsArticle
        for move in big_moves:
            d = move["date"]
            # News around that date in relevant countries
            articles = db.execute(text("""
                SELECT title, primary_country, sentiment_score, severity
                FROM news_articles
                WHERE published_at >= :start AND published_at < :end
                  AND primary_country = ANY(:countries)
                ORDER BY severity DESC NULLS LAST
                LIMIT 5
            """), {
                "start": d - __import__('datetime').timedelta(days=1),
                "end": d + __import__('datetime').timedelta(days=1),
                "countries": relevant_countries,
            }).fetchall()

            # GDELT events around that date
            events = db.execute(text("""
                SELECT event_category, actor1_country, actor2_country,
                       goldstein_scale, actor1_name, actor2_name, event_root_code
                FROM geopolitical_events
                WHERE event_date >= :start AND event_date < :end
                  AND (actor1_country = ANY(:countries)
                       OR actor2_country = ANY(:countries))
                ORDER BY ABS(goldstein_scale) DESC
                LIMIT 5
            """), {
                "start": d - __import__('datetime').timedelta(days=1),
                "end": d + __import__('datetime').timedelta(days=1),
                "countries": relevant_countries,
            }).fetchall()

            if articles or events:
                results.append({
                    "date": d.isoformat() if hasattr(d, 'isoformat') else str(d),
                    "commodity": commodity,
                    "price": move["price"],
                    "return_pct": move["return_pct"],
                    "direction": "spike" if move["return_pct"] > 0 else "crash",
                    "related_articles": [
                        {"title": a[0], "country": a[1],
                         "sentiment": a[2], "severity": a[3]}
                        for a in articles
                    ],
                    "related_events": [
                        {"category": e[0], "actors": f"{e[1] or '?'}-{e[2] or '?'}",
                         "goldstein": e[3],
                         "description": f"{e[4] or ''} vs {e[5] or ''} (code {e[6]})"}
                        for e in events
                    ],
                })

    except Exception:
        logger.exception("Commodity correlation failed")
    finally:
        db.close()

    return results

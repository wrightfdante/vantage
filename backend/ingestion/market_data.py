import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.relationships import MarketIndex, MARKET_INDICES

logger = logging.getLogger("vantage.markets")

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"


async def fetch_index_history(symbol: str, period_days: int = 365) -> list[dict]:
    """Fetch daily OHLCV from Yahoo Finance chart API."""
    params = {
        "range": f"{period_days}d",
        "interval": "1d",
        "includePrePost": "false",
    }
    headers = {"User-Agent": "Vantage/1.0"}

    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        try:
            resp = await client.get(
                YAHOO_CHART_URL.format(symbol=symbol),
                params=params,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as e:
            logger.warning(f"Yahoo Finance fetch failed for {symbol}: {e}")
            return []

    chart = data.get("chart", {}).get("result", [])
    if not chart:
        return []

    result = chart[0]
    timestamps = result.get("timestamp", [])
    quote = result.get("indicators", {}).get("quote", [{}])[0]

    opens = quote.get("open", [])
    closes = quote.get("close", [])
    highs = quote.get("high", [])
    lows = quote.get("low", [])
    volumes = quote.get("volume", [])

    rows = []
    prev_close = None
    for i, ts in enumerate(timestamps):
        close_val = closes[i] if i < len(closes) else None
        if close_val is None:
            continue

        daily_return = None
        if prev_close and prev_close > 0:
            daily_return = round((close_val - prev_close) / prev_close * 100, 4)
        prev_close = close_val

        rows.append({
            "date": datetime.fromtimestamp(ts, tz=timezone.utc),
            "open_price": opens[i] if i < len(opens) else None,
            "close_price": close_val,
            "high": highs[i] if i < len(highs) else None,
            "low": lows[i] if i < len(lows) else None,
            "volume": float(volumes[i]) if i < len(volumes) and volumes[i] else None,
            "daily_return_pct": daily_return,
        })

    return rows


async def ingest_market_index(country_code: str, symbol: str, index_name: str) -> int:
    """Fetch and store market data for a single index."""
    rows = await fetch_index_history(symbol, period_days=730)
    if not rows:
        return 0

    db: Session = SessionLocal()
    try:
        db_rows = [
            {
                "country_code": country_code,
                "index_name": index_name,
                **row,
            }
            for row in rows
        ]

        stmt = insert(MarketIndex).values(db_rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["country_code", "index_name", "date"],
            set_={
                "close_price": stmt.excluded.close_price,
                "open_price": stmt.excluded.open_price,
                "high": stmt.excluded.high,
                "low": stmt.excluded.low,
                "volume": stmt.excluded.volume,
                "daily_return_pct": stmt.excluded.daily_return_pct,
            },
        )
        db.execute(stmt)
        db.commit()
        return len(db_rows)

    except Exception as e:
        logger.error(f"Market data insert failed for {index_name}: {e}")
        db.rollback()
        return 0
    finally:
        db.close()


async def run_market_ingestion():
    """Ingest daily market data for all tracked indices."""
    logger.info("Starting market data ingestion")
    total = 0
    for country_code, (symbol, index_name) in MARKET_INDICES.items():
        count = await ingest_market_index(country_code, symbol, index_name)
        if count:
            logger.info(f"  {index_name} ({country_code}): {count} days")
        total += count
    logger.info(f"Market ingestion complete: {total} data points across {len(MARKET_INDICES)} indices")


async def run_market_daily_update():
    """Lighter update — only fetches the last 5 days to catch gaps."""
    logger.info("Running daily market update")
    total = 0
    for country_code, (symbol, index_name) in MARKET_INDICES.items():
        rows = await fetch_index_history(symbol, period_days=5)
        if not rows:
            continue

        db: Session = SessionLocal()
        try:
            db_rows = [{"country_code": country_code, "index_name": index_name, **row} for row in rows]
            stmt = insert(MarketIndex).values(db_rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=["country_code", "index_name", "date"],
                set_={
                    "close_price": stmt.excluded.close_price,
                    "daily_return_pct": stmt.excluded.daily_return_pct,
                },
            )
            db.execute(stmt)
            db.commit()
            total += len(db_rows)
        except Exception as e:
            logger.error(f"Daily market update failed for {index_name}: {e}")
            db.rollback()
        finally:
            db.close()

    logger.info(f"Daily market update complete: {total} records")

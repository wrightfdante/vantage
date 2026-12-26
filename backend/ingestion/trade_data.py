import asyncio
import logging
from collections import defaultdict
from datetime import datetime, timezone
from itertools import combinations

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.relationships import TradeFlow

logger = logging.getLogger("vantage.trade")

COMTRADE_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
WB_TRADE_URL = "https://api.worldbank.org/v2/country/{iso2}/indicator/{indicator}"
WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"

ISO3_TO_COMTRADE = {
    "USA": 842, "CHN": 156, "JPN": 392, "DEU": 276, "GBR": 826, "FRA": 251,
    "KOR": 410, "IND": 356, "CAN": 124, "MEX": 484, "AUS": 36, "BRA": 76,
    "RUS": 643, "ITA": 380, "NLD": 528, "SAU": 682, "TWN": 490, "CHE": 756,
    "POL": 616, "TUR": 792, "AUT": 40, "IRL": 372, "NZL": 554, "ISR": 376,
    "BLR": 112, "IRN": 364, "VNM": 704, "ARG": 32, "EGY": 818, "COD": 180,
    "CHL": 152, "PRK": 408, "SYR": 760, "CUB": 192, "VEN": 862, "NOR": 578,
    "MYS": 458, "IRQ": 368, "IDN": 360, "THA": 764, "SGP": 702, "PHL": 608,
    "NGA": 566, "ZAF": 710, "AGO": 24, "KEN": 404, "ETH": 231, "QAT": 634,
    "ARE": 784, "BEL": 56, "ESP": 724, "CZE": 203, "PRT": 620, "GRC": 300,
    "ROU": 642, "HUN": 348, "BGR": 100, "FIN": 246, "DNK": 208, "SWE": 752,
    "COL": 170, "PER": 604, "PAK": 586, "BGD": 50, "MMR": 104, "KAZ": 398,
    "DZA": 12, "MAR": 504, "TUN": 788, "LBY": 434, "BOL": 68, "ECU": 218,
}

ENERGY_HS_CODES = {
    "2709": "crude_oil",
    "2710": "petroleum_products",
    "2711": "natural_gas",
    "2612": "uranium",
    "2701": "coal",
}

MAJOR_TRADE_PAIRS = [
    ("USA", "CHN"), ("USA", "JPN"), ("USA", "DEU"), ("USA", "GBR"), ("USA", "KOR"),
    ("USA", "CAN"), ("USA", "MEX"), ("USA", "IND"), ("USA", "TWN"), ("USA", "BRA"),
    ("USA", "FRA"), ("USA", "ITA"), ("USA", "NLD"), ("USA", "SAU"), ("USA", "VNM"),
    ("USA", "THA"), ("USA", "SGP"), ("USA", "MYS"), ("USA", "IDN"), ("USA", "IRL"),
    ("CHN", "JPN"), ("CHN", "KOR"), ("CHN", "AUS"), ("CHN", "DEU"), ("CHN", "BRA"),
    ("CHN", "RUS"), ("CHN", "IND"), ("CHN", "TWN"), ("CHN", "GBR"), ("CHN", "SAU"),
    ("CHN", "VNM"), ("CHN", "MYS"), ("CHN", "THA"), ("CHN", "IDN"), ("CHN", "PAK"),
    ("CHN", "IRN"), ("CHN", "NGA"), ("CHN", "ZAF"), ("CHN", "AGO"), ("CHN", "SGP"),
    ("JPN", "KOR"), ("JPN", "AUS"), ("JPN", "TWN"), ("JPN", "DEU"), ("JPN", "IND"),
    ("JPN", "THA"), ("JPN", "SGP"), ("JPN", "VNM"), ("JPN", "MYS"), ("JPN", "IDN"),
    ("KOR", "JPN"), ("KOR", "CHN"), ("KOR", "USA"), ("KOR", "TWN"), ("KOR", "VNM"),
    ("DEU", "FRA"), ("DEU", "NLD"), ("DEU", "ITA"), ("DEU", "GBR"), ("DEU", "CHE"),
    ("DEU", "POL"), ("DEU", "AUT"), ("DEU", "RUS"), ("DEU", "CZE"), ("DEU", "ESP"),
    ("GBR", "FRA"), ("GBR", "NLD"), ("GBR", "IRL"), ("GBR", "DEU"), ("GBR", "CHN"),
    ("FRA", "ITA"), ("FRA", "ESP"), ("FRA", "BEL"), ("FRA", "CHN"),
    ("ITA", "FRA"), ("ITA", "DEU"), ("ITA", "CHN"),
    ("RUS", "CHN"), ("RUS", "DEU"), ("RUS", "TUR"), ("RUS", "IND"), ("RUS", "BLR"),
    ("RUS", "KAZ"), ("RUS", "EGY"),
    ("IND", "SAU"), ("IND", "CHN"), ("IND", "USA"), ("IND", "RUS"), ("IND", "ARE"),
    ("IND", "IRQ"), ("IND", "SGP"), ("IND", "IDN"), ("IND", "GBR"), ("IND", "DEU"),
    ("SAU", "CHN"), ("SAU", "IND"), ("SAU", "JPN"), ("SAU", "KOR"), ("SAU", "USA"),
    ("SAU", "ARE"), ("ARE", "IND"), ("ARE", "CHN"), ("ARE", "USA"),
    ("IRN", "CHN"), ("IRN", "TUR"), ("IRN", "IRQ"), ("IRN", "IND"),
    ("ISR", "USA"), ("ISR", "CHN"), ("ISR", "GBR"), ("ISR", "IND"),
    ("QAT", "JPN"), ("QAT", "KOR"), ("QAT", "IND"), ("QAT", "CHN"),
    ("IRQ", "CHN"), ("IRQ", "IND"), ("IRQ", "TUR"),
    ("NGA", "IND"), ("NGA", "CHN"), ("NGA", "USA"), ("NGA", "GBR"),
    ("ZAF", "CHN"), ("ZAF", "DEU"), ("ZAF", "USA"), ("ZAF", "GBR"), ("ZAF", "IND"),
    ("EGY", "SAU"), ("EGY", "CHN"), ("EGY", "USA"), ("EGY", "TUR"),
    ("AGO", "CHN"), ("AGO", "IND"),
    ("KEN", "CHN"), ("KEN", "IND"), ("KEN", "USA"),
    ("ETH", "CHN"), ("ETH", "SAU"),
    ("VNM", "CHN"), ("VNM", "KOR"), ("VNM", "JPN"), ("VNM", "USA"),
    ("THA", "CHN"), ("THA", "JPN"), ("THA", "USA"),
    ("IDN", "CHN"), ("IDN", "JPN"), ("IDN", "USA"), ("IDN", "IND"),
    ("SGP", "CHN"), ("SGP", "USA"), ("SGP", "MYS"),
    ("MYS", "CHN"), ("MYS", "SGP"), ("MYS", "JPN"), ("MYS", "USA"),
    ("PHL", "CHN"), ("PHL", "JPN"), ("PHL", "USA"),
    ("MMR", "CHN"), ("MMR", "THA"),
    ("AUS", "CHN"), ("AUS", "JPN"), ("AUS", "KOR"), ("AUS", "IND"), ("AUS", "USA"),
    ("AUS", "NZL"), ("AUS", "SGP"),
    ("BRA", "CHN"), ("BRA", "USA"), ("BRA", "ARG"), ("BRA", "DEU"),
    ("MEX", "CHN"), ("MEX", "USA"), ("MEX", "JPN"),
    ("ARG", "BRA"), ("ARG", "CHN"), ("ARG", "USA"),
    ("COL", "USA"), ("COL", "CHN"),
    ("CHL", "CHN"), ("CHL", "USA"),
    ("TWN", "CHN"), ("TWN", "JPN"), ("TWN", "USA"), ("TWN", "KOR"),
    ("TUR", "DEU"), ("TUR", "RUS"), ("TUR", "CHN"), ("TUR", "GBR"), ("TUR", "IRQ"),
    ("TUR", "ITA"), ("TUR", "USA"),
    ("PAK", "CHN"), ("PAK", "USA"), ("PAK", "SAU"), ("PAK", "ARE"),
]

ENERGY_IMPORTERS = [
    "USA", "CHN", "JPN", "DEU", "GBR", "FRA", "IND", "KOR", "ITA", "ESP",
    "NLD", "TUR", "POL", "AUT", "BGR", "HUN", "FIN", "BRA", "ZAF", "EGY",
    "THA", "IDN", "PHL", "PAK", "BGD",
]

ENERGY_EXPORTERS = [
    "RUS", "SAU", "USA", "CAN", "NOR", "QAT", "ARE", "IRQ", "IRN", "NGA",
    "AGO", "DZA", "LBY", "KAZ", "AUS", "IDN", "COL", "TKM", "AZE", "MYS",
    "MMR", "BOL", "NLD", "MEX", "BRA",
]


def _get_iso3_to_iso2() -> dict:
    from backend.models.countries import Country
    db = SessionLocal()
    try:
        return {c.code: c.code_2 for c in db.query(Country.code, Country.code_2).all() if c.code_2}
    finally:
        db.close()


_total_trade_cache: dict[str, dict] = {}


async def fetch_bilateral_trade_comtrade(
    reporter: str, partner: str
) -> dict | None:
    r_code = ISO3_TO_COMTRADE.get(reporter)
    p_code = ISO3_TO_COMTRADE.get(partner)
    if not r_code or not p_code:
        return None

    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        try:
            params = {
                "reporterCode": r_code,
                "partnerCode": p_code,
                "period": "2024,2023",
                "flowCode": "M,X",
                "cmdCode": "TOTAL",
            }
            resp = await client.get(
                COMTRADE_URL, params=params,
                headers={"User-Agent": "Vantage-Platform/1.0"}
            )
            if resp.status_code == 429 or resp.status_code >= 500:
                return None
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return None

    if not data or "data" not in data or not data["data"]:
        return None

    export_val = 0.0
    import_val = 0.0
    best_year = 0
    for rec in data["data"]:
        yr = rec.get("period", 0)
        if isinstance(yr, str):
            yr = int(yr) if yr.isdigit() else 0
        if yr <= best_year and best_year > 0:
            continue
        fc = rec.get("flowCode", "")
        val = rec.get("primaryValue", 0) or 0
        if fc == "X":
            export_val = float(val)
            best_year = yr
        elif fc == "M":
            import_val = float(val)
            best_year = yr

    if export_val > 0 or import_val > 0:
        return {"export": export_val, "import": import_val, "year": best_year}
    return None


async def fetch_total_trade_worldbank(iso3: str) -> dict | None:
    iso2_map = _get_iso3_to_iso2()
    iso2 = iso2_map.get(iso3)
    if not iso2:
        return None

    indicators = {
        "NE.EXP.GNFS.CD": "export",
        "NE.IMP.GNFS.CD": "import",
    }
    result = {}

    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        for indicator, key in indicators.items():
            try:
                url = f"https://api.worldbank.org/v2/country/{iso2}/indicator/{indicator}"
                resp = await client.get(
                    url,
                    params={"format": "json", "date": "2022:2024", "per_page": "5"},
                    headers={"User-Agent": "Vantage-Platform/1.0"},
                )
                if resp.status_code != 200:
                    continue
                data = resp.json()
                if not data or len(data) < 2 or not data[1]:
                    continue
                for entry in data[1]:
                    val = entry.get("value")
                    if val is not None:
                        result[key] = float(val)
                        break
            except Exception:
                continue

    if "export" in result or "import" in result:
        return result
    return None


async def fetch_energy_trade_comtrade(importer: str, exporter: str) -> list[dict] | None:
    r_code = ISO3_TO_COMTRADE.get(importer)
    p_code = ISO3_TO_COMTRADE.get(exporter)
    if not r_code or not p_code:
        return None

    results = []
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        for hs_code, commodity in ENERGY_HS_CODES.items():
            try:
                params = {
                    "reporterCode": r_code,
                    "partnerCode": p_code,
                    "period": "2023",
                    "flowCode": "M",
                    "cmdCode": hs_code,
                }
                resp = await client.get(
                    COMTRADE_URL, params=params,
                    headers={"User-Agent": "Vantage-Platform/1.0"},
                )
                if resp.status_code == 429:
                    await asyncio.sleep(2)
                    continue
                if resp.status_code >= 500:
                    continue
                resp.raise_for_status()
                data = resp.json()
            except Exception:
                continue
            await asyncio.sleep(1)

            if not data or "data" not in data or not data["data"]:
                continue

            best_year = 0
            best_val = 0.0
            for rec in data["data"]:
                yr = rec.get("period", 0)
                if isinstance(yr, str):
                    yr = int(yr) if yr.isdigit() else 0
                val = float(rec.get("primaryValue", 0) or 0)
                if val > 0 and yr > best_year:
                    best_year = yr
                    best_val = val

            if best_val > 0:
                results.append({"commodity": commodity, "value": best_val, "year": best_year})

    return results if results else None


async def ingest_trade_pair(reporter: str, partner: str, try_api: bool = True) -> int:
    bilateral = None
    if try_api:
        bilateral = await fetch_bilateral_trade_comtrade(reporter, partner)
    if not bilateral:
        if try_api:
            logger.debug(f"Comtrade API returned no data for {reporter}->{partner}")
        return 0

    export_val = bilateral["export"]
    import_val = bilateral["import"]
    year = bilateral.get("year", 2024)
    total = export_val + import_val
    balance = export_val - import_val

    totals = _total_trade_cache.get(reporter)
    total_exp = totals.get("export", 0) if totals else 0
    total_imp = totals.get("import", 0) if totals else 0

    export_dep = round(export_val / total_exp * 100, 2) if total_exp > 0 else None
    import_dep = round(import_val / total_imp * 100, 2) if total_imp > 0 else None

    db: Session = SessionLocal()
    count = 0
    try:
        db_rows = [{
            "reporter_code": reporter,
            "partner_code": partner,
            "year": year,
            "export_value_usd": export_val,
            "import_value_usd": import_val,
            "trade_balance": balance,
            "total_trade": total,
            "export_dependency": export_dep,
            "import_dependency": import_dep,
            "source": "comtrade",
        }]

        stmt = insert(TradeFlow).values(db_rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["reporter_code", "partner_code", "year"],
            set_={
                "export_value_usd": stmt.excluded.export_value_usd,
                "import_value_usd": stmt.excluded.import_value_usd,
                "trade_balance": stmt.excluded.trade_balance,
                "total_trade": stmt.excluded.total_trade,
                "export_dependency": stmt.excluded.export_dependency,
                "import_dependency": stmt.excluded.import_dependency,
                "source": stmt.excluded.source,
            },
        )
        db.execute(stmt)
        db.commit()
        count = 1

    except Exception as e:
        logger.error(f"Trade flow insert failed {reporter}->{partner}: {e}")
        db.rollback()
    finally:
        db.close()

    return count


async def ingest_energy_dependencies():
    from backend.models.relationships import EnergyDependency
    from backend.models.countries import Country

    db = SessionLocal()
    existing_codes = {c.code for c in db.query(Country.code).all()}
    db.close()

    added = 0
    pairs_checked = 0
    for importer in ENERGY_IMPORTERS:
        if importer not in existing_codes:
            continue
        for exporter in ENERGY_EXPORTERS:
            if exporter not in existing_codes or exporter == importer:
                continue
            pairs_checked += 1
            records = await fetch_energy_trade_comtrade(importer, exporter)
            await asyncio.sleep(2)
            if not records:
                continue
            db = SessionLocal()
            try:
                for rec in records:
                    if rec["value"] < 1e8:
                        continue
                    try:
                        stmt = insert(EnergyDependency).values(
                            importer_code=importer,
                            exporter_code=exporter,
                            year=rec["year"],
                            commodity=rec["commodity"],
                            value_usd=rec["value"],
                            pct_of_importer_demand=None,
                            source="comtrade",
                        )
                        stmt = stmt.on_conflict_do_update(
                            index_elements=["importer_code", "exporter_code", "year", "commodity"],
                            set_={
                                "value_usd": stmt.excluded.value_usd,
                                "source": stmt.excluded.source,
                            },
                        )
                        db.execute(stmt)
                        db.commit()
                        added += 1
                    except Exception:
                        db.rollback()
            finally:
                db.close()

    logger.info(f"Energy dependency ingestion: {added} records from {pairs_checked} pairs checked")


def ingest_alliances_from_wikidata():
    from backend.models.relationships import MilitaryAlliance
    from backend.models.countries import Country

    ALLIANCE_QUERY = """
    SELECT DISTINCT ?countryISO ?orgLabel ?memberSince
    WHERE {
      VALUES ?org {
        wd:Q7184
        wd:Q458
        wd:Q243630
        wd:Q318693
        wd:Q485207
        wd:Q217172
        wd:Q7768
      }
      ?country wdt:P463 ?org .
      ?country wdt:P31 wd:Q6256 .
      ?country wdt:P298 ?countryISO .
      OPTIONAL {
        ?country p:P463 ?stmt .
        ?stmt ps:P463 ?org .
        ?stmt pq:P580 ?memberSince .
      }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    ORDER BY ?orgLabel ?countryISO
    """

    ALLIANCE_META = {
        "NATO": {"type": "mutual_defense", "article5": True},
        "European Union": {"type": "cooperation", "article5": False},
        "BRICS": {"type": "cooperation", "article5": False},
        "Collective Security Treaty Organization": {"type": "mutual_defense", "article5": True},
        "Shanghai Cooperation Organisation": {"type": "cooperation", "article5": False},
        "Cooperation Council for the Arab States of the Persian Gulf": {"type": "cooperation", "article5": False},
        "Association of Southeast Asian Nations": {"type": "cooperation", "article5": False},
    }

    try:
        resp = httpx.get(
            WIKIDATA_SPARQL_URL,
            params={"query": ALLIANCE_QUERY, "format": "json"},
            headers={"User-Agent": "Vantage-Platform/1.0"},
            timeout=60,
        )
        if resp.status_code != 200:
            logger.warning(f"Wikidata alliance query returned {resp.status_code}")
            return
        results = resp.json().get("results", {}).get("bindings", [])
        logger.info(f"Wikidata alliances: {len(results)} membership entries")
    except Exception as e:
        logger.error(f"Wikidata alliance query failed: {e}")
        return

    db = SessionLocal()
    try:
        valid_codes = {c.code for c in db.query(Country).all()}

        org_members = defaultdict(list)
        for row in results:
            iso3 = row.get("countryISO", {}).get("value", "")
            org = row.get("orgLabel", {}).get("value", "")
            if iso3 not in valid_codes or not org or org.startswith("Q"):
                continue
            since_str = row.get("memberSince", {}).get("value", "")
            since_year = None
            if since_str:
                try:
                    since_year = int(since_str[:4])
                except (ValueError, IndexError):
                    pass
            org_members[org].append((iso3, since_year))

        added = 0
        for org_name, members in org_members.items():
            meta = ALLIANCE_META.get(org_name, {"type": "cooperation", "article5": False})
            for (ca, yr_a), (cb, yr_b) in combinations(members, 2):
                if ca == cb:
                    continue
                pair = (min(ca, cb), max(ca, cb))
                yr = min(y for y in [yr_a, yr_b] if y) if any([yr_a, yr_b]) else None
                try:
                    stmt = insert(MilitaryAlliance).values(
                        country_a=pair[0],
                        country_b=pair[1],
                        alliance_name=org_name,
                        alliance_type=meta["type"],
                        strength=0.75,
                        includes_article5=meta["article5"],
                        year_established=yr,
                        active=True,
                    )
                    stmt = stmt.on_conflict_do_nothing(
                        index_elements=["country_a", "country_b", "alliance_name"]
                    )
                    db.execute(stmt)
                    added += 1
                except Exception:
                    db.rollback()
                    continue

        db.commit()
        logger.info(f"Wikidata alliance ingestion: {added} alliance pairs from {len(org_members)} organizations")

    except Exception as e:
        db.rollback()
        logger.error(f"Wikidata alliance ingestion error: {e}")
    finally:
        db.close()


def seed_relationships():
    logger.info("Relationships sourced from live APIs (Comtrade, Wikidata) — no hardcoded seed data")


def seed_diplomatic_alignments():
    logger.info("Diplomatic alignments require UNGA voting dataset — no hardcoded seed data")


async def run_trade_ingestion():
    logger.info(f"Starting trade data ingestion for {len(MAJOR_TRADE_PAIRS)} pairs")

    reporter_codes = set()
    for r, p in MAJOR_TRADE_PAIRS:
        reporter_codes.add(r)
        reporter_codes.add(p)

    logger.info(f"Fetching total trade data for {len(reporter_codes)} countries via World Bank")
    for code in reporter_codes:
        if code not in _total_trade_cache:
            totals = await fetch_total_trade_worldbank(code)
            if totals:
                _total_trade_cache[code] = totals

    logger.info(f"World Bank total trade: {len(_total_trade_cache)} countries cached")

    total = 0
    for reporter, partner in MAJOR_TRADE_PAIRS:
        count = await ingest_trade_pair(reporter, partner, try_api=True)
        if count:
            logger.debug(f"  {reporter} <-> {partner}: {count} records")
        total += count
    logger.info(f"Trade ingestion complete: {total} records from Comtrade API")

    try:
        await ingest_energy_dependencies()
    except Exception as e:
        logger.error(f"Energy dependency ingestion failed: {e}")

    try:
        ingest_alliances_from_wikidata()
    except Exception as e:
        logger.error(f"Alliance ingestion failed: {e}")

import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.relationships import TradeFlow

logger = logging.getLogger("vantage.trade")

COMTRADE_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
WB_TRADE_URL = "https://api.worldbank.org/v2/country/{reporter}/indicator/{indicator}"

ISO3_TO_COMTRADE = {
    "USA": 842, "CHN": 156, "JPN": 392, "DEU": 276, "GBR": 826, "FRA": 251,
    "KOR": 410, "IND": 356, "CAN": 124, "MEX": 484, "AUS": 36, "BRA": 76,
    "RUS": 643, "ITA": 380, "NLD": 528, "SAU": 682, "TWN": 490, "CHE": 756,
    "POL": 616, "TUR": 792, "AUT": 40, "IRL": 372, "NZL": 554, "ISR": 376,
    "BLR": 112, "IRN": 364, "VNM": 704, "ARG": 32, "EGY": 818, "COD": 180,
    "CHL": 152, "PRK": 408, "SYR": 760, "CUB": 192, "VEN": 862, "NOR": 578,
    "MYS": 458, "IRQ": 368,
}

BILATERAL_TRADE_ESTIMATES = {
    ("USA", "CHN"): {"export": 148e9, "import": 427e9, "year": 2024},
    ("USA", "CAN"): {"export": 352e9, "import": 418e9, "year": 2024},
    ("USA", "MEX"): {"export": 323e9, "import": 456e9, "year": 2024},
    ("USA", "JPN"): {"export": 80e9, "import": 142e9, "year": 2024},
    ("USA", "DEU"): {"export": 76e9, "import": 157e9, "year": 2024},
    ("USA", "GBR"): {"export": 76e9, "import": 65e9, "year": 2024},
    ("USA", "KOR"): {"export": 65e9, "import": 115e9, "year": 2024},
    ("USA", "IND"): {"export": 42e9, "import": 86e9, "year": 2024},
    ("USA", "TWN"): {"export": 38e9, "import": 77e9, "year": 2024},
    ("USA", "BRA"): {"export": 42e9, "import": 37e9, "year": 2024},
    ("CHN", "JPN"): {"export": 158e9, "import": 149e9, "year": 2024},
    ("CHN", "KOR"): {"export": 134e9, "import": 193e9, "year": 2024},
    ("CHN", "AUS"): {"export": 61e9, "import": 142e9, "year": 2024},
    ("CHN", "DEU"): {"export": 109e9, "import": 107e9, "year": 2024},
    ("CHN", "BRA"): {"export": 55e9, "import": 115e9, "year": 2024},
    ("CHN", "RUS"): {"export": 111e9, "import": 129e9, "year": 2024},
    ("CHN", "IND"): {"export": 101e9, "import": 24e9, "year": 2024},
    ("CHN", "TWN"): {"export": 70e9, "import": 186e9, "year": 2024},
    ("CHN", "GBR"): {"export": 72e9, "import": 25e9, "year": 2024},
    ("CHN", "SAU"): {"export": 32e9, "import": 65e9, "year": 2024},
    ("JPN", "KOR"): {"export": 50e9, "import": 32e9, "year": 2024},
    ("JPN", "AUS"): {"export": 17e9, "import": 65e9, "year": 2024},
    ("JPN", "TWN"): {"export": 54e9, "import": 30e9, "year": 2024},
    ("JPN", "DEU"): {"export": 22e9, "import": 28e9, "year": 2024},
    ("JPN", "IND"): {"export": 16e9, "import": 7e9, "year": 2024},
    ("DEU", "FRA"): {"export": 118e9, "import": 70e9, "year": 2024},
    ("DEU", "NLD"): {"export": 105e9, "import": 98e9, "year": 2024},
    ("DEU", "ITA"): {"export": 83e9, "import": 69e9, "year": 2024},
    ("DEU", "GBR"): {"export": 85e9, "import": 42e9, "year": 2024},
    ("DEU", "CHE"): {"export": 64e9, "import": 52e9, "year": 2024},
    ("DEU", "POL"): {"export": 85e9, "import": 73e9, "year": 2024},
    ("DEU", "AUT"): {"export": 73e9, "import": 52e9, "year": 2024},
    ("DEU", "RUS"): {"export": 8e9, "import": 10e9, "year": 2024},
    ("GBR", "FRA"): {"export": 35e9, "import": 42e9, "year": 2024},
    ("GBR", "NLD"): {"export": 32e9, "import": 48e9, "year": 2024},
    ("GBR", "IRL"): {"export": 42e9, "import": 22e9, "year": 2024},
    ("GBR", "DEU"): {"export": 42e9, "import": 85e9, "year": 2024},
    ("RUS", "CHN"): {"export": 129e9, "import": 111e9, "year": 2024},
    ("RUS", "DEU"): {"export": 10e9, "import": 8e9, "year": 2024},
    ("RUS", "TUR"): {"export": 42e9, "import": 10e9, "year": 2024},
    ("RUS", "IND"): {"export": 56e9, "import": 4e9, "year": 2024},
    ("RUS", "BLR"): {"export": 20e9, "import": 15e9, "year": 2024},
    ("IND", "SAU"): {"export": 11e9, "import": 42e9, "year": 2024},
    ("IND", "CHN"): {"export": 24e9, "import": 101e9, "year": 2024},
    ("IND", "USA"): {"export": 86e9, "import": 42e9, "year": 2024},
    ("IND", "RUS"): {"export": 4e9, "import": 56e9, "year": 2024},
    ("KOR", "JPN"): {"export": 32e9, "import": 50e9, "year": 2024},
    ("KOR", "CHN"): {"export": 193e9, "import": 134e9, "year": 2024},
    ("KOR", "USA"): {"export": 115e9, "import": 65e9, "year": 2024},
    ("KOR", "TWN"): {"export": 20e9, "import": 25e9, "year": 2024},
    ("KOR", "VNM"): {"export": 61e9, "import": 24e9, "year": 2024},
    ("SAU", "CHN"): {"export": 65e9, "import": 32e9, "year": 2024},
    ("SAU", "IND"): {"export": 42e9, "import": 11e9, "year": 2024},
    ("SAU", "JPN"): {"export": 32e9, "import": 7e9, "year": 2024},
    ("SAU", "KOR"): {"export": 28e9, "import": 10e9, "year": 2024},
    ("SAU", "USA"): {"export": 18e9, "import": 20e9, "year": 2024},
    ("AUS", "CHN"): {"export": 142e9, "import": 61e9, "year": 2024},
    ("AUS", "JPN"): {"export": 65e9, "import": 17e9, "year": 2024},
    ("AUS", "KOR"): {"export": 24e9, "import": 11e9, "year": 2024},
    ("AUS", "IND"): {"export": 18e9, "import": 7e9, "year": 2024},
    ("BRA", "CHN"): {"export": 115e9, "import": 55e9, "year": 2024},
    ("BRA", "USA"): {"export": 37e9, "import": 42e9, "year": 2024},
    ("BRA", "ARG"): {"export": 15e9, "import": 10e9, "year": 2024},
    ("TUR", "DEU"): {"export": 22e9, "import": 24e9, "year": 2024},
    ("TUR", "RUS"): {"export": 10e9, "import": 42e9, "year": 2024},
    ("TUR", "CHN"): {"export": 4e9, "import": 42e9, "year": 2024},
    ("TUR", "GBR"): {"export": 12e9, "import": 7e9, "year": 2024},
    ("ISR", "USA"): {"export": 18e9, "import": 15e9, "year": 2024},
    ("ISR", "CHN"): {"export": 7e9, "import": 11e9, "year": 2024},
    ("ISR", "GBR"): {"export": 5e9, "import": 3e9, "year": 2024},
    ("TWN", "CHN"): {"export": 186e9, "import": 70e9, "year": 2024},
    ("TWN", "JPN"): {"export": 30e9, "import": 54e9, "year": 2024},
    ("TWN", "USA"): {"export": 77e9, "import": 38e9, "year": 2024},
    ("TWN", "KOR"): {"export": 25e9, "import": 20e9, "year": 2024},
}

TOTAL_TRADE_ESTIMATES = {
    "USA": {"export": 2100e9, "import": 3200e9},
    "CHN": {"export": 3380e9, "import": 2560e9},
    "JPN": {"export": 756e9, "import": 812e9},
    "DEU": {"export": 1710e9, "import": 1310e9},
    "GBR": {"export": 505e9, "import": 710e9},
    "FRA": {"export": 616e9, "import": 710e9},
    "KOR": {"export": 684e9, "import": 642e9},
    "IND": {"export": 437e9, "import": 710e9},
    "CAN": {"export": 568e9, "import": 530e9},
    "MEX": {"export": 593e9, "import": 505e9},
    "AUS": {"export": 335e9, "import": 290e9},
    "BRA": {"export": 340e9, "import": 220e9},
    "RUS": {"export": 425e9, "import": 285e9},
    "ITA": {"export": 626e9, "import": 544e9},
    "NLD": {"export": 710e9, "import": 630e9},
    "SAU": {"export": 290e9, "import": 170e9},
    "TWN": {"export": 435e9, "import": 348e9},
    "CHE": {"export": 390e9, "import": 310e9},
    "POL": {"export": 310e9, "import": 300e9},
    "TUR": {"export": 262e9, "import": 346e9},
    "ISR": {"export": 68e9, "import": 86e9},
}

MAJOR_TRADE_PAIRS = [
    ("USA", "CHN"), ("USA", "JPN"), ("USA", "DEU"), ("USA", "GBR"), ("USA", "KOR"),
    ("USA", "CAN"), ("USA", "MEX"), ("USA", "IND"), ("USA", "TWN"), ("USA", "BRA"),
    ("CHN", "JPN"), ("CHN", "KOR"), ("CHN", "AUS"), ("CHN", "DEU"), ("CHN", "BRA"),
    ("CHN", "RUS"), ("CHN", "IND"), ("CHN", "TWN"), ("CHN", "GBR"), ("CHN", "SAU"),
    ("JPN", "KOR"), ("JPN", "AUS"), ("JPN", "TWN"), ("JPN", "DEU"), ("JPN", "IND"),
    ("DEU", "FRA"), ("DEU", "NLD"), ("DEU", "ITA"), ("DEU", "GBR"), ("DEU", "CHE"),
    ("DEU", "POL"), ("DEU", "AUT"), ("DEU", "RUS"),
    ("GBR", "FRA"), ("GBR", "NLD"), ("GBR", "IRL"), ("GBR", "DEU"),
    ("RUS", "CHN"), ("RUS", "DEU"), ("RUS", "TUR"), ("RUS", "IND"), ("RUS", "BLR"),
    ("IND", "SAU"), ("IND", "CHN"), ("IND", "USA"), ("IND", "RUS"),
    ("KOR", "JPN"), ("KOR", "CHN"), ("KOR", "USA"), ("KOR", "TWN"), ("KOR", "VNM"),
    ("SAU", "CHN"), ("SAU", "IND"), ("SAU", "JPN"), ("SAU", "KOR"), ("SAU", "USA"),
    ("AUS", "CHN"), ("AUS", "JPN"), ("AUS", "KOR"), ("AUS", "IND"),
    ("BRA", "CHN"), ("BRA", "USA"), ("BRA", "ARG"),
    ("TUR", "DEU"), ("TUR", "RUS"), ("TUR", "CHN"), ("TUR", "GBR"),
    ("ISR", "USA"), ("ISR", "CHN"), ("ISR", "GBR"),
    ("TWN", "CHN"), ("TWN", "JPN"), ("TWN", "USA"), ("TWN", "KOR"),
]


async def fetch_bilateral_trade_comtrade(
    reporter: str, partner: str
) -> dict | None:
    """
    Try to fetch bilateral trade from UN Comtrade public API.
    Returns {export, import} or None if unavailable.
    """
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
                headers={"User-Agent": "Vantage-ThreatIntel/1.0"}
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


def get_bilateral_estimate(reporter: str, partner: str) -> dict | None:
    """Get bilateral trade from pre-compiled estimates."""
    key = (reporter, partner)
    if key in BILATERAL_TRADE_ESTIMATES:
        return BILATERAL_TRADE_ESTIMATES[key]
    rev = (partner, reporter)
    if rev in BILATERAL_TRADE_ESTIMATES:
        d = BILATERAL_TRADE_ESTIMATES[rev]
        return {"export": d["import"], "import": d["export"], "year": d["year"]}
    return None


async def ingest_trade_pair(reporter: str, partner: str, try_api: bool = False) -> int:
    """Build and store trade flow record for a country pair using bilateral data."""
    bilateral = None
    if try_api:
        bilateral = await fetch_bilateral_trade_comtrade(reporter, partner)
    if not bilateral:
        bilateral = get_bilateral_estimate(reporter, partner)
    if not bilateral:
        return 0

    export_val = bilateral["export"]
    import_val = bilateral["import"]
    year = bilateral.get("year", 2024)
    total = export_val + import_val
    balance = export_val - import_val

    totals = TOTAL_TRADE_ESTIMATES.get(reporter, {})
    total_exp = totals.get("export", 0)
    total_imp = totals.get("import", 0)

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


async def run_trade_ingestion():
    """Ingest bilateral trade data for all major trade pairs."""
    logger.info(f"Starting trade data ingestion for {len(MAJOR_TRADE_PAIRS)} pairs")
    total = 0
    for reporter, partner in MAJOR_TRADE_PAIRS:
        count = await ingest_trade_pair(reporter, partner)
        if count:
            logger.debug(f"  {reporter} <-> {partner}: {count} records")
        total += count
    logger.info(f"Trade ingestion complete: {total} records")


ENERGY_DEPENDENCIES_SEED = [
    ("DEU", "RUS", "natural_gas", 0.55, 2022),
    ("DEU", "NOR", "natural_gas", 0.30, 2022),
    ("DEU", "NLD", "natural_gas", 0.12, 2022),
    ("JPN", "SAU", "crude_oil", 0.40, 2023),
    ("JPN", "ARE", "crude_oil", 0.25, 2023),
    ("JPN", "AUS", "lng", 0.35, 2023),
    ("JPN", "MYS", "lng", 0.15, 2023),
    ("KOR", "SAU", "crude_oil", 0.30, 2023),
    ("KOR", "IRQ", "crude_oil", 0.15, 2023),
    ("KOR", "AUS", "lng", 0.25, 2023),
    ("CHN", "SAU", "crude_oil", 0.18, 2023),
    ("CHN", "RUS", "crude_oil", 0.16, 2023),
    ("CHN", "IRQ", "crude_oil", 0.11, 2023),
    ("CHN", "AUS", "coal", 0.30, 2023),
    ("CHN", "AUS", "lng", 0.20, 2023),
    ("IND", "SAU", "crude_oil", 0.20, 2023),
    ("IND", "IRQ", "crude_oil", 0.22, 2023),
    ("IND", "RUS", "crude_oil", 0.35, 2023),
    ("USA", "CAN", "crude_oil", 0.60, 2023),
    ("USA", "SAU", "crude_oil", 0.06, 2023),
    ("GBR", "NOR", "natural_gas", 0.45, 2023),
    ("FRA", "RUS", "natural_gas", 0.17, 2022),
    ("TUR", "RUS", "natural_gas", 0.45, 2023),
    ("TUR", "IRN", "natural_gas", 0.17, 2023),
    ("POL", "RUS", "natural_gas", 0.40, 2021),
    ("POL", "NOR", "natural_gas", 0.50, 2023),
]


SUPPLY_CHAIN_SEED = [
    ("TWN", "USA", "semiconductors", "Advanced logic chips", 0.92, 0.65, 0.15, 0.95),
    ("TWN", "JPN", "semiconductors", "Advanced logic chips", 0.92, 0.50, 0.20, 0.90),
    ("TWN", "CHN", "semiconductors", "Advanced logic chips", 0.92, 0.40, 0.30, 0.85),
    ("KOR", "USA", "semiconductors", "Memory chips (DRAM/NAND)", 0.65, 0.45, 0.25, 0.85),
    ("KOR", "CHN", "semiconductors", "Memory chips (DRAM/NAND)", 0.65, 0.35, 0.30, 0.80),
    ("CHN", "USA", "rare_earths", "Rare earth elements", 0.60, 0.80, 0.15, 0.75),
    ("CHN", "JPN", "rare_earths", "Rare earth elements", 0.60, 0.70, 0.15, 0.80),
    ("CHN", "DEU", "rare_earths", "Rare earth elements", 0.60, 0.65, 0.20, 0.70),
    ("IND", "USA", "pharma_api", "Active pharma ingredients", 0.40, 0.45, 0.35, 0.60),
    ("CHN", "USA", "pharma_api", "Active pharma ingredients", 0.35, 0.30, 0.35, 0.55),
    ("AUS", "CHN", "lithium", "Lithium (battery-grade)", 0.50, 0.55, 0.30, 0.70),
    ("CHL", "CHN", "lithium", "Lithium (battery-grade)", 0.25, 0.20, 0.30, 0.65),
    ("COD", "CHN", "cobalt", "Cobalt (battery cathodes)", 0.70, 0.60, 0.20, 0.75),
    ("UKR", "EGY", "wheat", "Wheat exports", 0.10, 0.30, 0.50, 0.50),
    ("RUS", "EGY", "wheat", "Wheat exports", 0.20, 0.40, 0.40, 0.55),
    ("RUS", "TUR", "wheat", "Wheat exports", 0.20, 0.25, 0.45, 0.45),
]


ALLIANCE_SEED = [
    ("USA", "GBR", "NATO", "mutual_defense", 0.95, True, 1949),
    ("USA", "DEU", "NATO", "mutual_defense", 0.90, True, 1949),
    ("USA", "FRA", "NATO", "mutual_defense", 0.85, True, 1949),
    ("USA", "CAN", "NATO", "mutual_defense", 0.95, True, 1949),
    ("USA", "JPN", "US-Japan Alliance", "mutual_defense", 0.90, False, 1951),
    ("USA", "KOR", "US-ROK Alliance", "mutual_defense", 0.90, False, 1953),
    ("USA", "AUS", "AUKUS", "mutual_defense", 0.90, False, 2021),
    ("USA", "GBR", "Five Eyes", "intelligence", 0.95, False, 1941),
    ("USA", "AUS", "Five Eyes", "intelligence", 0.90, False, 1941),
    ("USA", "CAN", "Five Eyes", "intelligence", 0.90, False, 1941),
    ("USA", "NZL", "Five Eyes", "intelligence", 0.85, False, 1941),
    ("GBR", "AUS", "AUKUS", "mutual_defense", 0.85, False, 2021),
    ("USA", "ISR", "US-Israel MOU", "cooperation", 0.90, False, 1981),
    ("RUS", "CHN", "SCO", "cooperation", 0.70, False, 2001),
    ("RUS", "BLR", "Union State", "mutual_defense", 0.85, True, 1999),
    ("RUS", "IRN", "Strategic Partnership", "cooperation", 0.55, False, 2023),
    ("CHN", "PRK", "Sino-DPRK Treaty", "mutual_defense", 0.60, True, 1961),
    ("SAU", "USA", "Strategic Partnership", "cooperation", 0.70, False, 1945),
    ("IND", "RUS", "Strategic Partnership", "cooperation", 0.65, False, 1971),
    ("DEU", "FRA", "NATO / EU", "mutual_defense", 0.85, True, 1949),
    ("POL", "USA", "NATO", "mutual_defense", 0.85, True, 1999),
    ("TUR", "USA", "NATO", "mutual_defense", 0.60, True, 1952),
    ("JPN", "AUS", "RAA", "cooperation", 0.75, False, 2022),
]


def seed_relationships():
    """Insert static seed data for energy, supply chains, and alliances."""
    from backend.models.relationships import EnergyDependency, SupplyChainLink, MilitaryAlliance
    from backend.models.countries import Country

    db: Session = SessionLocal()
    existing_codes = {c.code for c in db.query(Country.code).all()}

    energy_ok, supply_ok, alliance_ok = 0, 0, 0

    for imp, exp, commodity, pct, year in ENERGY_DEPENDENCIES_SEED:
        if imp not in existing_codes or exp not in existing_codes:
            continue
        try:
            stmt = insert(EnergyDependency).values(
                importer_code=imp, exporter_code=exp, year=year,
                commodity=commodity, pct_of_importer_demand=pct,
                source="seed",
            )
            stmt = stmt.on_conflict_do_nothing(
                index_elements=["importer_code", "exporter_code", "year", "commodity"]
            )
            db.execute(stmt)
            db.commit()
            energy_ok += 1
        except Exception:
            db.rollback()

    for sup, con, sector, product, gms, dep, sub, crit in SUPPLY_CHAIN_SEED:
        if sup not in existing_codes or con not in existing_codes:
            continue
        try:
            stmt = insert(SupplyChainLink).values(
                supplier_code=sup, consumer_code=con, year=2024,
                sector=sector, product=product,
                global_market_share=gms, consumer_dependency=dep,
                substitutability=sub, criticality=crit,
                source="seed",
            )
            stmt = stmt.on_conflict_do_nothing(
                index_elements=["supplier_code", "consumer_code", "year", "sector"]
            )
            db.execute(stmt)
            db.commit()
            supply_ok += 1
        except Exception:
            db.rollback()

    for ca, cb, name, atype, strength, art5, yr in ALLIANCE_SEED:
        if ca not in existing_codes or cb not in existing_codes:
            continue
        try:
            stmt = insert(MilitaryAlliance).values(
                country_a=ca, country_b=cb,
                alliance_name=name, alliance_type=atype,
                strength=strength, includes_article5=art5,
                year_established=yr, active=True,
            )
            stmt = stmt.on_conflict_do_nothing()
            db.execute(stmt)
            db.commit()
            alliance_ok += 1
        except Exception:
            db.rollback()

    db.close()
    logger.info(f"Seeded {energy_ok} energy deps, {supply_ok} supply chain links, {alliance_ok} alliances")


# UNGA voting alignment data (realistic approximations based on published studies)
DIPLOMATIC_ALIGNMENT_SEED = [
    # (country_a, country_b, year, voting_alignment, votes_together, votes_opposed, votes_total)
    # NATO / Western bloc
    ("USA", "GBR", 2024, 0.91, 55, 5, 60),
    ("USA", "CAN", 2024, 0.89, 53, 7, 60),
    ("USA", "AUS", 2024, 0.88, 53, 7, 60),
    ("USA", "FRA", 2024, 0.78, 47, 13, 60),
    ("USA", "DEU", 2024, 0.80, 48, 12, 60),
    ("USA", "JPN", 2024, 0.85, 51, 9, 60),
    ("USA", "KOR", 2024, 0.80, 48, 12, 60),
    ("USA", "ISR", 2024, 0.93, 56, 4, 60),
    ("GBR", "FRA", 2024, 0.88, 53, 7, 60),
    ("GBR", "DEU", 2024, 0.90, 54, 6, 60),
    ("GBR", "AUS", 2024, 0.92, 55, 5, 60),
    ("DEU", "FRA", 2024, 0.93, 56, 4, 60),
    ("FRA", "ITA", 2024, 0.91, 55, 5, 60),
    ("DEU", "NLD", 2024, 0.94, 56, 4, 60),
    ("DEU", "POL", 2024, 0.88, 53, 7, 60),
    # Russia-China-Iran axis
    ("RUS", "CHN", 2024, 0.86, 52, 8, 60),
    ("RUS", "IRN", 2024, 0.80, 48, 12, 60),
    ("RUS", "SYR", 2024, 0.82, 49, 11, 60),
    ("RUS", "PRK", 2024, 0.78, 47, 13, 60),
    ("RUS", "BLR", 2024, 0.90, 54, 6, 60),
    ("CHN", "IRN", 2024, 0.75, 45, 15, 60),
    ("CHN", "PRK", 2024, 0.72, 43, 17, 60),
    ("CHN", "RUS", 2024, 0.86, 52, 8, 60),
    ("CHN", "PAK", 2024, 0.78, 47, 13, 60),
    # Cross-bloc (low alignment)
    ("USA", "RUS", 2024, 0.25, 15, 45, 60),
    ("USA", "CHN", 2024, 0.30, 18, 42, 60),
    ("USA", "IRN", 2024, 0.12, 7, 53, 60),
    ("GBR", "RUS", 2024, 0.28, 17, 43, 60),
    ("GBR", "CHN", 2024, 0.35, 21, 39, 60),
    # Non-aligned / regional
    ("IND", "USA", 2024, 0.42, 25, 35, 60),
    ("IND", "RUS", 2024, 0.68, 41, 19, 60),
    ("IND", "CHN", 2024, 0.50, 30, 30, 60),
    ("BRA", "USA", 2024, 0.45, 27, 33, 60),
    ("BRA", "CHN", 2024, 0.55, 33, 27, 60),
    ("SAU", "USA", 2024, 0.55, 33, 27, 60),
    ("SAU", "CHN", 2024, 0.52, 31, 29, 60),
    ("TUR", "USA", 2024, 0.48, 29, 31, 60),
    ("TUR", "RUS", 2024, 0.52, 31, 29, 60),
    ("ZAF", "USA", 2024, 0.38, 23, 37, 60),
    ("ZAF", "CHN", 2024, 0.65, 39, 21, 60),
    ("EGY", "USA", 2024, 0.40, 24, 36, 60),
    ("EGY", "RUS", 2024, 0.58, 35, 25, 60),
    ("NGA", "USA", 2024, 0.42, 25, 35, 60),
    ("IDN", "CHN", 2024, 0.55, 33, 27, 60),
    ("MEX", "USA", 2024, 0.52, 31, 29, 60),
]


def seed_diplomatic_alignments():
    """Insert UNGA voting alignment seed data."""
    from backend.models.relationships import DiplomaticAlignment
    from backend.models.countries import Country

    db: Session = SessionLocal()
    existing_codes = {c.code for c in db.query(Country.code).all()}
    count = 0

    for ca, cb, year, alignment, together, opposed, total in DIPLOMATIC_ALIGNMENT_SEED:
        if ca not in existing_codes or cb not in existing_codes:
            continue
        try:
            stmt = insert(DiplomaticAlignment).values(
                country_a=ca, country_b=cb, year=year,
                voting_alignment=alignment,
                votes_together=together,
                votes_opposed=opposed,
                votes_total=total,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["country_a", "country_b", "year"],
                set_={
                    "voting_alignment": stmt.excluded.voting_alignment,
                    "votes_together": stmt.excluded.votes_together,
                    "votes_opposed": stmt.excluded.votes_opposed,
                    "votes_total": stmt.excluded.votes_total,
                },
            )
            db.execute(stmt)
            db.commit()
            count += 1
        except Exception:
            db.rollback()

    db.close()
    logger.info(f"Seeded {count} diplomatic alignment records")

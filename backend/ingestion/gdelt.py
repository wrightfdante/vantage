import logging
from datetime import datetime, timedelta, timezone
from io import StringIO
from zipfile import ZipFile, BadZipFile
from io import BytesIO

import httpx
import pandas as pd
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.events import GeopoliticalEvent, cameo_to_category
from config import settings

logger = logging.getLogger("vantage.gdelt")

GDELT_EVENTS_COLUMNS = [
    "GLOBALEVENTID", "SQLDATE", "MonthYear", "Year", "FractionDate",
    "Actor1Code", "Actor1Name", "Actor1CountryCode", "Actor1KnownGroupCode",
    "Actor1EthnicCode", "Actor1Religion1Code", "Actor1Religion2Code",
    "Actor1Type1Code", "Actor1Type2Code", "Actor1Type3Code",
    "Actor2Code", "Actor2Name", "Actor2CountryCode", "Actor2KnownGroupCode",
    "Actor2EthnicCode", "Actor2Religion1Code", "Actor2Religion2Code",
    "Actor2Type1Code", "Actor2Type2Code", "Actor2Type3Code",
    "IsRootEvent", "EventCode", "EventBaseCode", "EventRootCode",
    "QuadClass", "GoldsteinScale", "NumMentions", "NumSources",
    "NumArticles", "AvgTone",
    "Actor1Geo_Type", "Actor1Geo_FullName", "Actor1Geo_CountryCode",
    "Actor1Geo_ADM1Code", "Actor1Geo_ADM2Code",
    "Actor1Geo_Lat", "Actor1Geo_Long", "Actor1Geo_FeatureID",
    "Actor2Geo_Type", "Actor2Geo_FullName", "Actor2Geo_CountryCode",
    "Actor2Geo_ADM1Code", "Actor2Geo_ADM2Code",
    "Actor2Geo_Lat", "Actor2Geo_Long", "Actor2Geo_FeatureID",
    "ActionGeo_Type", "ActionGeo_FullName", "ActionGeo_CountryCode",
    "ActionGeo_ADM1Code", "ActionGeo_ADM2Code",
    "ActionGeo_Lat", "ActionGeo_Long", "ActionGeo_FeatureID",
    "DATEADDED", "SOURCEURL",
]

FIPS_TO_ISO3 = None


def _load_fips_mapping():
    global FIPS_TO_ISO3
    if FIPS_TO_ISO3 is not None:
        return
    # GDELT uses FIPS 10-4 codes, we need ISO 3166. Common mappings.
    FIPS_TO_ISO3 = {
        "US": "USA", "UK": "GBR", "RS": "RUS", "CH": "CHN", "UP": "UKR",
        "IR": "IRN", "IS": "ISR", "TU": "TUR", "GM": "DEU", "FR": "FRA",
        "JA": "JPN", "KS": "KOR", "KN": "PRK", "IN": "IND", "PK": "PAK",
        "SA": "SAU", "SY": "SYR", "IZ": "IRQ", "AF": "AFG", "EG": "EGY",
        "BR": "BRA", "MX": "MEX", "CA": "CAN", "AS": "AUS", "NZ": "NZL",
        "PL": "POL", "SP": "ESP", "IT": "ITA", "SW": "SWE", "NO": "NOR",
        "DA": "DNK", "FI": "FIN", "NL": "NLD", "BE": "BEL", "AU": "AUT",
        "SZ": "CHE", "GR": "GRC", "PO": "PRT", "EI": "IRL", "RO": "ROU",
        "BU": "BGR", "HU": "HUN", "LO": "SVK", "EN": "EST", "LG": "LVA",
        "LH": "LTU", "CG": "COD", "CF": "COG", "SF": "ZAF", "NI": "NGA",
        "ET": "ETH", "KE": "KEN", "UG": "UGA", "SU": "SDN", "LY": "LBY",
        "MO": "MAR", "AG": "DZA", "TS": "TUN", "VM": "VNM", "TH": "THA",
        "BM": "MMR", "MY": "MYS", "ID": "IDN", "RP": "PHL", "SN": "SGP",
        "TW": "TWN", "CO": "COL", "VE": "VEN", "PE": "PER", "CI": "CHL",
        "AR": "ARG", "CU": "CUB", "HA": "HTI", "CS": "CRI",
        "BO": "BLR", "GG": "GEO", "AM": "ARM", "AJ": "AZE",
        "KZ": "KAZ", "UZ": "UZB", "TX": "TKM", "KG": "KGZ",
        "TI": "TJK", "JO": "JOR", "LE": "LBN", "AE": "ARE",
        "QA": "QAT", "KU": "KWT", "MU": "OMN", "BA": "BHR",
        "YM": "YEM", "SO": "SOM", "ML": "MLI", "NU": "NIC",
        "RU": "RUS",
    }


_ISO3_PASSTHROUGH = {
    "USA", "GBR", "RUS", "CHN", "UKR", "IRN", "ISR", "TUR", "DEU", "FRA",
    "JPN", "KOR", "PRK", "IND", "PAK", "SAU", "SYR", "IRQ", "AFG", "EGY",
    "BRA", "MEX", "CAN", "AUS", "NZL", "POL", "ESP", "ITA", "SWE", "NOR",
    "DNK", "FIN", "NLD", "BEL", "AUT", "CHE", "GRC", "PRT", "IRL", "ROU",
    "BGR", "HUN", "SVK", "EST", "LVA", "LTU", "COD", "COG", "ZAF", "NGA",
    "ETH", "KEN", "UGA", "SDN", "LBY", "MAR", "DZA", "TUN", "VNM", "THA",
    "MMR", "MYS", "IDN", "PHL", "SGP", "TWN", "COL", "VEN", "PER", "CHL",
    "ARG", "CUB", "HTI", "CRI", "LBN", "JOR", "ARE", "QAT", "KWT", "OMN",
    "BHR", "YEM", "SOM", "MLI", "NIC", "BLR", "GEO", "ARM", "AZE", "KAZ",
    "UZB", "NPL", "LKA", "BGD", "KHM", "LAO", "MNG", "CYP", "ISL", "LUX",
    "MLT", "MNE", "SRB", "BIH", "ALB", "MKD", "SVN", "HRV", "CZE", "XKX",
}


def _fips_to_iso3(fips_code: str) -> str | None:
    if not fips_code or len(fips_code) < 2:
        return None
    code_upper = fips_code.strip().upper()
    # GDELT sometimes sends 3-letter ISO codes directly
    if len(code_upper) == 3 and code_upper in _ISO3_PASSTHROUGH:
        return code_upper
    _load_fips_mapping()
    code = code_upper[:2]
    return FIPS_TO_ISO3.get(code)


async def fetch_latest_events() -> pd.DataFrame | None:
    """Fetch the latest 15-minute GDELT event update."""
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        try:
            resp = await client.get(settings.gdelt_realtime_url)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.error(f"Failed to fetch GDELT update list: {e}")
            return None

        lines = resp.text.strip().split("\n")
        export_url = None
        for line in lines:
            if ".export.CSV" in line:
                parts = line.split()
                if len(parts) >= 3:
                    export_url = parts[2]
                break

        if not export_url:
            logger.warning("No export URL found in GDELT update")
            return None

        try:
            resp = await client.get(export_url)
            resp.raise_for_status()
        except httpx.HTTPError:
            # lastupdate.txt sometimes references a file not yet propagated.
            # Fall back to the previous few 15-minute windows.
            resp = None
            now = datetime.now(timezone.utc)
            for offset_min in (15, 30, 45, 60):
                ts = (now - timedelta(minutes=offset_min)).strftime("%Y%m%d%H%M00")
                # Round down to nearest 15-min boundary
                minute = int(ts[10:12])
                minute = (minute // 15) * 15
                ts = ts[:10] + f"{minute:02d}" + ts[12:]
                fallback_url = f"http://data.gdeltproject.org/gdeltv2/{ts}.export.CSV.zip"
                try:
                    resp = await client.get(fallback_url)
                    resp.raise_for_status()
                    logger.info(f"GDELT fallback succeeded with {ts}")
                    break
                except httpx.HTTPError:
                    resp = None
                    continue
            if resp is None:
                logger.error("Failed to download GDELT export (tried fallbacks)")
                return None

        try:
            with ZipFile(BytesIO(resp.content)) as zf:
                csv_name = zf.namelist()[0]
                with zf.open(csv_name) as f:
                    df = pd.read_csv(
                        f, sep="\t", header=None,
                        names=GDELT_EVENTS_COLUMNS[:len(GDELT_EVENTS_COLUMNS)],
                        dtype=str, on_bad_lines="skip"
                    )
        except (BadZipFile, Exception) as e:
            logger.error(f"Failed to parse GDELT export: {e}")
            return None

    return df


def parse_gdelt_date(date_str: str) -> datetime | None:
    if not date_str or len(date_str) < 8:
        return None
    try:
        return datetime.strptime(date_str[:14].ljust(14, "0"), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            return datetime.strptime(date_str[:8], "%Y%m%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return None


CONFLICT_ACTOR_TYPES = {"GOV", "MIL", "REB", "OPP", "SPY", "UAF", "COP", "SET"}

NON_ACTOR_NAMES = {
    # US states
    "ALABAMA", "ALASKA", "ARIZONA", "ARKANSAS", "CALIFORNIA", "COLORADO",
    "CONNECTICUT", "DELAWARE", "FLORIDA", "GEORGIA", "HAWAII", "IDAHO",
    "ILLINOIS", "INDIANA", "IOWA", "KANSAS", "KENTUCKY", "LOUISIANA",
    "MAINE", "MARYLAND", "MASSACHUSETTS", "MICHIGAN", "MINNESOTA",
    "MISSISSIPPI", "MISSOURI", "MONTANA", "NEBRASKA", "NEVADA",
    "NEW HAMPSHIRE", "NEW JERSEY", "NEW MEXICO", "NEW YORK",
    "NORTH CAROLINA", "NORTH DAKOTA", "OHIO", "OKLAHOMA", "OREGON",
    "PENNSYLVANIA", "RHODE ISLAND", "SOUTH CAROLINA", "SOUTH DAKOTA",
    "TENNESSEE", "TEXAS", "UTAH", "VERMONT", "VIRGINIA", "WASHINGTON",
    "WEST VIRGINIA", "WISCONSIN", "WYOMING",
    # US/global cities
    "NASHVILLE", "PHILADELPHIA", "SEATTLE", "PROVIDENCE", "MILWAUKEE",
    "BOSTON", "CHICAGO", "HOUSTON", "DALLAS", "DENVER", "PORTLAND",
    "ATLANTA", "DETROIT", "CLEVELAND", "PHOENIX", "CHARLOTTE", "MEMPHIS",
    "LOS ANGELES", "SAN FRANCISCO", "PITTSBURGH", "BUFFALO", "CHARLESTON",
    "MIAMI", "ROCHESTER", "INDIANAPOLIS", "SPRINGFIELD", "JACKSONVILLE",
    "SAN DIEGO", "SAN ANTONIO", "AUSTIN", "COLUMBUS", "MINNEAPOLIS",
    "SACRAMENTO", "RALEIGH", "NEWARK", "OAKLAND", "TUCSON", "TULSA",
    "TAMPA", "ORLANDO", "RICHMOND", "LOUISVILLE", "BALTIMORE",
    "LONDON", "PARIS", "BERLIN", "TOKYO", "SYDNEY", "TORONTO", "DUBLIN",
    # Domestic/institutional actors — not geopolitical
    "STUDENT", "SCHOOL", "TRAVELER", "COMMUNITY", "COMPANY", "HOSPITAL",
    "UNIVERSITY", "VILLAGE", "CITY", "TOWN", "COUNTY", "DISTRICT",
    "NASA", "DEPUTIES", "JUDGE", "PROSECUTOR", "LAWYER", "TEACHER",
    "DOCTOR", "NURSE", "FARMER", "WORKER", "DRIVER", "RESIDENT",
    "EMPLOYEE", "TROOPER", "GUNMAN", "SUSPECT", "VICTIM", "MAYOR",
    "SHERIFF", "FIREFIGHTER", "PARAMEDIC", "COACH", "ATHLETE",
    "PASSENGER", "PILOT", "OFFICER", "DETECTIVE", "INMATE", "PRISONER",
    "AMERICAN", "BRITISH", "FRENCH", "CANADIAN", "AUSTRALIAN",
    "PRISON", "SAINT", "CHURCH", "TEMPLE", "MOSQUE", "SYNAGOGUE",
    "AIRPORT", "STADIUM", "MUSEUM", "LIBRARY", "PARK", "MALL",
    "POLICE OFFICER", "CORRECTIONS", "WARDEN",
}


def _is_quality_event(row, category: str, num_mentions: int | None) -> bool:
    """Filter out GDELT noise — city names as actors, domestic non-conflict events."""
    actor1_name = str(row.get("Actor1Name", "")).upper().strip()
    actor2_name = str(row.get("Actor2Name", "")).upper().strip()
    actor1_type = str(row.get("Actor1Type1Code", "")).strip()
    actor2_type = str(row.get("Actor2Type1Code", "")).strip()

    if actor1_name in NON_ACTOR_NAMES or actor2_name in NON_ACTOR_NAMES:
        return False

    if category in ("armed_conflict", "mass_violence"):
        has_conflict_actor = (
            actor1_type in CONFLICT_ACTOR_TYPES
            or actor2_type in CONFLICT_ACTOR_TYPES
        )
        has_enough_mentions = (num_mentions or 0) >= 5
        if not has_conflict_actor and not has_enough_mentions:
            return False

    if category in ("armed_conflict", "mass_violence", "coercion", "show_of_force"):
        a1_country = str(row.get("Actor1CountryCode", "")).strip()
        a2_country = str(row.get("Actor2CountryCode", "")).strip()
        if a1_country and a2_country and a1_country == a2_country:
            if actor1_type not in ("MIL", "REB", "OPP", "UAF", "SPY") and \
               actor2_type not in ("MIL", "REB", "OPP", "UAF", "SPY"):
                return False

    return True


def ingest_events(df: pd.DataFrame) -> int:
    """Parse GDELT DataFrame and upsert into the database."""
    db: Session = SessionLocal()
    count = 0
    skipped = 0

    try:
        rows = []
        for _, row in df.iterrows():
            event_date = parse_gdelt_date(str(row.get("SQLDATE", "")))
            if not event_date:
                continue

            goldstein = None
            try:
                goldstein = float(row["GoldsteinScale"])
            except (ValueError, TypeError, KeyError):
                pass

            avg_tone = None
            try:
                avg_tone = float(row["AvgTone"])
            except (ValueError, TypeError, KeyError):
                pass

            root_code = str(row.get("EventRootCode", ""))
            category = cameo_to_category(root_code)

            # Determine severity from Goldstein scale (negative = more severe conflict)
            severity = 0.0
            if goldstein is not None:
                severity = max(0, min(1, (goldstein * -1 + 10) / 20))

            lat, lon = None, None
            try:
                lat = float(row["ActionGeo_Lat"])
                lon = float(row["ActionGeo_Long"])
            except (ValueError, TypeError, KeyError):
                pass

            action_country = _fips_to_iso3(str(row.get("ActionGeo_CountryCode", "")))
            actor1_country = _fips_to_iso3(str(row.get("Actor1CountryCode", "")))
            actor2_country = _fips_to_iso3(str(row.get("Actor2CountryCode", "")))

            num_mentions = None
            try:
                num_mentions = int(row["NumMentions"])
            except (ValueError, TypeError, KeyError):
                pass

            num_sources = None
            try:
                num_sources = int(row["NumSources"])
            except (ValueError, TypeError, KeyError):
                pass

            num_articles = None
            try:
                num_articles = int(row["NumArticles"])
            except (ValueError, TypeError, KeyError):
                pass

            if not _is_quality_event(row, category, num_mentions):
                skipped += 1
                continue

            def _clean_actor(val):
                s = str(val).strip()
                return s[:500] if s and s.lower() != "nan" else None

            rows.append({
                "source": "gdelt",
                "source_id": str(row.get("GLOBALEVENTID", "")),
                "event_date": event_date,
                "latitude": lat,
                "longitude": lon,
                "location_name": str(row.get("ActionGeo_FullName", ""))[:500] or None,
                "country_code": action_country,
                "event_code": str(row.get("EventCode", ""))[:10] or None,
                "event_base_code": str(row.get("EventBaseCode", ""))[:10] or None,
                "event_root_code": root_code[:10] or None,
                "goldstein_scale": goldstein,
                "num_mentions": num_mentions,
                "num_sources": num_sources,
                "num_articles": num_articles,
                "avg_tone": avg_tone,
                "actor1_name": _clean_actor(row.get("Actor1Name", "")),
                "actor1_country": actor1_country,
                "actor1_type": _clean_actor(row.get("Actor1Type1Code", "")),
                "actor2_name": _clean_actor(row.get("Actor2Name", "")),
                "actor2_country": actor2_country,
                "actor2_type": _clean_actor(row.get("Actor2Type1Code", "")),
                "event_category": category,
                "severity": severity,
                "source_url": str(row.get("SOURCEURL", ""))[:2000] or None,
            })

        if rows:
            batch_size = 500
            for i in range(0, len(rows), batch_size):
                batch = rows[i:i + batch_size]
                stmt = insert(GeopoliticalEvent).values(batch)
                stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
                db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"Error ingesting GDELT events: {e}")
        db.rollback()
    finally:
        db.close()

    if skipped:
        logger.info(f"Filtered {skipped} low-quality GDELT events")
    return count


async def fetch_gdelt_for_datetime(dt: datetime) -> pd.DataFrame | None:
    """Fetch GDELT export for a specific 15-minute window."""
    ts = dt.strftime("%Y%m%d%H%M%S")
    url = f"https://data.gdeltproject.org/gdeltv2/{ts}.export.CSV.zip"
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        try:
            resp = await client.get(url)
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
        except httpx.HTTPError:
            return None
        try:
            with ZipFile(BytesIO(resp.content)) as zf:
                csv_name = zf.namelist()[0]
                with zf.open(csv_name) as f:
                    return pd.read_csv(f, sep="\t", header=None,
                        names=GDELT_EVENTS_COLUMNS[:len(GDELT_EVENTS_COLUMNS)],
                        dtype=str, on_bad_lines="skip")
        except Exception:
            return None


async def backfill_gdelt(days: int = 30, samples_per_day: int = 4):
    """Pull historical GDELT data — sample a few 15-min windows per day to avoid hammering the API."""
    import asyncio
    logger.info(f"Starting GDELT backfill: {days} days, {samples_per_day} samples/day")
    total = 0
    now = datetime.now(timezone.utc)
    for d in range(days, 0, -1):
        day = now - timedelta(days=d)
        for h_offset in range(samples_per_day):
            hour = int(24 * h_offset / samples_per_day)
            dt = day.replace(hour=hour, minute=0, second=0, microsecond=0)
            df = await fetch_gdelt_for_datetime(dt)
            if df is not None and not df.empty:
                count = ingest_events(df)
                total += count
                logger.debug(f"  GDELT backfill {dt.strftime('%Y-%m-%d %H:%M')}: {count} events")
            await asyncio.sleep(0.5)
    logger.info(f"GDELT backfill complete: {total} events from {days} days")
    return total


async def run_gdelt_ingestion():
    """Main entry point for scheduled GDELT ingestion."""
    logger.info("Starting GDELT ingestion cycle")
    df = await fetch_latest_events()
    if df is not None and not df.empty:
        count = ingest_events(df)
        logger.info(f"Ingested {count} GDELT events")
    else:
        logger.warning("No GDELT events to ingest")

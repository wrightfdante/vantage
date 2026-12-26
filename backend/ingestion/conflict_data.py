import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.conflict import ConflictEvent, ConflictZone
from backend.models.countries import Country
from config import settings

logger = logging.getLogger("vantage.conflict")

# ---------------------------------------------------------------------------
# ACLED event-type mapping
# ---------------------------------------------------------------------------
ACLED_EVENT_TYPE_MAP = {
    "Battles": "battle",
    "Battle": "battle",
    "Explosions/Remote violence": "explosion_remote_violence",
    "Violence against civilians": "violence_against_civilians",
    "Protests": "protest",
    "Riots": "riot",
    "Strategic developments": "strategic_development",
}

ACLED_ACTOR_TYPE_MAP = {
    "State Forces": "state_forces",
    "Rebel Groups": "rebel_group",
    "Political Militias": "militia",
    "Identity Militias": "militia",
    "Protesters": "protesters",
    "Rioters": "rioters",
    "Civilians": "civilians",
    "External/Other Forces": "external_forces",
}

# ---------------------------------------------------------------------------
# UCDP event-type mapping (fallback source)
# ---------------------------------------------------------------------------
UCDP_TYPE_MAP = {
    1: "battle",         # state-based
    2: "battle",         # non-state
    3: "violence_against_civilians",  # one-sided
}


def _classify_actor_type(actor_str: str) -> str:
    """Best-effort classification of an actor string."""
    if not actor_str:
        return ""
    lowered = actor_str.lower()
    for keyword, actor_type in [
        ("military", "state_forces"), ("army", "state_forces"),
        ("police", "state_forces"), ("government", "state_forces"),
        ("rebel", "rebel_group"), ("opposition", "rebel_group"),
        ("militia", "militia"), ("paramilitary", "militia"),
        ("protesters", "protesters"), ("rioters", "rioters"),
        ("civilian", "civilians"),
    ]:
        if keyword in lowered:
            return actor_type
    return ""


def _compute_severity(event_type: str, fatalities: int) -> float:
    """Compute a 0-1 severity score from event type and fatalities."""
    base = {
        "battle": 0.6,
        "explosion_remote_violence": 0.7,
        "violence_against_civilians": 0.8,
        "protest": 0.2,
        "riot": 0.4,
        "strategic_development": 0.3,
    }.get(event_type, 0.5)

    if fatalities > 100:
        fatality_bump = 0.3
    elif fatalities > 10:
        fatality_bump = 0.2
    elif fatalities > 0:
        fatality_bump = 0.1
    else:
        fatality_bump = 0.0

    return min(1.0, base + fatality_bump)


def _get_valid_country_codes(db: Session) -> set:
    """Return the set of ISO3 country codes currently in the database."""
    rows = db.query(Country.code).all()
    return {r[0] for r in rows}


# ===================================================================
# ACLED ingestion
# ===================================================================

async def ingest_acled_data(days: int = 30) -> int:
    """
    Fetch recent conflict events from ACLED.

    ACLED provides open access to their data API. If the request is
    rejected (e.g. 401/403 — API key required), falls back to the
    UCDP Georeferenced Event Dataset.
    """
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    start_str = start.strftime("%Y-%m-%d")
    end_str = end.strftime("%Y-%m-%d")

    count = await _fetch_acled(start_str, end_str)
    if count is None:
        logger.info("ACLED unavailable, falling back to UCDP")
        count = await _fetch_ucdp(start_str, end_str)
    return count


async def _fetch_acled(start_str: str, end_str: str) -> int | None:
    """Attempt to fetch from ACLED API. Returns None if auth fails."""
    url = (
        "https://api.acleddata.com/acled/read"
        f"?terms=accept&limit=5000"
        f"&event_date={start_str}|{end_str}&event_date_where=BETWEEN"
    )

    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        try:
            resp = await client.get(url)
            if resp.status_code in (401, 403):
                logger.warning(
                    f"ACLED API returned {resp.status_code} — "
                    "API key or registration may be required"
                )
                return None
            resp.raise_for_status()
            payload = resp.json()
        except httpx.HTTPError as e:
            logger.error(f"ACLED fetch failed: {e}")
            return None

    data = payload.get("data", [])
    if not data:
        logger.info("ACLED returned 0 events")
        return 0

    db: Session = SessionLocal()
    valid_codes = _get_valid_country_codes(db)
    count = 0

    try:
        rows = []
        for ev in data:
            iso3 = (ev.get("iso3") or ev.get("country", ""))[:3].upper() if ev.get("iso3") else None
            if iso3 and iso3 not in valid_codes:
                iso3 = None

            raw_type = ev.get("event_type", "")
            event_type = ACLED_EVENT_TYPE_MAP.get(raw_type, raw_type.lower().replace(" ", "_")[:100])
            sub_event_type = (ev.get("sub_event_type") or "")[:100]

            actor1 = (ev.get("actor1") or "")[:500]
            actor2 = (ev.get("actor2") or "")[:500]
            inter1 = ev.get("inter1", "")
            inter2 = ev.get("inter2", "")
            actor1_type = ACLED_ACTOR_TYPE_MAP.get(str(inter1), _classify_actor_type(actor1))
            actor2_type = ACLED_ACTOR_TYPE_MAP.get(str(inter2), _classify_actor_type(actor2))

            fatalities = int(ev.get("fatalities", 0) or 0)
            severity = _compute_severity(event_type, fatalities)

            is_state = actor1_type == "state_forces" or actor2_type == "state_forces"

            # Parse date
            event_date = None
            raw_date = ev.get("event_date") or ev.get("timestamp")
            if raw_date:
                for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d %B %Y"):
                    try:
                        event_date = datetime.strptime(str(raw_date)[:19], fmt).replace(tzinfo=timezone.utc)
                        break
                    except ValueError:
                        continue
            if not event_date:
                continue

            lat = _safe_float(ev.get("latitude"))
            lon = _safe_float(ev.get("longitude"))

            rows.append({
                "source": "acled",
                "source_id": str(ev.get("data_id", ev.get("event_id_cnty", "")))[:255],
                "event_date": event_date,
                "country_code": iso3,
                "region": (ev.get("region") or "")[:255],
                "location_name": (ev.get("location") or "")[:500],
                "latitude": lat,
                "longitude": lon,
                "event_type": event_type,
                "sub_event_type": sub_event_type,
                "actor1": actor1,
                "actor1_type": actor1_type,
                "actor2": actor2,
                "actor2_type": actor2_type,
                "fatalities": fatalities,
                "fatalities_civilians": 0,  # ACLED doesn't always break this out
                "notes": (ev.get("notes") or "")[:5000],
                "severity": severity,
                "is_state_actor_involved": is_state,
                "tags": [t for t in [raw_type, sub_event_type] if t],
            })

        if rows:
            stmt = insert(ConflictEvent).values(rows)
            stmt = stmt.on_conflict_do_nothing(
                index_elements=["source", "source_id"]
            )
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"ACLED ingestion error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"ACLED: {count} conflict events processed")
    return count


# ===================================================================
# UCDP fallback
# ===================================================================

async def _fetch_ucdp(start_str: str, end_str: str) -> int:
    """Fetch from UCDP Georeferenced Event Dataset as ACLED fallback."""
    url = (
        "https://ucdpapi.pcr.uu.se/api/gedevents/24.1"
        f"?pagesize=1000&StartDate={start_str}&EndDate={end_str}"
    )

    headers = {}
    ucdp_token = getattr(settings, "ucdp_api_token", None) or ""
    if ucdp_token:
        headers["x-ucdp-access-token"] = ucdp_token

    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        try:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 401:
                logger.warning("UCDP API now requires an access token (set VANTAGE_UCDP_API_TOKEN)")
                return 0
            resp.raise_for_status()
            payload = resp.json()
        except httpx.HTTPError as e:
            logger.error(f"UCDP fetch failed: {e}")
            return 0

    results = payload.get("Result", [])
    if not results:
        logger.info("UCDP returned 0 events")
        return 0

    db: Session = SessionLocal()
    valid_codes = _get_valid_country_codes(db)
    count = 0

    try:
        rows = []
        for ev in results:
            iso3 = (ev.get("country") or "")[:3].upper()
            if iso3 and iso3 not in valid_codes:
                iso3 = None

            type_of_violence = ev.get("type_of_violence", 1)
            event_type = UCDP_TYPE_MAP.get(type_of_violence, "battle")

            fatalities_best = int(ev.get("best", 0) or 0)
            severity = _compute_severity(event_type, fatalities_best)

            # Parse date
            event_date = None
            raw_date = ev.get("date_start") or ev.get("date_prec")
            if raw_date:
                try:
                    event_date = datetime.strptime(str(raw_date)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
            if not event_date:
                continue

            lat = _safe_float(ev.get("latitude"))
            lon = _safe_float(ev.get("longitude"))

            side_a = (ev.get("side_a") or "")[:500]
            side_b = (ev.get("side_b") or "")[:500]

            is_state = bool(ev.get("side_a_dset_id"))

            rows.append({
                "source": "ucdp",
                "source_id": str(ev.get("id", ""))[:255],
                "event_date": event_date,
                "country_code": iso3 if iso3 else None,
                "region": (ev.get("region") or "")[:255],
                "location_name": (ev.get("where_description") or "")[:500],
                "latitude": lat,
                "longitude": lon,
                "event_type": event_type,
                "sub_event_type": "",
                "actor1": side_a,
                "actor1_type": "state_forces" if is_state else _classify_actor_type(side_a),
                "actor2": side_b,
                "actor2_type": _classify_actor_type(side_b),
                "fatalities": fatalities_best,
                "fatalities_civilians": int(ev.get("deaths_civilians", 0) or 0),
                "notes": (ev.get("source_article") or "")[:5000],
                "severity": severity,
                "is_state_actor_involved": is_state,
                "tags": ["ucdp", event_type],
            })

        if rows:
            stmt = insert(ConflictEvent).values(rows)
            stmt = stmt.on_conflict_do_nothing(
                index_elements=["source", "source_id"]
            )
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"UCDP ingestion error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"UCDP: {count} conflict events processed")
    return count


# ===================================================================
# Conflict zone seeding
# ===================================================================

ACTIVE_CONFLICTS = [
    {
        "name": "Russia-Ukraine War",
        "countries": ["UKR", "RUS"],
        "primary": "UKR",
        "type": "interstate_war",
        "status": "active_combat",
        "start": "2022-02-24",
        "attack_types": ["drones", "artillery", "missiles", "armour", "infantry", "cyber", "naval"],
    },
    {
        "name": "Israel-Palestine Conflict",
        "countries": ["ISR", "PSE"],
        "primary": "PSE",
        "type": "armed_conflict",
        "status": "active_combat",
        "start": "2023-10-07",
        "attack_types": ["airstrikes", "artillery", "rockets", "infantry", "tunnels", "naval_blockade"],
    },
    {
        "name": "Sudan Civil War",
        "countries": ["SDN"],
        "primary": "SDN",
        "type": "civil_war",
        "status": "active_combat",
        "start": "2023-04-15",
        "attack_types": ["artillery", "infantry", "airstrikes", "militia", "looting"],
    },
    {
        "name": "Myanmar Civil War",
        "countries": ["MMR"],
        "primary": "MMR",
        "type": "civil_war",
        "status": "active_combat",
        "start": "2021-02-01",
        "attack_types": ["infantry", "airstrikes", "artillery", "guerrilla", "IEDs"],
    },
    {
        "name": "Ethiopian Tigray/Amhara",
        "countries": ["ETH"],
        "primary": "ETH",
        "type": "civil_war",
        "status": "ceasefire",
        "start": "2020-11-04",
        "attack_types": ["infantry", "artillery", "airstrikes", "militia", "siege"],
    },
    {
        "name": "Syrian Civil War",
        "countries": ["SYR", "TUR", "RUS", "IRN", "ISR"],
        "primary": "SYR",
        "type": "civil_war",
        "status": "ceasefire",
        "start": "2011-03-15",
        "attack_types": ["airstrikes", "artillery", "drones", "chemical", "infantry", "siege"],
    },
    {
        "name": "Sahel Insurgency",
        "countries": ["MLI", "BFA", "NER", "NGA", "TCD"],
        "primary": "MLI",
        "type": "insurgency",
        "status": "active_combat",
        "start": "2012-01-01",
        "attack_types": ["IEDs", "ambushes", "infantry", "kidnapping", "raids"],
    },
    {
        "name": "Somalia Al-Shabaab",
        "countries": ["SOM"],
        "primary": "SOM",
        "type": "insurgency",
        "status": "active_combat",
        "start": "2006-01-01",
        "attack_types": ["IEDs", "VBIED", "ambushes", "mortar", "assassinations"],
    },
    {
        "name": "DRC Eastern Conflict",
        "countries": ["COD", "RWA", "UGA", "BDI"],
        "primary": "COD",
        "type": "civil_war",
        "status": "escalating",
        "start": "1998-08-02",
        "attack_types": ["infantry", "artillery", "militia", "mining_conflict", "looting", "drones"],
    },
    {
        "name": "Yemen Civil War",
        "countries": ["YEM", "SAU", "IRN"],
        "primary": "YEM",
        "type": "civil_war",
        "status": "active_combat",
        "start": "2014-09-21",
        "attack_types": ["drones", "missiles", "naval", "airstrikes", "artillery", "anti-ship"],
    },
    {
        "name": "Afghanistan Taliban Insurgency",
        "countries": ["AFG"],
        "primary": "AFG",
        "type": "insurgency",
        "status": "active_combat",
        "start": "2001-10-07",
        "attack_types": ["IEDs", "infantry", "raids", "suicide_bombing"],
    },
    {
        "name": "Nagorno-Karabakh",
        "countries": ["AZE", "ARM"],
        "primary": "AZE",
        "type": "territorial_dispute",
        "status": "resolved",
        "start": "2020-09-27",
        "attack_types": ["drones", "artillery", "armour", "infantry"],
    },
    {
        "name": "Taiwan Strait Tensions",
        "countries": ["TWN", "CHN"],
        "primary": "TWN",
        "type": "territorial_dispute",
        "status": "frozen",
        "start": "1949-01-01",
        "attack_types": ["naval_patrol", "airspace_incursion", "cyber", "grey_zone"],
    },
    {
        "name": "India-Pakistan Kashmir",
        "countries": ["IND", "PAK"],
        "primary": "IND",
        "type": "territorial_dispute",
        "status": "frozen",
        "start": "1947-10-22",
        "attack_types": ["skirmish", "artillery", "infiltration", "terrorism"],
    },
    {
        "name": "South China Sea Disputes",
        "countries": ["CHN", "PHL", "VNM", "MYS", "TWN"],
        "primary": "CHN",
        "type": "territorial_dispute",
        "status": "escalating",
        "attack_types": ["naval_standoff", "water_cannon", "ramming", "grey_zone", "reef_building"],
    },
    {
        "name": "Nigeria Boko Haram/ISWAP Insurgency",
        "countries": ["NGA", "NER", "TCD", "CMR"],
        "primary": "NGA",
        "type": "insurgency",
        "status": "active_combat",
        "start": "2009-07-01",
        "attack_types": ["IEDs", "suicide_bombing", "kidnapping", "infantry", "raids"],
    },
    {
        "name": "Nigeria Banditry Crisis",
        "countries": ["NGA"],
        "primary": "NGA",
        "type": "insurgency",
        "status": "active_combat",
        "start": "2017-01-01",
        "attack_types": ["kidnapping", "raids", "infantry", "cattle_rustling"],
    },
    {
        "name": "Global Ransomware Operations",
        "countries": ["RUS", "PRK", "CHN", "IRN"],
        "primary": "RUS",
        "type": "cyber_conflict",
        "status": "escalating",
        "start": "2017-05-01",
        "attack_types": ["ransomware", "data_exfiltration", "supply_chain", "phishing", "zero_day"],
    },
    {
        "name": "Haiti Gang Crisis",
        "countries": ["HTI"],
        "primary": "HTI",
        "type": "civil_war",
        "status": "active_combat",
        "start": "2021-07-07",
        "attack_types": ["infantry", "kidnapping", "raids", "arson", "sniper"],
    },
    {
        "name": "Mozambique Cabo Delgado Insurgency",
        "countries": ["MOZ"],
        "primary": "MOZ",
        "type": "insurgency",
        "status": "active_combat",
        "start": "2017-10-01",
        "attack_types": ["infantry", "raids", "kidnapping", "arson", "IEDs"],
    },
    {
        "name": "State-Sponsored Cyber Operations",
        "countries": ["RUS", "CHN", "IRN", "PRK", "USA", "ISR"],
        "primary": "USA",
        "type": "cyber_conflict",
        "status": "escalating",
        "start": "2007-01-01",
        "attack_types": ["APT", "espionage", "infrastructure_attack", "influence_operations", "zero_day", "supply_chain"],
    },
]


def seed_conflict_zones():
    """Seed major ongoing conflict zones if they don't already exist."""
    db: Session = SessionLocal()
    valid_codes = _get_valid_country_codes(db)
    inserted = 0

    try:
        for conflict in ACTIVE_CONFLICTS:
            existing = db.query(ConflictZone).filter(
                ConflictZone.name == conflict["name"]
            ).first()
            if existing:
                existing.countries_involved = conflict.get("countries", existing.countries_involved)
                existing.conflict_type = conflict.get("type", existing.conflict_type)
                if conflict.get("attack_types"):
                    existing.attack_types = conflict["attack_types"]
                continue

            primary = conflict.get("primary")
            if primary and primary not in valid_codes:
                logger.warning(
                    f"Country code {primary} not in DB, setting primary_country=NULL "
                    f"for conflict zone '{conflict['name']}'"
                )
                primary = None

            start_date = None
            if conflict.get("start"):
                try:
                    start_date = datetime.strptime(conflict["start"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                except ValueError:
                    pass

            zone = ConflictZone(
                name=conflict["name"],
                countries_involved=conflict["countries"],
                primary_country=primary,
                status=conflict.get("status", "active_combat"),
                start_date=start_date,
                conflict_type=conflict.get("type", "civil_war"),
                total_fatalities=0,
                civilian_fatalities=0,
                displaced_persons=0,
                intensity_score=_calc_intensity(conflict),
                trend=_status_to_trend(conflict.get("status", "")),
                attack_types=conflict.get("attack_types"),
                last_updated=datetime.now(timezone.utc),
            )
            db.add(zone)
            inserted += 1

        db.commit()
        logger.info(f"Seeded {inserted} conflict zones ({len(ACTIVE_CONFLICTS)} total defined)")

    except Exception as e:
        logger.error(f"Conflict zone seeding error: {e}")
        db.rollback()
    finally:
        db.close()


def _calc_intensity(conflict: dict) -> float:
    base = {
        "active_combat": 0.55,
        "escalating": 0.45,
        "ceasefire": 0.2,
        "frozen": 0.1,
        "resolved": 0.05,
    }.get(conflict.get("status", ""), 0.35)
    fat = conflict.get("fatalities", 0) or 0
    disp = conflict.get("displaced", 0) or 0
    fat_score = min(0.3, fat / 2000000)
    disp_score = min(0.15, disp / 50000000)
    return round(min(0.98, base + fat_score + disp_score), 2)


def _status_to_trend(status: str) -> str:
    return {
        "active_combat": "stable",
        "escalating": "escalating",
        "ceasefire": "de_escalating",
        "frozen": "stable",
        "resolved": "de_escalating",
    }.get(status, "stable")


# ===================================================================
# Orchestrator
# ===================================================================

ACLED_SUB_TO_ATTACK_TYPE = {
    "armed clash": "infantry",
    "government regains territory": "infantry",
    "non-state actor overtakes territory": "infantry",
    "air/drone strike": "drones",
    "shelling/artillery/missile attack": "artillery",
    "remote explosive/landmine/ied": "IEDs",
    "grenade": "grenade",
    "suicide bomb": "suicide_bombing",
    "chemical weapon": "chemical",
    "attack": "raids",
    "abduction/forced disappearance": "kidnapping",
    "sexual violence": "atrocity",
    "mob violence": "mob_violence",
    "peaceful protest": "protest",
    "protest with intervention": "protest",
    "excessive force against protesters": "repression",
    "violent demonstration": "riot",
}


def enrich_zone_attack_types():
    """Derive attack types from recent ACLED events for each conflict zone."""
    db: Session = SessionLocal()
    try:
        zones = db.query(ConflictZone).all()
        cutoff = datetime.now(timezone.utc) - timedelta(days=90)

        for zone in zones:
            codes = zone.countries_involved or []
            if not codes:
                continue

            events = (
                db.query(ConflictEvent.sub_event_type)
                .filter(
                    ConflictEvent.country_code.in_(codes),
                    ConflictEvent.event_date >= cutoff,
                )
                .all()
            )

            derived = set()
            for (sub_type,) in events:
                if sub_type:
                    mapped = ACLED_SUB_TO_ATTACK_TYPE.get(sub_type.lower().strip())
                    if mapped:
                        derived.add(mapped)

            if derived:
                existing = set(zone.attack_types or [])
                merged = sorted(existing | derived)
                zone.attack_types = merged

        db.commit()
        logger.info(f"Enriched attack types for {len(zones)} conflict zones")
    except Exception as e:
        logger.error(f"Attack type enrichment failed: {e}")
        db.rollback()
    finally:
        db.close()


# Countries where GDELT domestic events should NOT be treated as armed conflicts.
# GDELT geocodes news about lawsuits, healthcare, media etc. in these countries
# with highly negative Goldstein scores, producing false conflict signals.
_DEVELOPED_COUNTRIES = {
    'USA', 'GBR', 'CAN', 'AUS', 'NZL', 'FRA', 'DEU', 'ITA', 'ESP', 'PRT',
    'NLD', 'BEL', 'CHE', 'AUT', 'SWE', 'NOR', 'DNK', 'FIN', 'ISL', 'IRL',
    'JPN', 'KOR', 'SGP', 'LUX', 'CZE', 'POL', 'HUN', 'SVK', 'SVN', 'EST',
    'LVA', 'LTU', 'HRV', 'GRC', 'CYP', 'ROU', 'BGR',
}

# Actors that signal domestic/institutional noise, not armed conflict
_GDELT_NOISE_ACTORS = {
    '', 'MEDIA', 'JUDGE', 'COURT', 'FEDERAL COURT', 'SUPREME COURT',
    'HOSPITAL', 'DOCTOR', 'NURSE', 'MEDICAL', 'BUSINESS', 'INDUSTRY',
    'EDUCATION', 'SCHOOL', 'UNIVERSITY', 'COMPANY', 'CORPORATION',
    'CONGRESS', 'SENATE', 'DEPUTIES', 'ATTORNEY', 'LAWYER',
    'REPORTER', 'JOURNALIST', 'NEWSPAPER', 'TELEVISION', 'RADIO',
    'SPOKESPERSON', 'OFFICIAL', 'CITIZEN', 'CITIZENS', 'WORKER', 'WORKERS',
    'STUDENT', 'TEACHER', 'PROFESSOR', 'CLERIC', 'POLICE',
}

# US states / major cities that GDELT misidentifies as conflict actors
_GDELT_PLACE_ACTORS = {
    'ALABAMA', 'ALASKA', 'ARIZONA', 'ARKANSAS', 'CALIFORNIA', 'COLORADO',
    'CONNECTICUT', 'DELAWARE', 'FLORIDA', 'GEORGIA', 'HAWAII', 'IDAHO',
    'ILLINOIS', 'INDIANA', 'IOWA', 'KANSAS', 'KENTUCKY', 'LOUISIANA',
    'MAINE', 'MARYLAND', 'MASSACHUSETTS', 'MICHIGAN', 'MINNESOTA',
    'MISSISSIPPI', 'MISSOURI', 'MONTANA', 'NEBRASKA', 'NEVADA',
    'NEW HAMPSHIRE', 'NEW JERSEY', 'NEW MEXICO', 'NEW YORK',
    'NORTH CAROLINA', 'NORTH DAKOTA', 'OHIO', 'OKLAHOMA', 'OREGON',
    'PENNSYLVANIA', 'RHODE ISLAND', 'SOUTH CAROLINA', 'SOUTH DAKOTA',
    'TENNESSEE', 'TEXAS', 'UTAH', 'VERMONT', 'VIRGINIA', 'WASHINGTON',
    'WEST VIRGINIA', 'WISCONSIN', 'WYOMING',
    'PITTSBURGH', 'BUFFALO', 'CHARLESTON', 'BOSTON', 'DETROIT', 'ATLANTA',
    'MIAMI', 'DALLAS', 'CHICAGO', 'SEATTLE', 'DENVER', 'PORTLAND',
    'AMERICAN', 'UNITED STATES',
}

_ALL_GDELT_NOISE = _GDELT_NOISE_ACTORS | _GDELT_PLACE_ACTORS

# Actors that are NEVER armed conflict participants, regardless of country
_GLOBAL_NOISE_ACTORS = {
    'THE ASSOCIATED PRESS', 'REUTERS', 'AFP', 'BBC', 'CNN', 'AL JAZEERA',
    'NETFLIX', 'NVIDIA', 'GOOGLE', 'APPLE', 'MICROSOFT', 'AMAZON', 'META',
    'COMMERCE SECRETARY', 'SECRETARY OF STATE', 'PRIME MINISTER', 'PRESIDENT',
    'ADMINISTRATION', 'LAWMAKER', 'SENATOR', 'CONGRESSMAN', 'GOVERNOR',
    'REGIONAL GOVERNOR', 'FOREIGN MINISTER', 'FINANCE MINISTER', 'AMBASSADOR',
    'INTELLIGENCE SERVICE', 'INTELLIGENCE AGENT', 'SERVER', 'ADVOCATE',
    'NATIONAL GUARD', 'COAST GUARD', 'BORDER PATROL', 'CUSTOMS',
    'COMMANDER', 'CAPTAIN', 'TANKER', 'WARSHIP', 'FIGHTER JET', 'NAVAL',
    'MINIST OF HEALTH', 'HEALTH MINISTER', 'MINISTRY',
    'BHOPAL', 'DELHI', 'KHARKIV', 'TEHRAN', 'BEIJING', 'LIAONING',
    'SARAWAK', 'CEBU', 'ALEXANDRIA', 'DUBAI',
    'PANAMANIAN', 'KUWAITI', 'WORSHIPPER', 'CHRISTIAN', 'FOREIGN NATIONAL',
    'RESIDENTS', 'TROOPER', 'DEMONSTRATOR',
}


def _is_gdelt_noise(country_code: str, actor1: str, actor2: str) -> bool:
    """Return True if a GDELT event is domestic/institutional noise."""
    a1 = (actor1 or '').upper().strip()
    a2 = (actor2 or '').upper().strip()

    # Global noise — these are never conflict actors in any country
    if a1 in _GLOBAL_NOISE_ACTORS or a2 in _GLOBAL_NOISE_ACTORS:
        return True

    if country_code not in _DEVELOPED_COUNTRIES:
        return False

    # Both actors are noise/generic/place names (developed countries only)
    if (a1 in _ALL_GDELT_NOISE or not a1) and (a2 in _ALL_GDELT_NOISE or not a2):
        return True

    # Place name actor vs domestic institution
    if a1 in _GDELT_PLACE_ACTORS and a2 in _GDELT_NOISE_ACTORS:
        return True
    if a2 in _GDELT_PLACE_ACTORS and a1 in _GDELT_NOISE_ACTORS:
        return True

    return False


_GDELT_GENERIC_ACTORS = {
    'MILITARY', 'POLICE', 'SECURITY FORCE', 'SECURITY PERSONNEL',
    'INTELLIGENCE', 'MINIST', 'GOVERNMENT FORCES', 'GOVERNMENT TROOPS',
    'ARMED MEN', 'ARMED GROUP', 'ARMED GANG', 'GUNMEN', 'ASSAILANT',
    'RIOTER', 'PROTESTER', 'MILITANT', 'TERRORIST', 'REBEL',
    'AUTHORITIES', 'GOVERNMENT', 'ARMY', 'NAVY', 'AIR FORCE',
    'MILITARY BASE', 'BATTALION', 'SPECIAL FORCES', 'DEFENSE FORCE',
    'APACHE', 'NORTH WEST', 'AFRICA', 'SCIENTIST', 'SETTLEMENT',
    'INSPECTOR GENERAL', 'GOVERNMENT OFFICIAL', 'DEPUTY',
    'INSURGENCY', 'MILITIA', 'CIVILIAN', 'MALE', 'FEMALE',
    'THE CHRISTIAN COMMUNITY', 'THE OPPOSITION', 'UPRISING',
    'INTERNATIONAL ORGANIZATION FOR MIGRATION',
}

_GDELT_COUNTRY_NAME_ACTORS = {
    'ISRAEL', 'ISRAELI', 'IRAN', 'IRANIAN', 'IRAQ', 'IRAQI',
    'RUSSIA', 'RUSSIAN', 'UKRAINE', 'UKRAINIAN',
    'PAKISTAN', 'PAKISTANI', 'INDIA', 'INDIAN',
    'CHINA', 'CHINESE', 'TURKEY', 'TURK', 'TURKISH',
    'SYRIA', 'SYRIAN', 'YEMEN', 'YEMENI',
    'NIGERIA', 'NIGERIAN', 'SUDAN', 'SUDANESE',
    'AFGHANISTAN', 'AFGHAN', 'SOMALIA', 'SOMALI',
    'CONGO', 'CONGOLESE', 'MYANMAR', 'SAUDI', 'SAUDI ARABIA',
    'PALESTINIAN', 'GAZA', 'HAMAS', 'HEZBOLLAH', 'TALIBAN',
    'HAITI', 'HAITIAN', 'MOZAMBIQUE', 'MOZAMBICAN',
    'THE US', 'U. S.', 'UNITED STATES', 'A US', 'AMERICAN',
    'GUATEMALA', 'LIBYAN', 'LIBYA', 'RWANDAN', 'SALVADORAN', 'EL SALVADOR',
    'ISLAMABAD', 'JAIPUR', 'HAIFA', 'DRUZE', 'WEST BENGAL',
    'ISLAMIC', 'KACHIN',
    'MOGADISHU', 'KHARTOUM', 'DAMASCUS', 'KABUL', 'BAGHDAD',
    'LAGOS', 'KINSHASA', 'PORT-AU-PRINCE', 'HASSAN',
    'ETHIOPIA', 'ERITREA', 'MALI', 'MALIAN',
    'ZAWAHIRI', 'PATNA', 'MADRAS', 'UTTAR PRADESH',
}


def _is_gdelt_quality_conflict(g, primary_countries: set) -> bool:
    """Return True only if a GDELT event looks like a real conflict event."""
    cc = g.country_code
    a1 = (g.actor1_name or '').upper().strip()
    a2 = (g.actor2_name or '').upper().strip()

    if _is_gdelt_noise(cc, g.actor1_name, g.actor2_name):
        return False

    # Only derive events for primary conflict countries, not secondary participants
    if cc not in primary_countries:
        return False

    # Both actors are just country/generic names — no real actor identified
    a1_generic = (not a1) or a1 in _GDELT_COUNTRY_NAME_ACTORS or a1 in _GDELT_GENERIC_ACTORS
    a2_generic = (not a2) or a2 in _GDELT_COUNTRY_NAME_ACTORS or a2 in _GDELT_GENERIC_ACTORS
    if a1_generic and a2_generic:
        return False

    # Require minimum source credibility
    mentions = g.num_mentions or 0
    sources = g.num_sources or 0
    if mentions < 3 and sources < 2:
        return False

    return True


def derive_conflict_events_from_gdelt(days: int = 7) -> int:
    """
    Pull armed-conflict and mass-violence GDELT events and mirror them
    into the conflict_events table.  Fully free — no API keys required.

    Only uses primary conflict countries (not secondary participants) to
    avoid pulling domestic noise from countries like India, China, Iran
    that appear as secondary parties in conflict zones.
    """
    from backend.models.events import GeopoliticalEvent

    db: Session = SessionLocal()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    zones = db.query(ConflictZone).all()
    primary_countries = set()
    for z in zones:
        if z.conflict_type == 'cyber_conflict':
            continue
        # Only derive GDELT events for zones with actual ongoing violence
        if z.status in ('frozen', 'resolved'):
            continue
        # Territorial disputes rarely produce quality GDELT events
        if z.conflict_type == 'territorial_dispute':
            continue
        if z.primary_country:
            primary_countries.add(z.primary_country)

    query_countries = primary_countries
    if not query_countries:
        logger.info("No physical conflict zones with country codes to derive events for")
        db.close()
        return 0

    CAMEO_TO_EVENT_TYPE = {
        "18": "battle",
        "19": "explosion_remote_violence",
        "20": "violence_against_civilians",
    }

    gdelt_rows = (
        db.query(GeopoliticalEvent)
        .filter(
            GeopoliticalEvent.event_category.in_(["armed_conflict", "mass_violence"]),
            GeopoliticalEvent.event_date >= cutoff,
            GeopoliticalEvent.latitude.isnot(None),
            GeopoliticalEvent.longitude.isnot(None),
            GeopoliticalEvent.country_code.in_(list(query_countries)),
        )
        .order_by(GeopoliticalEvent.event_date.desc())
        .limit(2000)
        .all()
    )

    count = 0
    skipped = 0
    for g in gdelt_rows:
        if not _is_gdelt_quality_conflict(g, primary_countries):
            skipped += 1
            continue

        source_id = f"gdelt-{g.source_id}"
        existing = db.query(ConflictEvent.id).filter(
            ConflictEvent.source == "gdelt",
            ConflictEvent.source_id == source_id,
        ).first()
        if existing:
            continue

        root = (g.event_root_code or "")[:2]
        event_type = CAMEO_TO_EVENT_TYPE.get(root, "battle")

        severity = g.severity if g.severity is not None else 0.5

        ev = ConflictEvent(
            source="gdelt",
            source_id=source_id,
            event_date=g.event_date,
            country_code=g.country_code,
            location_name=g.location_name,
            latitude=g.latitude,
            longitude=g.longitude,
            event_type=event_type,
            actor1=g.actor1_name,
            actor1_type=g.actor1_type,
            actor2=g.actor2_name,
            actor2_type=g.actor2_type,
            fatalities=0,
            severity=severity,
            is_state_actor_involved=g.actor1_type in ("GOV", "MIL") if g.actor1_type else False,
            notes=f"GDELT event {g.source_id}. Goldstein: {g.goldstein_scale}",
        )
        db.add(ev)
        count += 1

    if skipped:
        logger.info(f"Skipped {skipped} low-quality GDELT events")

    if count:
        try:
            db.commit()
            logger.info(f"Derived {count} conflict events from GDELT data")
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to commit GDELT-derived conflict events: {e}")
    else:
        logger.info("No new GDELT events to derive into conflict events")

    db.close()
    return count


def update_zone_stats_from_events():
    """Aggregate ACLED event fatalities into conflict zone totals."""
    db: Session = SessionLocal()
    try:
        zones = db.query(ConflictZone).all()
        updated = 0
        for zone in zones:
            codes = zone.countries_involved or []
            if not codes:
                continue

            from sqlalchemy import func as sqlfunc
            fatality_sum = db.query(
                sqlfunc.coalesce(sqlfunc.sum(ConflictEvent.fatalities), 0)
            ).filter(
                ConflictEvent.country_code.in_(codes),
            ).scalar()

            recent_90d = datetime.now(timezone.utc) - timedelta(days=90)
            recent_events = db.query(sqlfunc.count()).filter(
                ConflictEvent.country_code.in_(codes),
                ConflictEvent.event_date >= recent_90d,
            ).scalar()

            recent_fatalities = db.query(
                sqlfunc.coalesce(sqlfunc.sum(ConflictEvent.fatalities), 0)
            ).filter(
                ConflictEvent.country_code.in_(codes),
                ConflictEvent.event_date >= recent_90d,
            ).scalar()

            if fatality_sum > 0:
                zone.total_fatalities = max(zone.total_fatalities or 0, fatality_sum)
            zone.intensity_score = _calc_zone_intensity(
                zone.status or "active_combat", fatality_sum, recent_events, recent_fatalities
            )
            zone.last_updated = datetime.now(timezone.utc)
            updated += 1

        db.commit()
        logger.info(f"Updated stats for {updated} conflict zones from ACLED events")
    except Exception as e:
        logger.error(f"Zone stats update error: {e}")
        db.rollback()
    finally:
        db.close()


def _calc_zone_intensity(status: str, total_fat: int, recent_events: int, recent_fat: int) -> float:
    base = {
        "active_combat": 0.55,
        "escalating": 0.45,
        "ceasefire": 0.2,
        "frozen": 0.1,
        "resolved": 0.05,
    }.get(status, 0.35)
    event_score = min(0.2, recent_events / 500)
    fat_score = min(0.2, recent_fat / 10000)
    return round(min(0.98, base + event_score + fat_score), 2)


async def run_conflict_ingestion():
    """Orchestrate conflict data ingestion: ACLED events + zone seeding + stats aggregation."""
    logger.info("Starting conflict data ingestion")

    event_count = await ingest_acled_data(days=30)
    logger.info(f"ACLED/UCDP conflict events: {event_count}")

    seed_conflict_zones()
    enrich_zone_attack_types()
    update_zone_stats_from_events()

    logger.info("Conflict data ingestion complete")


# ===================================================================
# Utility
# ===================================================================

def _safe_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from backend.database import SessionLocal

logger = logging.getLogger("vantage.political")


def seed_political_data():
    from backend.database import init_db
    init_db()
    db = SessionLocal()
    try:
        _seed_leaders(db)
        _seed_business_leaders(db)
        _seed_military_leaders(db)
        _seed_intelligence_leaders(db)
        _seed_central_bankers(db)
        _seed_elections(db)
        _seed_political_events(db)
        db.commit()
        logger.info("Political data seeded (all categories)")
    except Exception as e:
        db.rollback()
        logger.error(f"Political seeding error: {e}")
    finally:
        db.close()


def _seed_leaders(db: Session):
    logger.info("Heads of state/government sourced from Wikidata — skipping hardcoded seed")


def _seed_business_leaders(db: Session):
    logger.info("Business/tech leaders sourced from Wikidata — skipping hardcoded seed")


def _seed_military_leaders(db: Session):
    logger.info("Military leaders sourced from Wikidata — skipping hardcoded seed")


def _seed_intelligence_leaders(db: Session):
    logger.info("Intelligence leaders sourced from Wikidata — skipping hardcoded seed")


def _seed_central_bankers(db: Session):
    logger.info("Central bankers sourced from Wikidata — skipping hardcoded seed")


def _seed_elections(db: Session):
    logger.info("Elections sourced from Wikidata — skipping hardcoded seed")


def _seed_political_events(db: Session):
    logger.info("Political events derived from news pipeline — skipping hardcoded seed")


def update_political_data_from_news():
    from backend.database import init_db
    init_db()
    db = SessionLocal()
    try:
        from backend.models.political import PoliticalLeader, PoliticalEvent
        from backend.models.news import NewsArticle
        from backend.models.countries import Country

        d7 = datetime.now(timezone.utc) - timedelta(days=7)
        leaders = db.query(PoliticalLeader).filter(PoliticalLeader.is_current == True).all()
        leader_names = {l.name.lower(): l for l in leaders}
        last_name_map = {}
        for l in leaders:
            parts = l.name.split()
            if len(parts) >= 2:
                last_name_map[parts[-1].lower()] = l

        articles = db.query(NewsArticle).filter(
            NewsArticle.published_at >= d7,
            NewsArticle.processed == True,
        ).all()

        leader_articles = defaultdict(list)
        leader_sentiments = defaultdict(list)

        for art in articles:
            title_lower = (art.title or '').lower()
            content_lower = (art.content or '')[:500].lower()
            text = title_lower + ' ' + content_lower

            for name_lower, leader in leader_names.items():
                if name_lower in text:
                    leader_articles[leader.id].append(art)
                    if art.sentiment_score is not None:
                        leader_sentiments[leader.id].append(art.sentiment_score)

            for last_name, leader in last_name_map.items():
                if leader.id not in leader_articles and last_name in title_lower:
                    leader_articles[leader.id].append(art)
                    if art.sentiment_score is not None:
                        leader_sentiments[leader.id].append(art.sentiment_score)

        updated = 0
        for leader in leaders:
            sents = leader_sentiments.get(leader.id, [])
            if sents:
                import numpy as np
                avg_sent = float(np.mean(sents))
                if leader.approval_rating is not None:
                    shift = avg_sent * 2
                    new_approval = max(5, min(95, leader.approval_rating + shift))
                    if abs(new_approval - leader.approval_rating) > 0.5:
                        leader.approval_rating = round(new_approval, 1)
                        updated += 1

        events_created = 0
        leaders_marked_replaced = 0
        all_countries = {c.code for c in db.query(Country).all()}

        DEPARTURE_KEYWORDS = ['resigns', 'resigned', 'ousted', 'impeached', 'removed from office',
                              'steps down', 'stepped down', 'leaves office', 'left office',
                              'no longer', 'replaced by', 'successor']
        ARRIVAL_KEYWORDS = ['elected', 'inaugurated', 'sworn in', 'takes office',
                            'new president', 'new prime minister', 'appointed',
                            'named prime minister', 'named president', 'becomes president',
                            'becomes prime minister']

        for art in articles:
            title = art.title or ''
            title_lower = title.lower()
            content_lower = (art.content or '')[:500].lower()
            full_text = title_lower + ' ' + content_lower

            if any(kw in title_lower for kw in DEPARTURE_KEYWORDS):
                country = art.primary_country
                if country and country in all_countries:
                    for name_lower, leader in leader_names.items():
                        if leader.country_code == country and name_lower in full_text:
                            if leader.is_current:
                                leader.is_current = False
                                leader.left_office = art.published_at or datetime.now(timezone.utc)
                                leaders_marked_replaced += 1
                                logger.info(f"Leader departure detected: {leader.name} ({country}) from '{art.source_name}'")

            if any(kw in title_lower for kw in ARRIVAL_KEYWORDS + DEPARTURE_KEYWORDS + ['coup']):
                country = art.primary_country
                if country and country in all_countries:
                    existing = db.query(PoliticalEvent).filter(
                        PoliticalEvent.title == title[:200]
                    ).first()
                    if not existing:
                        for kw, etype in [
                            ('elected', 'election'), ('inaugurated', 'inauguration'),
                            ('sworn in', 'inauguration'), ('resigns', 'resignation'),
                            ('ousted', 'regime_change'), ('impeached', 'impeachment'),
                            ('coup', 'regime_change'), ('appointed', 'appointment'),
                            ('steps down', 'resignation'), ('replaced by', 'leadership_change'),
                        ]:
                            if kw in title_lower:
                                event_type = etype
                                break
                        else:
                            event_type = 'political_change'

                        event = PoliticalEvent(
                            country_code=country,
                            event_type=event_type,
                            title=title[:200],
                            description=(art.content or title)[:500],
                            event_date=art.published_at or datetime.now(timezone.utc),
                            severity=art.severity or 0.7,
                            impact_assessment=f"Detected from news: {art.source_name}",
                            related_leaders=[],
                        )
                        db.add(event)
                        events_created += 1

        db.commit()
        logger.info(f"Political update: {updated} approvals updated, {events_created} events, {leaders_marked_replaced} departures detected")
    except Exception as e:
        db.rollback()
        logger.error(f"Political news update error: {e}")
    finally:
        db.close()


WIKIDATA_NAME_BLOCKLIST = {
    "Mojtaba Khamenei is dead",
    "Mojtaba Khamenei",
    "Gadi Eisenkot",
    "Ilir Meta",
    "Serhii Koretskyi",
    "Serhiy Koretskyi",
}

# Countries where head_of_government from Wikidata should keep title "President"
# (the SPARQL P6 query returns them as head_of_government but they are Presidents)
PRESIDENT_NOT_PM_COUNTRIES = {"IRN", "USA", "BRA", "ARG", "MEX", "CHL", "COL", "PER"}

MONARCH_COUNTRIES = {
    "GBR", "AUS", "CAN", "NZL", "JAM", "PNG", "BLZ", "BHS", "SLB", "TUV",
    "PLW", "GRD", "ATG", "KNA", "LCA", "VCT",
    "BEL", "NLD", "LUX", "ESP", "SWE", "NOR", "DNK", "JPN", "THA",
    "MYS", "BHR", "JOR", "KWT", "MAR", "OMN", "QAT", "SAU", "ARE",
    "BRN", "TON", "BTN", "KHM", "LSO", "SWZ",
}

MONARCH_TITLE_MAP = {
    "GBR": "King", "AUS": "King", "CAN": "King", "NZL": "King",
    "JAM": "King", "PNG": "King", "BLZ": "King", "BHS": "King",
    "SLB": "King", "TUV": "King", "PLW": "King", "GRD": "King",
    "ATG": "King", "KNA": "King", "LCA": "King", "VCT": "King",
    "BEL": "King", "NLD": "King", "LUX": "Grand Duke",
    "ESP": "King", "SWE": "King", "NOR": "King", "DNK": "King",
    "JPN": "Emperor", "THA": "King", "MYS": "King",
    "BHR": "King", "JOR": "King", "KWT": "Emir", "MAR": "King",
    "OMN": "Sultan", "QAT": "Emir", "SAU": "King", "ARE": "President",
    "BRN": "Sultan", "TON": "King", "BTN": "King",
    "KHM": "King", "LSO": "King", "SWZ": "King",
}

NO_PM_COUNTRIES = {
    "USA", "BRA", "ARG", "MEX", "CHL", "COL", "PER", "ECU", "BOL", "URY",
    "VEN", "CRI", "PAN", "GTM", "HND", "SLV", "NIC", "DOM",
    "ZAF", "NGA", "GHA", "KEN", "AGO", "BWA",
    "TUR", "CYP",
    "PHL", "IDN", "TWN",
}

import re
_CLEAN_NAME_RE = re.compile(r"[^a-zA-ZÀ-ÿ\u0100-\u017F\s\-'.()]")
_JUNK_PHRASES = re.compile(
    r"\b(is dead|was |died |formerly |née |born |also known as)\b.*",
    re.IGNORECASE,
)

def _clean_leader_name(name):
    name = _JUNK_PHRASES.sub("", name).strip()
    name = _CLEAN_NAME_RE.sub("", name).strip()
    name = re.sub(r"\s+", " ", name).strip(" .-'")
    return name if len(name) >= 2 else ""


def _names_are_similar(a, b):
    a_norm = a.lower().replace("-", " ").replace("'", "").split()
    b_norm = b.lower().replace("-", " ").replace("'", "").split()
    if a_norm == b_norm:
        return True
    a_set, b_set = set(a_norm), set(b_norm)
    if len(a_set & b_set) >= max(len(a_set), len(b_set)) - 1 and len(a_set & b_set) >= 2:
        return True
    return False


def ingest_leaders_from_wikidata():
    from backend.database import init_db
    init_db()
    import httpx as requests

    SPARQL_URL = "https://query.wikidata.org/sparql"

    HEAD_OF_STATE_QUERY = """
    SELECT DISTINCT ?countryISO ?leaderLabel ?startDate ?role
    WHERE {
      ?country wdt:P31 wd:Q6256 .
      ?country wdt:P298 ?countryISO .
      ?country p:P35 ?stmt .
      ?stmt ps:P35 ?leader .
      FILTER NOT EXISTS { ?stmt pq:P582 ?endDate }
      OPTIONAL { ?stmt pq:P580 ?startDate . }
      BIND("head_of_state" AS ?role)
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    ORDER BY ?countryISO
    """

    HEAD_OF_GOV_QUERY = """
    SELECT DISTINCT ?countryISO ?leaderLabel ?startDate ?role
    WHERE {
      ?country wdt:P31 wd:Q6256 .
      ?country wdt:P298 ?countryISO .
      ?country p:P6 ?stmt .
      ?stmt ps:P6 ?leader .
      FILTER NOT EXISTS { ?stmt pq:P582 ?endDate }
      OPTIONAL { ?stmt pq:P580 ?startDate . }
      BIND("head_of_government" AS ?role)
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    ORDER BY ?countryISO
    """

    PARTY_QUERY = """
    SELECT DISTINCT ?leaderLabel ?partyLabel
    WHERE {
      {
        ?country wdt:P31 wd:Q6256 .
        ?country p:P35/ps:P35 ?leader .
      } UNION {
        ?country wdt:P31 wd:Q6256 .
        ?country p:P6/ps:P6 ?leader .
      }
      ?leader wdt:P102 ?party .
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    """

    db = SessionLocal()
    try:
        from backend.models.political import PoliticalLeader
        from backend.models.countries import Country

        valid_codes = {c.code for c in db.query(Country).all()}
        headers = {"User-Agent": "Vantage-Platform/1.0"}

        cleanup_count = 0
        for bad_name in WIKIDATA_NAME_BLOCKLIST:
            bad = db.query(PoliticalLeader).filter(PoliticalLeader.name == bad_name).all()
            for b in bad:
                db.delete(b)
                cleanup_count += 1
        bad_like = db.query(PoliticalLeader).filter(PoliticalLeader.name.like("%is dead%")).all()
        for b in bad_like:
            db.delete(b)
            cleanup_count += 1
        bad_like2 = db.query(PoliticalLeader).filter(PoliticalLeader.name.like("%was %")).all()
        for b in bad_like2:
            db.delete(b)
            cleanup_count += 1
        monarch_dupes = db.query(PoliticalLeader).filter(
            PoliticalLeader.country_code.in_(MONARCH_COUNTRIES),
            PoliticalLeader.category == 'head_of_state',
            PoliticalLeader.title == 'President',
        ).all()
        for md in monarch_dupes:
            correct_title = MONARCH_TITLE_MAP.get(md.country_code, "Monarch")
            others = db.query(PoliticalLeader).filter(
                PoliticalLeader.country_code == md.country_code,
                PoliticalLeader.name == md.name,
                PoliticalLeader.id != md.id,
            ).all()
            if others:
                db.delete(md)
                cleanup_count += 1
            else:
                md.title = correct_title
                cleanup_count += 1

        for no_pm_code in NO_PM_COUNTRIES:
            bad_pms = db.query(PoliticalLeader).filter(
                PoliticalLeader.country_code == no_pm_code,
                PoliticalLeader.title == "Prime Minister",
                PoliticalLeader.category.in_(["head_of_state", "head_of_government"]),
            ).all()
            for b in bad_pms:
                db.delete(b)
                cleanup_count += 1
        for iso3 in valid_codes:
            same_role = db.query(PoliticalLeader).filter(
                PoliticalLeader.country_code == iso3,
                PoliticalLeader.is_current == True,
                PoliticalLeader.category.in_(["head_of_state", "head_of_government"]),
            ).all()
            seen_names = []
            for leader in sorted(same_role, key=lambda l: l.in_office_since or datetime.min.replace(tzinfo=timezone.utc), reverse=True):
                is_dup = False
                for sn in seen_names:
                    if _names_are_similar(leader.name, sn):
                        is_dup = True
                        break
                if is_dup:
                    db.delete(leader)
                    cleanup_count += 1
                else:
                    seen_names.append(leader.name)
        if cleanup_count:
            db.flush()
            logger.info(f"Wikidata cleanup: removed {cleanup_count} bad/duplicate entries")

        leaders_data = {}

        for query_name, query in [
            ("heads_of_state", HEAD_OF_STATE_QUERY),
            ("heads_of_government", HEAD_OF_GOV_QUERY),
        ]:
            try:
                resp = requests.get(
                    SPARQL_URL,
                    params={"query": query, "format": "json"},
                    headers=headers,
                    timeout=60,
                )
                if resp.status_code != 200:
                    logger.warning(f"Wikidata {query_name} returned {resp.status_code}")
                    continue
                results = resp.json().get("results", {}).get("bindings", [])
                logger.info(f"Wikidata {query_name}: {len(results)} entries")
            except httpx.HTTPError as e:
                logger.error(f"Wikidata {query_name} request failed: {e}")
                continue

            for row in results:
                iso3 = row.get("countryISO", {}).get("value", "")
                if iso3 not in valid_codes:
                    continue
                raw_name = row.get("leaderLabel", {}).get("value", "")
                if not raw_name or raw_name.startswith("Q"):
                    continue
                name = _clean_leader_name(raw_name)
                if not name:
                    logger.debug(f"Wikidata: skipping garbage name '{raw_name}' for {iso3}")
                    continue
                if name in WIKIDATA_NAME_BLOCKLIST or raw_name in WIKIDATA_NAME_BLOCKLIST:
                    logger.debug(f"Wikidata: blocklisted '{name}' for {iso3}")
                    continue
                role = row.get("role", {}).get("value", "head_of_state")
                start_str = row.get("startDate", {}).get("value", "")

                if role == "head_of_government" and iso3 in NO_PM_COUNTRIES:
                    logger.debug(f"Wikidata: skipping PM '{name}' for {iso3} (no-PM country)")
                    continue

                key = (iso3, name)
                if key not in leaders_data:
                    leaders_data[key] = {
                        "iso3": iso3, "name": name, "role": role,
                        "start_str": start_str, "party": "", "title": "",
                    }

                if role == "head_of_government":
                    if iso3 in PRESIDENT_NOT_PM_COUNTRIES:
                        leaders_data[key]["title"] = "President"
                    else:
                        leaders_data[key]["title"] = "Prime Minister"
                elif not leaders_data[key]["title"]:
                    leaders_data[key]["title"] = MONARCH_TITLE_MAP.get(iso3, "President")

        party_map = {}
        try:
            resp = requests.get(
                SPARQL_URL,
                params={"query": PARTY_QUERY, "format": "json"},
                headers=headers,
                timeout=60,
            )
            if resp.status_code == 200:
                for row in resp.json().get("results", {}).get("bindings", []):
                    lname = row.get("leaderLabel", {}).get("value", "")
                    party = row.get("partyLabel", {}).get("value", "")
                    if lname and party and not party.startswith("Q"):
                        party_map[lname] = party
                logger.info(f"Wikidata parties: {len(party_map)} entries")
        except httpx.HTTPError as e:
            logger.error(f"Wikidata party query failed: {e}")

        formerly_removed = {
            r[0] for r in db.query(PoliticalLeader.name).filter(
                PoliticalLeader.is_current == False,
                PoliticalLeader.left_office.isnot(None),
            ).all()
        }

        by_country = defaultdict(list)
        for (iso3, name), data in leaders_data.items():
            by_country[iso3].append((name, data))
        deduped_leaders = {}
        for iso3, entries in by_country.items():
            seen = []
            for name, data in entries:
                duplicate_of = None
                for existing_name, _ in seen:
                    if _names_are_similar(name, existing_name):
                        duplicate_of = existing_name
                        break
                if duplicate_of:
                    dup_data = deduped_leaders[(iso3, duplicate_of)]
                    cur_start = data.get("start_str", "")
                    dup_start = dup_data.get("start_str", "")
                    if cur_start > dup_start:
                        del deduped_leaders[(iso3, duplicate_of)]
                        seen = [(n, d) for n, d in seen if n != duplicate_of]
                        deduped_leaders[(iso3, name)] = data
                        seen.append((name, data))
                        logger.debug(f"Wikidata dedup: '{duplicate_of}' replaced by '{name}' for {iso3}")
                    else:
                        logger.debug(f"Wikidata dedup: skipping '{name}', keeping '{duplicate_of}' for {iso3}")
                else:
                    deduped_leaders[(iso3, name)] = data
                    seen.append((name, data))

        leaders_data = deduped_leaders

        import unicodedata

        wikidata_current = defaultdict(dict)
        for (iso3, name), data in leaders_data.items():
            role_key = "head_of_government" if data["role"] == "head_of_government" else "head_of_state"
            wikidata_current[iso3][role_key] = (name, data)

        replaced = 0
        for iso3, roles in wikidata_current.items():
            for role_key, (wiki_name, wiki_data) in roles.items():
                db_cat = role_key
                if role_key == "head_of_state":
                    db_cats = ["head_of_state"]
                else:
                    db_cats = ["head_of_government", "head_of_state"]

                current_holders = db.query(PoliticalLeader).filter(
                    PoliticalLeader.country_code == iso3,
                    PoliticalLeader.is_current == True,
                    PoliticalLeader.category.in_(db_cats),
                ).all()

                wiki_norm = unicodedata.normalize("NFKD", wiki_name).encode("ascii", "ignore").decode().lower()
                title_match = wiki_data.get("title", "").lower()

                for holder in current_holders:
                    holder_norm = unicodedata.normalize("NFKD", holder.name).encode("ascii", "ignore").decode().lower()
                    is_same = _names_are_similar(wiki_name, holder.name) or wiki_norm == holder_norm
                    holder_title = (holder.title or "").lower()
                    same_role = (
                        (title_match and holder_title and title_match == holder_title) or
                        holder.category == db_cat
                    )
                    if not is_same and same_role:
                        holder.is_current = False
                        holder.left_office = datetime.now(timezone.utc)
                        replaced += 1
                        logger.info(f"Leader replaced: {holder.name} ({iso3} {holder.title}) → {wiki_name}")

        if replaced:
            db.flush()
            logger.info(f"Wikidata replacement: {replaced} former leaders marked as not current")

        added, updated = 0, 0
        for (iso3, name), data in leaders_data.items():
            if name in formerly_removed:
                continue

            party = party_map.get(name, "")
            title = data["title"] or "Head of State"

            start_date = None
            if data["start_str"]:
                try:
                    start_date = datetime.fromisoformat(data["start_str"].replace("Z", "+00:00"))
                except (ValueError, TypeError):
                    pass

            name_norm = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
            existing = db.query(PoliticalLeader).filter(
                PoliticalLeader.name == name,
                PoliticalLeader.is_current == True,
            ).first()
            if not existing:
                existing = db.query(PoliticalLeader).filter(
                    PoliticalLeader.country_code == iso3,
                    PoliticalLeader.is_current == True,
                    PoliticalLeader.category == 'head_of_state',
                ).all()
                for ex in existing:
                    ex_norm = unicodedata.normalize("NFKD", ex.name).encode("ascii", "ignore").decode()
                    if ex_norm.lower() == name_norm.lower():
                        existing = ex
                        break
                else:
                    existing = None

            if existing:
                changed = False
                if party and existing.party != party:
                    existing.party = party
                    changed = True
                cat = 'head_of_government' if data["role"] == "head_of_government" else 'head_of_state'
                if existing.category != cat:
                    existing.category = cat
                    changed = True
                if title and existing.title != title:
                    existing.title = title
                    changed = True
                if changed:
                    updated += 1
            else:
                cat = 'head_of_government' if data["role"] == "head_of_government" else 'head_of_state'
                leader = PoliticalLeader(
                    country_code=iso3,
                    name=name,
                    title=title,
                    party=party or "Independent",
                    in_office_since=start_date or datetime.now(timezone.utc),
                    ideology="Unknown",
                    is_current=True,
                    category=cat,
                )
                db.add(leader)
                added += 1

        db.commit()
        logger.info(f"Wikidata ingestion: {added} added, {updated} updated, {replaced} replaced from {len(leaders_data)} entries")

    except httpx.HTTPError as e:
        logger.error(f"Wikidata request failed: {e}")
    except Exception as e:
        db.rollback()
        logger.error(f"Wikidata ingestion error: {e}")
    finally:
        db.close()


def ingest_extended_leaders_from_wikidata():
    from backend.database import init_db
    init_db()
    import httpx as requests

    SPARQL_URL = "https://query.wikidata.org/sparql"
    headers = {"User-Agent": "Vantage-Platform/1.0"}

    CENTRAL_BANK_QUERY = """
    SELECT DISTINCT ?countryISO ?leaderLabel ?startDate ?orgLabel
    WHERE {
      ?country wdt:P31 wd:Q6256 .
      ?country wdt:P298 ?countryISO .
      ?country wdt:P1304 ?org .
      ?org wdt:P31/wdt:P279* wd:Q66344 .
      ?org p:P488 ?stmt .
      ?stmt ps:P488 ?leader .
      FILTER NOT EXISTS { ?stmt pq:P582 ?endDate }
      OPTIONAL { ?stmt pq:P580 ?startDate . }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    ORDER BY ?countryISO
    """

    INTEL_AGENCY_QUERY = """
    SELECT DISTINCT ?countryISO ?leaderLabel ?startDate ?orgLabel
    WHERE {
      ?country wdt:P31 wd:Q6256 .
      ?country wdt:P298 ?countryISO .
      ?org wdt:P31/wdt:P279* wd:Q47913 .
      ?org wdt:P17 ?country .
      ?org p:P488 ?stmt .
      ?stmt ps:P488 ?leader .
      FILTER NOT EXISTS { ?stmt pq:P582 ?endDate }
      ?stmt pq:P580 ?startDate .
      FILTER(?startDate >= "2000-01-01T00:00:00Z"^^xsd:dateTime)
      FILTER NOT EXISTS { ?leader wdt:P31 wd:Q95074 }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    ORDER BY ?countryISO
    """

    DEFENSE_MINISTER_QUERY = """
    SELECT DISTINCT ?countryISO ?leaderLabel ?startDate ?posLabel
    WHERE {
      ?country wdt:P31 wd:Q6256 .
      ?country wdt:P298 ?countryISO .
      ?leader p:P39 ?stmt .
      ?stmt ps:P39 ?pos .
      ?pos wdt:P17 ?country .
      {
        ?pos wdt:P31/wdt:P279* wd:Q2518691 .
      } UNION {
        VALUES ?pos {
          wd:Q735015   wd:Q23016036 wd:Q3533315
          wd:Q4119164  wd:Q2908770  wd:Q922360
          wd:Q1550934  wd:Q936714   wd:Q2068795
          wd:Q2379126  wd:Q1055756  wd:Q1753994
          wd:Q1377573  wd:Q2991534  wd:Q1766230
          wd:Q1526994  wd:Q2321456  wd:Q653937
        }
      }
      FILTER NOT EXISTS { ?stmt pq:P582 ?endDate }
      ?stmt pq:P580 ?startDate .
      FILTER(?startDate >= "2000-01-01T00:00:00Z"^^xsd:dateTime)
      FILTER NOT EXISTS { ?leader wdt:P31 wd:Q95074 }
      FILTER NOT EXISTS { ?leader wdt:P1080 ?universe }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    ORDER BY ?countryISO
    """

    db = SessionLocal()
    try:
        from backend.models.political import PoliticalLeader
        from backend.models.countries import Country
        import unicodedata

        valid_codes = {c.code for c in db.query(Country).all()}

        stale_cats = ['military', 'intelligence', 'business', 'tech_leader', 'central_bank']
        stale = db.query(PoliticalLeader).filter(
            PoliticalLeader.category.in_(stale_cats),
            PoliticalLeader.ideology != 'Unknown',
        ).all()
        if stale:
            for s in stale:
                db.delete(s)
            db.flush()
            logger.info(f"Cleaned {len(stale)} stale hardcoded leaders from categories: {stale_cats}")

        added = 0

        queries = [
            ("central_bank", CENTRAL_BANK_QUERY, "central_bank", "Central Bank Governor"),
            ("intelligence", INTEL_AGENCY_QUERY, "intelligence", "Intelligence Director"),
            ("defense", DEFENSE_MINISTER_QUERY, "military", "Minister of Defence"),
        ]

        for query_label, query, category, default_title in queries:
            try:
                resp = requests.get(
                    SPARQL_URL,
                    params={"query": query, "format": "json"},
                    headers=headers,
                    timeout=60,
                )
                if resp.status_code != 200:
                    logger.warning(f"Wikidata {query_label} returned {resp.status_code}")
                    continue
                results = resp.json().get("results", {}).get("bindings", [])
                logger.info(f"Wikidata {query_label}: {len(results)} entries")
            except Exception as e:
                logger.error(f"Wikidata {query_label} request failed: {e}")
                continue

            for row in results:
                iso3 = row.get("countryISO", {}).get("value", "")
                if iso3 not in valid_codes:
                    continue
                raw_name = row.get("leaderLabel", {}).get("value", "")
                if not raw_name or raw_name.startswith("Q"):
                    continue
                name = _clean_leader_name(raw_name)
                if not name or name in WIKIDATA_NAME_BLOCKLIST:
                    continue

                title = default_title
                if query_label == "central_bank":
                    org_name = row.get("orgLabel", {}).get("value", "")
                    if org_name and not org_name.startswith("Q"):
                        title = f"Governor, {org_name}"
                elif query_label == "intelligence":
                    org_name = row.get("orgLabel", {}).get("value", "")
                    if org_name and not org_name.startswith("Q"):
                        title = f"Director, {org_name}"
                elif query_label in ("defense", "foreign_affairs"):
                    pos_name = row.get("posLabel", {}).get("value", "")
                    if pos_name and not pos_name.startswith("Q"):
                        title = pos_name

                start_str = row.get("startDate", {}).get("value", "")
                start_date = None
                if start_str:
                    try:
                        start_date = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
                    except (ValueError, TypeError):
                        pass

                name_norm = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
                existing = db.query(PoliticalLeader).filter(
                    PoliticalLeader.name == name,
                    PoliticalLeader.is_current == True,
                ).first()
                if not existing:
                    existing = db.query(PoliticalLeader).filter(
                        PoliticalLeader.country_code == iso3,
                        PoliticalLeader.category == category,
                        PoliticalLeader.is_current == True,
                    ).all()
                    for ex in existing:
                        ex_norm = unicodedata.normalize("NFKD", ex.name).encode("ascii", "ignore").decode()
                        if _names_are_similar(name, ex.name) or ex_norm.lower() == name_norm.lower():
                            existing = ex
                            break
                    else:
                        existing = None

                if not existing:
                    leader = PoliticalLeader(
                        country_code=iso3,
                        name=name,
                        title=title,
                        party="Independent",
                        in_office_since=start_date or datetime.now(timezone.utc),
                        ideology="Unknown",
                        is_current=True,
                        category=category,
                    )
                    db.add(leader)
                    added += 1

        db.commit()
        logger.info(f"Extended Wikidata ingestion: {added} new leaders added (central bank, defense, intelligence, foreign affairs)")

    except Exception as e:
        db.rollback()
        logger.error(f"Extended Wikidata ingestion error: {e}")
    finally:
        db.close()


def ingest_business_leaders_from_wikidata():
    from backend.database import init_db
    init_db()
    import httpx as requests

    SPARQL_URL = "https://query.wikidata.org/sparql"
    headers = {"User-Agent": "Vantage-Platform/1.0"}

    BUSINESS_CEO_QUERY = """
    SELECT DISTINCT ?leader ?leaderLabel ?companyLabel ?countryISO ?startDate
    WHERE {
      VALUES ?exchange { wd:Q13677 wd:Q82059 wd:Q171240 wd:Q217475 wd:Q151139 }
      ?company wdt:P414 ?exchange .
      ?company p:P169 ?ceoStmt .
      ?ceoStmt ps:P169 ?leader .
      FILTER NOT EXISTS { ?ceoStmt pq:P582 ?endDate }
      OPTIONAL { ?ceoStmt pq:P580 ?startDate . }
      OPTIONAL {
        ?company wdt:P17 ?country .
        ?country wdt:P298 ?countryISO .
      }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    LIMIT 600
    """

    db = SessionLocal()
    try:
        from backend.models.political import PoliticalLeader
        from backend.models.countries import Country
        import unicodedata

        valid_codes = {c.code for c in db.query(Country).all()}
        added = 0

        try:
            resp = requests.get(
                SPARQL_URL,
                params={"query": BUSINESS_CEO_QUERY, "format": "json"},
                headers=headers,
                timeout=90,
            )
            if resp.status_code != 200:
                logger.warning(f"Wikidata business_ceo returned {resp.status_code}")
                return
            results = resp.json().get("results", {}).get("bindings", [])
            logger.info(f"Wikidata business_ceo: {len(results)} entries")
        except Exception as e:
            logger.error(f"Wikidata business_ceo request failed: {e}")
            return

        seen_leaders = set()
        for row in results:
            iso3 = row.get("countryISO", {}).get("value", "")
            if iso3 not in valid_codes:
                continue
            raw_name = row.get("leaderLabel", {}).get("value", "")
            if not raw_name or raw_name.startswith("Q"):
                continue
            name = _clean_leader_name(raw_name)
            if not name or name in WIKIDATA_NAME_BLOCKLIST:
                continue

            dedup_key = (name, iso3)
            if dedup_key in seen_leaders:
                continue
            seen_leaders.add(dedup_key)

            company = row.get("companyLabel", {}).get("value", "")
            if not company or company.startswith("Q"):
                continue
            title = f"CEO, {company}"

            start_str = row.get("startDate", {}).get("value", "")
            start_date = None
            if start_str:
                try:
                    start_date = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
                except (ValueError, TypeError):
                    pass

            name_norm = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
            existing = db.query(PoliticalLeader).filter(
                PoliticalLeader.name == name,
                PoliticalLeader.is_current == True,
            ).first()
            if not existing:
                existing = db.query(PoliticalLeader).filter(
                    PoliticalLeader.country_code == iso3,
                    PoliticalLeader.category.in_(["business", "tech_leader"]),
                    PoliticalLeader.is_current == True,
                ).all()
                for ex in existing:
                    ex_norm = unicodedata.normalize("NFKD", ex.name).encode("ascii", "ignore").decode()
                    if _names_are_similar(name, ex.name) or ex_norm.lower() == name_norm.lower():
                        existing = ex
                        break
                else:
                    existing = None

            if not existing:
                leader = PoliticalLeader(
                    country_code=iso3,
                    name=name,
                    title=title,
                    party=company,
                    in_office_since=start_date or datetime.now(timezone.utc),
                    ideology="Unknown",
                    is_current=True,
                    category="business",
                )
                db.add(leader)
                added += 1

        db.commit()
        logger.info(f"Business leaders Wikidata ingestion: {added} CEOs added")

    except Exception as e:
        db.rollback()
        logger.error(f"Business leaders Wikidata ingestion error: {e}")
    finally:
        db.close()


def ingest_elections_from_wikidata():
    from backend.database import init_db
    init_db()
    import httpx as requests

    SPARQL_URL = "https://query.wikidata.org/sparql"
    headers = {"User-Agent": "Vantage-Platform/1.0"}

    ELECTION_TYPES = [
        ("Q858439", "Presidential"),
        ("Q1076105", "Parliamentary"),
        ("Q40231", "Election"),
    ]

    db = SessionLocal()
    try:
        from backend.models.political import Election
        from backend.models.countries import Country

        valid_codes = {c.code for c in db.query(Country).all()}
        added = 0

        for qid, type_label in ELECTION_TYPES:
            query = f"""
            SELECT ?countryISO ?electionLabel ?date
            WHERE {{
              ?election wdt:P31 wd:{qid} .
              ?election wdt:P585 ?date .
              FILTER(?date >= "2020-01-01"^^xsd:dateTime)
              OPTIONAL {{
                ?election wdt:P17 ?country .
                ?country wdt:P298 ?countryISO .
              }}
              SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en" . }}
            }}
            ORDER BY DESC(?date)
            LIMIT 300
            """
            try:
                resp = requests.get(
                    SPARQL_URL,
                    params={"query": query, "format": "json"},
                    headers=headers,
                    timeout=90,
                )
                if resp.status_code != 200:
                    logger.warning(f"Wikidata elections ({type_label}) returned {resp.status_code}")
                    continue
                results = resp.json().get("results", {}).get("bindings", [])
                logger.info(f"Wikidata elections ({type_label}): {len(results)} entries")
            except Exception as e:
                logger.error(f"Wikidata elections ({type_label}) failed: {e}")
                continue

            for row in results:
                iso3 = row.get("countryISO", {}).get("value", "")
                if iso3 not in valid_codes:
                    continue

                date_str = row.get("date", {}).get("value", "")
                if not date_str:
                    continue
                try:
                    election_date = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                except (ValueError, TypeError):
                    continue

                label = row.get("electionLabel", {}).get("value", "")
                if not label or label.startswith("Q"):
                    continue

                label_lower = label.lower()
                if "presidential" in label_lower:
                    election_type = "Presidential"
                elif "parliamentary" in label_lower or "legislative" in label_lower:
                    election_type = "Parliamentary"
                elif "general" in label_lower:
                    election_type = "General Election"
                elif "referendum" in label_lower:
                    election_type = "Referendum"
                else:
                    election_type = type_label

                existing = db.query(Election).filter(
                    Election.country_code == iso3,
                    Election.election_date == election_date,
                ).first()
                if existing:
                    continue

                now = datetime.now(timezone.utc)
                status = "completed" if election_date < now else "upcoming"

                election = Election(
                    country_code=iso3,
                    election_type=election_type,
                    election_date=election_date,
                    status=status,
                    result_summary=label,
                    significance=0.7,
                )
                db.add(election)
                added += 1

        db.commit()
        logger.info(f"Elections Wikidata ingestion: {added} elections added")

    except Exception as e:
        db.rollback()
        logger.error(f"Elections Wikidata ingestion error: {e}")
    finally:
        db.close()


async def run_political_ingestion():
    seed_political_data()
    ingest_leaders_from_wikidata()
    ingest_extended_leaders_from_wikidata()
    ingest_business_leaders_from_wikidata()
    ingest_elections_from_wikidata()
    update_political_data_from_news()

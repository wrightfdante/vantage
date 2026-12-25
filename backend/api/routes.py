import logging
import math
import threading
import time as _time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text, desc, func, Text, or_, and_
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.api.auth import require_user

logger = logging.getLogger("vantage.routes")

_cache_store: dict[str, tuple[float, any]] = {}
_cache_lock = threading.Lock()

def _cached(key: str, ttl: int, fn):
    now = _time.time()
    with _cache_lock:
        if key in _cache_store:
            ts, val = _cache_store[key]
            if now - ts < ttl:
                return val
    result = fn()
    with _cache_lock:
        _cache_store[key] = (now, result)
    return result


def _clean(v):
    """Sanitize float values — NaN/Inf are not JSON-serializable."""
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, str) and v.lower() == 'nan':
        return None
    return v
from backend.models.countries import Country, CountryProfile, CountryRelationship
from backend.models.events import GeopoliticalEvent
from backend.models.cyber import CyberThreat, CyberAttribution
from backend.models.indicators import EconomicIndicator, Alert, Correlation
from backend.models.news import NewsArticle, NewsCluster, NewsClusterArticle
from backend.models.conflict import ConflictZone, ConflictEvent
from backend.models.relationships import TradeFlow, SupplyChainLink, EnergyDependency, MilitaryAlliance
from backend.models.political import PoliticalLeader, Election, PoliticalEvent
from backend.models.entities import Entity, EntityRelationship
from backend.ingestion.sanctions import SanctionEntry

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])

_STOP_WORDS = {'a','an','the','of','for','in','on','to','and','or','is','are','was',
               'were','it','its','this','that','with','from','by','at','as','has','had',
               'be','been','not','but','if','so','no','do','does','did','will','would',
               'can','could','may','might','shall','should','than','then','into','about',
               'up','out','over','after','before','between','under','above','very','more',
               'new','year','says','said','warns','show','set','top','how','why','what',
               'who','which','just','also','made','make','many','get','got','take','give',
               'first','last','most','record','amid','during','against'}


def _build_topic_filter(topic_terms, columns):
    if not topic_terms:
        return ""
    if len(topic_terms) <= 2:
        clauses = []
        for i in range(len(topic_terms)):
            clauses.append("(" + " OR ".join(f"{col} ILIKE :tp{i}" for col in columns) + ")")
        return "AND (" + " AND ".join(clauses) + ")"
    per_term = []
    for i in range(len(topic_terms)):
        per_term.append("CASE WHEN " + " OR ".join(f"{col} ILIKE :tp{i}" for col in columns) + " THEN 1 ELSE 0 END")
    threshold = max(2, (len(topic_terms) + 1) // 2)
    return f"AND ({' + '.join(per_term)}) >= {threshold}"


# --- Dashboard overview ---

@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db)):
    def _build():
        now = datetime.now(timezone.utc)
        d7 = now - timedelta(days=7)
        d1 = now - timedelta(days=1)

        try:
            row = db.execute(text("""
                SELECT
                    (SELECT COUNT(*) FROM geopolitical_events WHERE event_date >= :d7),
                    (SELECT COUNT(*) FROM cyber_threats WHERE created_at >= :d7),
                    (SELECT COUNT(*) FROM alerts WHERE created_at >= :d1 AND acknowledged IS NULL),
                    (SELECT COUNT(*) FROM correlations WHERE is_active = true),
                    (SELECT COUNT(*) FROM news_articles WHERE published_at >= :d7),
                    (SELECT COUNT(*) FROM conflict_zones WHERE status = 'active_combat'),
                    (SELECT COUNT(*) FROM conflict_zones WHERE status = 'escalating'),
                    (SELECT COUNT(*) FROM sanction_entries WHERE active = true),
                    (SELECT COUNT(*) FROM political_leaders)
            """), {"d7": d7, "d1": d1}).fetchone()
            event_count_7d, cyber_count_7d, alert_count_24h, correlation_count, \
                news_count, conflict_count, escalating_count, sanction_count, actor_count = row
        except Exception:
            event_count_7d = cyber_count_7d = alert_count_24h = correlation_count = 0
            news_count = conflict_count = escalating_count = sanction_count = actor_count = 0

        top_risk_q = db.query(CountryProfile, Country.name).outerjoin(Country, CountryProfile.country_code == Country.code).order_by(desc(CountryProfile.overall_risk)).limit(10).all()
        top_risk_countries = [(p, name) for p, name in top_risk_q]

        return {
            "stats": {
                "events_7d": event_count_7d,
                "cyber_threats_7d": cyber_count_7d,
                "active_alerts": alert_count_24h,
                "active_correlations": correlation_count,
                "news_articles_7d": news_count,
                "active_conflicts": conflict_count,
                "escalating_conflicts": escalating_count,
                "active_sanctions": sanction_count,
                "tracked_actors": actor_count,
            },
            "top_risk_countries": [
                {
                    "code": p.country_code,
                    "name": name or p.country_code,
                    "overall_risk": p.overall_risk,
                    "conflict_risk": p.conflict_risk,
                    "cyber_risk": p.cyber_risk,
                    "economic_risk": p.economic_risk,
                    "political_risk": p.political_risk,
                    "assessment": p.assessment,
                }
                for p, name in top_risk_countries
            ],
        }
    return _cached("dashboard", 60, _build)


# --- Countries ---

@router.get("/countries")
def list_countries(db: Session = Depends(get_db)):
    countries = db.query(Country).order_by(Country.name).all()
    profiles = {
        p.country_code: p.overall_risk
        for p in db.query(CountryProfile).all()
    }
    return [
        {
            "code": c.code,
            "code_2": c.code_2,
            "name": c.name,
            "region": c.region,
            "sub_region": c.sub_region,
            "latitude": c.latitude,
            "longitude": c.longitude,
            "risk_score": profiles.get(c.code),
        }
        for c in countries
    ]


@router.get("/countries/{country_code}")
def get_country_profile(country_code: str, db: Session = Depends(get_db)):
    country = db.query(Country).filter(Country.code == country_code.upper()).first()
    if not country:
        return {"error": "Country not found"}

    profile = db.query(CountryProfile).filter(CountryProfile.country_code == country_code.upper()).first()

    d7 = datetime.now(timezone.utc) - timedelta(days=7)
    recent_events = (
        db.query(GeopoliticalEvent)
        .filter(GeopoliticalEvent.country_code == country_code.upper(), GeopoliticalEvent.event_date >= d7)
        .order_by(desc(GeopoliticalEvent.event_date))
        .limit(50)
        .all()
    )

    relationships = (
        db.query(CountryRelationship)
        .filter(
            (CountryRelationship.country_a == country_code.upper()) |
            (CountryRelationship.country_b == country_code.upper())
        )
        .order_by(desc(CountryRelationship.interaction_volume))
        .limit(20)
        .all()
    )

    indicators = (
        db.query(EconomicIndicator)
        .filter(EconomicIndicator.country_code == country_code.upper())
        .order_by(desc(EconomicIndicator.year))
        .all()
    )

    cyber = (
        db.query(CyberThreat)
        .filter(CyberThreat.attributed_country == country_code.upper())
        .order_by(desc(CyberThreat.created_at))
        .limit(20)
        .all()
    )

    market = db.execute(text("""
        SELECT index_name, date, close_price, daily_return_pct
        FROM market_indices
        WHERE country_code = :code
          AND date >= CURRENT_DATE - INTERVAL '90 days'
        ORDER BY date
    """), {"code": country_code.upper()}).fetchall()

    trade = db.execute(text("""
        SELECT partner_code, export_value_usd, import_value_usd,
               export_dependency, import_dependency, total_trade
        FROM trade_flows
        WHERE reporter_code = :code
          AND year = (SELECT MAX(year) FROM trade_flows WHERE reporter_code = :code)
        ORDER BY total_trade DESC
        LIMIT 10
    """), {"code": country_code.upper()}).fetchall()

    # Conflict zones involving this country
    conflict_zones = []
    try:
        zones = db.query(ConflictZone).all()
        for z in zones:
            involved = z.countries_involved or []
            if country_code.upper() in involved or z.primary_country == country_code.upper():
                conflict_zones.append({
                    "id": z.id, "name": z.name, "status": z.status,
                    "type": z.conflict_type, "fatalities": z.total_fatalities,
                    "civilians": z.civilian_fatalities, "displaced": z.displaced_persons,
                    "trend": z.trend, "intensity": z.intensity_score,
                })
    except Exception:
        pass

    # APT groups attributed to this country
    attributions = (
        db.query(CyberAttribution)
        .filter(CyberAttribution.country_code == country_code.upper())
        .all()
    )

    # Country name lookup for all partner references
    country_names = {c.code: c.name for c in db.query(Country).all()}

    # Energy dependencies
    energy_deps = []
    supply_chains = []
    alliances = []
    try:
        code_up = country_code.upper()

        for e in db.query(EnergyDependency).filter(
            (EnergyDependency.importer_code == code_up) | (EnergyDependency.exporter_code == code_up)
        ).all():
            is_importer = e.importer_code == code_up
            partner = e.exporter_code if is_importer else e.importer_code
            energy_deps.append({
                "partner": partner, "partner_name": country_names.get(partner, partner),
                "direction": "import" if is_importer else "export",
                "commodity": e.commodity, "pct_demand": e.pct_of_importer_demand,
                "value_usd": e.value_usd, "year": e.year,
            })

        for sc in db.query(SupplyChainLink).filter(
            (SupplyChainLink.supplier_code == code_up) | (SupplyChainLink.consumer_code == code_up)
        ).all():
            is_supplier = sc.supplier_code == code_up
            partner = sc.consumer_code if is_supplier else sc.supplier_code
            supply_chains.append({
                "partner": partner, "partner_name": country_names.get(partner, partner),
                "direction": "supplies" if is_supplier else "depends_on",
                "sector": sc.sector, "product": sc.product,
                "global_market_share": sc.global_market_share,
                "dependency": sc.consumer_dependency,
                "substitutability": sc.substitutability,
                "criticality": sc.criticality,
            })

        for a in db.query(MilitaryAlliance).filter(
            (MilitaryAlliance.country_a == code_up) | (MilitaryAlliance.country_b == code_up),
            MilitaryAlliance.active == True
        ).all():
            partner = a.country_b if a.country_a == code_up else a.country_a
            alliances.append({
                "partner": partner, "partner_name": country_names.get(partner, partner),
                "alliance": a.alliance_name, "type": a.alliance_type,
                "strength": a.strength, "article5": a.includes_article5,
                "year_established": a.year_established,
            })
    except Exception:
        pass

    # Sanctions on this country
    sanctions_list = []
    try:
        from backend.ingestion.sanctions import SanctionEntry
        sanctions_list = [
            {
                "id": s.id, "source": s.source, "name": s.name, "target": s.name,
                "type": s.entry_type, "program": s.program,
                "date": s.designation_date.isoformat() if s.designation_date else None,
            }
            for s in db.query(SanctionEntry)
                .filter(SanctionEntry.country_code == country_code.upper(), SanctionEntry.active == True)
                .limit(50).all()
        ]
    except Exception:
        pass

    # Recent news about this country
    news_items = []
    try:
        news_items = [
            {
                "id": a.id, "title": a.title, "source": a.source_name,
                "date": a.published_at.isoformat() if a.published_at else None,
                "event_type": a.event_type, "sentiment": a.sentiment_score,
                "url": a.source_url,
            }
            for a in db.query(NewsArticle)
                .filter(NewsArticle.primary_country == country_code.upper())
                .order_by(desc(NewsArticle.published_at))
                .limit(20).all()
        ]
    except Exception:
        pass

    # Political leaders for this country
    leaders_list = []
    elections_list = []
    political_events_list = []
    try:
        leaders_list = [
            {
                "id": l.id, "name": l.name, "title": l.title, "party": l.party,
                "in_office_since": l.in_office_since.isoformat() if l.in_office_since else None,
                "approval_rating": l.approval_rating, "ideology": l.ideology,
                "is_current": l.is_current, "category": l.category or "head_of_state",
            }
            for l in db.query(PoliticalLeader)
                .filter(PoliticalLeader.country_code == country_code.upper(), PoliticalLeader.is_current == True)
                .all()
        ]
        elections_list = [
            {
                "id": e.id, "election_type": e.election_type,
                "election_date": e.election_date.isoformat() if e.election_date else None,
                "status": e.status, "winner_name": e.winner_name,
                "winner_party": e.winner_party, "turnout_pct": e.turnout_pct,
                "significance": e.significance,
            }
            for e in db.query(Election)
                .filter(Election.country_code == country_code.upper())
                .order_by(desc(Election.election_date))
                .limit(5).all()
        ]
        political_events_list = [
            {
                "id": ev.id, "event_type": ev.event_type, "title": ev.title,
                "description": ev.description[:200] if ev.description else None,
                "event_date": ev.event_date.isoformat() if ev.event_date else None,
                "severity": ev.severity,
            }
            for ev in db.query(PoliticalEvent)
                .filter(PoliticalEvent.country_code == country_code.upper())
                .order_by(desc(PoliticalEvent.event_date))
                .limit(10).all()
        ]
    except Exception:
        pass

    return {
        "country": {
            "code": country.code,
            "name": country.name,
            "region": country.region,
            "sub_region": country.sub_region,
            "latitude": country.latitude,
            "longitude": country.longitude,
        },
        "profile": {
            "overall_risk": profile.overall_risk if profile else 0,
            "conflict_risk": profile.conflict_risk if profile else 0,
            "cyber_risk": profile.cyber_risk if profile else 0,
            "economic_risk": profile.economic_risk if profile else 0,
            "political_risk": profile.political_risk if profile else 0,
            "civil_unrest_risk": profile.civil_unrest_risk if profile else 0,
            "goldstein_avg_7d": profile.goldstein_avg_7d if profile else None,
            "goldstein_avg_30d": profile.goldstein_avg_30d if profile else None,
            "event_volume_7d": profile.event_volume_7d if profile else 0,
            "event_volume_30d": profile.event_volume_30d if profile else 0,
            "active_conflicts": profile.active_conflicts if profile else 0,
            "cyber_attacks_30d": profile.cyber_attacks_30d if profile else 0,
            "gdp_current": profile.gdp_current if profile else None,
            "debt_to_gdp": profile.debt_to_gdp if profile else None,
            "inflation_latest": profile.inflation_latest if profile else None,
            "assessment": profile.assessment if profile else None,
            "updated_at": profile.updated_at.isoformat() if profile and profile.updated_at else None,
        } if profile else None,
        "market_data": [
            {"date": str(m[1]), "index": m[0], "close": m[2], "return_pct": m[3]}
            for m in market
        ],
        "trade_partners": [
            {
                "partner": t[0],
                "partner_name": country_names.get(t[0], t[0]),
                "exports": t[1], "imports": t[2],
                "export_dep": t[3], "import_dep": t[4], "total": t[5],
            }
            for t in trade
        ],
        "energy_dependencies": energy_deps,
        "supply_chains": supply_chains,
        "alliances": alliances,
        "recent_events": [
            {
                "id": e.id, "date": e.event_date.isoformat(),
                "category": e.event_category, "goldstein": e.goldstein_scale,
                "actor1": e.actor1_name, "actor2": e.actor2_name,
                "location": e.location_name, "severity": e.severity,
                "source_url": e.source_url,
            }
            for e in recent_events
        ],
        "relationships": [
            {
                "partner": r.country_b if r.country_a == country_code.upper() else r.country_a,
                "type": r.relationship_type, "net_score": r.net_score,
                "volume": r.interaction_volume,
            }
            for r in relationships
        ],
        "economic_indicators": [
            {"code": i.indicator_code, "name": i.indicator_name, "year": i.year, "value": i.value}
            for i in indicators
        ],
        "cyber_threats": [
            {"id": t.id, "type": t.threat_type, "name": t.name, "severity": t.severity, "date": t.created_at.isoformat()}
            for t in cyber
        ],
        "cyber_attributions": [
            {
                "id": a.id, "actor": a.actor_name, "aliases": a.aliases,
                "motivation": a.primary_motivation, "mitre_id": a.mitre_group_id,
                "sectors": a.target_sectors, "ttps": a.known_ttps, "malware": a.known_malware,
                "active": a.active,
            }
            for a in attributions
        ],
        "conflict_zones": conflict_zones,
        "sanctions": sanctions_list,
        "news": news_items,
        "leaders": leaders_list,
        "elections": elections_list,
        "political_events": political_events_list,
    }


# --- Events ---

_NOISE_ACTOR_NAMES = {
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
    "NASHVILLE", "PHILADELPHIA", "SEATTLE", "PROVIDENCE", "MILWAUKEE",
    "BOSTON", "CHICAGO", "HOUSTON", "DALLAS", "DENVER", "PORTLAND",
    "ATLANTA", "DETROIT", "CLEVELAND", "PHOENIX", "CHARLOTTE", "MEMPHIS",
    "LOS ANGELES", "SAN FRANCISCO", "PITTSBURGH", "BUFFALO", "CHARLESTON",
    "MIAMI", "ROCHESTER", "INDIANAPOLIS", "SPRINGFIELD", "JACKSONVILLE",
    "SAN DIEGO", "SAN ANTONIO", "AUSTIN", "COLUMBUS", "MINNEAPOLIS",
    "SACRAMENTO", "RALEIGH", "NEWARK", "OAKLAND", "TUCSON", "TULSA",
    "TAMPA", "ORLANDO", "RICHMOND", "LOUISVILLE", "BALTIMORE",
    "LONDON", "PARIS", "BERLIN", "TOKYO", "SYDNEY", "TORONTO", "DUBLIN",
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


def _is_quality_event_record(e: GeopoliticalEvent) -> bool:
    """Filter garbage GDELT events from API responses."""
    a1 = (e.actor1_name or "").upper().strip()
    a2 = (e.actor2_name or "").upper().strip()
    if a1 in _NOISE_ACTOR_NAMES or a2 in _NOISE_ACTOR_NAMES:
        return False
    if e.event_category in ("armed_conflict", "mass_violence"):
        conflict_types = {"GOV", "MIL", "REB", "OPP", "SPY", "UAF", "COP"}
        a1t = (e.actor1_type or "").strip()
        a2t = (e.actor2_type or "").strip()
        has_conflict_actor = a1t in conflict_types or a2t in conflict_types
        has_mentions = (e.num_mentions or 0) >= 5
        if not has_conflict_actor and not has_mentions:
            return False
        if e.actor1_country and e.actor2_country and e.actor1_country == e.actor2_country:
            if a1t not in ("MIL", "REB", "OPP", "UAF", "SPY") and \
               a2t not in ("MIL", "REB", "OPP", "UAF", "SPY"):
                return False
    return True


@router.get("/events")
def list_events(
    country: Optional[str] = None,
    category: Optional[str] = None,
    days: int = Query(default=7, le=90),
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
):
    start = datetime.now(timezone.utc) - timedelta(days=days)
    q = db.query(GeopoliticalEvent).filter(GeopoliticalEvent.event_date >= start)

    if country:
        q = q.filter(GeopoliticalEvent.country_code == country.upper())
    if category:
        q = q.filter(GeopoliticalEvent.event_category == category)

    raw_events = q.order_by(desc(GeopoliticalEvent.event_date)).limit(limit * 3).all()
    events = [e for e in raw_events if _is_quality_event_record(e)][:limit]

    return [
        {
            "id": e.id, "date": e.event_date.isoformat(), "country": e.country_code,
            "category": e.event_category, "goldstein": _clean(e.goldstein_scale),
            "severity": _clean(e.severity), "actor1": _clean(e.actor1_name),
            "actor1_country": _clean(e.actor1_country), "actor2": _clean(e.actor2_name),
            "actor2_country": _clean(e.actor2_country), "location": _clean(e.location_name),
            "lat": _clean(e.latitude), "lon": _clean(e.longitude),
            "mentions": e.num_mentions, "source_url": e.source_url,
        }
        for e in events
    ]


# --- Cyber threats ---

@router.get("/cyber")
def list_cyber_threats(
    threat_type: Optional[str] = None,
    country: Optional[str] = None,
    days: int = Query(default=7, le=90),
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
):
    def _build():
        start = datetime.now(timezone.utc) - timedelta(days=days)
        q = db.query(CyberThreat).filter(CyberThreat.created_at >= start)
        if threat_type:
            q = q.filter(CyberThreat.threat_type == threat_type)
        if country:
            q = q.filter(CyberThreat.attributed_country == country.upper())
        threats = q.order_by(desc(func.coalesce(CyberThreat.first_seen, CyberThreat.created_at))).limit(limit).all()
        return [
            {
                "id": t.id, "source": t.source, "type": t.threat_type,
                "name": t.name, "description": t.description,
                "severity": t.severity, "cvss_score": t.cvss_score, "cve": t.cve_id,
                "ioc_type": t.ioc_type, "ioc_value": t.ioc_value,
                "attributed_country": t.attributed_country,
                "attributed_actor": t.attributed_actor,
                "malware_family": t.malware_family,
                "mitre_tactics": t.mitre_tactics, "mitre_techniques": t.mitre_techniques,
                "target_sectors": t.target_sectors, "target_countries": t.target_countries,
                "source_url": t.source_url,
                "first_seen": t.first_seen.isoformat() if t.first_seen else None,
                "last_seen": t.last_seen.isoformat() if t.last_seen else None,
                "date": t.created_at.isoformat(),
            }
            for t in threats
        ]
    return _cached(f"cyber:{threat_type}:{country}:{days}:{limit}", 60, _build)


# --- Cyber Attributions (APT/threat actor profiles) ---

@router.get("/cyber/actors")
def list_threat_actors(
    country: Optional[str] = None,
    active_only: bool = True,
    db: Session = Depends(get_db),
):
    q = db.query(CyberAttribution)
    if country:
        q = q.filter(CyberAttribution.country_code == country.upper())
    if active_only:
        q = q.filter(CyberAttribution.active == True)
    actors = q.order_by(CyberAttribution.actor_name).all()

    return [
        {
            "id": a.id, "name": a.actor_name, "actor": a.actor_name, "aliases": a.aliases,
            "country": a.country_code, "mitre_id": a.mitre_group_id,
            "motivation": a.primary_motivation,
            "sectors": a.target_sectors, "regions": a.target_regions,
            "ttps": a.known_ttps, "malware": a.known_malware,
            "active": a.active,
            "last_activity": a.last_activity.isoformat() if a.last_activity else None,
        }
        for a in actors
    ]


@router.get("/cyber/actors/{actor_name}")
def get_threat_actor(actor_name: str, db: Session = Depends(get_db)):
    actor = db.query(CyberAttribution).filter(CyberAttribution.actor_name == actor_name).first()
    if not actor:
        return {"error": "Actor not found"}

    threats = (
        db.query(CyberThreat)
        .filter(CyberThreat.attributed_actor == actor_name)
        .order_by(desc(CyberThreat.created_at))
        .limit(50).all()
    )

    return {
        "actor": {
            "id": actor.id, "name": actor.actor_name, "aliases": actor.aliases,
            "country": actor.country_code, "mitre_id": actor.mitre_group_id,
            "motivation": actor.primary_motivation,
            "sectors": actor.target_sectors, "regions": actor.target_regions,
            "ttps": actor.known_ttps, "malware": actor.known_malware,
            "active": actor.active,
        },
        "recent_threats": [
            {
                "id": t.id, "type": t.threat_type, "name": t.name,
                "severity": t.severity, "date": t.created_at.isoformat(),
                "ioc_type": t.ioc_type, "ioc_value": t.ioc_value,
                "target_sectors": t.target_sectors,
            }
            for t in threats
        ],
    }


@router.get("/cyber/stats")
def get_cyber_stats(db: Session = Depends(get_db)):
    d7 = datetime.now(timezone.utc) - timedelta(days=7)
    d30 = datetime.now(timezone.utc) - timedelta(days=30)

    total = db.query(CyberThreat).count()
    total_7d = db.query(CyberThreat).filter(
        func.coalesce(CyberThreat.first_seen, CyberThreat.created_at) >= d7
    ).count()
    total_30d = db.query(CyberThreat).filter(
        func.coalesce(CyberThreat.first_seen, CyberThreat.created_at) >= d30
    ).count()

    cve_count = db.query(CyberThreat).filter(CyberThreat.threat_type == 'vulnerability').count()
    critical_cves = db.query(CyberThreat).filter(
        CyberThreat.threat_type == 'vulnerability',
        or_(
            CyberThreat.cvss_score >= 9.0,
            and_(CyberThreat.cvss_score.is_(None), CyberThreat.severity >= 0.9)
        )
    ).count()

    kev_count = db.query(CyberThreat).filter(CyberThreat.source == 'cisa_kev').count()
    c2_count = db.query(CyberThreat).filter(CyberThreat.threat_type.in_(['c2', 'botnet'])).count()
    malware_count = db.query(CyberThreat).filter(CyberThreat.threat_type == 'malware').count()
    url_count = db.query(CyberThreat).filter(CyberThreat.source == 'abuse_urlhaus').count()

    actor_count = db.query(CyberAttribution).count()
    active_actors = db.query(CyberAttribution).filter(CyberAttribution.active == True).count()

    type_breakdown = db.execute(text("""
        SELECT threat_type, COUNT(*) FROM cyber_threats
        WHERE created_at >= :d30
        GROUP BY threat_type ORDER BY COUNT(*) DESC
    """), {"d30": d30}).fetchall()

    source_breakdown = db.execute(text("""
        SELECT source, COUNT(*) FROM cyber_threats
        WHERE created_at >= :d30
        GROUP BY source ORDER BY COUNT(*) DESC
    """), {"d30": d30}).fetchall()

    severity_dist = db.execute(text("""
        SELECT
            CASE WHEN COALESCE(cvss_score, severity * 10) >= 9 THEN 'critical'
                 WHEN COALESCE(cvss_score, severity * 10) >= 7 THEN 'high'
                 WHEN COALESCE(cvss_score, severity * 10) >= 4 THEN 'medium'
                 ELSE 'low' END as sev_level,
            COUNT(*)
        FROM cyber_threats
        WHERE created_at >= :d30
        GROUP BY sev_level
    """), {"d30": d30}).fetchall()

    high_cves = db.query(CyberThreat).filter(
        CyberThreat.threat_type == 'vulnerability',
        or_(
            and_(CyberThreat.cvss_score >= 7.0, CyberThreat.cvss_score < 9.0),
            and_(CyberThreat.cvss_score.is_(None), CyberThreat.severity >= 0.7, CyberThreat.severity < 0.9)
        )
    ).count()

    avg_cvss_row = db.execute(text(
        "SELECT AVG(cvss_score) FROM cyber_threats WHERE cvss_score IS NOT NULL"
    )).scalar()
    avg_cvss = round(float(avg_cvss_row), 1) if avg_cvss_row else None

    inactive_actors = actor_count - active_actors
    ransomware_groups = db.query(CyberAttribution).filter(
        CyberAttribution.primary_motivation == 'financial'
    ).count()

    indicators_by_type = {t[0] or "unknown": t[1] for t in
        db.execute(text("SELECT threat_type, COUNT(*) FROM cyber_threats GROUP BY threat_type ORDER BY COUNT(*) DESC")).fetchall()}

    return {
        "total": total, "total_7d": total_7d, "total_30d": total_30d,
        "cves": cve_count, "critical_cves": critical_cves, "high_cves": high_cves,
        "avg_cvss": avg_cvss,
        "kev_exploited": kev_count, "c2_servers": c2_count,
        "malware_samples": malware_count, "malicious_urls": url_count,
        "apt_groups": actor_count, "active_actors": active_actors,
        "inactive_actors": inactive_actors, "ransomware_groups": ransomware_groups,
        "indicators_total": total, "indicators_by_type": indicators_by_type,
        "by_type": [{"type": t[0] or "unknown", "count": t[1]} for t in type_breakdown],
        "by_source": [{"source": s[0], "count": s[1]} for s in source_breakdown],
        "severity_dist": [{"level": s[0], "count": s[1]} for s in severity_dist],
    }


@router.get("/cyber/feeds")
def get_cyber_feeds(
    source: Optional[str] = None,
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
):
    d7 = datetime.now(timezone.utc) - timedelta(days=7)
    q = db.query(CyberThreat).filter(CyberThreat.created_at >= d7)
    if source:
        q = q.filter(CyberThreat.source == source)
    threats = q.order_by(desc(CyberThreat.created_at)).limit(limit).all()

    feed_health = db.execute(text("""
        SELECT source, COUNT(*), MAX(created_at)
        FROM cyber_threats
        WHERE created_at >= :d7
        GROUP BY source
    """), {"d7": d7}).fetchall()

    total_indicators = db.query(CyberThreat).filter(CyberThreat.created_at >= d7).count()
    by_type_rows = db.execute(text("""
        SELECT threat_type, COUNT(*) FROM cyber_threats
        WHERE created_at >= :d7
        GROUP BY threat_type ORDER BY COUNT(*) DESC
    """), {"d7": d7}).fetchall()
    by_type = {r[0] or "unknown": r[1] for r in by_type_rows}

    return {
        "entries": [
            {
                "id": t.id, "source": t.source, "type": t.threat_type,
                "name": t.name, "severity": t.severity, "cvss": t.cvss_score,
                "cve": t.cve_id, "ioc_type": t.ioc_type, "ioc_value": t.ioc_value,
                "country": t.attributed_country, "actor": t.attributed_actor,
                "malware": t.malware_family, "source_url": t.source_url,
                "date": t.created_at.isoformat(),
                "description": (t.description or "")[:200],
            }
            for t in threats
        ],
        "feed_health": [
            {"source": f[0], "count_7d": f[1], "last_update": f[2].isoformat() if f[2] else None}
            for f in feed_health
        ],
        "total_indicators": total_indicators,
        "by_type": by_type,
    }


@router.get("/cyber/kev")
def get_kev_entries(
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
):
    entries = (
        db.query(CyberThreat)
        .filter(CyberThreat.source == 'cisa_kev')
        .order_by(desc(CyberThreat.created_at))
        .limit(limit).all()
    )
    return [
        {
            "id": t.id, "cve": t.cve_id, "name": t.name,
            "severity": t.severity, "cvss": t.cvss_score,
            "description": (t.description or "")[:300],
            "source_url": t.source_url,
            "date": t.created_at.isoformat(),
        }
        for t in entries
    ]


@router.get("/cyber/timeline")
def get_cyber_timeline(
    days: int = Query(default=30, le=90),
    db: Session = Depends(get_db),
):
    def _build():
        start = datetime.now(timezone.utc) - timedelta(days=days)
        rows = db.execute(text("""
            SELECT DATE(COALESCE(first_seen, created_at)) AS day, threat_type, COUNT(*) AS cnt
            FROM cyber_threats
            WHERE COALESCE(first_seen, created_at) >= :start
            GROUP BY DATE(COALESCE(first_seen, created_at)), threat_type
            ORDER BY day
        """), {"start": start}).fetchall()
        by_day = {}
        for r in rows:
            d = str(r[0])
            if d not in by_day:
                by_day[d] = {"date": d, "total": 0}
            by_day[d][r[1] or "other"] = r[2]
            by_day[d]["total"] += r[2]
        return sorted(by_day.values(), key=lambda x: x["date"])
    return _cached(f"cyber_timeline:{days}", 120, _build)


@router.get("/cyber/ransomware")
def get_ransomware_data(
    days: int = Query(default=90, le=365),
    db: Session = Depends(get_db),
):
    def _build():
        start = datetime.now(timezone.utc) - timedelta(days=days)
        attacks = db.query(CyberThreat).filter(
            CyberThreat.threat_type == 'ransomware',
            CyberThreat.created_at >= start,
        ).order_by(desc(func.coalesce(CyberThreat.first_seen, CyberThreat.created_at))).limit(200).all()

        by_group = {}
        recent = []
        for t in attacks:
            group = t.malware_family or t.attributed_actor or 'Unknown'
            by_group[group] = by_group.get(group, 0) + 1
            victim = (t.name or '').replace('Ransomware: ', '').split(' -> ')
            attack_date = t.first_seen or t.created_at
            sectors = t.target_sectors or []
            countries = t.target_countries or []
            recent.append({
                "id": t.id, "group": group,
                "victim": victim[-1].strip() if len(victim) > 1 else (victim[0].strip() if victim else ''),
                "date": attack_date.isoformat() if attack_date else None,
                "description": (t.description or "")[:300],
                "source_url": t.source_url,
                "sector": sectors[0] if sectors else None,
                "country": countries[0] if countries else None,
            })

        top_groups = sorted(by_group.items(), key=lambda x: x[1], reverse=True)[:20]
        top_group_names = [g for g, _ in top_groups[:8]]

        daily_rows = db.execute(text("""
            SELECT DATE(COALESCE(first_seen, created_at)) AS day,
                   COALESCE(malware_family, attributed_actor, 'Unknown') AS grp,
                   COUNT(*) AS cnt
            FROM cyber_threats
            WHERE threat_type = 'ransomware' AND created_at >= :start
            GROUP BY day, grp ORDER BY day
        """), {"start": start}).fetchall()

        daily_map = {}
        for r in daily_rows:
            d = str(r[0])
            if d not in daily_map:
                daily_map[d] = {"date": d}
            grp = r[1] if r[1] in top_group_names else "Other"
            daily_map[d][grp] = daily_map[d].get(grp, 0) + r[2]
        daily = sorted(daily_map.values(), key=lambda x: x["date"])

        sector_counts = {}
        country_counts = {}
        for t in attacks:
            for sec in (t.target_sectors or []):
                sector_counts[sec] = sector_counts.get(sec, 0) + 1
            for co in (t.target_countries or []):
                country_counts[co] = country_counts.get(co, 0) + 1
        top_sectors = sorted(sector_counts.items(), key=lambda x: x[1], reverse=True)[:12]
        top_countries = sorted(country_counts.items(), key=lambda x: x[1], reverse=True)[:12]

        days_with_data = len(daily) or 1
        avg_per_day = round(len(attacks) / days_with_data, 1)
        top_sector = top_sectors[0][0] if top_sectors else None
        top_country = top_countries[0][0] if top_countries else None

        if not attacks:
            try:
                zones = db.execute(text(
                    "SELECT name, description, attack_types, countries_involved, "
                    "       intensity_score, status "
                    "FROM conflict_zones "
                    "WHERE (conflict_type = 'cyber_conflict' OR name ILIKE '%ransomware%') "
                    "  AND attack_types IS NOT NULL"
                )).fetchall()
                for z in zones:
                    desc_text = z[1] or ""
                    atk_types = z[2] if isinstance(z[2], list) else []
                    involved = z[3] if isinstance(z[3], list) else []
                    import re
                    groups_found = re.findall(
                        r'(?:LockBit|BlackCat|ALPHV|Cl0p|Black Basta|Akira|Lazarus'
                        r'|Fancy Bear|Cozy Bear|APT41|Volt Typhoon|Charming Kitten'
                        r'|APT28|APT29|Sandworm|Turla|Kimsuky|Equation Group)',
                        desc_text
                    )
                    for g in set(groups_found):
                        by_group[g] = by_group.get(g, 0) + 1
                    top_groups = sorted(by_group.items(), key=lambda x: x[1], reverse=True)
                    for at in atk_types:
                        sector_counts[at] = sector_counts.get(at, 0) + 1
                    for co in involved:
                        country_counts[co] = country_counts.get(co, 0) + 1
                    recent.append({
                        "id": None, "group": z[0],
                        "victim": "Multiple sectors",
                        "date": None,
                        "description": desc_text[:300],
                        "source_url": None,
                        "sector": atk_types[0] if atk_types else None,
                        "country": involved[0] if involved else None,
                        "source": "conflict_zone_intel",
                    })
                top_sectors = sorted(sector_counts.items(), key=lambda x: x[1], reverse=True)[:12]
                top_countries = sorted(country_counts.items(), key=lambda x: x[1], reverse=True)[:12]
                top_sector = top_sectors[0][0] if top_sectors else None
                top_country = top_countries[0][0] if top_countries else None
            except Exception:
                pass

        return {
            "total": len(attacks) or len(recent),
            "attacks": recent,
            "top_groups": [{"group": g, "count": c} for g, c in top_groups],
            "daily": daily,
            "daily_groups": top_group_names,
            "sectors": [{"sector": s, "count": c} for s, c in top_sectors],
            "countries": [{"country": co, "count": c} for co, c in top_countries],
            "avg_per_day": avg_per_day,
            "top_sector": top_sector,
            "top_country": top_country,
        }
    return _cached(f"ransomware:{days}", 120, _build)


# --- Alerts ---

@router.get("/alerts")
def list_alerts(
    domain: Optional[str] = None,
    days: int = Query(default=7, le=30),
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
):
    def _build():
        start = datetime.now(timezone.utc) - timedelta(days=days)
        q = db.query(Alert).filter(Alert.created_at >= start)
        if domain:
            q = q.filter(Alert.domain == domain)
        alerts = q.order_by(desc(Alert.severity), desc(Alert.created_at)).limit(limit).all()
        return [
            {
                "id": a.id, "type": a.alert_type, "severity": a.severity,
                "domain": a.domain, "title": a.title, "description": a.description,
                "country": a.country_code, "evidence": a.evidence,
                "date": a.created_at.isoformat(),
                "acknowledged": a.acknowledged.isoformat() if a.acknowledged else None,
            }
            for a in alerts
        ]
    return _cached(f"alerts:{domain}:{days}:{limit}", 60, _build)


# --- Correlations ---

@router.get("/correlations")
def list_correlations(
    country_code: Optional[str] = None,
    domain: Optional[str] = None,
    limit: int = Query(50, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(Correlation).filter(Correlation.is_active == True)

    if country_code:
        q = q.filter(Correlation.country_code == country_code.upper())
    if domain:
        q = q.filter((Correlation.domain_a == domain) | (Correlation.domain_b == domain))

    all_correlations = q.order_by(desc(Correlation.strength)).limit(500).all()

    by_type = {}
    for c in all_correlations:
        t = c.correlation_type or "unknown"
        if t not in by_type:
            by_type[t] = []
        by_type[t].append(c)

    result = []
    type_priority = [
        "causal_chain", "cascade_event", "trade_vulnerability",
        "sanctions_cyber_nexus", "conflict_market_impact", "treasury_exposure",
        "sentiment_divergence", "negative_sentiment_cluster", "cyber_business_impact",
        "political_stability", "leader_influence", "power_network",
        "business_influence", "compound_risk", "trending_topic",
    ]
    slots_per_type = max(2, limit // max(len(by_type), 1))
    for t in type_priority:
        if t in by_type:
            result.extend(by_type[t][:slots_per_type])
    for t, items in by_type.items():
        if t not in type_priority:
            result.extend(items[:slots_per_type])

    seen_ids = set()
    deduped = []
    for c in result:
        if c.id not in seen_ids:
            seen_ids.add(c.id)
            deduped.append(c)
    deduped.sort(key=lambda c: c.strength or 0, reverse=True)
    deduped = deduped[:limit]

    return [
        {
            "id": c.id,
            "domain_a": c.domain_a,
            "domain_b": c.domain_b,
            "country_code": c.country_code,
            "correlation_type": c.correlation_type,
            "strength": c.strength,
            "confidence": c.confidence,
            "lag_hours": c.lag_hours,
            "description": c.description,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in deduped
    ]


# --- World heatmap data ---

@router.get("/heatmap")
def get_heatmap(db: Session = Depends(get_db)):
    def _build():
        profiles = db.query(CountryProfile).all()
        countries = {c.code: c for c in db.query(Country).all()}
        return [
            {
                "code": p.country_code,
                "code_2": countries[p.country_code].code_2 if p.country_code in countries else None,
                "name": countries[p.country_code].name if p.country_code in countries else p.country_code,
                "lat": countries[p.country_code].latitude if p.country_code in countries else None,
                "lon": countries[p.country_code].longitude if p.country_code in countries else None,
                "overall_risk": p.overall_risk,
                "conflict_risk": p.conflict_risk,
                "cyber_risk": p.cyber_risk,
                "economic_risk": p.economic_risk,
            }
            for p in profiles
        ]
    return _cached("heatmap", 300, _build)


# --- Leader detail with related articles ---

@router.get("/political/leaders/{leader_id}")
def get_leader_detail(leader_id: int, db: Session = Depends(get_db)):

    leader = db.query(PoliticalLeader).filter(PoliticalLeader.id == leader_id).first()
    if not leader:
        return {"error": "Leader not found"}

    country = db.query(Country).filter(Country.code == leader.country_code).first()

    last_name = leader.name.split()[-1] if leader.name else ""
    articles = db.query(NewsArticle).filter(
        (NewsArticle.title.ilike(f"%{leader.name}%")) |
        (NewsArticle.title.ilike(f"%{last_name}%") if len(last_name) > 2 else False)
    ).order_by(desc(NewsArticle.published_at)).limit(50).all()

    sentiments = [a.sentiment_score for a in articles if a.sentiment_score is not None]
    sentiment_avg = round(sum(sentiments) / len(sentiments), 3) if sentiments else 0.0

    events = db.query(PoliticalEvent).filter(
        PoliticalEvent.country_code == leader.country_code
    ).order_by(desc(PoliticalEvent.event_date)).limit(20).all()

    profile = db.query(CountryProfile).filter(
        CountryProfile.country_code == leader.country_code
    ).first()

    # Correlations mentioning this leader
    from sqlalchemy import or_
    corr_query = db.query(Correlation).filter(
        Correlation.is_active == True,
        or_(
            Correlation.description.ilike(f"%{leader.name}%"),
            Correlation.description.ilike(f"%{last_name}%") if len(last_name) > 2 else False,
            Correlation.country_code == leader.country_code,
        )
    ).order_by(desc(Correlation.strength)).limit(20).all()

    correlations_out = [
        {
            "id": c.id,
            "domain_a": c.domain_a,
            "domain_b": c.domain_b,
            "country_code": c.country_code,
            "correlation_type": c.correlation_type,
            "strength": c.strength,
            "confidence": c.confidence,
            "lag_hours": c.lag_hours,
            "description": c.description,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in corr_query
    ]

    # Sentiment trend: average sentiment per week
    sentiment_trend = []
    try:
        week_trunc = func.date_trunc('week', NewsArticle.published_at)
        trend_q = db.query(
            week_trunc.label('week'),
            func.avg(NewsArticle.sentiment_score).label('avg_sentiment'),
            func.count(NewsArticle.id).label('article_count'),
        ).filter(
            NewsArticle.sentiment_score.isnot(None),
            (NewsArticle.title.ilike(f"%{leader.name}%")) |
            (NewsArticle.title.ilike(f"%{last_name}%") if len(last_name) > 2 else False)
        ).group_by(week_trunc).order_by(week_trunc).all()
        sentiment_trend = [
            {
                "week": row.week.isoformat() if row.week else None,
                "avg_sentiment": round(float(row.avg_sentiment), 3) if row.avg_sentiment else 0,
                "article_count": row.article_count,
            }
            for row in trend_q
        ]
    except Exception:
        pass

    # Country profile for the leader's country
    country_profile = None
    if profile:
        country_profile = {
            "country_code": profile.country_code,
            "overall_risk": profile.overall_risk,
            "conflict_risk": profile.conflict_risk,
            "cyber_risk": profile.cyber_risk,
            "economic_risk": profile.economic_risk,
            "political_risk": profile.political_risk,
            "assessment": profile.assessment if hasattr(profile, 'assessment') else None,
            "updated_at": profile.updated_at.isoformat() if hasattr(profile, 'updated_at') and profile.updated_at else None,
        }

    return {
        "leader": {
            "id": leader.id,
            "country_code": leader.country_code,
            "country": country.name if country else leader.country_code,
            "name": leader.name,
            "title": leader.title,
            "party": leader.party,
            "in_office_since": leader.in_office_since.isoformat() if leader.in_office_since else None,
            "approval_rating": leader.approval_rating,
            "ideology": leader.ideology,
            "is_current": leader.is_current,
            "category": leader.category or "head_of_state",
        },
        "articles": [
            {
                "id": a.id, "title": a.title, "source": a.source_name,
                "url": a.source_url, "date": a.published_at.isoformat() if a.published_at else None,
                "sentiment": a.sentiment_score, "severity": a.severity,
                "event_type": a.event_type,
            }
            for a in articles
        ],
        "sentiment_avg": sentiment_avg,
        "article_count": len(articles),
        "political_events": [
            {
                "title": ev.title, "description": ev.description,
                "event_type": ev.event_type,
                "date": ev.event_date.isoformat() if ev.event_date else None,
                "severity": ev.severity,
                "impact_assessment": ev.impact_assessment,
            }
            for ev in events
        ],
        "correlations": correlations_out,
        "sentiment_trend": sentiment_trend,
        "country_profile": country_profile,
        "country_risk": {
            "overall": profile.overall_risk if profile else 0,
            "conflict": profile.conflict_risk if profile else 0,
            "cyber": profile.cyber_risk if profile else 0,
            "economic": profile.economic_risk if profile else 0,
            "political": profile.political_risk if profile else 0,
        } if profile else None,
    }



# --- Conflict zones ---

@router.get("/conflicts")
def list_conflicts(
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    # ConflictZone, ConflictEvent imported at module level

    q = db.query(ConflictZone)
    if status:
        q = q.filter(ConflictZone.status == status)

    zones = q.order_by(desc(ConflictZone.intensity_score)).all()

    return [
        {
            "id": z.id, "name": z.name, "status": z.status,
            "type": z.conflict_type,
            "countries": z.countries_involved,
            "primary_country": z.primary_country,
            "fatalities": z.total_fatalities,
            "civilians": z.civilian_fatalities,
            "displaced": z.displaced_persons,
            "trend": z.trend,
            "intensity": z.intensity_score,
            "start_date": z.start_date.isoformat() if z.start_date else None,
            "belligerents": z.belligerents,
            "attack_types": z.attack_types,
            "description": z.description,
            "last_major_event": z.last_major_event,
        }
        for z in zones
    ]


# Developed/OECD countries where GDELT domestic events are NOT armed conflicts
_DEVELOPED_COUNTRIES = {
    'USA', 'GBR', 'CAN', 'AUS', 'NZL', 'FRA', 'DEU', 'ITA', 'ESP', 'PRT',
    'NLD', 'BEL', 'CHE', 'AUT', 'SWE', 'NOR', 'DNK', 'FIN', 'ISL', 'IRL',
    'JPN', 'KOR', 'SGP', 'LUX', 'CZE', 'POL', 'HUN', 'SVK', 'SVN', 'EST',
    'LVA', 'LTU', 'HRV', 'GRC', 'CYP', 'ROU', 'BGR',
}

# Actors that signal domestic/institutional noise, not armed conflict
_NOISE_ACTORS = {
    '', 'MEDIA', 'JUDGE', 'COURT', 'FEDERAL COURT', 'SUPREME COURT',
    'HOSPITAL', 'DOCTOR', 'NURSE', 'MEDICAL', 'BUSINESS', 'INDUSTRY',
    'EDUCATION', 'SCHOOL', 'UNIVERSITY', 'COMPANY', 'CORPORATION',
    'CONGRESS', 'SENATE', 'DEPUTIES', 'ATTORNEY', 'LAWYER',
    'REPORTER', 'JOURNALIST', 'NEWSPAPER', 'TELEVISION', 'RADIO',
    'SPOKESPERSON', 'OFFICIAL', 'CITIZEN', 'CITIZENS', 'WORKER', 'WORKERS',
    'STUDENT', 'TEACHER', 'PROFESSOR', 'CLERIC',
}

# US states / major cities that GDELT misidentifies as conflict actors
_PLACE_ACTORS = {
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

_ALL_NOISE = _NOISE_ACTORS | _PLACE_ACTORS


def _is_noise_conflict_event(event) -> bool:
    """Return True if a conflict event is domestic/institutional noise, not a real armed conflict."""
    cc = event.country_code
    if cc not in _DEVELOPED_COUNTRIES:
        return False

    a1 = (event.actor1 or '').upper().strip()
    a2 = (event.actor2 or '').upper().strip()

    # Both actors are noise/generic/place names -> definitely not armed conflict
    if (a1 in _ALL_NOISE or not a1) and (a2 in _ALL_NOISE or not a2):
        return True

    # One actor is a country name fighting a domestic institution
    if a1 in _PLACE_ACTORS and a2 in _NOISE_ACTORS:
        return True
    if a2 in _PLACE_ACTORS and a1 in _NOISE_ACTORS:
        return True

    return False


@router.get("/conflicts/all-events")
def get_all_conflict_events(
    days: int = Query(default=30, le=365),
    limit: int = Query(default=200, le=500),
    db: Session = Depends(get_db),
):
    zones = db.query(ConflictZone).all()
    start = datetime.now(timezone.utc) - timedelta(days=days)

    country_to_zones = {}
    for z in zones:
        if z.conflict_type == 'cyber_conflict':
            continue
        for cc in (z.countries_involved or []):
            country_to_zones.setdefault(cc, []).append(z)

    if not country_to_zones:
        return []

    events = (
        db.query(ConflictEvent)
        .filter(
            ConflictEvent.country_code.in_(list(country_to_zones.keys())),
            ConflictEvent.event_date >= start,
            ConflictEvent.event_type.notin_(['protest', 'riot']),
        )
        .order_by(desc(ConflictEvent.event_date))
        .limit(limit * len(zones))
        .all()
    )

    result = []
    for e in events:
        if _is_noise_conflict_event(e):
            continue
        matched_zones = country_to_zones.get(e.country_code, [])
        z = matched_zones[0] if matched_zones else None
        if not z:
            continue
        result.append({
            "id": e.id, "date": e.event_date.isoformat(),
            "country": e.country_code, "type": e.event_type,
            "sub_type": e.sub_event_type,
            "actor1": e.actor1, "actor2": e.actor2,
            "fatalities": e.fatalities,
            "fatalities_civilians": e.fatalities_civilians,
            "location": e.location_name,
            "lat": e.latitude, "lon": e.longitude,
            "notes": e.notes,
            "_conflictId": z.id, "_conflictName": z.name, "_conflictType": z.conflict_type,
        })
    return result


@router.get("/conflicts/{conflict_id}/events")
def get_conflict_events(
    conflict_id: int,
    days: int = Query(default=30, le=365),
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
):
    pass  # ConflictZone, ConflictEvent imported at module level

    zone = db.query(ConflictZone).filter(ConflictZone.id == conflict_id).first()
    if not zone:
        return {"error": "Conflict zone not found"}

    country_codes = zone.countries_involved or []
    start = datetime.now(timezone.utc) - timedelta(days=days)

    # Cyber conflict zones should not show physical violence markers on the map
    if zone.conflict_type == 'cyber_conflict':
        return {
            "zone": {"id": zone.id, "name": zone.name},
            "events": [],
        }

    q = (
        db.query(ConflictEvent)
        .filter(ConflictEvent.country_code.in_(country_codes), ConflictEvent.event_date >= start)
    )

    # Exclude protests and riots from the conflict map — they are not armed conflicts
    q = q.filter(ConflictEvent.event_type.notin_(['protest', 'riot']))

    events = q.order_by(desc(ConflictEvent.event_date)).limit(limit * 2).all()

    # Post-filter: remove domestic/institutional noise events (GDELT artifacts)
    filtered = [e for e in events if not _is_noise_conflict_event(e)][:limit]

    return {
        "zone": {"id": zone.id, "name": zone.name},
        "events": [
            {
                "id": e.id, "date": e.event_date.isoformat(),
                "country": e.country_code, "type": e.event_type,
                "sub_type": e.sub_event_type,
                "actor1": e.actor1, "actor2": e.actor2,
                "fatalities": e.fatalities,
                "fatalities_civilians": e.fatalities_civilians,
                "location": e.location_name,
                "lat": e.latitude, "lon": e.longitude,
                "notes": e.notes,
            }
            for e in filtered
        ],
    }


# --- News feed ---

@router.get("/news")
def list_news(
    country: Optional[str] = None,
    category: Optional[str] = None,
    event_type: Optional[str] = None,
    q: Optional[str] = Query(default=None),
    days: int = Query(default=3, le=365),
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
):

    start = datetime.now(timezone.utc) - timedelta(days=days)
    query = db.query(NewsArticle).filter(NewsArticle.published_at >= start)

    if country:
        query = query.filter(NewsArticle.primary_country == country.upper())
    if event_type:
        query = query.filter(NewsArticle.event_type == event_type)

    search_tokens = None
    if q and q.strip():
        search_tokens = [t.strip() for t in q.lower().replace("-", " ").replace(",", " ").split() if t.strip()]
        if search_tokens:
            from sqlalchemy import or_
            token_clauses = []
            for token in search_tokens:
                pat = f"%{token}%"
                token_clauses.append(NewsArticle.title.ilike(pat))
            query = query.filter(or_(*token_clauses))
    else:
        query = query.filter(
            NewsArticle.event_type.isnot(None),
            NewsArticle.event_type != "unknown",
            NewsArticle.primary_country.isnot(None),
        )

    articles = query.order_by(desc(NewsArticle.published_at)).limit(limit).all()

    if search_tokens and len(search_tokens) > 1:
        def _relevance(a):
            title = (a.title or "").lower()
            return sum(1 for t in search_tokens if t in title)
        articles.sort(key=lambda a: (-_relevance(a), -(a.published_at.timestamp() if a.published_at else 0)))

    return [
        {
            "id": a.id, "title": a.title, "source": a.source_name,
            "url": a.source_url,
            "date": a.published_at.isoformat() if a.published_at else None,
            "country": a.primary_country,
            "countries": a.country_codes,
            "categories": a.categories,
            "event_type": a.event_type,
            "sentiment": a.sentiment_score,
            "severity": a.severity,
            "entities": a.entities_extracted,
        }
        for a in articles
    ]


@router.get("/news/clusters")
def list_news_clusters(
    days: int = Query(default=3, le=14),
    db: Session = Depends(get_db),
):

    start = datetime.now(timezone.utc) - timedelta(days=days)
    clusters = (
        db.query(NewsCluster)
        .filter(NewsCluster.latest_article_date >= start)
        .order_by(desc(NewsCluster.significance_score))
        .limit(30)
        .all()
    )

    return [
        {
            "id": c.id, "label": c.cluster_label,
            "articles": c.article_count,
            "sentiment": c.avg_sentiment,
            "countries": c.countries_involved,
            "category": c.dominant_category,
            "developing": c.is_developing,
            "significance": c.significance_score,
            "first_seen": c.first_article_date.isoformat() if c.first_article_date else None,
            "latest": c.latest_article_date.isoformat() if c.latest_article_date else None,
        }
        for c in clusters
    ]



# --- Entity / Knowledge Graph ---

@router.get("/entities")
def list_entities(
    entity_type: Optional[str] = None,
    country: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
):

    q = db.query(Entity).filter(Entity.active == True)

    if entity_type:
        q = q.filter(Entity.entity_type == entity_type)
    if country:
        q = q.filter(Entity.country_code == country.upper())
    if search:
        q = q.filter(Entity.name.ilike(f"%{search}%"))

    entities = q.order_by(desc(Entity.updated_at)).limit(limit).all()

    return [
        {
            "id": e.id, "type": e.entity_type, "name": e.name,
            "aliases": e.aliases, "country": e.country_code,
            "description": e.description[:200] if e.description else None,
            "confidence": e.confidence,
            "source": e.source,
        }
        for e in entities
    ]


@router.get("/entities/{entity_id}")
def get_entity(entity_id: int, db: Session = Depends(get_db)):

    entity = db.query(Entity).filter(Entity.id == entity_id).first()
    if not entity:
        return {"error": "Entity not found"}

    outgoing = (
        db.query(EntityRelationship)
        .filter(EntityRelationship.source_entity_id == entity_id, EntityRelationship.active == True)
        .all()
    )
    incoming = (
        db.query(EntityRelationship)
        .filter(EntityRelationship.target_entity_id == entity_id, EntityRelationship.active == True)
        .all()
    )

    out_entity_ids = [r.target_entity_id for r in outgoing]
    in_entity_ids = [r.source_entity_id for r in incoming]
    all_related_ids = list(set(out_entity_ids + in_entity_ids))

    related_entities = {}
    if all_related_ids:
        for e in db.query(Entity).filter(Entity.id.in_(all_related_ids)).all():
            related_entities[e.id] = {"id": e.id, "name": e.name, "type": e.entity_type}

    return {
        "entity": {
            "id": entity.id, "type": entity.entity_type, "name": entity.name,
            "aliases": entity.aliases, "description": entity.description,
            "country": entity.country_code, "source": entity.source,
            "confidence": entity.confidence,
            "first_seen": entity.first_seen.isoformat() if entity.first_seen else None,
            "last_seen": entity.last_seen.isoformat() if entity.last_seen else None,
        },
        "relationships": {
            "outgoing": [
                {
                    "type": r.relationship_type,
                    "target": related_entities.get(r.target_entity_id, {"id": r.target_entity_id}),
                    "strength": r.strength, "confidence": r.confidence,
                }
                for r in outgoing
            ],
            "incoming": [
                {
                    "type": r.relationship_type,
                    "source": related_entities.get(r.source_entity_id, {"id": r.source_entity_id}),
                    "strength": r.strength, "confidence": r.confidence,
                }
                for r in incoming
            ],
        },
    }



# --- ML / Intelligence analysis ---

@router.get("/intelligence/trends")
def get_entity_trends(days: int = Query(default=7, le=30)):
    try:
        from backend.analysis.ml_engine import detect_entity_trends
        return detect_entity_trends(days)
    except ImportError:
        return {"trending": [], "new_entities": []}




# --- Search (unified) ---

@router.get("/search")
def search_all(
    q: str = Query(..., min_length=2),
    db: Session = Depends(get_db),
):
    term = f"%{q}%"
    results = []

    countries = db.query(Country).filter(Country.name.ilike(term)).limit(5).all()
    for c in countries:
        results.append({"type": "country", "id": c.code, "name": c.name, "sub": c.region})

    threats = db.query(CyberThreat).filter(CyberThreat.name.ilike(term)).limit(10).all()
    for t in threats:
        results.append({"type": "cyber_threat", "id": t.id, "name": t.name, "sub": t.threat_type})

    actors = db.query(CyberAttribution).filter(CyberAttribution.actor_name.ilike(term)).limit(10).all()
    for a in actors:
        results.append({"type": "threat_actor", "id": a.id, "name": a.actor_name, "sub": a.country_code})

    try:
        entities = db.query(Entity).filter(Entity.name.ilike(term), Entity.active == True).limit(10).all()
        for e in entities:
            results.append({"type": e.entity_type, "id": e.id, "name": e.name, "sub": e.country_code})
    except Exception:
        pass

    try:
        from backend.ingestion.sanctions import SanctionEntry
        sanctions = db.query(SanctionEntry).filter(SanctionEntry.name.ilike(term)).limit(10).all()
        for s in sanctions:
            results.append({"type": "sanction", "id": s.id, "name": s.name, "sub": s.program})
    except Exception:
        pass

    return results


# --- Timeline (article volume + sentiment over time) ---

@router.get("/timeline")
def get_timeline(
    days: int = Query(default=7, le=400),
    db: Session = Depends(get_db),
):
    def _build():
        start = datetime.now(timezone.utc) - timedelta(days=days)

        rows = db.execute(text("""
            SELECT day, source, event_type, cnt, sentiment_count, sentiment_sum FROM (
                SELECT DATE(published_at) AS day, 'news' AS source, event_type,
                       COUNT(*) AS cnt,
                       SUM(CASE WHEN sentiment_score IS NOT NULL THEN 1 ELSE 0 END) AS sentiment_count,
                       SUM(sentiment_score) AS sentiment_sum
                FROM news_articles WHERE published_at >= :start
                GROUP BY DATE(published_at), event_type
                UNION ALL
                SELECT DATE(created_at) AS day, 'cyber' AS source, 'cyber_threat' AS event_type,
                       COUNT(*) AS cnt, 0, 0
                FROM cyber_threats WHERE created_at >= :start
                GROUP BY DATE(created_at)
                UNION ALL
                SELECT DATE(created_at) AS day, 'alert' AS source, 'alert' AS event_type,
                       COUNT(*) AS cnt, 0, 0
                FROM alerts WHERE created_at >= :start
                GROUP BY DATE(created_at)
            ) combined ORDER BY day
        """), {"start": start}).fetchall()

        by_day = {}
        _sent_accum = {}
        for r in rows:
            day_str = str(r[0])
            if day_str not in by_day:
                by_day[day_str] = {"date": day_str, "total": 0, "avg_sentiment": 0, "types": {}}
                _sent_accum[day_str] = {"sum": 0.0, "count": 0}
            by_day[day_str]["types"][r[2] or "unknown"] = r[3]
            if r[1] == 'news':
                by_day[day_str]["total"] += r[3]
                _sent_accum[day_str]["count"] += (r[4] or 0)
                _sent_accum[day_str]["sum"] += float(r[5] or 0)

        for day_str, acc in _sent_accum.items():
            if acc["count"] > 0:
                by_day[day_str]["avg_sentiment"] = round(acc["sum"] / acc["count"], 3)

        return sorted(by_day.values(), key=lambda x: x["date"])
    return _cached(f"timeline:{days}", 120, _build)


# --- Explore: Stories (GDELT Cloud equivalent) ---

def _extract_entities(title: str) -> list[str]:
    """Extract likely entity names from a headline (capitalized multi-word sequences)."""
    import re
    skip = {
        "The", "A", "An", "In", "On", "At", "To", "For", "Of", "And", "But",
        "Or", "By", "With", "From", "Is", "Are", "Was", "Were", "Has", "Have",
        "How", "Why", "What", "Who", "Where", "When", "Will", "Would", "Could",
        "Should", "May", "New", "After", "Over", "Its", "Says", "Said", "As",
        "Not", "No", "Up", "Out", "More", "Than", "Into", "About", "Also",
        "Can", "Be", "Do", "Does", "Did", "His", "Her", "He", "She", "They",
        "It", "This", "That", "If", "So", "All", "Just", "Now", "Back",
    }
    tokens = re.findall(r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*", title)
    return [t for t in tokens if t not in skip and len(t) > 2]


@router.get("/explore/stories")
def explore_stories(
    sort: str = Query(default="newest"),
    type: Optional[str] = Query(default=None, alias="type"),
    place: Optional[str] = None,
    days: int = Query(default=1, le=30),
    db: Session = Depends(get_db),
):
    cache_key = f"stories:{sort}:{type}:{place}:{days}"
    def _build():
        return _build_stories(sort, type, place, days, db)
    return _cached(cache_key, 120, _build)


def _build_stories(sort, type, place, days, db):
    start = datetime.now(timezone.utc) - timedelta(days=days)

    cluster_q = db.query(NewsCluster).filter(
        NewsCluster.latest_article_date >= start,
    )
    if type or place:
        matching_cluster_ids_q = db.query(NewsClusterArticle.cluster_id).join(
            NewsArticle, NewsClusterArticle.article_id == NewsArticle.id
        )
        if type:
            matching_cluster_ids_q = matching_cluster_ids_q.filter(NewsArticle.event_type == type)
        if place:
            matching_cluster_ids_q = matching_cluster_ids_q.filter(
                (NewsArticle.primary_country == place.upper()) |
                (NewsArticle.country_codes.cast(Text).contains(place.upper()))
            )
        matching_ids = matching_cluster_ids_q.distinct().subquery()
        cluster_q = cluster_q.filter(NewsCluster.id.in_(db.query(matching_ids.c.cluster_id)))

    clusters = cluster_q.limit(200).all()

    if not clusters:
        cluster_articles_map = {}
    else:
        cluster_ids = [cl.id for cl in clusters]
        all_links = db.query(NewsClusterArticle).filter(
            NewsClusterArticle.cluster_id.in_(cluster_ids),
        ).all()
        cluster_to_article_ids = {}
        all_article_ids_needed = set()
        for lnk in all_links:
            cluster_to_article_ids.setdefault(lnk.cluster_id, []).append(lnk.article_id)
            all_article_ids_needed.add(lnk.article_id)
        all_articles_by_id = {}
        if all_article_ids_needed:
            for a in db.query(NewsArticle).filter(NewsArticle.id.in_(all_article_ids_needed)).all():
                all_articles_by_id[a.id] = a
        cluster_articles_map = {
            cid: [all_articles_by_id[aid] for aid in aids if aid in all_articles_by_id]
            for cid, aids in cluster_to_article_ids.items()
        }

    stories = []
    seen_article_ids = set()

    for cl in clusters:
        articles = cluster_articles_map.get(cl.id, [])
        if not articles:
            continue
        article_ids = [a.id for a in articles]

        lead = max(articles, key=lambda a: a.published_at or datetime.min.replace(tzinfo=timezone.utc))
        sources = list({a.source_name for a in articles})
        seen_article_ids.update(article_ids)

        stories.append({
            "id": f"cl-{cl.id}",
            "title": cl.cluster_label or lead.title,
            "url": lead.source_url,
            "source": lead.source_name,
            "event_type": cl.dominant_category or lead.event_type,
            "sentiment_score": cl.avg_sentiment,
            "severity": lead.severity,
            "country_codes": cl.countries_involved or lead.country_codes or [],
            "published_at": (lead.published_at or lead.ingested_at).isoformat() if lead.published_at or lead.ingested_at else None,
            "source_count": len(sources),
            "article_count": cl.article_count or len(articles),
            "sources": sources[:5],
            "entities": _extract_entities(cl.cluster_label or lead.title),
            "is_developing": cl.is_developing,
            "days_active": max(1, ((cl.latest_article_date or cl.created_at) - (cl.first_article_date or cl.created_at)).days) if cl.latest_article_date and cl.first_article_date else 1,
        })

    # Add unclustered articles as individual stories
    q = db.query(NewsArticle).filter(
        NewsArticle.published_at >= start,
        ~NewsArticle.id.in_(seen_article_ids) if seen_article_ids else NewsArticle.id.isnot(None),
    )
    if type:
        q = q.filter(NewsArticle.event_type == type)
    if place:
        q = q.filter(
            (NewsArticle.primary_country == place.upper()) |
            (NewsArticle.country_codes.cast(Text).contains(place.upper()))
        )
    unclustered = q.order_by(desc(NewsArticle.published_at)).limit(100).all()
    for a in unclustered:
        stories.append({
            "id": f"art-{a.id}",
            "title": a.title,
            "url": a.source_url,
            "source": a.source_name,
            "event_type": a.event_type,
            "sentiment_score": a.sentiment_score,
            "severity": a.severity,
            "country_codes": a.country_codes or [],
            "published_at": a.published_at.isoformat() if a.published_at else None,
            "source_count": 1,
            "article_count": 1,
            "sources": [a.source_name],
            "entities": _extract_entities(a.title),
            "is_developing": False,
            "days_active": 0,
        })

    # Sort
    if sort == "widest":
        stories.sort(key=lambda s: s["source_count"], reverse=True)
    elif sort == "biggest":
        stories.sort(key=lambda s: s["article_count"], reverse=True)
    elif sort == "rising":
        stories.sort(key=lambda s: (s["is_developing"], s["article_count"]), reverse=True)
    else:  # newest
        stories.sort(key=lambda s: s.get("published_at") or "", reverse=True)

    return stories[:50]


# --- Explore: Events ---

@router.get("/explore/events")
def explore_events(
    sort: str = Query(default="prominent"),
    days: int = Query(default=1, le=30),
    db: Session = Depends(get_db),
):
    start = datetime.now(timezone.utc) - timedelta(days=days)
    now = datetime.now(timezone.utc)

    results = []

    # Pull from news articles with conflict/cyber/terrorism types
    try:
        event_types = ["conflict", "cyber_attack", "terrorism", "protest", "election", "natural_disaster"]
        articles = db.query(NewsArticle).filter(
            NewsArticle.published_at >= start,
            NewsArticle.event_type.in_(event_types),
        ).order_by(desc(NewsArticle.severity)).limit(100).all()

        for a in articles:
            delta = now - a.published_at if a.published_at else timedelta(0)
            if delta.total_seconds() < 3600:
                time_ago = f"{int(delta.total_seconds() / 60)}m ago"
            elif delta.total_seconds() < 86400:
                time_ago = f"{int(delta.total_seconds() / 3600)}h ago"
            else:
                time_ago = f"{delta.days}d ago"

            results.append({
                "id": f"news-{a.id}",
                "type": a.event_type,
                "description": a.title,
                "prominence": round(a.severity or 0, 2),
                "time_ago": time_ago,
                "published_at": a.published_at.isoformat() if a.published_at else None,
                "actors": _extract_entities(a.title)[:3],
                "country": a.primary_country,
                "country_codes": a.country_codes or [],
                "source": a.source_name,
                "url": a.source_url,
                "sentiment": a.sentiment_score,
            })
    except Exception:
        pass

    # Also pull GDELT events (filtered for quality)
    raw_gdelt = db.query(GeopoliticalEvent).filter(
        GeopoliticalEvent.event_date >= start,
    ).order_by(desc(GeopoliticalEvent.severity)).limit(150).all()
    gdelt_events = [e for e in raw_gdelt if _is_quality_event_record(e)][:50]
    for e in gdelt_events:
        delta = now - e.event_date if e.event_date else timedelta(0)
        if delta.total_seconds() < 3600:
            time_ago = f"{int(delta.total_seconds() / 60)}m ago"
        elif delta.total_seconds() < 86400:
            time_ago = f"{int(delta.total_seconds() / 3600)}h ago"
        else:
            time_ago = f"{delta.days}d ago"

        a1 = e.actor1_name if e.actor1_name and e.actor1_name.lower() != "nan" else None
        a2 = e.actor2_name if e.actor2_name and e.actor2_name.lower() != "nan" else None
        actors = [a for a in [a1, a2] if a]

        event_desc_parts = []
        if a1:
            event_desc_parts.append(a1.title())
        if a2:
            event_desc_parts.append(a2.title())
        event_desc = " → ".join(event_desc_parts) if event_desc_parts else e.location_name or "Event"
        event_desc = f"{event_desc} ({e.event_category})"

        results.append({
            "id": f"gdelt-{e.id}",
            "type": e.event_category or "unknown",
            "description": event_desc,
            "prominence": round(e.severity or 0, 2),
            "time_ago": time_ago,
            "published_at": e.event_date.isoformat() if e.event_date else None,
            "actors": actors,
            "country": e.country_code,
            "country_codes": [e.country_code] if e.country_code else [],
            "source": "Event Intelligence",
            "url": e.source_url,
            "sentiment": e.avg_tone,
        })

    if sort == "widest":
        results.sort(key=lambda r: len(r.get("country_codes", [])), reverse=True)
    elif sort == "rising":
        results.sort(key=lambda r: r.get("published_at") or "", reverse=True)
    elif sort == "severe":
        results.sort(key=lambda r: abs(r.get("sentiment") or 0), reverse=True)
    else:  # prominent
        results.sort(key=lambda r: r["prominence"], reverse=True)

    return results[:50]


# --- Explore: Situations (rising story clusters) ---

@router.get("/explore/situations")
def explore_situations(
    days: int = Query(default=7, le=30),
    db: Session = Depends(get_db),
):
    def _build():
        return _build_situations(days, db)
    return _cached(f"situations:{days}", 120, _build)


def _build_situations(days, db):
    start = datetime.now(timezone.utc) - timedelta(days=days)
    now = datetime.now(timezone.utc)

    clusters = db.query(NewsCluster).filter(
        NewsCluster.latest_article_date >= start,
        NewsCluster.article_count >= 2,
    ).order_by(desc(NewsCluster.article_count)).limit(100).all()

    if not clusters:
        sit_articles_map = {}
    else:
        sit_cluster_ids = [cl.id for cl in clusters]
        sit_links = db.query(NewsClusterArticle).filter(
            NewsClusterArticle.cluster_id.in_(sit_cluster_ids),
        ).all()
        sit_cid_to_aids = {}
        sit_all_aids = set()
        for lnk in sit_links:
            sit_cid_to_aids.setdefault(lnk.cluster_id, []).append(lnk.article_id)
            sit_all_aids.add(lnk.article_id)
        sit_all_articles = {}
        if sit_all_aids:
            for a in db.query(NewsArticle).filter(NewsArticle.id.in_(sit_all_aids)).all():
                sit_all_articles[a.id] = a
        sit_articles_map = {
            cid: [sit_all_articles[aid] for aid in aids if aid in sit_all_articles]
            for cid, aids in sit_cid_to_aids.items()
        }

    situations = []
    for cl in clusters:
        hours_active = max(1, (
            (cl.latest_article_date or cl.created_at) - (cl.first_article_date or cl.created_at)
        ).total_seconds() / 3600) if cl.latest_article_date and cl.first_article_date else 1

        articles_per_hour = (cl.article_count or 1) / hours_active

        articles = sit_articles_map.get(cl.id, [])

        pos = sum(1 for a in articles if (a.sentiment_score or 0) > 0.2)
        neg = sum(1 for a in articles if (a.sentiment_score or 0) < -0.2)
        neu = len(articles) - pos - neg
        total = max(1, len(articles))

        all_entities = set()
        for a in articles:
            all_entities.update(_extract_entities(a.title))

        # Determine situation type tag based on dominant category or article types
        type_tag = cl.dominant_category or "unknown"
        is_new = cl.first_article_date and (now - cl.first_article_date).total_seconds() < 86400

        # Velocity multiplier: articles per hour vs expected (assume 0.5/hr baseline)
        velocity = round(articles_per_hour / 0.5, 1) if articles_per_hour > 0 else 1.0

        situations.append({
            "id": cl.id,
            "label": cl.cluster_label or (articles[0].title if articles else "Unknown Situation"),
            "name": cl.cluster_label or (articles[0].title if articles else "Unknown Situation"),
            "category": type_tag,
            "type": type_tag,
            "developing": is_new,
            "is_new": is_new,
            "articleCount": cl.article_count or len(articles),
            "article_count": cl.article_count or len(articles),
            "entity_count": len(all_entities),
            "velocity": velocity,
            "days_active": max(1, ((cl.latest_article_date or cl.created_at) - (cl.first_article_date or cl.created_at)).days) if cl.latest_article_date and cl.first_article_date else 1,
            "sentiment_bar": {
                "positive": round(pos / total, 2),
                "negative": round(neg / total, 2),
                "neutral": round(neu / total, 2),
            },
            "countries": cl.countries_involved or [],
            "significance": cl.significance_score or velocity,
            "sentiment": round((pos - neg) / total, 2) if total > 0 else 0,
            "first_seen": cl.first_article_date.isoformat() if cl.first_article_date else None,
            "latest": cl.latest_article_date.isoformat() if cl.latest_article_date else None,
            "articles": [
                {"title": a.title, "source": a.source_name, "url": a.source_url, "date": a.published_at.isoformat() if a.published_at else None}
                for a in articles[:5]
            ],
        })

    seen_labels = set()
    deduped = []
    for s in situations:
        key = s["label"][:100]
        if key not in seen_labels:
            seen_labels.add(key)
            deduped.append(s)

    deduped.sort(key=lambda s: s["velocity"], reverse=True)
    return deduped[:20]


# --- Explore: Categories (story count by event_type) ---

@router.get("/explore/categories")
def explore_categories(
    days: int = Query(default=1, le=30),
    db: Session = Depends(get_db),
):
    def _build():
        start = datetime.now(timezone.utc) - timedelta(days=days)
        rows = db.query(
            NewsArticle.event_type, func.count(NewsArticle.id),
        ).filter(NewsArticle.published_at >= start).group_by(NewsArticle.event_type).all()

        total = sum(r[1] for r in rows)
        type_meta = {
            "conflict": {"label": "Conflict / Security", "color": "#e53e3e"},
            "cyber_attack": {"label": "Cyber", "color": "#b794f4"},
            "economic_crisis": {"label": "Economic", "color": "#fbd38d"},
            "diplomatic": {"label": "Political", "color": "#63b3ed"},
            "policy": {"label": "Policy", "color": "#4299e1"},
            "protest": {"label": "Protest", "color": "#fc8181"},
            "election": {"label": "Election", "color": "#68d391"},
            "terrorism": {"label": "Terrorism", "color": "#f56565"},
            "natural_disaster": {"label": "Natural Disaster", "color": "#ed8936"},
            "cooperation": {"label": "Cooperation", "color": "#38a169"},
            "unknown": {"label": "Other", "color": "#a0aec0"},
        }
        categories = []
        for event_type, count in sorted(rows, key=lambda r: r[1], reverse=True):
            et = event_type or "unknown"
            meta = type_meta.get(et, {"label": et.replace("_", " ").title(), "color": "#a0aec0"})
            categories.append({
                "type": et, "label": meta["label"], "color": meta["color"],
                "count": count, "pct": round(count / total * 100, 1) if total else 0,
            })
        return {"total": total, "categories": categories}
    return _cached(f"categories:{days}", 120, _build)


# --- Stats: Sparklines (7-day daily counts) ---

@router.get("/stats/sparklines")
def get_sparklines(db: Session = Depends(get_db)):
    def _build():
        now = datetime.now(timezone.utc)
        dates = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]

        def _daily_counts(query_text: str) -> list[int]:
            rows = db.execute(text(query_text), {"start": now - timedelta(days=7)}).fetchall()
            by_day = {str(r[0]): r[1] for r in rows}
            return [by_day.get(d, 0) for d in dates]

        events = _daily_counts("SELECT DATE(event_date) AS day, COUNT(*) FROM geopolitical_events WHERE event_date >= :start GROUP BY DATE(event_date)")
        stories = _daily_counts("SELECT DATE(published_at) AS day, COUNT(*) FROM news_articles WHERE published_at >= :start GROUP BY DATE(published_at)")
        cyber = _daily_counts("SELECT DATE(created_at) AS day, COUNT(*) FROM cyber_threats WHERE created_at >= :start GROUP BY DATE(created_at)")
        alerts_sp = _daily_counts("SELECT DATE(created_at) AS day, COUNT(*) FROM alerts WHERE created_at >= :start GROUP BY DATE(created_at)")

        try:
            from backend.ingestion.sanctions import SanctionEntry
            total_sanctions = db.query(SanctionEntry).filter(SanctionEntry.active == True).count()
        except Exception:
            total_sanctions = 0

        conflict = [0] * 7
        try:
            conflict = _daily_counts("SELECT DATE(event_date) AS day, COUNT(*) FROM conflict_events WHERE event_date >= :start GROUP BY DATE(event_date)")
        except Exception:
            pass

        return {
            "dates": dates, "events": events, "stories": stories,
            "cyber_threats": cyber, "alerts": alerts_sp,
            "sanctions_total": total_sanctions, "conflicts": conflict,
        }
    return _cached("sparklines", 120, _build)


# --- Political Intelligence ---

@router.get("/political/leaders")
def list_leaders(
    country_code: Optional[str] = None,
    category: Optional[str] = None,
    current_only: bool = True,
    db: Session = Depends(get_db)
):
    q = db.query(PoliticalLeader)
    if current_only:
        q = q.filter(PoliticalLeader.is_current == True)
    if country_code:
        q = q.filter(PoliticalLeader.country_code == country_code.upper())
    if category:
        q = q.filter(PoliticalLeader.category == category)
    leaders = q.order_by(PoliticalLeader.country_code).all()
    return [
        {
            "id": l.id,
            "country_code": l.country_code,
            "name": l.name,
            "title": l.title,
            "party": l.party,
            "in_office_since": l.in_office_since.isoformat() if l.in_office_since else None,
            "approval_rating": l.approval_rating,
            "ideology": l.ideology,
            "is_current": l.is_current,
            "category": l.category or "head_of_state",
        }
        for l in leaders
    ]


@router.get("/political/elections")
def list_elections(
    status: Optional[str] = None,
    country_code: Optional[str] = None,
    db: Session = Depends(get_db)
):
    q = db.query(Election)
    if status:
        q = q.filter(Election.status == status)
    if country_code:
        q = q.filter(Election.country_code == country_code.upper())
    elections = q.order_by(desc(Election.election_date)).all()
    return [
        {
            "id": e.id,
            "country_code": e.country_code,
            "election_type": e.election_type,
            "election_date": e.election_date.isoformat() if e.election_date else None,
            "status": e.status,
            "winner_name": e.winner_name,
            "winner_party": e.winner_party,
            "turnout_pct": e.turnout_pct,
            "result_summary": e.result_summary,
            "is_snap": e.is_snap,
            "significance": e.significance,
        }
        for e in elections
    ]


@router.get("/political/events")
def list_political_events(
    country_code: Optional[str] = None,
    event_type: Optional[str] = None,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db)
):
    q = db.query(PoliticalEvent)
    if country_code:
        q = q.filter(PoliticalEvent.country_code == country_code.upper())
    if event_type:
        q = q.filter(PoliticalEvent.event_type == event_type)
    events = q.order_by(desc(PoliticalEvent.event_date)).limit(limit).all()
    return [
        {
            "id": ev.id,
            "country_code": ev.country_code,
            "event_type": ev.event_type,
            "title": ev.title,
            "description": ev.description,
            "event_date": ev.event_date.isoformat() if ev.event_date else None,
            "severity": ev.severity,
            "impact_assessment": ev.impact_assessment,
            "related_leaders": ev.related_leaders,
        }
        for ev in events
    ]


@router.get("/political/overview")
def political_overview(db: Session = Depends(get_db)):
    from datetime import datetime, timedelta, timezone
    from collections import Counter

    now = datetime.now(timezone.utc)
    d7 = now - timedelta(days=7)
    d30 = now - timedelta(days=30)

    current_leaders = db.query(PoliticalLeader).filter(PoliticalLeader.is_current == True).all()
    leader_count = len(current_leaders)
    upcoming = db.query(Election).filter(Election.status == 'upcoming').count()
    recent_events = db.query(PoliticalEvent).filter(PoliticalEvent.event_date >= d7).count()

    category_counts = Counter(l.category or 'head_of_state' for l in current_leaders)
    country_codes = set(l.country_code for l in current_leaders)

    REGIONS = {
        'North America': {'USA', 'CAN', 'MEX'},
        'Central America & Caribbean': {'GTM', 'HND', 'SLV', 'NIC', 'CRI', 'PAN', 'CUB', 'DOM', 'JAM', 'TTO', 'BLZ', 'BHS', 'HTI'},
        'South America': {'BRA', 'ARG', 'CHL', 'COL', 'PER', 'VEN', 'ECU', 'BOL', 'URY', 'PRY', 'GUY', 'SUR'},
        'Western Europe': {'GBR', 'FRA', 'DEU', 'ITA', 'ESP', 'PRT', 'NLD', 'BEL', 'LUX', 'IRL', 'AUT', 'CHE'},
        'Northern Europe': {'SWE', 'NOR', 'DNK', 'FIN', 'ISL', 'EST', 'LVA', 'LTU'},
        'Eastern Europe': {'POL', 'CZE', 'SVK', 'HUN', 'ROU', 'BGR', 'UKR', 'BLR', 'MDA'},
        'Balkans': {'SRB', 'HRV', 'BIH', 'MNE', 'ALB', 'MKD', 'SVN', 'XKX', 'GRC', 'CYP'},
        'Russia & Central Asia': {'RUS', 'KAZ', 'UZB', 'KGZ', 'TJK', 'TKM', 'GEO', 'ARM', 'AZE', 'MNG'},
        'Middle East': {'SAU', 'IRN', 'IRQ', 'ISR', 'JOR', 'LBN', 'SYR', 'YEM', 'ARE', 'QAT', 'KWT', 'BHR', 'OMN', 'PSE'},
        'South Asia': {'IND', 'PAK', 'BGD', 'LKA', 'NPL', 'AFG'},
        'East Asia': {'CHN', 'JPN', 'KOR', 'PRK', 'TWN', 'MNG'},
        'Southeast Asia': {'IDN', 'PHL', 'VNM', 'THA', 'MYS', 'SGP', 'MMR', 'KHM', 'LAO', 'BRN'},
        'Oceania': {'AUS', 'NZL', 'FJI', 'PNG'},
        'North Africa': {'EGY', 'LBY', 'TUN', 'DZA', 'MAR'},
        'West Africa': {'NGA', 'GHA', 'SEN', 'MLI', 'BFA', 'NER', 'BEN', 'TGO', 'GMB', 'SLE', 'LBR', 'GIN', 'GNQ', 'CMR'},
        'East Africa': {'KEN', 'ETH', 'TZA', 'UGA', 'RWA', 'SOM', 'SSD', 'SDN', 'DJI', 'ERI', 'BDI'},
        'Southern Africa': {'ZAF', 'ZWE', 'ZMB', 'MOZ', 'BWA', 'NAM', 'LSO', 'SWZ', 'MWI', 'MDG', 'AGO', 'COD', 'COG'},
        'Turkey': {'TUR'},
    }
    region_counts = {}
    for region, codes in REGIONS.items():
        count = len(country_codes & codes)
        if count > 0:
            region_counts[region] = count

    transitions = db.query(PoliticalLeader).filter(
        PoliticalLeader.is_current == False,
        PoliticalLeader.left_office >= d30,
    ).count()

    approval_leaders = [l for l in current_leaders if l.approval_rating is not None and l.category == 'head_of_state']
    top_approval = sorted(approval_leaders, key=lambda l: l.approval_rating or 0, reverse=True)[:5]
    low_approval = sorted(approval_leaders, key=lambda l: l.approval_rating or 100)[:5]

    return {
        "leaders_tracked": leader_count,
        "upcoming_elections": upcoming,
        "recent_political_events": recent_events,
        "countries_covered": len(country_codes),
        "transitions_30d": transitions,
        "categories": dict(category_counts),
        "regions": region_counts,
        "top_approval": [
            {"name": l.name, "country_code": l.country_code, "approval": l.approval_rating, "title": l.title, "id": l.id}
            for l in top_approval
        ],
        "low_approval": [
            {"name": l.name, "country_code": l.country_code, "approval": l.approval_rating, "title": l.title, "id": l.id}
            for l in low_approval
        ],
    }


# --- Compound Risk Analysis ---

@router.get("/compound-risks")
def get_compound_risks(db: Session = Depends(get_db)):
    def _build():
        return _build_compound_risks(db)
    return _cached("compound-risks", 300, _build)


def _build_compound_risks(db):
    profiles = db.query(CountryProfile).filter(CountryProfile.overall_risk > 0).all()
    countries_map = {c.code: c.name for c in db.query(Country).all()}

    # Count sanctions per country
    sanction_counts = {}
    try:
        rows = db.execute(text("SELECT country_code, COUNT(*) FROM sanction_entries WHERE country_code IS NOT NULL AND active = true GROUP BY country_code")).fetchall()
        for code, cnt in rows:
            if code:
                sanction_counts[code] = cnt
    except Exception:
        pass

    # Count negative news per country (last 7 days)
    neg_news = {}
    try:
        start = datetime.now(timezone.utc) - timedelta(days=7)
        rows = db.execute(text("""
            SELECT primary_country, COUNT(*) FROM news_articles
            WHERE published_at >= :start AND sentiment_score < -0.2 AND primary_country IS NOT NULL
            GROUP BY primary_country
        """), {"start": start}).fetchall()
        for code, cnt in rows:
            if code:
                neg_news[code] = cnt
    except Exception:
        pass

    # Active conflict zones per country
    conflict_countries = {}
    try:
        zones = db.query(ConflictZone).filter(ConflictZone.status.in_(["active_combat", "escalating"])).all()
        for z in zones:
            pc = z.primary_country
            if pc:
                conflict_countries[pc] = conflict_countries.get(pc, 0) + 1
            if z.countries_involved:
                for cc in z.countries_involved:
                    conflict_countries[cc] = conflict_countries.get(cc, 0) + 1
    except Exception:
        pass

    results = []
    for p in profiles:
        code = p.country_code
        factors = []

        if p.conflict_risk and p.conflict_risk > 50:
            factors.append({"type": "conflict", "score": round(p.conflict_risk, 1), "detail": f"{conflict_countries.get(code, 0)} active conflict zones"})
        if p.cyber_risk and p.cyber_risk > 50:
            factors.append({"type": "cyber", "score": round(p.cyber_risk, 1), "detail": "Elevated cyber threat activity"})
        if p.economic_risk and p.economic_risk > 50:
            factors.append({"type": "economic", "score": round(p.economic_risk, 1), "detail": "Economic instability indicators"})
        if p.political_risk and p.political_risk > 50:
            factors.append({"type": "political", "score": round(p.political_risk, 1), "detail": f"{sanction_counts.get(code, 0)} active sanctions"})
        if p.civil_unrest_risk and p.civil_unrest_risk > 50:
            factors.append({"type": "civil_unrest", "score": round(p.civil_unrest_risk, 1), "detail": f"{neg_news.get(code, 0)} negative news articles (7d)"})

        compound_count = len(factors)
        if compound_count == 0:
            continue

        severity_labels = {5: "CRITICAL", 4: "SEVERE", 3: "HIGH", 2: "MODERATE", 1: "LOW"}
        level = min(compound_count, 5)
        assessment = f"{severity_labels.get(level, 'LOW')} — {compound_count} compounding risk dimension{'s' if compound_count != 1 else ''}"

        results.append({
            "code": code,
            "name": countries_map.get(code, code),
            "overall_risk": round(p.overall_risk, 1),
            "risk_factors": factors,
            "compound_count": compound_count,
            "assessment": assessment,
            "sanctions_count": sanction_counts.get(code, 0),
            "negative_news_count": neg_news.get(code, 0),
            "active_conflicts": conflict_countries.get(code, 0),
        })

    results.sort(key=lambda x: (x["compound_count"], x["overall_risk"]), reverse=True)
    return results[:20]


@router.get("/analysis/trending-topics")
def get_trending_topics(
    days: int = Query(7, ge=1, le=30),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    from backend.analysis.ml_engine import extract_trending_topics
    return _cached(f"trending:{days}:{limit}", 300, lambda: extract_trending_topics(days=days, top_n=limit))


@router.get("/analysis/escalation-forecast")
def get_escalation_forecast(
    days: int = Query(default=30, le=90),
    region: str = Query(default=""),
    trend: str = Query(default=""),
    countries: str = Query(default=""),
    min_risk: float = Query(default=0.0, ge=0.0, le=1.0),
    sort_by: str = Query(default="risk_score"),
    has_conflict: bool = Query(default=False),
):
    try:
        from backend.analysis.ml_engine import forecast_escalation
        results = _cached(f"escalation:{days}", 300, lambda: forecast_escalation(days_lookback=days))
        results = list(results)

        if countries:
            codes = set(c.strip().upper() for c in countries.split(",") if c.strip())
            results = [r for r in results if r["country_code"] in codes]

        if region:
            region_map = {
                "middle_east": {"IRN","IRQ","ISR","PSE","SYR","YEM","LBY","EGY","SAU","ARE","QAT","KWT","BHR","OMN","JOR","LBN","TUN","DZA","MAR"},
                "sub_saharan_africa": {"NGA","SDN","SSD","COD","ETH","SOM","KEN","TZA","UGA","RWA","BDI","MOZ","ZWE","ZMB","AGO","GHA","SEN","CIV","MLI","BFA","NER","TCD","CMR","CAF","ERI","MWI","MDG"},
                "europe": {"UKR","RUS","GBR","DEU","FRA","ITA","ESP","POL","ROU","NLD","BEL","GRC","CZE","PRT","HUN","SWE","AUT","CHE","BGR","NOR","DNK","FIN","SVK","IRL","HRV","LTU","SVN","LVA","EST","CYP","MDA","BIH","SRB","ALB","MKD","MNE","BLR","GEO","ARM","AZE"},
                "east_asia": {"CHN","JPN","KOR","PRK","TWN","MNG","PHL","VNM","THA","MMR","KHM","LAO","MYS","SGP","IDN","BRN"},
                "south_asia": {"IND","PAK","BGD","LKA","NPL","AFG","KGZ","TJK","TKM","UZB","KAZ"},
                "americas": {"USA","CAN","MEX","BRA","ARG","COL","VEN","CHL","PER","ECU","BOL","PRY","URY","CRI","PAN","GTM","HND","SLV","NIC","CUB","HTI","DOM"},
            }
            codes = region_map.get(region.lower(), set())
            if codes:
                results = [r for r in results if r["country_code"] in codes]

        if trend:
            trends = set(t.strip().lower() for t in trend.split(","))
            results = [r for r in results if r["trend"] in trends]

        if min_risk > 0:
            results = [r for r in results if r["risk_score"] >= min_risk]

        if has_conflict:
            results = [r for r in results if r["has_active_conflict"]]

        valid_sorts = {"risk_score", "event_count", "news_count", "country_name"}
        sk = sort_by if sort_by in valid_sorts else "risk_score"
        reverse = sk != "country_name"
        results.sort(key=lambda f: f.get(sk, 0) or 0, reverse=reverse)

        return results
    except ImportError:
        return []


@router.get("/analysis/narratives")
def get_narrative_tracking(days: int = Query(default=14, le=60), country: str = Query(default="")):
    try:
        from backend.analysis.ml_engine import track_narratives
        results = _cached(f"narratives:{days}", 300, lambda: track_narratives(days=days))
        if country:
            code = country.strip().upper()
            results = [n for n in results if code in (n.get("countries") or [])]
        return results
    except ImportError:
        return []


@router.get("/analysis/entity-resolution-status")
def get_entity_resolution_status(db: Session = Depends(get_db)):
    try:
        total = db.query(Entity).count()
        active = db.query(Entity).filter(Entity.active == True).count()
        by_type = db.execute(text("""
            SELECT entity_type, COUNT(*) FROM entities
            WHERE active = true GROUP BY entity_type ORDER BY COUNT(*) DESC
        """)).fetchall()
        return {
            "total_entities": total,
            "active_entities": active,
            "merged": total - active,
            "by_type": [{"type": r[0], "count": r[1]} for r in by_type],
        }
    except Exception:
        return {"total_entities": 0, "active_entities": 0, "merged": 0, "by_type": []}



@router.get("/analysis/entity-relationships")
def get_entity_relationships(
    country: str = Query(default=""),
    entity_type: str = Query(default=""),
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
):
    try:
        q = (
            db.query(EntityRelationship)
            .filter(EntityRelationship.active.is_(True))
            .order_by(EntityRelationship.strength.desc())
        )
        if country:
            code = country.strip().upper()
            src_ids = db.query(Entity.id).filter(Entity.country_code == code, Entity.active.is_(True)).subquery()
            q = q.filter(
                (EntityRelationship.source_entity_id.in_(src_ids)) |
                (EntityRelationship.target_entity_id.in_(src_ids))
            )
        if entity_type:
            type_ids = db.query(Entity.id).filter(Entity.entity_type == entity_type, Entity.active.is_(True)).subquery()
            q = q.filter(
                (EntityRelationship.source_entity_id.in_(type_ids)) |
                (EntityRelationship.target_entity_id.in_(type_ids))
            )
        rels = q.limit(limit).all()
        entity_ids = set()
        for r in rels:
            entity_ids.add(r.source_entity_id)
            entity_ids.add(r.target_entity_id)
        entities = {e.id: e for e in db.query(Entity).filter(Entity.id.in_(entity_ids)).all()} if entity_ids else {}
        result = []
        for r in rels:
            src = entities.get(r.source_entity_id)
            tgt = entities.get(r.target_entity_id)
            if not src or not tgt:
                continue
            result.append({
                "id": r.id,
                "source": {"id": src.id, "name": src.name, "type": src.entity_type, "country": src.country_code},
                "target": {"id": tgt.id, "name": tgt.name, "type": tgt.entity_type, "country": tgt.country_code},
                "relationship_type": r.relationship_type,
                "strength": r.strength,
                "confidence": r.confidence,
                "evidence_count": len(r.evidence) if r.evidence else 0,
                "first_seen": r.first_seen.isoformat() if r.first_seen else None,
                "last_seen": r.last_seen.isoformat() if r.last_seen else None,
            })
        return result
    except Exception as e:
        logger.error(f"Entity relationships error: {e}")
        return []


@router.get("/analysis/anomalies")
def get_anomalies(days: int = Query(default=14, le=30), country: str = Query(default="")):
    try:
        from backend.analysis.ml_engine import detect_anomalies
        results = detect_anomalies(days=days)
        if country:
            code = country.strip().upper()
            results = [a for a in results if a.get("country") == code]
        return results
    except Exception:
        return []


@router.get("/analysis/sentiment-momentum")
def get_sentiment_momentum(days: int = Query(default=14, le=60), country: str = Query(default="")):
    try:
        from backend.analysis.ml_engine import analyze_sentiment_momentum
        results = analyze_sentiment_momentum(days=days)
        if country:
            code = country.strip().upper()
            results = [r for r in results if r.get("country") == code]
        return results
    except Exception:
        return []


@router.get("/analysis/cross-domain-patterns")
def get_cross_domain_patterns(days: int = Query(default=7, le=30)):
    try:
        from backend.analysis.ml_engine import find_cross_domain_patterns
        return find_cross_domain_patterns(days=days)
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Analysis workspace — country comparison, economic series, cross-search
# ---------------------------------------------------------------------------

@router.get("/analysis/compare-countries")
def compare_countries(
    countries: str = Query(..., description="Comma-separated ISO3 codes (2-6)"),
    indicators: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    codes = [c.strip().upper() for c in countries.split(",") if c.strip()][:6]
    if len(codes) < 2:
        return {"error": "Provide at least 2 country codes"}

    indicator_filter = None
    if indicators:
        indicator_filter = [i.strip() for i in indicators.split(",") if i.strip()]

    country_names = {c.code: c for c in db.query(Country).filter(Country.code.in_(codes)).all()}
    profiles = {p.country_code: p for p in db.query(CountryProfile).filter(CountryProfile.country_code.in_(codes)).all()}

    current_year = datetime.now().year
    min_year = current_year - 10

    result = []
    for code in codes:
        c = country_names.get(code)
        if not c:
            continue
        p = profiles.get(code)

        # Economic indicators
        ind_q = db.query(EconomicIndicator).filter(
            EconomicIndicator.country_code == code,
            EconomicIndicator.year >= min_year,
        )
        if indicator_filter:
            ind_q = ind_q.filter(EconomicIndicator.indicator_code.in_(indicator_filter))
        ind_rows = ind_q.order_by(EconomicIndicator.indicator_code, EconomicIndicator.year).all()

        indicators_grouped = {}
        for row in ind_rows:
            key = row.indicator_code
            if key not in indicators_grouped:
                indicators_grouped[key] = {"name": row.indicator_name, "data": []}
            indicators_grouped[key]["data"].append({"year": row.year, "value": _clean(row.value)})

        # Market data (last 90 days)
        d90 = datetime.now(timezone.utc) - timedelta(days=90)
        market_rows = db.execute(text("""
            SELECT index_name, date, close_price, daily_return_pct
            FROM market_indices
            WHERE country_code = :code AND date >= :d90
            ORDER BY date
        """), {"code": code, "d90": d90}).fetchall()

        market = [
            {"index": m[0], "date": m[1].strftime("%Y-%m-%d") if m[1] else None,
             "close": _clean(m[2]), "return_pct": _clean(m[3])}
            for m in market_rows
        ]

        # Sanctions count
        sanctions_count = db.query(func.count()).select_from(SanctionEntry).filter(
            SanctionEntry.country_code == code, SanctionEntry.active == True
        ).scalar() or 0

        # Conflict involvement
        all_zones = db.query(ConflictZone).all()
        involved_conflicts = []
        for z in all_zones:
            ci = z.countries_involved or []
            if code in ci or z.primary_country == code:
                involved_conflicts.append({
                    "name": z.name, "status": z.status, "type": z.conflict_type,
                    "fatalities": z.total_fatalities, "intensity": _clean(z.intensity_score),
                    "trend": z.trend,
                })

        # Trade summary (top 5 by total_trade, latest year)
        trade_rows = db.query(TradeFlow).filter(
            TradeFlow.reporter_code == code,
        ).order_by(desc(TradeFlow.year), desc(TradeFlow.total_trade)).limit(5).all()
        trade = [
            {"partner": t.partner_code, "partner_name": country_names.get(t.partner_code, Country()).name if country_names.get(t.partner_code) else t.partner_code,
             "exports": _clean(t.export_value_usd), "imports": _clean(t.import_value_usd),
             "total": _clean(t.total_trade), "year": t.year}
            for t in trade_rows
        ]

        # Military alliances
        alliance_rows = db.query(MilitaryAlliance).filter(
            ((MilitaryAlliance.country_a == code) | (MilitaryAlliance.country_b == code)),
            MilitaryAlliance.active == True,
        ).all()
        alliances = [
            {"partner": a.country_b if a.country_a == code else a.country_a,
             "alliance": a.alliance_name, "type": a.alliance_type,
             "strength": _clean(a.strength), "article5": a.includes_article5}
            for a in alliance_rows
        ]

        # Energy dependencies
        energy_rows = db.query(EnergyDependency).filter(
            (EnergyDependency.importer_code == code) | (EnergyDependency.exporter_code == code)
        ).all()
        energy = [
            {"partner": e.exporter_code if e.importer_code == code else e.importer_code,
             "direction": "import" if e.importer_code == code else "export",
             "commodity": e.commodity, "pct_demand": _clean(e.pct_of_importer_demand),
             "value_usd": _clean(e.value_usd)}
            for e in energy_rows
        ]

        # Supply chain links
        supply_rows = db.query(SupplyChainLink).filter(
            (SupplyChainLink.supplier_code == code) | (SupplyChainLink.consumer_code == code)
        ).all()
        supply = [
            {"partner": sc.consumer_code if sc.supplier_code == code else sc.supplier_code,
             "direction": "supplies" if sc.supplier_code == code else "depends_on",
             "sector": sc.sector, "product": sc.product,
             "market_share": _clean(sc.global_market_share),
             "dependency": _clean(sc.consumer_dependency),
             "criticality": _clean(sc.criticality)}
            for sc in supply_rows
        ]

        result.append({
            "country": {"code": c.code, "name": c.name, "region": c.region, "sub_region": c.sub_region},
            "profile": {
                "overall_risk": _clean(p.overall_risk) if p else None,
                "conflict_risk": _clean(p.conflict_risk) if p else None,
                "cyber_risk": _clean(p.cyber_risk) if p else None,
                "economic_risk": _clean(p.economic_risk) if p else None,
                "political_risk": _clean(p.political_risk) if p else None,
                "civil_unrest_risk": _clean(p.civil_unrest_risk) if p else None,
                "gdp_current": _clean(p.gdp_current) if p else None,
                "debt_to_gdp": _clean(p.debt_to_gdp) if p else None,
                "inflation_latest": _clean(p.inflation_latest) if p else None,
            } if p else None,
            "indicators": indicators_grouped,
            "market": market,
            "sanctions_count": sanctions_count,
            "conflicts": involved_conflicts,
            "trade": trade,
            "alliances": alliances,
            "energy": energy,
            "supply_chains": supply,
        })

    return {"countries": result}


@router.get("/analysis/economic-series")
def economic_series(
    countries: str = Query(..., description="Comma-separated ISO3 codes (up to 10)"),
    indicators: Optional[str] = Query(default=None, description="Comma-separated indicator codes"),
    years: int = Query(default=10, le=50),
    db: Session = Depends(get_db),
):
    codes = [c.strip().upper() for c in countries.split(",") if c.strip()][:10]
    min_year = datetime.now().year - years

    country_map = {c.code: c.name for c in db.query(Country).filter(Country.code.in_(codes)).all()}

    q = db.query(EconomicIndicator).filter(
        EconomicIndicator.country_code.in_(codes),
        EconomicIndicator.year >= min_year,
    )
    if indicators:
        ind_codes = [i.strip() for i in indicators.split(",") if i.strip()]
        q = q.filter(EconomicIndicator.indicator_code.in_(ind_codes))

    rows = q.order_by(EconomicIndicator.country_code, EconomicIndicator.indicator_code, EconomicIndicator.year).all()

    series = []
    current_key = None
    current_entry = None
    for row in rows:
        key = (row.country_code, row.indicator_code)
        if key != current_key:
            if current_entry:
                series.append(current_entry)
            current_key = key
            current_entry = {
                "country_code": row.country_code,
                "country_name": country_map.get(row.country_code, row.country_code),
                "indicator_code": row.indicator_code,
                "indicator_name": row.indicator_name,
                "data": [],
            }
        current_entry["data"].append({"year": row.year, "value": _clean(row.value)})
    if current_entry:
        series.append(current_entry)

    return {"series": series}



# ── Pressure analysis endpoints ──

@router.get("/analysis/pressures")
def get_pressure_analysis(
    days: int = Query(default=30, le=90),
    country: str = Query(default=""),
    db: Session = Depends(get_db),
):
    """Aggregate pressure tags across articles using SQL."""
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import text
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    country_filter = ""
    params = {"cutoff": cutoff}
    if country:
        codes = [c.strip().upper() for c in country.split(",") if c.strip()]
        if codes:
            country_filter = "AND primary_country = ANY(:codes)"
            params["codes"] = codes

    agg_sql = text(f"""
        SELECT
            pt->>'tag' AS tag,
            COUNT(*) AS cnt,
            AVG(sentiment_score) AS avg_sent,
            COALESCE(primary_country, 'UNK') AS cc
        FROM news_articles,
             json_array_elements(pressure_tags) AS pt
        WHERE published_at >= :cutoff
          AND pressure_tags IS NOT NULL
          AND pt->>'tag' IS NOT NULL
          {country_filter}
        GROUP BY pt->>'tag', COALESCE(primary_country, 'UNK')
    """)
    rows = db.execute(agg_sql, params).fetchall()

    tag_totals: dict = {}
    tag_sent: dict = {}
    country_pressures: dict = {}
    for tag, cnt, avg_s, cc in rows:
        tag_totals[tag] = tag_totals.get(tag, 0) + cnt
        if avg_s is not None:
            prev = tag_sent.get(tag, (0.0, 0))
            tag_sent[tag] = (prev[0] + avg_s * cnt, prev[1] + cnt)
        if cc not in country_pressures:
            country_pressures[cc] = {}
        country_pressures[cc][tag] = country_pressures[cc].get(tag, 0) + cnt

    total_articles = db.execute(text(f"""
        SELECT COUNT(DISTINCT id) FROM news_articles
        WHERE published_at >= :cutoff AND pressure_tags IS NOT NULL
        {country_filter}
    """), params).scalar() or 0

    top_tags = sorted(tag_totals, key=tag_totals.get, reverse=True)

    top_articles_sql = text(f"""
        SELECT pt->>'tag' AS tag, a.id, a.title,
               COALESCE(a.primary_country, 'UNK') AS cc,
               ROUND(a.sentiment_score::numeric, 3) AS sentiment,
               a.published_at, a.source_name, a.source_url,
               (pt->>'score')::float AS score
        FROM news_articles a,
             json_array_elements(a.pressure_tags) AS pt
        WHERE a.published_at >= :cutoff
          AND a.pressure_tags IS NOT NULL
          AND pt->>'tag' = ANY(:top_tags)
          {country_filter}
        ORDER BY (pt->>'score')::float DESC NULLS LAST
    """)
    params["top_tags"] = top_tags[:15]
    art_rows = db.execute(top_articles_sql, params).fetchall()

    tag_articles: dict = {}
    for tag, aid, title, cc, sentiment, pub, src, url, score in art_rows:
        if tag not in tag_articles:
            tag_articles[tag] = []
        if len(tag_articles[tag]) < 5:
            tag_articles[tag].append({
                "id": aid, "title": title, "country": cc,
                "sentiment": float(sentiment) if sentiment is not None else None,
                "date": pub.isoformat() if pub else None,
                "source": src, "url": url, "score": score or 0,
            })

    pressures = []
    for tag in top_tags:
        s_sum, s_cnt = tag_sent.get(tag, (0.0, 0))
        avg_sent = round(s_sum / s_cnt, 3) if s_cnt > 0 else 0.0
        pressures.append({
            "tag": tag,
            "label": tag.replace("_", " ").title(),
            "count": tag_totals[tag],
            "avg_sentiment": avg_sent,
            "trend_direction": "negative" if avg_sent < -0.15 else "positive" if avg_sent > 0.15 else "neutral",
            "top_articles": tag_articles.get(tag, []),
        })

    top_countries = []
    for cc, tags in sorted(country_pressures.items(), key=lambda x: sum(x[1].values()), reverse=True)[:20]:
        top_countries.append({
            "country_code": cc,
            "total_pressure_mentions": sum(tags.values()),
            "pressures": {k: v for k, v in sorted(tags.items(), key=lambda x: x[1], reverse=True)},
        })

    return {
        "total_articles_analyzed": total_articles,
        "days": days,
        "pressures": pressures,
        "country_breakdown": top_countries,
    }


@router.get("/analysis/pressures/{country_code}")
def get_country_pressures(
    country_code: str,
    days: int = Query(default=30, le=90),
    db: Session = Depends(get_db),
):
    """Detailed pressure breakdown for a single country."""
    from datetime import datetime, timedelta, timezone
    cc = country_code.upper()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    articles = db.query(NewsArticle).filter(
        NewsArticle.published_at >= cutoff,
        NewsArticle.pressure_tags.isnot(None),
        NewsArticle.primary_country == cc,
    ).order_by(desc(NewsArticle.published_at)).all()

    tag_data: dict = {}
    for a in articles:
        for pt in (a.pressure_tags or []):
            tag = pt.get("tag")
            if not tag:
                continue
            if tag not in tag_data:
                tag_data[tag] = {"count": 0, "sentiments": [], "articles": []}
            tag_data[tag]["count"] += 1
            if a.sentiment_score is not None:
                tag_data[tag]["sentiments"].append(a.sentiment_score)
            tag_data[tag]["articles"].append({
                "id": a.id,
                "title": a.title,
                "sentiment": round(a.sentiment_score, 3) if a.sentiment_score is not None else None,
                "date": a.published_at.isoformat() if a.published_at else None,
                "source": a.source_name,
                "url": a.source_url,
                "event_type": a.event_type,
                "score": pt.get("score", 0),
            })

    pressures = []
    for tag in sorted(tag_data, key=lambda t: tag_data[t]["count"], reverse=True):
        d = tag_data[tag]
        avg_s = sum(d["sentiments"]) / len(d["sentiments"]) if d["sentiments"] else 0.0
        pressures.append({
            "tag": tag,
            "label": tag.replace("_", " ").title(),
            "count": d["count"],
            "avg_sentiment": round(avg_s, 3),
            "articles": d["articles"][:10],
        })

    return {
        "country_code": cc,
        "total_articles": len(articles),
        "days": days,
        "pressures": pressures,
    }


# --- Country strategic data ---

@router.get("/country/{code}/strategic")
def get_country_strategic(code: str, db: Session = Depends(get_db)):
    cc = code.upper()
    country_names = {c.code: c.name for c in db.query(Country).all()}
    if cc not in country_names:
        return {"error": "Country not found"}

    alliances_rows = db.execute(text("""
        SELECT country_a, country_b, alliance_name, alliance_type, strength,
               includes_article5, year_established
        FROM military_alliances
        WHERE (country_a = :cc OR country_b = :cc) AND active = true
    """), {"cc": cc}).fetchall()
    alliances = []
    for r in alliances_rows:
        partner = r[1] if r[0] == cc else r[0]
        alliances.append({
            "partner": partner, "partner_name": country_names.get(partner, partner),
            "alliance": r[2], "type": r[3], "strength": r[4],
            "article5": r[5], "year_established": r[6],
        })

    energy_rows = db.execute(text("""
        SELECT importer_code, exporter_code, commodity, pct_of_importer_demand, value_usd, year
        FROM energy_dependencies
        WHERE importer_code = :cc OR exporter_code = :cc
    """), {"cc": cc}).fetchall()
    energy = []
    for r in energy_rows:
        is_importer = r[0] == cc
        partner = r[1] if is_importer else r[0]
        energy.append({
            "partner": partner, "partner_name": country_names.get(partner, partner),
            "direction": "import" if is_importer else "export",
            "commodity": r[2], "pct_demand": r[3], "value_usd": r[4], "year": r[5],
        })

    supply_rows = db.execute(text("""
        SELECT supplier_code, consumer_code, sector, product,
               global_market_share, consumer_dependency, substitutability, criticality
        FROM supply_chain_links
        WHERE supplier_code = :cc OR consumer_code = :cc
    """), {"cc": cc}).fetchall()
    supply = []
    for r in supply_rows:
        is_supplier = r[0] == cc
        partner = r[1] if is_supplier else r[0]
        supply.append({
            "partner": partner, "partner_name": country_names.get(partner, partner),
            "direction": "supplies" if is_supplier else "depends_on",
            "sector": r[2], "product": r[3],
            "global_market_share": r[4], "dependency": r[5],
            "substitutability": r[6], "criticality": r[7],
        })

    trade_rows = db.execute(text("""
        SELECT partner_code, export_value_usd, import_value_usd,
               export_dependency, import_dependency, total_trade, trade_balance
        FROM trade_flows
        WHERE reporter_code = :cc
          AND year = (SELECT MAX(year) FROM trade_flows WHERE reporter_code = :cc)
        ORDER BY total_trade DESC LIMIT 10
    """), {"cc": cc}).fetchall()
    trade = [{
        "partner": r[0], "partner_name": country_names.get(r[0], r[0]),
        "exports": r[1], "imports": r[2],
        "export_dependency": r[3], "import_dependency": r[4],
        "total_trade": r[5], "balance": r[6],
    } for r in trade_rows]

    diplo_rows = db.execute(text("""
        SELECT country_a, country_b, year, voting_alignment, votes_together, votes_opposed, votes_total
        FROM diplomatic_alignments
        WHERE country_a = :cc OR country_b = :cc
        ORDER BY voting_alignment DESC
    """), {"cc": cc}).fetchall()
    diplomatic = []
    for r in diplo_rows:
        partner = r[1] if r[0] == cc else r[0]
        diplomatic.append({
            "partner": partner, "partner_name": country_names.get(partner, partner),
            "year": r[2], "alignment": r[3],
            "votes_together": r[4], "votes_opposed": r[5], "votes_total": r[6],
        })

    sanctions_summary = {"total": 0, "by_source": {}, "top_programs": []}
    try:
        total = db.execute(text(
            "SELECT count(*) FROM sanction_entries WHERE country_code = :cc AND active = true"
        ), {"cc": cc}).scalar() or 0
        sanctions_summary["total"] = total

        by_source = db.execute(text("""
            SELECT source, count(*) FROM sanction_entries
            WHERE country_code = :cc AND active = true
            GROUP BY source ORDER BY count(*) DESC
        """), {"cc": cc}).fetchall()
        sanctions_summary["by_source"] = {r[0]: r[1] for r in by_source}

        top_programs = db.execute(text("""
            SELECT program, count(*) as cnt FROM sanction_entries
            WHERE country_code = :cc AND active = true AND program IS NOT NULL
            GROUP BY program ORDER BY cnt DESC LIMIT 10
        """), {"cc": cc}).fetchall()
        sanctions_summary["top_programs"] = [{"program": r[0], "count": r[1]} for r in top_programs]
    except Exception:
        pass

    return {
        "country_code": cc,
        "country_name": country_names.get(cc, cc),
        "alliances": alliances,
        "energy_dependencies": energy,
        "supply_chains": supply,
        "trade_partners": trade,
        "diplomatic_relations": diplomatic,
        "sanctions_exposure": sanctions_summary,
    }


# --- Markets overview ---

INDEX_COUNTRY_MAP = {
    "S&P 500": "USA", "FTSE 100": "GBR", "DAX": "DEU", "CAC 40": "FRA",
    "Nikkei 225": "JPN", "Hang Seng": "HKG", "SSE Composite": "CHN",
    "KOSPI": "KOR", "BSE Sensex": "IND", "ASX 200": "AUS", "Bovespa": "BRA",
    "TSX": "CAN", "BIST 100": "TUR", "MERVAL": "ARG", "JSE Top 40": "ZAF",
    "Jakarta Composite": "IDN", "TAIEX": "TWN", "TA-125": "ISR", "SMI": "CHE",
    "STI": "SGP", "IBEX 35": "ESP", "FTSE MIB": "ITA", "AEX": "NLD",
    "IPC Mexico": "MEX",
}


@router.get("/markets")
def get_markets_overview(db: Session = Depends(get_db)):
    indices_raw = db.execute(text("""
        SELECT index_name, date, close_price, daily_return_pct
        FROM market_indices
        WHERE date >= CURRENT_DATE - INTERVAL '90 days'
        ORDER BY index_name, date
    """)).fetchall()

    by_index: dict = {}
    for name, dt, close, ret_pct in indices_raw:
        if name not in by_index:
            by_index[name] = []
        by_index[name].append({
            "date": dt.strftime("%Y-%m-%d") if dt else None,
            "close": round(close, 2) if close else None,
            "change_pct": round(ret_pct, 2) if ret_pct else None,
        })

    result = []
    for name, points in by_index.items():
        if not points:
            continue
        latest = points[-1]
        latest_close = latest["close"]

        change_1d = points[-1]["change_pct"] if len(points) >= 1 else None
        change_7d = None
        change_30d = None
        if latest_close and len(points) >= 5:
            p7 = points[-min(5, len(points))]["close"]
            if p7:
                change_7d = round((latest_close - p7) / p7 * 100, 2)
        if latest_close and len(points) >= 22:
            p30 = points[-min(22, len(points))]["close"]
            if p30:
                change_30d = round((latest_close - p30) / p30 * 100, 2)

        result.append({
            "name": name,
            "country_code": INDEX_COUNTRY_MAP.get(name),
            "latest_close": latest_close,
            "latest_date": latest["date"],
            "change_1d": change_1d,
            "change_7d": change_7d,
            "change_30d": change_30d,
            "data": points,
        })

    result.sort(key=lambda x: x["name"])
    return {"indices": result}


@router.get("/markets/{index_name:path}")
def get_market_detail(index_name: str, days: int = Query(default=365), db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT date, open_price, high, low, close_price, volume, daily_return_pct
        FROM market_indices
        WHERE index_name = :name AND date >= CURRENT_DATE - MAKE_INTERVAL(days => :days)
        ORDER BY date
    """), {"name": index_name, "days": days}).fetchall()

    if not rows:
        return {"error": "Index not found", "name": index_name}

    data = [{
        "date": r[0].strftime("%Y-%m-%d") if r[0] else None,
        "open": round(r[1], 2) if r[1] else None,
        "high": round(r[2], 2) if r[2] else None,
        "low": round(r[3], 2) if r[3] else None,
        "close": round(r[4], 2) if r[4] else None,
        "volume": r[5],
        "change_pct": round(r[6], 2) if r[6] else None,
    } for r in rows]

    latest = data[-1] if data else {}
    return {
        "name": index_name,
        "country_code": INDEX_COUNTRY_MAP.get(index_name),
        "latest": latest,
        "total_points": len(data),
        "data": data,
    }


@router.get("/analysis/policy-intelligence")
def policy_intelligence(
    country: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    country_names = {c.code: c.name for c in db.query(Country).all()}
    cc_filter = ""
    params: dict = {}
    if country:
        cc_filter = "AND issuing_country = :cc"
        params["cc"] = country.upper()

    # Policy type breakdown
    type_rows = db.execute(text(f"""
        SELECT policy_type, count(*), status
        FROM policies
        WHERE 1=1 {cc_filter}
        GROUP BY policy_type, status
        ORDER BY count(*) DESC
    """), params).fetchall()

    type_summary: dict = {}
    for ptype, cnt, status in type_rows:
        if ptype not in type_summary:
            type_summary[ptype] = {"total": 0, "statuses": {}}
        type_summary[ptype]["total"] += cnt
        type_summary[ptype]["statuses"][status] = cnt

    # Policy timeline (monthly)
    timeline_rows = db.execute(text(f"""
        SELECT DATE_TRUNC('month', effective_date) as month,
               policy_type, count(*)
        FROM policies
        WHERE effective_date IS NOT NULL {cc_filter}
        GROUP BY month, policy_type
        ORDER BY month
    """), params).fetchall()

    timeline: dict = {}
    for month, ptype, cnt in timeline_rows:
        mkey = month.strftime("%Y-%m") if month else "unknown"
        if mkey not in timeline:
            timeline[mkey] = {}
        timeline[mkey][ptype] = cnt

    # Sanctions impact per country
    sanctions_rows = db.execute(text("""
        SELECT issuing_country, count(*) as cnt,
               array_agg(DISTINCT unnested_country) FILTER (WHERE unnested_country IS NOT NULL) as targets
        FROM policies,
             LATERAL (SELECT jsonb_array_elements_text(affected_countries::jsonb) as unnested_country
                      WHERE affected_countries IS NOT NULL AND affected_countries::text != 'null'
                        AND affected_countries::text != '[]') t
        WHERE policy_type IN ('sanction', 'sanctions')
        GROUP BY issuing_country
        ORDER BY cnt DESC
        LIMIT 20
    """)).fetchall()

    sanctions_map = [{
        "country": r[0], "country_name": country_names.get(r[0], r[0]),
        "count": r[1], "targets": r[2] or [],
    } for r in sanctions_rows]

    # Cross-country policy impacts
    impact_rows = db.execute(text(f"""
        SELECT p.issuing_country,
               unnested_country as affected_country,
               p.policy_type,
               count(*) as cnt
        FROM policies p,
             LATERAL (SELECT jsonb_array_elements_text(p.affected_countries::jsonb) as unnested_country
                      WHERE p.affected_countries IS NOT NULL AND p.affected_countries::text != 'null'
                        AND p.affected_countries::text != '[]') t
        WHERE 1=1 {cc_filter}
        GROUP BY p.issuing_country, unnested_country, p.policy_type
        ORDER BY cnt DESC
        LIMIT 50
    """), params).fetchall()

    policy_impacts = [{
        "issuer": r[0], "issuer_name": country_names.get(r[0], r[0]),
        "affected": r[1], "affected_name": country_names.get(r[1], r[1]),
        "policy_type": r[2], "count": r[3],
    } for r in impact_rows]

    # Sector exposure analysis
    sector_rows = db.execute(text(f"""
        SELECT unnested_sector, count(*), issuing_country
        FROM policies,
             LATERAL (SELECT jsonb_array_elements_text(affected_sectors::jsonb) as unnested_sector
                      WHERE affected_sectors IS NOT NULL AND affected_sectors::text != 'null'
                        AND affected_sectors::text != '[]') t
        WHERE 1=1 {cc_filter}
        GROUP BY unnested_sector, issuing_country
        ORDER BY count(*) DESC
        LIMIT 50
    """), params).fetchall()

    sector_exposure: dict = {}
    for sector, cnt, cc in sector_rows:
        if sector not in sector_exposure:
            sector_exposure[sector] = {"total": 0, "countries": []}
        sector_exposure[sector]["total"] += cnt
        sector_exposure[sector]["countries"].append({"code": cc, "name": country_names.get(cc, cc), "count": cnt})

    # Recent notable policies
    recent = db.execute(text(f"""
        SELECT id, title, policy_type, issuing_country, status,
               effective_date, affected_countries, affected_sectors, policy_text_url
        FROM policies
        WHERE title IS NOT NULL {cc_filter}
        ORDER BY effective_date DESC NULLS LAST
        LIMIT 20
    """), params).fetchall()

    recent_policies = [{
        "id": r[0], "title": r[1], "policy_type": r[2],
        "issuing_country": r[3], "country_name": country_names.get(r[3], r[3]),
        "status": r[4],
        "effective_date": r[5].isoformat() if r[5] else None,
        "affected_countries": r[6], "affected_sectors": r[7],
        "source_url": r[8],
    } for r in recent]

    return {
        "total_policies": sum(v["total"] for v in type_summary.values()),
        "type_summary": type_summary,
        "timeline": timeline,
        "sanctions_map": sanctions_map,
        "policy_impacts": policy_impacts,
        "sector_exposure": sector_exposure,
        "recent_policies": recent_policies,
    }


@router.get("/country/{code}/policy-landscape")
def get_country_policy_landscape(code: str, db: Session = Depends(get_db)):
    """Aggregate policy landscape for a country: issued policies, affected-by policies, sector breakdown, timeline."""
    cc = code.upper()
    country_names = {c.code: c.name for c in db.query(Country).all()}
    if cc not in country_names:
        return {"error": "Country not found"}

    issued = db.execute(text("""
        SELECT id, policy_type, issuing_body, status, effective_date,
               affected_countries, affected_sectors, title, policy_text_url
        FROM policies
        WHERE issuing_country = :cc
        ORDER BY effective_date DESC NULLS LAST
    """), {"cc": cc}).fetchall()

    affected_by = db.execute(text("""
        SELECT id, policy_type, issuing_country, issuing_body, status,
               effective_date, affected_sectors, title, policy_text_url
        FROM policies
        WHERE affected_countries::text LIKE :pattern
          AND issuing_country != :cc
        ORDER BY effective_date DESC NULLS LAST
    """), {"cc": cc, "pattern": f'%"{cc}"%'}).fetchall()

    type_breakdown = db.execute(text("""
        SELECT policy_type, count(*) FROM policies
        WHERE issuing_country = :cc GROUP BY policy_type ORDER BY count(*) DESC
    """), {"cc": cc}).fetchall()

    sector_breakdown = db.execute(text("""
        SELECT s.sector, count(*) FROM policies p,
        LATERAL jsonb_array_elements_text(p.affected_sectors::jsonb) AS s(sector)
        WHERE p.issuing_country = :cc
        GROUP BY s.sector ORDER BY count(*) DESC
    """), {"cc": cc}).fetchall()

    monthly = db.execute(text("""
        SELECT TO_CHAR(effective_date, 'YYYY-MM') as month, count(*)
        FROM policies WHERE issuing_country = :cc AND effective_date IS NOT NULL
        GROUP BY month ORDER BY month
    """), {"cc": cc}).fetchall()

    return {
        "country_code": cc,
        "country_name": country_names.get(cc, cc),
        "total_issued": len(issued),
        "total_affected_by": len(affected_by),
        "issued_policies": [{
            "id": r[0], "type": r[1], "body": r[2], "status": r[3],
            "date": r[4].isoformat() if r[4] else None,
            "affected_countries": r[5], "sectors": r[6],
            "title": r[7], "url": r[8],
        } for r in issued],
        "affected_by_policies": [{
            "id": r[0], "type": r[1],
            "issuer": r[2], "issuer_name": country_names.get(r[2], r[2]),
            "body": r[3], "status": r[4],
            "date": r[5].isoformat() if r[5] else None,
            "sectors": r[6], "title": r[7], "url": r[8],
        } for r in affected_by],
        "type_breakdown": {r[0]: r[1] for r in type_breakdown},
        "sector_breakdown": {r[0]: r[1] for r in sector_breakdown},
        "monthly_timeline": [{"month": r[0], "count": r[1]} for r in monthly],
    }


# ═══════════════════════════════════════════════════════
# Investigation & Deep Analysis Endpoints
# ═══════════════════════════════════════════════════════


@router.get("/analysis/investigate")
def investigate(
    q: str = Query(...),
    country: Optional[str] = Query(default=None),
    days: int = Query(default=90),
    limit: int = Query(default=100),
    db: Session = Depends(get_db),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    cc = country.upper() if country else None
    cc_clause_news = "AND primary_country = :cc" if cc else ""
    cc_clause_std = "AND country_code = :cc" if cc else ""
    cc_clause_issuer = "AND issuing_country = :cc" if cc else ""

    base_params: dict = {"cutoff": cutoff, "lim": limit, "phrase": f"%{q}%"}
    if cc:
        base_params["cc"] = cc

    q_lower = q.lower()
    known_countries = db.execute(text("SELECT name FROM countries")).fetchall()
    country_names = sorted([r[0] for r in known_countries], key=len, reverse=True)
    search_terms = []
    remaining = q_lower
    for cn in country_names:
        if cn.lower() in remaining:
            search_terms.append(cn)
            remaining = remaining.replace(cn.lower(), " ", 1)
    leftover = [t.strip() for t in remaining.split() if t.strip() and t.strip() not in _STOP_WORDS and len(t.strip()) > 1]
    search_terms.extend(leftover)
    if not search_terms:
        search_terms = [q]

    for i, term in enumerate(search_terms):
        base_params[f"p{i}"] = f"%{term}%"

    def _ilike_all(columns):
        clauses = []
        for i in range(len(search_terms)):
            clauses.append("(" + " OR ".join(f"{col} ILIKE :p{i}" for col in columns) + ")")
        return " AND ".join(clauses)

    def _ilike_majority(columns):
        """Require at least half+1 of the search terms to match — relaxed AND."""
        if len(search_terms) <= 2:
            return _ilike_all(columns)
        per_term = []
        for i in range(len(search_terms)):
            per_term.append("CASE WHEN " + " OR ".join(f"{col} ILIKE :p{i}" for col in columns) + " THEN 1 ELSE 0 END")
        threshold = max(2, (len(search_terms) + 1) // 2)
        return f"({' + '.join(per_term)}) >= {threshold}"

    def _ilike_any(columns):
        clauses = []
        for i in range(len(search_terms)):
            clauses.append("(" + " OR ".join(f"{col} ILIKE :p{i}" for col in columns) + ")")
        return " OR ".join(clauses)

    news = []
    try:
        where_strict = _ilike_all(["title", "content"])
        rows = db.execute(text(f"""
            SELECT id, title, published_at, source_url, primary_country,
                   sentiment_score, event_type, pressure_tags
            FROM news_articles
            WHERE ({where_strict})
              AND published_at >= :cutoff {cc_clause_news}
            ORDER BY published_at DESC LIMIT :lim
        """), base_params).fetchall()
        if len(rows) < 3 and len(search_terms) > 2:
            where_relaxed = _ilike_majority(["title", "content"])
            rows = db.execute(text(f"""
                SELECT id, title, published_at, source_url, primary_country,
                       sentiment_score, event_type, pressure_tags
                FROM news_articles
                WHERE ({where_relaxed})
                  AND published_at >= :cutoff {cc_clause_news}
                ORDER BY published_at DESC LIMIT :lim
            """), base_params).fetchall()
        news = [{
            "id": r[0], "title": r[1],
            "date": r[2].isoformat() if r[2] else None,
            "url": r[3], "country": r[4],
            "sentiment": _clean(r[5]), "event_type": r[6],
            "pressure_tags": r[7],
        } for r in rows]
    except Exception:
        pass

    sanctions = []
    try:
        where_s = _ilike_all(["name", "program"])
        rows = db.execute(text(f"""
            SELECT id, name, program, source, country_code, designation_date
            FROM sanction_entries
            WHERE ({where_s})
              AND active = true {cc_clause_std}
            ORDER BY designation_date DESC NULLS LAST LIMIT :lim
        """), base_params).fetchall()
        if len(rows) < 3 and len(search_terms) > 2:
            where_relaxed = _ilike_majority(["name", "program"])
            rows = db.execute(text(f"""
                SELECT id, name, program, source, country_code, designation_date
                FROM sanction_entries
                WHERE ({where_relaxed})
                  AND active = true {cc_clause_std}
                ORDER BY designation_date DESC NULLS LAST LIMIT :lim
            """), base_params).fetchall()
        sanctions = [{
            "id": r[0], "entity_name": r[1], "program": r[2],
            "source": r[3], "country": r[4],
            "date": r[5].isoformat() if r[5] else None,
        } for r in rows]
    except Exception:
        pass

    events = []
    try:
        cc_clause_event = "AND country_code = :cc" if cc else ""
        where_e = _ilike_all(["actor1_name", "actor2_name", "event_category"])
        rows = db.execute(text(f"""
            SELECT id, event_category, actor1_name, actor2_name, country_code,
                   event_date, goldstein_scale, source_url
            FROM geopolitical_events
            WHERE ({where_e})
              AND event_date >= :cutoff {cc_clause_event}
            ORDER BY event_date DESC LIMIT :lim
        """), base_params).fetchall()
        if len(rows) < 3 and len(search_terms) > 2:
            where_relaxed = _ilike_majority(["actor1_name", "actor2_name", "event_category"])
            rows = db.execute(text(f"""
                SELECT id, event_category, actor1_name, actor2_name, country_code,
                       event_date, goldstein_scale, source_url
                FROM geopolitical_events
                WHERE ({where_relaxed})
                  AND event_date >= :cutoff {cc_clause_event}
                ORDER BY event_date DESC LIMIT :lim
            """), base_params).fetchall()
        events = [{
            "id": r[0], "event_type": r[1],
            "description": f"{r[2] or ''} → {r[3] or ''}",
            "country": r[4],
            "date": r[5].isoformat() if r[5] else None,
            "goldstein_scale": _clean(r[6]), "url": r[7],
        } for r in rows]
    except Exception:
        pass

    policies = []
    try:
        where_p = _ilike_all(["title"])
        rows = db.execute(text(f"""
            SELECT id, title, policy_type, issuing_country, status,
                   effective_date, policy_text_url
            FROM policies
            WHERE ({where_p})
              AND effective_date >= :cutoff {cc_clause_issuer}
            ORDER BY effective_date DESC NULLS LAST LIMIT :lim
        """), base_params).fetchall()
        if len(rows) < 3 and len(search_terms) > 2:
            where_relaxed = _ilike_majority(["title"])
            rows = db.execute(text(f"""
                SELECT id, title, policy_type, issuing_country, status,
                       effective_date, policy_text_url
                FROM policies
                WHERE ({where_relaxed})
                  AND effective_date >= :cutoff {cc_clause_issuer}
                ORDER BY effective_date DESC NULLS LAST LIMIT :lim
            """), base_params).fetchall()
        policies = [{
            "id": r[0], "title": r[1], "policy_type": r[2],
            "country": r[3], "status": r[4],
            "date": r[5].isoformat() if r[5] else None,
            "url": r[6],
        } for r in rows]
    except Exception:
        pass

    conflicts = []
    try:
        where_cf = _ilike_all(["notes", "event_type", "actor1", "actor2"])
        rows = db.execute(text(f"""
            SELECT id, event_type, fatalities, country_code, event_date,
                   source, LEFT(notes, 200)
            FROM conflict_events
            WHERE ({where_cf})
              AND event_date >= :cutoff {cc_clause_std}
            ORDER BY event_date DESC LIMIT :lim
        """), base_params).fetchall()
        if len(rows) < 3 and len(search_terms) > 2:
            where_relaxed = _ilike_majority(["notes", "event_type", "actor1", "actor2"])
            rows = db.execute(text(f"""
                SELECT id, event_type, fatalities, country_code, event_date,
                       source, LEFT(notes, 200)
                FROM conflict_events
                WHERE ({where_relaxed})
                  AND event_date >= :cutoff {cc_clause_std}
                ORDER BY event_date DESC LIMIT :lim
            """), base_params).fetchall()
        conflicts = [{
            "id": r[0], "event_type": r[1], "fatalities": r[2],
            "country": r[3],
            "date": r[4].isoformat() if r[4] else None,
            "source": r[5], "notes": r[6],
        } for r in rows]
    except Exception:
        pass

    cyber = []
    try:
        cc_clause_cyber = "AND attributed_country = :cc" if cc else ""
        where_cy = _ilike_all(["name", "description"])
        rows = db.execute(text(f"""
            SELECT id, name, threat_type, severity, attributed_country, first_seen
            FROM cyber_threats
            WHERE ({where_cy})
              AND first_seen >= :cutoff {cc_clause_cyber}
            ORDER BY first_seen DESC LIMIT :lim
        """), base_params).fetchall()
        if len(rows) < 3 and len(search_terms) > 2:
            where_relaxed = _ilike_majority(["name", "description"])
            rows = db.execute(text(f"""
                SELECT id, name, threat_type, severity, attributed_country, first_seen
                FROM cyber_threats
                WHERE ({where_relaxed})
                  AND first_seen >= :cutoff {cc_clause_cyber}
                ORDER BY first_seen DESC LIMIT :lim
            """), base_params).fetchall()
        cyber = [{
            "id": r[0], "name": r[1], "threat_type": r[2],
            "severity": r[3], "country": r[4],
            "date": r[5].isoformat() if r[5] else None,
        } for r in rows]
    except Exception:
        pass

    total = len(news) + len(sanctions) + len(events) + len(policies) + len(conflicts) + len(cyber)
    return {
        "query": q, "country": cc, "days": days,
        "total_results": total,
        "results": {
            "news": news, "sanctions": sanctions, "events": events,
            "policies": policies, "conflicts": conflicts, "cyber": cyber,
        },
    }


@router.get("/analysis/entity-timeline/{code}")
def entity_timeline(
    code: str,
    days: int = Query(default=90),
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    cc = code.upper()
    country_names = {c.code: c.name for c in db.query(Country).all()}
    if cc not in country_names:
        return {"error": "Country not found"}
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    timeline = []

    topic_terms = []
    topic_params = {}
    if q:
        topic_terms = [t.strip() for t in q.lower().split() if t.strip() not in _STOP_WORDS and len(t.strip()) > 1]
        for i, term in enumerate(topic_terms):
            topic_params[f"tp{i}"] = f"%{term}%"

    base_params = {"cc": cc, "cutoff": cutoff, **topic_params}

    try:
        topic_clause = _build_topic_filter(topic_terms, ["title", "content"])
        rows = db.execute(text(f"""
            SELECT title, published_at, source_url, sentiment_score, event_type
            FROM news_articles
            WHERE primary_country = :cc AND published_at >= :cutoff {topic_clause}
            ORDER BY published_at DESC LIMIT 200
        """), base_params).fetchall()
        for r in rows:
            timeline.append({
                "date": r[1].isoformat() if r[1] else None,
                "type": "news", "title": r[0],
                "detail": r[4] or "",
                "url": r[2],
                "metadata": {"sentiment": _clean(r[3]), "event_type": r[4]},
            })
    except Exception:
        pass

    try:
        topic_ev = _build_topic_filter(topic_terms, ["event_category", "actor1_name", "actor2_name"])
        rows = db.execute(text(f"""
            SELECT event_category, actor1_name, actor2_name, event_date,
                   goldstein_scale, source_url
            FROM geopolitical_events
            WHERE country_code = :cc AND event_date >= :cutoff {topic_ev}
            ORDER BY event_date DESC LIMIT 100
        """), base_params).fetchall()
        for r in rows:
            timeline.append({
                "date": r[3].isoformat() if r[3] else None,
                "type": "event",
                "title": f"{r[0] or 'Event'}: {r[1] or ''} → {r[2] or ''}",
                "detail": r[0] or "",
                "url": r[5],
                "metadata": {"goldstein_scale": _clean(r[4])},
            })
    except Exception:
        pass

    try:
        topic_pol = _build_topic_filter(topic_terms, ["title", "policy_type"])
        rows = db.execute(text(f"""
            SELECT title, policy_type, effective_date, status, policy_text_url,
                   issuing_country, affected_countries
            FROM policies
            WHERE (issuing_country = :cc OR affected_countries::text ILIKE '%' || :cc || '%')
              AND effective_date >= :cutoff {topic_pol}
            ORDER BY effective_date DESC LIMIT 100
        """), base_params).fetchall()
        for r in rows:
            direction = "issued" if r[5] == cc else "affected_by"
            timeline.append({
                "date": r[2].isoformat() if r[2] else None,
                "type": "policy", "title": r[0] or r[1],
                "detail": f"{r[1]} — {r[3]}",
                "url": r[4],
                "metadata": {"policy_type": r[1], "status": r[3], "direction": direction},
            })
    except Exception:
        pass

    try:
        topic_cf = _build_topic_filter(topic_terms, ["event_type", "notes", "actor1", "actor2"])
        rows = db.execute(text(f"""
            SELECT event_type, fatalities, event_date, source, notes
            FROM conflict_events
            WHERE country_code = :cc AND event_date >= :cutoff {topic_cf}
            ORDER BY event_date DESC LIMIT 100
        """), base_params).fetchall()
        for r in rows:
            timeline.append({
                "date": r[2].isoformat() if r[2] else None,
                "type": "conflict",
                "title": r[0] or "Conflict event",
                "detail": (r[4] or "")[:200],
                "url": r[3],
                "metadata": {"fatalities": r[1], "event_type": r[0]},
            })
    except Exception:
        pass

    try:
        topic_san = _build_topic_filter(topic_terms, ["name", "program"])
        rows = db.execute(text(f"""
            SELECT name, program, source, designation_date
            FROM sanction_entries
            WHERE country_code = :cc AND active = true {topic_san}
            ORDER BY designation_date DESC NULLS LAST LIMIT 50
        """), base_params).fetchall()
        for r in rows:
            timeline.append({
                "date": r[3].isoformat() if r[3] else None,
                "type": "sanction",
                "title": f"Sanction: {r[0]}",
                "detail": f"Program: {r[1]} — Source: {r[2]}",
                "url": None,
                "metadata": {"program": r[1], "source": r[2]},
            })
    except Exception:
        pass

    try:
        rows = db.execute(text("""
            SELECT date, close_price, daily_return_pct, index_name
            FROM market_indices
            WHERE country_code = :cc AND date >= :cutoff
            ORDER BY date DESC LIMIT 100
        """), base_params).fetchall()
        for r in rows:
            chg = _clean(r[2])
            if chg is not None and abs(chg) >= 2.0:
                timeline.append({
                    "date": r[0].isoformat() if r[0] else None,
                    "type": "market",
                    "title": f"{r[3]}: {'▲' if chg > 0 else '▼'} {abs(chg):.1f}%",
                    "detail": f"Close: {r[1]:.2f}" if r[1] else "",
                    "url": None,
                    "metadata": {"index": r[3], "close": _clean(r[1]), "change_pct": chg},
                })
    except Exception:
        pass

    timeline.sort(key=lambda x: x["date"] or "", reverse=True)
    return {
        "country_code": cc,
        "country_name": country_names.get(cc, cc),
        "total_events": len(timeline),
        "timeline": timeline[:500],
    }


@router.get("/analysis/evidence-chain/{code}/{factor}")
def evidence_chain(
    code: str,
    factor: str,
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    cc = code.upper()
    country_names = {c.code: c.name for c in db.query(Country).all()}
    if cc not in country_names:
        return {"error": "Country not found"}

    _FACTOR_MAP = {
        "profile_risk": "profile", "conflict_events": "events",
        "news_signal": "news", "gdelt_signal": "events",
        "conflict_zone": "conflict", "sanctions_pressure": "sanctions",
        "volume_spike": "events", "economic_stress": "economic",
        "dependency_risk": "dependency", "pressure_signal": "pressures",
        "market_volatility": "market", "policy_activity": "policy",
        "conflict_risk": "conflict", "political_instability": "policy",
        "cyber_threat": "cyber",
        "confidence": "profile", "avg_news_sentiment": "news",
        "avg_goldstein": "events", "gdelt_conflict_ratio": "events",
        "news_conflict_ratio": "news",
    }
    factor = _FACTOR_MAP.get(factor, factor)

    topic_terms = []
    topic_params = {}
    if q:
        topic_terms = [t.strip() for t in q.lower().split() if t.strip() not in _STOP_WORDS and len(t.strip()) > 1]
        for i, term in enumerate(topic_terms):
            topic_params[f"tp{i}"] = f"%{term}%"

    cutoff_90 = datetime.now(timezone.utc) - timedelta(days=90)
    base_params = {"cc": cc, "cutoff": cutoff_90, **topic_params}
    evidence: list = []
    signal_value = None
    summary = None

    if factor == "profile":
        try:
            row = db.execute(text("""
                SELECT conflict_risk, economic_risk, political_risk,
                       civil_unrest_risk, cyber_risk, overall_risk
                FROM country_profiles WHERE country_code = :cc
            """), base_params).fetchone()
            if row:
                scores = {
                    "conflict_risk": row[0], "economic_risk": row[1],
                    "political_risk": row[2], "civil_unrest_risk": row[3],
                    "cyber_risk": row[4], "overall_risk": row[5],
                }
                signal_value = round((row[5] or 0) / 100.0, 3)
                highest = max(scores, key=lambda k: scores[k] or 0)
                summary = f"Overall risk {row[5]}/100. Highest sub-factor: {highest.replace('_', ' ')} at {scores[highest]}/100."
                evidence = [{"type": "profile_scores", **scores}]
        except Exception:
            pass

    elif factor == "news":
        try:
            topic_news = _build_topic_filter(topic_terms, ["title", "content"])
            rows = db.execute(text(f"""
                SELECT id, title, published_at, source_url, sentiment_score, event_type
                FROM news_articles
                WHERE primary_country = :cc AND published_at >= :cutoff {topic_news}
                ORDER BY published_at DESC LIMIT 50
            """), base_params).fetchall()
            sentiments = [float(r[4]) for r in rows if r[4] is not None]
            neg_count = sum(1 for s in sentiments if s < -0.3)
            avg_sent = round(sum(sentiments) / len(sentiments), 3) if sentiments else 0
            signal_value = round(min(1.0, neg_count / max(len(sentiments), 1)), 3)
            summary = f"{len(rows)} articles in 90d. Avg sentiment: {avg_sent}. {neg_count} negative ({round(neg_count/max(len(rows),1)*100)}%). Signal driven by volume of negative coverage."
            evidence = [{
                "id": r[0], "title": r[1],
                "date": r[2].isoformat() if r[2] else None,
                "url": r[3], "sentiment": _clean(r[4]), "event_type": r[5],
            } for r in rows]
        except Exception:
            pass

    elif factor == "events":
        try:
            topic_ev = _build_topic_filter(topic_terms, ["event_category", "actor1_name", "actor2_name"])
            rows = db.execute(text(f"""
                SELECT id, event_category, actor1_name, actor2_name, event_date,
                       goldstein_scale, source_url
                FROM geopolitical_events
                WHERE country_code = :cc AND event_date >= :cutoff {topic_ev}
                ORDER BY event_date DESC LIMIT 50
            """), base_params).fetchall()
            goldsteins = [float(r[5]) for r in rows if r[5] is not None]
            neg_events = sum(1 for g in goldsteins if g < -2.0)
            avg_g = round(sum(goldsteins) / len(goldsteins), 2) if goldsteins else 0
            signal_value = round(min(1.0, neg_events / max(len(goldsteins), 1)), 3)
            summary = f"{len(rows)} events in 90d. Avg Goldstein: {avg_g}. {neg_events} hostile (Goldstein < -2). Lower Goldstein = more conflictual."
            evidence = [{
                "id": r[0], "event_type": r[1],
                "description": f"{r[2] or ''} → {r[3] or ''}",
                "date": r[4].isoformat() if r[4] else None,
                "goldstein_scale": _clean(r[5]), "url": r[6],
            } for r in rows]
        except Exception:
            pass

    elif factor == "conflict":
        try:
            zones = db.execute(text("""
                SELECT name, status, countries_involved, total_fatalities,
                       start_date, conflict_type, intensity_score
                FROM conflict_zones
                WHERE primary_country = :cc
                   OR countries_involved::text ILIKE '%' || :cc || '%'
            """), base_params).fetchall()
            zone_list = [{
                "zone_name": r[0], "status": r[1],
                "countries": r[2], "fatalities": r[3],
                "start_date": r[4].isoformat() if r[4] else None,
                "type": r[5], "intensity": _clean(r[6]),
            } for r in zones]

            topic_cf = _build_topic_filter(topic_terms, ["event_type", "notes"])
            events_rows = db.execute(text(f"""
                SELECT id, event_type, fatalities, event_date, notes,
                       sub_event_type, actor1, actor2
                FROM conflict_events
                WHERE country_code = :cc AND event_date >= :cutoff
                  AND event_type NOT IN ('protest', 'riot')
                  {topic_cf}
                ORDER BY fatalities DESC NULLS LAST, event_date DESC LIMIT 50
            """), base_params).fetchall()
            events_list = [{
                "id": r[0], "event_type": r[1], "fatalities": r[2],
                "date": r[3].isoformat() if r[3] else None,
                "notes": (r[4] or "")[:200],
                "sub_event_type": r[5], "actor1": r[6], "actor2": r[7],
            } for r in events_rows]

            active_zones = sum(1 for z in zone_list if z["status"] in ("active_combat", "active"))
            total_fatalities = sum(e["fatalities"] or 0 for e in events_list)
            max_intensity = max((z["intensity"] or 0 for z in zone_list), default=0)
            signal_value = round(min(1.0, max_intensity) if max_intensity else (0.5 if active_zones > 0 else 0.0), 3)
            summary = f"{len(zone_list)} conflict zones ({active_zones} active). {len(events_list)} events in 90d with {total_fatalities} fatalities. Max intensity: {max_intensity}."
            evidence = [{"zones": zone_list, "events": events_list}]
        except Exception:
            pass

    elif factor == "sanctions":
        try:
            by_source = db.execute(text("""
                SELECT source, count(*) FROM sanction_entries
                WHERE country_code = :cc AND active = true
                GROUP BY source ORDER BY count(*) DESC
            """), {"cc": cc}).fetchall()

            by_program = db.execute(text("""
                SELECT program, count(*) FROM sanction_entries
                WHERE country_code = :cc AND active = true AND program IS NOT NULL
                GROUP BY program ORDER BY count(*) DESC LIMIT 15
            """), {"cc": cc}).fetchall()

            recent = db.execute(text("""
                SELECT name, program, source, designation_date
                FROM sanction_entries
                WHERE country_code = :cc AND active = true
                ORDER BY designation_date DESC NULLS LAST LIMIT 20
            """), {"cc": cc}).fetchall()

            total_sanctions = sum(r[1] for r in by_source)
            sources_str = ", ".join(f"{r[0]}:{r[1]}" for r in by_source[:3])
            signal_value = round(min(1.0, total_sanctions / 500.0), 3)
            summary = f"{total_sanctions} active sanctions across {len(by_source)} sources ({sources_str}). {len(by_program)} distinct programs. More sanctions = higher risk signal."
            evidence = [{
                "by_source": {r[0]: r[1] for r in by_source},
                "by_program": {r[0]: r[1] for r in by_program},
                "total": total_sanctions,
                "recent": [{
                    "entity": r[0], "program": r[1],
                    "source": r[2],
                    "date": r[3].isoformat() if r[3] else None,
                } for r in recent],
            }]
        except Exception:
            pass

    elif factor == "economic":
        try:
            rows = db.execute(text("""
                SELECT DISTINCT ON (indicator_code) indicator_code, value, year
                FROM economic_indicators
                WHERE country_code = :cc
                ORDER BY indicator_code, year DESC
            """), {"cc": cc}).fetchall()
            indicator_names = {
                "NY.GDP.MKTP.KD.ZG": "GDP Growth %", "FP.CPI.TOTL.ZG": "Inflation %",
                "SL.UEM.TOTL.ZS": "Unemployment %", "GC.DOD.TOTL.GD.ZS": "Debt/GDP %",
                "MS.MIL.XPND.GD.ZS": "Military Spend % GDP",
                "BN.CAB.XOKA.GD.ZS": "Current Account % GDP",
                "NY.GDP.MKTP.CD": "GDP (USD)", "SP.POP.TOTL": "Population",
            }
            evidence = [{
                "indicator": r[0],
                "name": indicator_names.get(r[0], r[0]),
                "value": _clean(r[1]), "year": r[2],
            } for r in rows]
            stress_score = 0
            for e in evidence:
                v = e["value"]
                if v is None:
                    continue
                if e["indicator"] == "FP.CPI.TOTL.ZG" and v > 10:
                    stress_score += 0.3
                elif e["indicator"] == "SL.UEM.TOTL.ZS" and v > 10:
                    stress_score += 0.2
                elif e["indicator"] == "GC.DOD.TOTL.GD.ZS" and v > 80:
                    stress_score += 0.2
                elif e["indicator"] == "NY.GDP.MKTP.KD.ZG" and v < 0:
                    stress_score += 0.3
            signal_value = round(min(1.0, stress_score), 3)
            flags = []
            for e in evidence:
                v = e["value"]
                if v is None:
                    continue
                if e["indicator"] == "FP.CPI.TOTL.ZG" and v > 5:
                    flags.append(f"inflation {v:.1f}%")
                if e["indicator"] == "SL.UEM.TOTL.ZS" and v > 8:
                    flags.append(f"unemployment {v:.1f}%")
                if e["indicator"] == "GC.DOD.TOTL.GD.ZS" and v > 60:
                    flags.append(f"debt/GDP {v:.1f}%")
            summary = f"{len(evidence)} indicators tracked. " + ("Stress signals: " + ", ".join(flags) + "." if flags else "No major stress signals.")
        except Exception:
            pass

    elif factor == "dependency":
        try:
            energy = db.execute(text("""
                SELECT importer_code, exporter_code, commodity,
                       pct_of_importer_demand, value_usd
                FROM energy_dependencies
                WHERE importer_code = :cc OR exporter_code = :cc
            """), {"cc": cc}).fetchall()
            energy_list = [{
                "partner": r[1] if r[0] == cc else r[0],
                "partner_name": country_names.get(r[1] if r[0] == cc else r[0], ""),
                "direction": "imports" if r[0] == cc else "exports",
                "commodity": r[2],
                "pct_demand": _clean(r[3]), "value_usd": _clean(r[4]),
            } for r in energy]

            supply = db.execute(text("""
                SELECT supplier_code, consumer_code, sector, product,
                       global_market_share, consumer_dependency, criticality
                FROM supply_chain_links
                WHERE supplier_code = :cc OR consumer_code = :cc
            """), {"cc": cc}).fetchall()
            supply_list = [{
                "partner": r[1] if r[0] == cc else r[0],
                "partner_name": country_names.get(r[1] if r[0] == cc else r[0], ""),
                "direction": "supplies" if r[0] == cc else "depends_on",
                "sector": r[2], "product": r[3],
                "market_share": _clean(r[4]),
                "dependency": _clean(r[5]), "criticality": _clean(r[6]),
            } for r in supply]

            evidence = [{"energy": energy_list, "supply_chains": supply_list}]
            high_deps = [e for e in energy_list if (e.get("pct_demand") or 0) > 30]
            critical_supply = [s for s in supply_list if (s.get("criticality") or 0) > 0.5]
            signal_value = round(min(1.0, (len(high_deps) * 0.15 + len(critical_supply) * 0.2)), 3)
            summary = f"{len(energy_list)} energy links, {len(supply_list)} supply chains. {len(high_deps)} high-dependency energy imports (>30%), {len(critical_supply)} critical supply chains."
        except Exception:
            pass

    elif factor == "pressures":
        try:
            rows = db.execute(text("""
                SELECT id, title, published_at, source_url,
                       sentiment_score, pressure_tags
                FROM news_articles
                WHERE primary_country = :cc
                  AND pressure_tags IS NOT NULL
                  AND pressure_tags::text != '[]'
                  AND published_at >= :cutoff
                ORDER BY published_at DESC LIMIT 100
            """), {"cc": cc, "cutoff": cutoff_90}).fetchall()

            by_tag: dict = {}
            for r in rows:
                raw_tags = r[5] if isinstance(r[5], list) else []
                for entry in raw_tags:
                    tag = entry.get("tag", entry) if isinstance(entry, dict) else str(entry)
                    if not tag:
                        continue
                    if tag not in by_tag:
                        by_tag[tag] = {"count": 0, "articles": [], "avg_sentiment": []}
                    by_tag[tag]["count"] += 1
                    if r[4] is not None:
                        by_tag[tag]["avg_sentiment"].append(r[4])
                    if len(by_tag[tag]["articles"]) < 5:
                        by_tag[tag]["articles"].append({
                            "id": r[0], "title": r[1],
                            "date": r[2].isoformat() if r[2] else None,
                            "url": r[3], "sentiment": _clean(r[4]),
                        })

            evidence = [{
                "tag": tag,
                "label": tag.replace("_", " ").title(),
                "count": data["count"],
                "avg_sentiment": round(sum(data["avg_sentiment"]) / len(data["avg_sentiment"]), 3)
                    if data["avg_sentiment"] else None,
                "articles": data["articles"],
            } for tag, data in sorted(by_tag.items(), key=lambda x: -x[1]["count"])]
            total_pressure_articles = len(rows)
            n_categories = len(by_tag)
            signal_value = round(min(1.0, total_pressure_articles / 50.0), 3)
            top_tags = [e["label"] for e in evidence[:3]]
            summary = f"{total_pressure_articles} pressure articles across {n_categories} categories. Top: {', '.join(top_tags)}. More pressure articles = higher instability signal."
        except Exception:
            pass

    elif factor == "market":
        try:
            rows = db.execute(text("""
                SELECT date, index_name, close_price, daily_return_pct
                FROM market_indices
                WHERE country_code = :cc AND date >= :cutoff
                ORDER BY date DESC
            """), {"cc": cc, "cutoff": cutoff_90}).fetchall()

            indices: dict = {}
            for r in rows:
                name = r[1]
                if name not in indices:
                    indices[name] = {"points": [], "changes": []}
                indices[name]["points"].append({
                    "date": r[0].isoformat() if r[0] else None,
                    "close": _clean(r[2]), "change_pct": _clean(r[3]),
                })
                if r[3] is not None:
                    indices[name]["changes"].append(float(r[3]))

            for name, data in indices.items():
                changes = data["changes"]
                n = len(changes)
                if n > 1:
                    mean = sum(changes) / n
                    var = sum((x - mean) ** 2 for x in changes) / (n - 1)
                    data["volatility"] = round(var ** 0.5, 3)
                    data["avg_change"] = round(mean, 3)
                    data["n_days"] = n
                else:
                    data["volatility"] = 0
                    data["avg_change"] = 0
                    data["n_days"] = n
                del data["changes"]

            evidence = [{"index": name, **data} for name, data in indices.items()]
            if evidence:
                max_vol = max(e.get("volatility", 0) for e in evidence)
                signal_value = round(min(1.0, max_vol / 5.0), 3)
                summary = f"{len(evidence)} market indices tracked. Max volatility: {max_vol:.2f}%. Higher volatility signals economic instability."
        except Exception:
            pass

    elif factor == "policy":
        try:
            issued = db.execute(text("""
                SELECT id, title, policy_type, status, effective_date,
                       affected_countries, affected_sectors, policy_text_url
                FROM policies
                WHERE issuing_country = :cc AND effective_date >= :cutoff
                ORDER BY effective_date DESC LIMIT 20
            """), {"cc": cc, "cutoff": cutoff_90}).fetchall()
            issued_list = [{
                "id": r[0], "title": r[1], "type": r[2], "status": r[3],
                "date": r[4].isoformat() if r[4] else None,
                "affected_countries": r[5], "sectors": r[6], "url": r[7],
            } for r in issued]

            affected = db.execute(text("""
                SELECT id, title, policy_type, issuing_country, status,
                       effective_date, policy_text_url
                FROM policies
                WHERE affected_countries::text ILIKE '%' || :cc || '%'
                  AND effective_date >= :cutoff
                ORDER BY effective_date DESC LIMIT 20
            """), {"cc": cc, "cutoff": cutoff_90}).fetchall()
            affected_list = [{
                "id": r[0], "title": r[1], "type": r[2],
                "issuer": r[3], "issuer_name": country_names.get(r[3], r[3]),
                "status": r[4],
                "date": r[5].isoformat() if r[5] else None, "url": r[6],
            } for r in affected]

            evidence = [{"issued": issued_list, "affected_by": affected_list}]
            total_policy = len(issued_list) + len(affected_list)
            signal_value = round(min(1.0, total_policy / 20.0), 3)
            summary = f"{len(issued_list)} policies issued, {len(affected_list)} affecting this country in 90d. High policy activity signals regulatory volatility."
        except Exception:
            pass

    elif factor == "cyber":
        try:
            apts = db.execute(text("""
                SELECT actor_name, aliases, mitre_group_id, primary_motivation,
                       target_sectors, target_regions, active, last_activity
                FROM cyber_attributions
                WHERE country_code = :cc
                ORDER BY active DESC NULLS LAST, last_activity DESC NULLS LAST
            """), {"cc": cc}).fetchall()
            apt_list = [{
                "actor": r[0], "aliases": r[1] or [],
                "mitre_id": r[2], "motivation": r[3],
                "target_sectors": r[4] or [], "target_regions": r[5] or [],
                "active": r[6],
                "last_activity": r[7].isoformat() if r[7] else None,
            } for r in apts]

            iso2_map = {"USA": "US", "GBR": "GB", "FRA": "FR", "DEU": "DE", "CHN": "CN",
                       "RUS": "RU", "UKR": "UA", "IRN": "IR", "ISR": "IL", "IND": "IN",
                       "JPN": "JP", "KOR": "KR", "PRK": "KP", "SAU": "SA", "TUR": "TR",
                       "AUS": "AU", "CAN": "CA", "BRA": "BR", "MEX": "MX", "PAK": "PK",
                       "TWN": "TW", "NGA": "NG", "ZAF": "ZA", "EGY": "EG", "ARE": "AE",
                       "ITA": "IT", "ESP": "ES", "NLD": "NL", "POL": "PL", "SWE": "SE",
                       "NOR": "NO", "CHE": "CH", "AUT": "AT", "BEL": "BE", "PRT": "PT",
                       "ARG": "AR", "COL": "CO", "CHL": "CL", "PER": "PE", "VEN": "VE"}
            cc2 = iso2_map.get(cc, cc[:2])
            threats_targeting = db.execute(text("""
                SELECT name, threat_type, severity, cve_id, attributed_actor,
                       malware_family, created_at, source_url
                FROM cyber_threats
                WHERE target_countries::text ILIKE :pattern
                   OR target_countries::text ILIKE :pattern2
                ORDER BY created_at DESC LIMIT 20
            """), {"pattern": f"%{cc}%", "pattern2": f"%{cc2}%"}).fetchall()
            threat_list = [{
                "name": r[0], "type": r[1], "severity": _clean(r[2]),
                "cve_id": r[3], "actor": r[4], "malware": r[5],
                "date": r[6].isoformat() if r[6] else None, "url": r[7],
            } for r in threats_targeting]

            cyber_news = db.execute(text("""
                SELECT id, title, published_at, source_url, sentiment_score
                FROM news_articles
                WHERE primary_country = :cc
                  AND pressure_tags::text ILIKE '%cyber%'
                  AND published_at >= :cutoff
                ORDER BY published_at DESC LIMIT 20
            """), {"cc": cc, "cutoff": cutoff_90}).fetchall()
            cyber_articles = [{
                "id": r[0], "title": r[1],
                "date": r[2].isoformat() if r[2] else None,
                "url": r[3], "sentiment": _clean(r[4]),
            } for r in cyber_news]

            evidence = [{
                "apt_groups": apt_list,
                "threats_targeting": threat_list,
                "cyber_news": cyber_articles,
            }]
            active_apts = sum(1 for a in apt_list if a["active"])
            signal_value = round(min(1.0, (active_apts * 0.1 + len(threat_list) * 0.05 + len(cyber_articles) * 0.02)), 3)
            summary = f"{len(apt_list)} attributed APT groups ({active_apts} active). {len(threat_list)} threats targeting this country. {len(cyber_articles)} cyber-related news in 90d."
        except Exception:
            pass

    return {
        "country_code": cc,
        "country_name": country_names.get(cc, cc),
        "factor": factor,
        "signal_value": signal_value,
        "summary": summary,
        "evidence": evidence,
    }


@router.get("/analysis/correlate")
def correlate_signals(
    signal_a: str = Query(...),
    signal_b: str = Query(...),
    country: str = Query(...),
    days: int = Query(default=365),
    lag: int = Query(default=0),
    db: Session = Depends(get_db),
):
    cc = country.upper()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    def _build_series(signal_name: str) -> dict:
        daily: dict = {}
        try:
            if signal_name == "news_volume":
                rows = db.execute(text("""
                    SELECT DATE(published_at), count(*)
                    FROM news_articles
                    WHERE primary_country = :cc AND published_at >= :cutoff
                    GROUP BY DATE(published_at) ORDER BY 1
                """), {"cc": cc, "cutoff": cutoff}).fetchall()
                for r in rows:
                    daily[r[0].isoformat()] = r[1]

            elif signal_name == "news_sentiment":
                rows = db.execute(text("""
                    SELECT DATE(published_at), AVG(sentiment_score)
                    FROM news_articles
                    WHERE primary_country = :cc AND published_at >= :cutoff
                      AND sentiment_score IS NOT NULL
                    GROUP BY DATE(published_at) ORDER BY 1
                """), {"cc": cc, "cutoff": cutoff}).fetchall()
                for r in rows:
                    daily[r[0].isoformat()] = round(float(r[1]), 4)

            elif signal_name == "sanctions_count":
                total = db.execute(text("""
                    SELECT count(*) FROM sanction_entries
                    WHERE country_code = :cc AND active = true
                """), {"cc": cc}).scalar() or 0
                start = cutoff.date()
                for i in range(days):
                    d = start + timedelta(days=i)
                    daily[d.isoformat()] = total

            elif signal_name == "conflict_events":
                rows = db.execute(text("""
                    SELECT DATE(event_date), count(*)
                    FROM conflict_events
                    WHERE country_code = :cc AND event_date >= :cutoff
                    GROUP BY DATE(event_date) ORDER BY 1
                """), {"cc": cc, "cutoff": cutoff}).fetchall()
                for r in rows:
                    daily[r[0].isoformat()] = r[1]

            elif signal_name == "market_change":
                rows = db.execute(text("""
                    SELECT DATE(date), AVG(daily_return_pct)
                    FROM market_indices
                    WHERE country_code = :cc AND date >= :cutoff
                      AND daily_return_pct IS NOT NULL
                    GROUP BY DATE(date) ORDER BY 1
                """), {"cc": cc, "cutoff": cutoff}).fetchall()
                for r in rows:
                    daily[r[0].isoformat()] = round(float(r[1]), 4)

            elif signal_name == "policy_count":
                rows = db.execute(text("""
                    SELECT DATE(effective_date), count(*)
                    FROM policies
                    WHERE issuing_country = :cc AND effective_date >= :cutoff
                    GROUP BY DATE(effective_date) ORDER BY 1
                """), {"cc": cc, "cutoff": cutoff}).fetchall()
                for r in rows:
                    daily[r[0].isoformat()] = r[1]

            elif signal_name == "pressure_count":
                rows = db.execute(text("""
                    SELECT DATE(published_at), count(*)
                    FROM news_articles
                    WHERE primary_country = :cc AND published_at >= :cutoff
                      AND pressure_tags IS NOT NULL
                    GROUP BY DATE(published_at) ORDER BY 1
                """), {"cc": cc, "cutoff": cutoff}).fetchall()
                for r in rows:
                    daily[r[0].isoformat()] = r[1]
        except Exception:
            pass
        return daily

    series_a_raw = _build_series(signal_a)
    series_b_raw = _build_series(signal_b)

    all_dates = sorted(set(series_a_raw.keys()) | set(series_b_raw.keys()))

    pairs = []
    for d in all_dates:
        va = series_a_raw.get(d)
        if lag == 0:
            vb = series_b_raw.get(d)
        else:
            from datetime import date as date_type
            d_obj = date_type.fromisoformat(d)
            lagged = (d_obj + timedelta(days=lag)).isoformat()
            vb = series_b_raw.get(lagged)
        if va is not None and vb is not None:
            pairs.append((va, vb))

    correlation = None
    t_statistic = None
    n = len(pairs)
    if n >= 5:
        vals_a = [p[0] for p in pairs]
        vals_b = [p[1] for p in pairs]
        mean_a = sum(vals_a) / n
        mean_b = sum(vals_b) / n
        cov = sum((a - mean_a) * (b - mean_b) for a, b in pairs) / n
        std_a = (sum((a - mean_a) ** 2 for a in vals_a) / n) ** 0.5
        std_b = (sum((b - mean_b) ** 2 for b in vals_b) / n) ** 0.5
        if std_a > 0 and std_b > 0:
            r = cov / (std_a * std_b)
            correlation = round(r, 4)
            if abs(r) < 1.0 and n > 2:
                t_statistic = round(r * ((n - 2) ** 0.5) / ((1 - r * r) ** 0.5), 3)

    series_a_out = [{"date": d, "value": series_a_raw.get(d, 0)} for d in all_dates]
    series_b_out = [{"date": d, "value": series_b_raw.get(d, 0)} for d in all_dates]

    return {
        "country_code": cc,
        "signal_a": signal_a, "signal_b": signal_b,
        "lag_days": lag, "days": days,
        "correlation": correlation,
        "t_statistic": t_statistic,
        "n_points": n,
        "series_a": series_a_out,
        "series_b": series_b_out,
    }


@router.get("/analysis/correlate-discover")
def correlate_discover(
    country: str = Query(...),
    days: int = Query(default=365),
    db: Session = Depends(get_db),
):
    cc = country.upper()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    signal_names = ["news_sentiment", "sanctions_count",
                    "conflict_events", "market_change", "policy_count", "pressure_count"]

    def _quick_series(sig):
        daily = {}
        try:
            if sig == "news_volume":
                for r in db.execute(text("SELECT DATE(published_at), count(*) FROM news_articles WHERE primary_country=:cc AND published_at>=:c GROUP BY 1"), {"cc": cc, "c": cutoff}).fetchall():
                    daily[r[0].isoformat()] = r[1]
            elif sig == "news_sentiment":
                for r in db.execute(text("SELECT DATE(published_at), AVG(sentiment_score) FROM news_articles WHERE primary_country=:cc AND published_at>=:c AND sentiment_score IS NOT NULL GROUP BY 1"), {"cc": cc, "c": cutoff}).fetchall():
                    daily[r[0].isoformat()] = round(float(r[1]), 4)
            elif sig == "conflict_events":
                for r in db.execute(text("SELECT DATE(event_date), count(*) FROM conflict_events WHERE country_code=:cc AND event_date>=:c GROUP BY 1"), {"cc": cc, "c": cutoff}).fetchall():
                    daily[r[0].isoformat()] = r[1]
            elif sig == "market_change":
                for r in db.execute(text("SELECT DATE(date), AVG(daily_return_pct) FROM market_indices WHERE country_code=:cc AND date>=:c AND daily_return_pct IS NOT NULL GROUP BY 1"), {"cc": cc, "c": cutoff}).fetchall():
                    daily[r[0].isoformat()] = round(float(r[1]), 4)
            elif sig == "policy_count":
                for r in db.execute(text("SELECT DATE(effective_date), count(*) FROM policies WHERE issuing_country=:cc AND effective_date>=:c GROUP BY 1"), {"cc": cc, "c": cutoff}).fetchall():
                    daily[r[0].isoformat()] = r[1]
            elif sig == "pressure_count":
                for r in db.execute(text("SELECT DATE(published_at), count(*) FROM news_articles WHERE primary_country=:cc AND published_at>=:c AND pressure_tags IS NOT NULL AND pressure_tags::text!='[]' GROUP BY 1"), {"cc": cc, "c": cutoff}).fetchall():
                    daily[r[0].isoformat()] = r[1]
            elif sig == "sanctions_count":
                total = db.execute(text("SELECT count(*) FROM sanction_entries WHERE country_code=:cc AND active=true"), {"cc": cc}).scalar() or 0
                start = cutoff.date()
                for i in range(days):
                    daily[(start + timedelta(days=i)).isoformat()] = total
        except Exception:
            pass
        return daily

    series_cache = {s: _quick_series(s) for s in signal_names}

    def _pearson(sa, sb):
        dates = set(sa.keys()) & set(sb.keys())
        pairs = [(sa[d], sb[d]) for d in dates if sa[d] is not None and sb[d] is not None]
        n = len(pairs)
        if n < 10:
            return None, n
        va = [p[0] for p in pairs]
        vb = [p[1] for p in pairs]
        ma = sum(va) / n
        mb = sum(vb) / n
        cov = sum((a - ma) * (b - mb) for a, b in pairs) / n
        sa_std = (sum((a - ma) ** 2 for a in va) / n) ** 0.5
        sb_std = (sum((b - mb) ** 2 for b in vb) / n) ** 0.5
        if sa_std == 0 or sb_std == 0:
            return None, n
        return round(cov / (sa_std * sb_std), 4), n

    results = []
    for i, sa_name in enumerate(signal_names):
        for sb_name in signal_names[i + 1:]:
            r, n = _pearson(series_cache[sa_name], series_cache[sb_name])
            if r is not None:
                results.append({
                    "signal_a": sa_name, "signal_b": sb_name,
                    "correlation": r, "abs_correlation": abs(r),
                    "n_points": n,
                    "strength": "strong" if abs(r) > 0.6 else "moderate" if abs(r) > 0.3 else "weak",
                    "direction": "positive" if r > 0 else "negative",
                })

    results.sort(key=lambda x: -x["abs_correlation"])
    return {"country_code": cc, "days": days, "pairs": results}


# ══════════════════════════════════════════════════════════════════════
# Advanced Intelligence Endpoints
# ══════════════════════════════════════════════════════════════════════


@router.get("/analysis/bilateral-tensions")
def get_bilateral_tensions(days: int = Query(default=90, le=180)):
    try:
        from backend.analysis.bilateral_tension import build_bilateral_tension_index
        return build_bilateral_tension_index(days=days)
    except Exception as e:
        logger.error(f"Bilateral tensions error: {e}")
        return []


@router.get("/analysis/escalation-sequences")
def get_escalation_sequences(
    days: int = Query(default=180, le=365),
    country_a: str = Query(default=None),
    country_b: str = Query(default=None),
):
    try:
        from backend.analysis.geopolitical_intel import detect_escalation_sequences
        results = detect_escalation_sequences(days=days)
        if country_a:
            results = [r for r in results if r["country_a"] == country_a or r["country_b"] == country_a]
        if country_b:
            results = [r for r in results if r["country_a"] == country_b or r["country_b"] == country_b]
        return results
    except Exception as e:
        logger.error(f"Escalation sequences error: {e}")
        return []


@router.get("/analysis/geopolitical-network")
def get_geopolitical_network():
    try:
        from backend.analysis.bilateral_tension import build_bilateral_tension_index
        tensions = build_bilateral_tension_index(days=90)
        nodes = set()
        edges = []
        for t in tensions:
            nodes.add(t["country_a"])
            nodes.add(t["country_b"])
            edges.append({
                "source": t["country_a"], "target": t["country_b"],
                "tension": t["tension_index"], "relationship": t["relationship"],
                "events": t["event_count"],
            })
        return {
            "nodes": [{"id": n} for n in sorted(nodes)],
            "edges": edges[:200],
            "communities": [],
        }
    except Exception as e:
        logger.error(f"Geopolitical network error: {e}")
        return {"nodes": [], "edges": [], "communities": []}


@router.get("/analysis/sanctions-impact")
def get_sanctions_impact_route(country_code: str = Query(default=None)):
    try:
        from backend.analysis.bilateral_tension import get_sanctions_impact
        return get_sanctions_impact(country_code=country_code)
    except Exception as e:
        logger.error(f"Sanctions impact error: {e}")
        return []


@router.get("/analysis/trade-disruption")
def get_trade_disruption(source: str = Query(...), target: str = Query(default="")):
    try:
        from backend.analysis.economic_intel import model_trade_disruption
        return model_trade_disruption(source.strip().upper(), target.strip().upper() if target else None)
    except Exception as e:
        logger.error(f"Trade disruption error: {e}")
        return {"error": str(e)}


@router.get("/analysis/economic-stress")
def get_economic_stress():
    try:
        from backend.analysis.economic_intel import compute_economic_stress_index
        return compute_economic_stress_index()
    except Exception as e:
        logger.error(f"Economic stress error: {e}")
        return []


@router.get("/analysis/threat-landscape")
def get_threat_landscape(days: int = Query(default=365, le=730)):
    try:
        from backend.analysis.cyber_intel import build_threat_landscape
        return build_threat_landscape(days=days)
    except Exception as e:
        logger.error(f"Threat landscape error: {e}")
        return {}


@router.get("/analysis/attack-campaigns")
def get_attack_campaigns(days: int = Query(default=365, le=730)):
    try:
        from backend.analysis.cyber_intel import cluster_attack_campaigns
        return cluster_attack_campaigns(days=days)
    except Exception as e:
        logger.error(f"Attack campaigns error: {e}")
        return []


@router.get("/analysis/cyber-risk")
def get_cyber_risk():
    try:
        from backend.analysis.cyber_intel import compute_cyber_risk_by_country
        return compute_cyber_risk_by_country()
    except Exception as e:
        logger.error(f"Cyber risk error: {e}")
        return []


@router.get("/analysis/exploited-vulnerabilities")
def get_exploited_vulnerabilities():
    try:
        from backend.ingestion.cisa_kev import get_exploited_vulnerabilities
        return get_exploited_vulnerabilities()
    except Exception as e:
        logger.error(f"Exploited vulnerabilities error: {e}")
        return []


@router.get("/analysis/commodity-correlations")
def get_commodity_correlations(commodity: str = Query(default="WTI Crude Oil"), days: int = Query(default=30, le=90)):
    try:
        from backend.ingestion.fred_data import get_commodity_correlations
        return get_commodity_correlations(commodity=commodity, days=days)
    except Exception as e:
        logger.error(f"Commodity correlations error: {e}")
        return []


@router.get("/analysis/commodity-prices")
def get_commodity_prices(days: int = Query(default=30, le=90), db: Session = Depends(get_db)):
    try:
        rows = db.execute(text("""
            SELECT index_name, date, close_price, daily_return_pct
            FROM market_indices
            WHERE country_code = 'GLB'
              AND date >= CURRENT_DATE - :days * INTERVAL '1 day'
            ORDER BY index_name, date DESC
        """), {"days": days}).fetchall()
        result = {}
        for r in rows:
            name = r[0]
            if name not in result:
                result[name] = []
            result[name].append({
                "date": r[1].isoformat() if r[1] else None,
                "price": float(r[2]) if r[2] else None,
                "change_pct": float(r[3]) if r[3] else None,
            })
        return result
    except Exception as e:
        logger.error(f"Commodity prices error: {e}")
        return {}

"""Extract policy signals from news articles and populate the policies table."""

import re
import logging
from datetime import datetime, timezone
from collections import defaultdict

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import get_db

logger = logging.getLogger(__name__)

POLICY_KEYWORDS = {
    "legislation": [
        "bill", "law", "legislation", "statute", "amendment", "act",
        "parliamentary", "congress", "passed", "enacted", "ratified",
    ],
    "executive_order": [
        "executive order", "decree", "presidential", "directive",
        "proclamation", "mandate", "edict",
    ],
    "sanction": [
        "sanction", "embargo", "restriction", "blacklist", "asset freeze",
        "export control", "trade ban", "penalty", "punitive",
    ],
    "trade_agreement": [
        "trade agreement", "trade deal", "free trade", "tariff",
        "trade pact", "trade war", "customs", "import duty", "export",
        "trade policy", "protectionism", "trade barrier",
    ],
    "regulation": [
        "regulation", "regulatory", "compliance", "enforcement",
        "oversight", "deregulation", "licensing", "audit", "reform",
    ],
    "treaty": [
        "treaty", "accord", "pact", "agreement", "convention",
        "protocol", "alliance", "ceasefire", "armistice", "peace deal",
    ],
    "diplomatic": [
        "diplomatic", "diplomacy", "ambassador", "envoy", "summit",
        "bilateral", "multilateral", "negotiations", "talks",
        "recognition", "consulate", "embassy",
    ],
    "defense": [
        "defense policy", "military spending", "arms deal",
        "security pact", "defense agreement", "nuclear",
        "weapons", "military aid", "defense budget",
    ],
}

SECTOR_KEYWORDS = {
    "finance": ["bank", "financial", "monetary", "currency", "interest rate", "central bank", "fiscal"],
    "technology": ["technology", "tech", "ai", "artificial intelligence", "cyber", "digital", "semiconductor"],
    "energy": ["energy", "oil", "gas", "renewable", "solar", "wind", "nuclear", "petroleum", "lng"],
    "healthcare": ["health", "medical", "pharmaceutical", "vaccine", "pandemic", "drug"],
    "defense": ["military", "defense", "weapon", "arms", "army", "navy", "air force"],
    "trade": ["trade", "export", "import", "tariff", "customs", "commerce"],
    "agriculture": ["agriculture", "food", "farming", "crop", "grain", "livestock"],
    "environment": ["climate", "environment", "carbon", "emission", "pollution", "green"],
}

STATUS_PATTERNS = [
    (r"\b(passed|enacted|signed|ratified|approved|adopted)\b", "enacted"),
    (r"\b(proposed|introduced|drafted|submitted|tabled)\b", "proposed"),
    (r"\b(effective|entered into force|implemented|enforced)\b", "effective"),
    (r"\b(repealed|revoked|withdrawn|overturned|struck down)\b", "repealed"),
    (r"\b(expired|lapsed|sunset)\b", "expired"),
    (r"\b(suspended|paused|halted|frozen)\b", "suspended"),
]


def _classify_policy_type(title: str, content: str) -> str:
    combined = (title + " " + (content or "")).lower()
    scores = {}
    for ptype, keywords in POLICY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in combined)
        if score > 0:
            scores[ptype] = score
    if not scores:
        return "regulation"
    return max(scores, key=scores.get)


def _extract_sectors(title: str, content: str) -> list:
    combined = (title + " " + (content or "")).lower()
    found = []
    for sector, keywords in SECTOR_KEYWORDS.items():
        if any(kw in combined for kw in keywords):
            found.append(sector)
    return found[:5]


def _extract_status(title: str, content: str) -> str:
    combined = (title + " " + (content or "")).lower()
    for pattern, status in STATUS_PATTERNS:
        if re.search(pattern, combined):
            return status
    return "proposed"


def _extract_issuing_body(title: str, content: str) -> str | None:
    combined = (title + " " + (content or ""))
    bodies = [
        "European Union", "United Nations", "NATO", "ASEAN",
        "African Union", "G7", "G20", "IMF", "World Bank",
        "WTO", "OPEC", "Federal Reserve", "European Central Bank",
        "Bank of England", "Congress", "Parliament", "Senate",
        "House of Representatives", "Supreme Court",
        "European Commission", "Security Council",
    ]
    for body in bodies:
        if body.lower() in combined.lower():
            return body
    return None


def populate_policies(db: Session | None = None):
    """Extract policy signals from news articles and upsert into policies table."""
    own_session = db is None
    if own_session:
        db = next(get_db())

    try:
        existing_urls = set()
        rows = db.execute(text(
            "SELECT policy_text_url FROM policies WHERE policy_text_url IS NOT NULL"
        )).fetchall()
        for r in rows:
            existing_urls.add(r[0])

        articles = db.execute(text("""
            SELECT id, title, content, summary, country_codes, primary_country,
                   source_url, published_at, event_type, pressure_tags
            FROM news_articles
            WHERE event_type IN ('policy', 'diplomatic', 'cooperation')
              AND processed = true
              AND source_url IS NOT NULL
            ORDER BY published_at DESC
        """)).fetchall()

        logger.info("Processing %d policy-relevant articles", len(articles))

        created = 0
        skipped = 0

        for art in articles:
            art_id, title, content, summary, country_codes, primary_country, \
                source_url, published_at, event_type, pressure_tags = art

            if source_url in existing_urls:
                skipped += 1
                continue

            text_body = content or summary or ""
            policy_type = _classify_policy_type(title, text_body)
            sectors = _extract_sectors(title, text_body)
            status = _extract_status(title, text_body)
            issuing_body = _extract_issuing_body(title, text_body)
            issuing_country = primary_country

            affected_countries = []
            if country_codes:
                if isinstance(country_codes, list):
                    affected_countries = [c for c in country_codes if c != primary_country]
                elif isinstance(country_codes, str):
                    try:
                        import json
                        codes = json.loads(country_codes)
                        affected_countries = [c for c in codes if c != primary_country]
                    except (json.JSONDecodeError, TypeError):
                        pass

            import json as _json
            db.execute(text("""
                INSERT INTO policies (policy_type, issuing_country, issuing_body, status,
                                     effective_date, affected_countries, affected_sectors,
                                     policy_text_url, title, description, source_article_id)
                VALUES (:ptype, :cc, :body, :status, :edate,
                        CAST(:affected_cc AS json), CAST(:sectors AS json),
                        :url, :title, :desc, :art_id)
                ON CONFLICT DO NOTHING
            """), {
                "ptype": policy_type,
                "cc": issuing_country,
                "body": issuing_body,
                "status": status,
                "edate": published_at,
                "affected_cc": _json.dumps(affected_countries) if affected_countries else "[]",
                "sectors": _json.dumps(sectors) if sectors else "[]",
                "url": source_url,
                "title": title[:500],
                "desc": (summary or title)[:1000],
                "art_id": art_id,
            })

            existing_urls.add(source_url)
            created += 1

            if created % 100 == 0:
                db.commit()

        db.commit()
        logger.info("Policies: created=%d, skipped=%d", created, skipped)
        return {"created": created, "skipped": skipped, "total_articles": len(articles)}

    except Exception as e:
        db.rollback()
        logger.error("Policy extraction failed: %s", e)
        raise
    finally:
        if own_session:
            db.close()

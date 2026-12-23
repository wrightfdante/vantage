"""
ReliefWeb humanitarian report ingestion via RSS feed.
The ReliefWeb API v2 requires an approved appname, so we use their
public RSS feed which provides the latest reports without authentication.
"""
import logging
from datetime import datetime, timezone

import feedparser
import httpx
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.news import NewsArticle

logger = logging.getLogger("vantage.reliefweb")

RELIEFWEB_RSS = "https://reliefweb.int/updates/rss.xml"


CONFLICT_KEYWORDS = {
    "conflict", "war", "fighting", "displacement", "armed", "military",
    "violence", "attack", "casualties", "killed", "bombing", "shelling",
}
DISASTER_KEYWORDS = {
    "earthquake", "flood", "cyclone", "hurricane", "typhoon", "tsunami",
    "drought", "famine", "volcano", "landslide", "wildfire",
}


def _classify_report(title: str, body: str) -> str:
    text = f"{title} {body}".lower()
    if any(kw in text for kw in CONFLICT_KEYWORDS):
        return "conflict"
    if any(kw in text for kw in DISASTER_KEYWORDS):
        return "natural_disaster"
    return "humanitarian"


def _score_severity(title: str, body: str) -> float:
    text = f"{title} {body}".lower()
    high = {"killed", "dead", "casualties", "massacre", "famine", "emergency",
            "crisis", "catastrophe", "epidemic", "devastation"}
    hits = sum(1 for w in high if w in text)
    return round(min(1.0, 0.3 + hits * 0.12), 3)


def _strip_html(text: str) -> str:
    import re
    clean = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", clean).strip()


async def fetch_reliefweb_reports() -> int:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        try:
            resp = await client.get(RELIEFWEB_RSS)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.error("ReliefWeb RSS fetch failed: %s", e)
            return 0

    parsed = feedparser.parse(resp.text)
    if not parsed.entries:
        logger.info("ReliefWeb RSS returned 0 entries")
        return 0

    db: Session = SessionLocal()
    count = 0

    try:
        for entry in parsed.entries:
            source_url = entry.get("link", "")
            if not source_url:
                continue

            existing = db.query(NewsArticle.id).filter(
                NewsArticle.source_url == source_url
            ).first()
            if existing:
                continue

            title = (entry.get("title") or "")[:500]
            content = ""
            if hasattr(entry, "summary"):
                content = _strip_html(entry.get("summary", ""))
            if not content:
                content = title

            published = None
            if hasattr(entry, "published_parsed") and entry.published_parsed:
                try:
                    published = datetime(
                        *entry.published_parsed[:6], tzinfo=timezone.utc
                    )
                except Exception:
                    pass

            event_type = _classify_report(title, content)
            severity = _score_severity(title, content)

            article = NewsArticle(
                source_feed="reliefweb_rss",
                source_name="ReliefWeb",
                source_url=source_url,
                title=title,
                content=content[:5000],
                summary=content[:500],
                published_at=published,
                language="en",
                categories=["humanitarian"],
                event_type=event_type,
                severity=severity,
                processed=False,
            )
            db.add(article)
            count += 1

        if count:
            db.commit()
            logger.info("ReliefWeb: stored %d new reports", count)

    except Exception as e:
        logger.error("ReliefWeb ingestion error: %s", e)
        db.rollback()
    finally:
        db.close()

    return count


async def run_reliefweb_ingestion():
    logger.info("Starting ReliefWeb ingestion")
    count = await fetch_reliefweb_reports()
    logger.info("ReliefWeb ingestion complete: %d reports", count)

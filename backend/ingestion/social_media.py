"""Social media ingestion for Vantage — pulls from public RSS feeds and APIs."""
import logging
from datetime import datetime, timedelta, timezone

import feedparser
import httpx
from backend.database import SessionLocal

logger = logging.getLogger("vantage.social_media")

REDDIT_FEEDS = [
    ("https://www.reddit.com/r/worldnews/top/.rss?t=day", "r/worldnews"),
    ("https://www.reddit.com/r/geopolitics/top/.rss?t=day", "r/geopolitics"),
    ("https://www.reddit.com/r/cybersecurity/top/.rss?t=day", "r/cybersecurity"),
    ("https://www.reddit.com/r/netsec/top/.rss?t=day", "r/netsec"),
    ("https://www.reddit.com/r/economics/top/.rss?t=day", "r/economics"),
    ("https://www.reddit.com/r/intelligence/top/.rss?t=day", "r/intelligence"),
]

YOUTUBE_FEEDS = [
    ("https://www.youtube.com/feeds/videos.xml?channel_id=UCNye-wNBqNL5ZzHSJj3l8Bg", "Al Jazeera"),
    ("https://www.youtube.com/feeds/videos.xml?channel_id=UC16niRr50-MSBwiO3YDb3RA", "BBC News"),
    ("https://www.youtube.com/feeds/videos.xml?channel_id=UCAql2DyGU2un1Ei2nMYsqOA", "Reuters"),
    ("https://www.youtube.com/feeds/videos.xml?channel_id=UCBi2mrWuNuyYy4gbM6fU18Q", "ABC News"),
    ("https://www.youtube.com/feeds/videos.xml?channel_id=UCupvZG-5ko_eiXAupbDfxWw", "CNN"),
    ("https://www.youtube.com/feeds/videos.xml?channel_id=UCeY0bbntWzzVIaj2z3QigXg", "NBC News"),
]

BLUESKY_KEYWORDS = [
    "cyber attack", "sanctions", "military", "geopolitical",
    "data breach", "ransomware", "conflict", "tariff",
    "intelligence", "defense", "NATO", "nuclear",
]

HEADERS = {"User-Agent": "Vantage-Platform/1.0"}


def _process_text(title: str, content: str = ""):
    """Run lightweight NLP on social media text to extract country codes and sentiment."""
    from backend.models.countries import Country

    db = SessionLocal()
    try:
        countries = {c.name.lower(): c.code for c in db.query(Country).all()}
    finally:
        db.close()

    text = f"{title} {content}".lower()
    found_codes = []
    primary = None

    for cname, ccode in countries.items():
        if cname in text:
            found_codes.append(ccode)
            if not primary:
                primary = ccode

    # Event type classification
    event_type = "unknown"
    type_keywords = {
        "conflict": ["war", "attack", "military", "strike", "bomb", "missile", "fighting", "troops"],
        "cyber_attack": ["cyber", "hack", "breach", "ransomware", "malware", "vulnerability", "exploit"],
        "economic_crisis": ["recession", "inflation", "crash", "default", "debt", "gdp"],
        "diplomatic": ["summit", "treaty", "agreement", "diplomat", "ambassador", "negotiat"],
        "policy": ["regulation", "law", "bill", "legislation", "sanction", "tariff", "ban"],
        "protest": ["protest", "demonstration", "riot", "unrest", "march"],
        "election": ["election", "vote", "ballot", "poll", "candidate"],
        "terrorism": ["terror", "extremis", "radical", "jihad"],
    }
    for etype, keywords in type_keywords.items():
        if any(kw in text for kw in keywords):
            event_type = etype
            break

    # Simple sentiment from keyword presence
    neg_words = ["crisis", "attack", "war", "death", "kill", "threat", "risk", "fail",
                 "crash", "collapse", "breach", "hack", "bomb", "conflict", "sanctions"]
    pos_words = ["peace", "agreement", "growth", "cooperation", "success", "deal",
                 "recover", "progress", "alliance", "reform", "invest"]
    neg_count = sum(1 for w in neg_words if w in text)
    pos_count = sum(1 for w in pos_words if w in text)
    total = neg_count + pos_count
    sentiment = (pos_count - neg_count) / max(total, 1)
    severity = min(1.0, neg_count * 0.15 + 0.3) if neg_count > 0 else 0.3

    return {
        "country_codes": found_codes[:5],
        "primary_country": primary,
        "event_type": event_type,
        "sentiment_score": round(sentiment, 3),
        "severity": round(severity, 3),
    }


async def ingest_reddit_feeds() -> int:
    db = SessionLocal()
    added = 0
    try:
        from backend.models.news import NewsArticle
        d2 = datetime.now(timezone.utc) - timedelta(days=2)

        for feed_url, feed_name in REDDIT_FEEDS:
            try:
                feed = feedparser.parse(feed_url)
                for entry in feed.entries[:20]:
                    title = entry.get("title", "").strip()
                    if not title:
                        continue

                    link = entry.get("link", "")
                    published = None
                    if hasattr(entry, "published_parsed") and entry.published_parsed:
                        published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                    elif hasattr(entry, "updated_parsed") and entry.updated_parsed:
                        published = datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)
                    else:
                        published = datetime.now(timezone.utc)

                    if published < d2:
                        continue

                    existing = db.query(NewsArticle).filter(
                        NewsArticle.source_url == link
                    ).first()
                    if existing:
                        continue

                    content = entry.get("summary", "")[:1000]
                    nlp = _process_text(title, content)

                    article = NewsArticle(
                        source_feed=f"reddit:{feed_name}",
                        source_name=f"Social: Reddit {feed_name}",
                        source_url=link,
                        title=title[:1000],
                        content=content,
                        published_at=published,
                        country_codes=nlp["country_codes"],
                        primary_country=nlp["primary_country"],
                        event_type=nlp["event_type"],
                        sentiment_score=nlp["sentiment_score"],
                        severity=nlp["severity"],
                        processed=True,
                    )
                    db.add(article)
                    added += 1

            except Exception as e:
                logger.warning(f"Reddit feed {feed_name} failed: {e}")

        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"Reddit ingestion error: {e}")
    finally:
        db.close()

    logger.info(f"Reddit ingestion: {added} articles added")
    return added


async def ingest_youtube_feeds() -> int:
    db = SessionLocal()
    added = 0
    try:
        from backend.models.news import NewsArticle
        d2 = datetime.now(timezone.utc) - timedelta(days=2)

        for feed_url, channel_name in YOUTUBE_FEEDS:
            try:
                feed = feedparser.parse(feed_url)
                for entry in feed.entries[:15]:
                    title = entry.get("title", "").strip()
                    if not title:
                        continue

                    link = entry.get("link", "")
                    published = None
                    if hasattr(entry, "published_parsed") and entry.published_parsed:
                        published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                    else:
                        published = datetime.now(timezone.utc)

                    if published < d2:
                        continue

                    existing = db.query(NewsArticle).filter(
                        NewsArticle.source_url == link
                    ).first()
                    if existing:
                        continue

                    content = entry.get("summary", "")[:1000]
                    nlp = _process_text(title, content)

                    article = NewsArticle(
                        source_feed=f"youtube:{channel_name}",
                        source_name=f"Social: YouTube {channel_name}",
                        source_url=link,
                        title=title[:1000],
                        content=content,
                        published_at=published,
                        country_codes=nlp["country_codes"],
                        primary_country=nlp["primary_country"],
                        event_type=nlp["event_type"],
                        sentiment_score=nlp["sentiment_score"],
                        severity=nlp["severity"],
                        processed=True,
                    )
                    db.add(article)
                    added += 1

            except Exception as e:
                logger.warning(f"YouTube feed {channel_name} failed: {e}")

        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"YouTube ingestion error: {e}")
    finally:
        db.close()

    logger.info(f"YouTube ingestion: {added} articles added")
    return added


async def ingest_bluesky_search() -> int:
    db = SessionLocal()
    added = 0
    try:
        from backend.models.news import NewsArticle
        d1 = datetime.now(timezone.utc) - timedelta(days=1)

        async with httpx.AsyncClient(timeout=30, headers=HEADERS) as client:
            for keyword in BLUESKY_KEYWORDS[:6]:
                try:
                    resp = await client.get(
                        "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts",
                        params={"q": keyword, "limit": 10, "sort": "latest"},
                    )
                    if resp.status_code != 200:
                        continue

                    posts = resp.json().get("posts", [])
                    for post in posts:
                        record = post.get("record", {})
                        text = record.get("text", "").strip()
                        if not text or len(text) < 20:
                            continue

                        created_at_str = record.get("createdAt", "")
                        try:
                            created_at = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
                        except (ValueError, TypeError):
                            created_at = datetime.now(timezone.utc)

                        if created_at < d1:
                            continue

                        author = post.get("author", {})
                        handle = author.get("handle", "unknown")
                        uri = post.get("uri", "")
                        post_url = f"https://bsky.app/profile/{handle}/post/{uri.split('/')[-1]}" if uri else ""

                        existing = db.query(NewsArticle).filter(
                            NewsArticle.source_url == post_url
                        ).first()
                        if existing:
                            continue

                        nlp = _process_text(text)

                        article = NewsArticle(
                            source_feed=f"bluesky:{keyword}",
                            source_name=f"Social: Bluesky @{handle}",
                            source_url=post_url,
                            title=text[:200],
                            content=text,
                            published_at=created_at,
                            country_codes=nlp["country_codes"],
                            primary_country=nlp["primary_country"],
                            event_type=nlp["event_type"],
                            sentiment_score=nlp["sentiment_score"],
                            severity=nlp["severity"],
                            processed=True,
                        )
                        db.add(article)
                        added += 1

                except Exception as e:
                    logger.warning(f"Bluesky search '{keyword}' failed: {e}")

        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"Bluesky ingestion error: {e}")
    finally:
        db.close()

    logger.info(f"Bluesky ingestion: {added} posts added")
    return added


async def run_social_media_ingestion() -> dict:
    logger.info("Starting social media ingestion")
    results = {}

    try:
        results["reddit"] = await ingest_reddit_feeds()
    except Exception as e:
        logger.error(f"Reddit ingestion failed: {e}")
        results["reddit"] = 0

    try:
        results["youtube"] = await ingest_youtube_feeds()
    except Exception as e:
        logger.error(f"YouTube ingestion failed: {e}")
        results["youtube"] = 0

    try:
        results["bluesky"] = await ingest_bluesky_search()
    except Exception as e:
        logger.error(f"Bluesky ingestion failed: {e}")
        results["bluesky"] = 0

    total = sum(results.values())
    logger.info(f"Social media ingestion complete: {total} total ({results})")
    return results

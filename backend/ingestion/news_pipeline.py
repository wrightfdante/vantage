"""
Vantage News/RSS NLP Ingestion Pipeline

Fetches articles from open RSS feeds, runs spaCy NER, classifies events,
scores sentiment/severity, generates embeddings, and clusters related stories.
No API keys required for the base feed set.
"""

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

import feedparser
import httpx
import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy.orm import Session

from sqlalchemy import func as sa_func

from backend.database import SessionLocal
from backend.models.entities import Entity
from backend.models.news import NewsArticle, NewsCluster, NewsClusterArticle
from config import settings

logger = logging.getLogger("vantage.news")

# ---------------------------------------------------------------------------
# Lazy-loaded singletons for heavy models
# ---------------------------------------------------------------------------

_nlp = None
_embedder = None


def _get_nlp():
    global _nlp
    if _nlp is None:
        import spacy
        _nlp = spacy.load(settings.spacy_model)
        logger.info(f"Loaded spaCy model: {settings.spacy_model}")
    return _nlp


def _get_embedder():
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(settings.embedding_model)
        logger.info(f"Loaded embedding model: {settings.embedding_model}")
    return _embedder


# ---------------------------------------------------------------------------
# Feed sources — all open, no authentication required
# ---------------------------------------------------------------------------

FEEDS = [
    # === Major wire services / world news ===
    {"url": "https://feeds.bbci.co.uk/news/world/rss.xml", "name": "BBC World", "category": "general"},
    {"url": "https://feeds.bbci.co.uk/news/world/europe/rss.xml", "name": "BBC Europe", "category": "general"},
    {"url": "https://feeds.bbci.co.uk/news/world/middle_east/rss.xml", "name": "BBC Middle East", "category": "general"},
    {"url": "https://feeds.bbci.co.uk/news/world/asia/rss.xml", "name": "BBC Asia", "category": "general"},
    {"url": "https://feeds.bbci.co.uk/news/world/africa/rss.xml", "name": "BBC Africa", "category": "general"},
    {"url": "https://feeds.bbci.co.uk/news/world/latin_america/rss.xml", "name": "BBC Latin America", "category": "general"},
    {"url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml", "name": "NYT World", "category": "general"},
    {"url": "https://rss.nytimes.com/services/xml/rss/nyt/Politics.xml", "name": "NYT Politics", "category": "general"},
    {"url": "https://www.aljazeera.com/xml/rss/all.xml", "name": "Al Jazeera", "category": "general"},
    {"url": "https://rss.dw.com/xml/rss-en-world", "name": "DW World", "category": "general"},
    {"url": "https://rss.dw.com/xml/rss-en-eu", "name": "DW Europe", "category": "general"},
    {"url": "https://rss.dw.com/xml/rss-en-asia", "name": "DW Asia", "category": "general"},
    {"url": "https://www.france24.com/en/rss", "name": "France24", "category": "general"},
    {"url": "https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRFZxYUdjU0FtVnVHZ0pWVXlnQVAB", "name": "Google News World", "category": "general"},
    {"url": "https://www.theguardian.com/world/rss", "name": "Guardian World", "category": "general"},
    {"url": "https://feeds.washingtonpost.com/rss/world", "name": "Washington Post", "category": "general"},
    {"url": "https://www.jpost.com/rss/rssfeedsfrontpage.aspx", "name": "Jerusalem Post", "category": "general"},
    {"url": "https://tass.com/rss/v2.xml", "name": "TASS", "category": "general"},
    {"url": "https://www.scmp.com/rss/91/feed", "name": "South China Morning Post", "category": "general"},
    {"url": "https://rsshub.app/apnews/topics/world-news", "name": "AP World", "category": "general"},
    {"url": "https://www.cbc.ca/webfeed/rss/rss-world", "name": "CBC World", "category": "general"},
    {"url": "https://www.euronews.com/rss?level=theme&name=news", "name": "Euronews", "category": "general"},
    {"url": "https://rss.cnn.com/rss/edition_world.rss", "name": "CNN World", "category": "general"},
    {"url": "https://rss.cnn.com/rss/edition_meast.rss", "name": "CNN Middle East", "category": "general"},
    {"url": "https://rss.cnn.com/rss/edition_asia.rss", "name": "CNN Asia", "category": "general"},
    {"url": "https://www.rt.com/rss/news/", "name": "RT News", "category": "general"},
    {"url": "https://www.globaltimes.cn/rss/outbrain.xml", "name": "Global Times", "category": "general"},
    {"url": "https://www.aa.com.tr/en/rss/default?cat=world", "name": "Anadolu Agency", "category": "general"},
    {"url": "https://www.middleeasteye.net/rss", "name": "Middle East Eye", "category": "general"},
    {"url": "https://www.haaretz.com/cmlink/1.4475750", "name": "Haaretz", "category": "general"},
    # === Defense / conflict focused ===
    {"url": "https://www.defensenews.com/arc/outboundfeeds/rss/", "name": "Defense News", "category": "conflict"},
    {"url": "https://www.thedefensepost.com/feed/", "name": "Defense Post", "category": "conflict"},
    {"url": "https://www.militarytimes.com/arc/outboundfeeds/rss/", "name": "Military Times", "category": "conflict"},
    {"url": "https://www.navalnews.com/feed/", "name": "Naval News", "category": "conflict"},
    {"url": "https://www.airforcetimes.com/arc/outboundfeeds/rss/", "name": "Air Force Times", "category": "conflict"},
    {"url": "https://www.marinecorpstimes.com/arc/outboundfeeds/rss/", "name": "Marine Corps Times", "category": "conflict"},
    {"url": "https://breakingdefense.com/feed/", "name": "Breaking Defense", "category": "conflict"},
    {"url": "https://warontherocks.com/feed/", "name": "War on the Rocks", "category": "conflict"},
    # === Humanitarian ===
    {"url": "https://reliefweb.int/updates/rss.xml", "name": "ReliefWeb", "category": "humanitarian"},
    {"url": "https://news.un.org/en/rss.xml", "name": "UN News", "category": "humanitarian"},
    # === Cyber / tech ===
    {"url": "https://feeds.feedburner.com/TheHackersNews", "name": "Hacker News", "category": "cyber"},
    {"url": "https://www.bleepingcomputer.com/feed/", "name": "BleepingComputer", "category": "cyber"},
    {"url": "https://krebsonsecurity.com/feed/", "name": "Krebs", "category": "cyber"},
    {"url": "https://www.darkreading.com/rss.xml", "name": "Dark Reading", "category": "cyber"},
    {"url": "https://www.securityweek.com/feed", "name": "SecurityWeek", "category": "cyber"},
    {"url": "https://www.cyberscoop.com/feed/", "name": "CyberScoop", "category": "cyber"},
    {"url": "https://www.infosecurity-magazine.com/rss/news/", "name": "Infosecurity Mag", "category": "cyber"},
    {"url": "https://www.csoonline.com/feed/", "name": "CSO Online", "category": "cyber"},
    {"url": "https://grahamcluley.com/feed/", "name": "Graham Cluley", "category": "cyber"},
    {"url": "https://therecord.media/feed", "name": "The Record", "category": "cyber"},
    {"url": "https://www.cisa.gov/news.xml", "name": "CISA News", "category": "cyber"},
    # === Finance / markets ===
    {"url": "https://feeds.bloomberg.com/markets/news.rss", "name": "Bloomberg", "category": "finance"},
    {"url": "https://www.ft.com/rss/home/uk", "name": "FT", "category": "finance"},
    {"url": "https://www.cnbc.com/id/100727362/device/rss/rss.html", "name": "CNBC World", "category": "finance"},
    {"url": "https://www.economist.com/international/rss.xml", "name": "Economist", "category": "finance"},
    {"url": "https://www.economist.com/finance-and-economics/rss.xml", "name": "Economist Finance", "category": "finance"},
    {"url": "https://feeds.marketwatch.com/marketwatch/topstories/", "name": "MarketWatch", "category": "finance"},
    # === Additional world news ===
    {"url": "https://www.independent.co.uk/news/world/rss", "name": "Independent World", "category": "general"},
    {"url": "https://feeds.skynews.com/feeds/rss/world.xml", "name": "Sky News World", "category": "general"},
    {"url": "https://www.abc.net.au/news/feed/51120/rss.xml", "name": "ABC Australia", "category": "general"},
    {"url": "https://timesofindia.indiatimes.com/rssfeeds/296589292.cms", "name": "Times of India", "category": "general"},
    {"url": "https://www3.nhk.or.jp/rss/news/cat0.xml", "name": "NHK World", "category": "general"},
    {"url": "https://www.irishtimes.com/cmlink/news-1.1319192", "name": "Irish Times World", "category": "general"},
    # === Regional / area-specific ===
    {"url": "https://www.africanews.com/feed/", "name": "Africanews", "category": "general"},
    {"url": "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml", "name": "CNA Asia", "category": "general"},
    {"url": "https://www.themoscowtimes.com/rss/news", "name": "Moscow Times", "category": "general"},
    {"url": "https://english.aawsat.com/feed", "name": "Asharq Al-Awsat", "category": "general"},
    {"url": "https://www.bangkokpost.com/rss/data/topstories.xml", "name": "Bangkok Post", "category": "general"},
    {"url": "https://www.japantimes.co.jp/feed/", "name": "Japan Times", "category": "general"},
    {"url": "https://www.timesofisrael.com/feed/", "name": "Times of Israel", "category": "general"},
    {"url": "https://english.alaraby.co.uk/rss", "name": "New Arab", "category": "general"},
    {"url": "https://www.voanews.com/api/z-oqteivm_q", "name": "VOA News", "category": "general"},
    {"url": "https://www.rfi.fr/en/rss", "name": "RFI English", "category": "general"},
    {"url": "https://thediplomat.com/feed/", "name": "The Diplomat", "category": "general"},
    {"url": "https://www.dawn.com/feed", "name": "Dawn", "category": "general"},
    {"url": "https://www.thehindu.com/news/international/feeder/default.rss", "name": "The Hindu", "category": "general"},
    {"url": "https://www.nation.africa/rss", "name": "Nation Africa", "category": "general"},
    {"url": "https://en.mercopress.com/rss", "name": "MercoPress", "category": "general"},
    {"url": "https://www.koreaherald.com/rss", "name": "Korea Herald", "category": "general"},
    {"url": "https://www.straitstimes.com/news/world/rss.xml", "name": "Straits Times", "category": "general"},
    {"url": "https://globalnews.ca/feed/", "name": "Global News", "category": "general"},
    # === Policy / think tanks ===
    {"url": "https://www.brookings.edu/feed/", "name": "Brookings", "category": "policy"},
    {"url": "https://carnegieendowment.org/rss/solr/?lang=en", "name": "Carnegie", "category": "policy"},
    {"url": "https://www.iiss.org/en/rss", "name": "IISS", "category": "policy"},
    {"url": "https://www.crisisgroup.org/rss.xml", "name": "Crisis Group", "category": "policy"},
    {"url": "https://www.foreignaffairs.com/rss.xml", "name": "Foreign Affairs", "category": "policy"},
    {"url": "https://www.sipri.org/rss.xml", "name": "SIPRI", "category": "policy"},
    # === Google News topic feeds (high volume) ===
    {"url": "https://news.google.com/rss/topics/CAAqIQgKIhtDQkFTRGdvSUwyMHZNREU0ZERFU0FtVnVLQUFQAQ", "name": "Google News Conflict", "category": "conflict"},
    {"url": "https://news.google.com/rss/search?q=economy+geopolitics&hl=en-US&gl=US&ceid=US:en", "name": "Google News Economy", "category": "finance"},
    {"url": "https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx1YlY4U0FtVnVHZ0pWVXlnQVAB", "name": "Google News Science", "category": "general"},
]

# Continuous Google News search queries — run periodically to pull trending geopolitical articles
GOOGLE_NEWS_QUERIES = [
    "war conflict military", "sanctions geopolitical", "terrorism attack",
    "cyberattack hacking", "election interference", "coup political crisis",
    "refugee migration crisis", "trade war tariffs", "nuclear weapons",
    "climate crisis", "economic recession", "debt crisis",
    "China Taiwan", "Russia Ukraine", "Israel Palestine", "Iran nuclear",
    "NATO alliance", "BRICS summit", "UN Security Council",
    "North Korea missile", "India Pakistan", "Syria conflict",
    "Yemen war", "Sudan civil war", "Myanmar coup",
    "South China Sea", "Arctic geopolitics", "Africa Sahel security",
    "ransomware critical infrastructure", "supply chain crisis",
    "oil price OPEC", "inflation central bank", "sovereign debt",
    "protest demonstration government", "diplomatic expulsion",
    "arms deal weapons", "intelligence espionage spy",
    "border dispute territory", "ceasefire peace talks",
    "humanitarian aid crisis", "food security famine",
    "Latin America politics", "Africa coup military", "Gulf states diplomacy",
    "Central Asia geopolitics", "Pacific islands security", "Balkans tensions",
    "Venezuela Colombia crisis", "Ethiopia conflict", "Congo DRC war",
    "Bangladesh political", "Turkey foreign policy", "Egypt political",
]

# ---------------------------------------------------------------------------
# Country-name-to-ISO3 mapping (covers all 87 seeded countries + variants)
# ---------------------------------------------------------------------------

COUNTRY_NAME_MAP: dict[str, str] = {
    # North America
    "United States": "USA", "US": "USA", "USA": "USA", "America": "USA", "U.S.": "USA",
    "U.S.A.": "USA", "the United States": "USA",
    "Canada": "CAN",
    "Mexico": "MEX",
    # South America
    "Brazil": "BRA",
    "Argentina": "ARG",
    "Colombia": "COL",
    "Venezuela": "VEN",
    "Peru": "PER",
    "Chile": "CHL",
    "Costa Rica": "CRI",
    "Cuba": "CUB",
    # Europe — Western
    "United Kingdom": "GBR", "UK": "GBR", "Britain": "GBR", "Great Britain": "GBR", "England": "GBR",
    "France": "FRA",
    "Germany": "DEU",
    "Netherlands": "NLD", "Holland": "NLD", "the Netherlands": "NLD",
    "Belgium": "BEL",
    "Switzerland": "CHE",
    "Austria": "AUT",
    "Ireland": "IRL",
    # Europe — Southern
    "Spain": "ESP",
    "Italy": "ITA",
    "Greece": "GRC",
    "Portugal": "PRT",
    # Europe — Northern
    "Sweden": "SWE",
    "Norway": "NOR",
    "Finland": "FIN",
    "Denmark": "DNK",
    "Estonia": "EST",
    "Latvia": "LVA",
    "Lithuania": "LTU",
    # Europe — Eastern
    "Russia": "RUS", "Russian Federation": "RUS",
    "Ukraine": "UKR",
    "Poland": "POL",
    "Romania": "ROU",
    "Bulgaria": "BGR",
    "Hungary": "HUN",
    "Moldova": "MDA",
    "Belarus": "BLR",
    "Georgia": "GEO",
    # East Asia
    "China": "CHN", "People's Republic of China": "CHN", "PRC": "CHN",
    "Japan": "JPN",
    "South Korea": "KOR", "Republic of Korea": "KOR", "Korea": "KOR",
    "North Korea": "PRK", "DPRK": "PRK",
    "Taiwan": "TWN",
    "Hong Kong": "HKG",
    # South / Central Asia
    "India": "IND",
    "Pakistan": "PAK",
    "Afghanistan": "AFG",
    "Kazakhstan": "KAZ",
    "Uzbekistan": "UZB",
    "Iran": "IRN",
    # Southeast Asia
    "Vietnam": "VNM", "Viet Nam": "VNM",
    "Thailand": "THA",
    "Myanmar": "MMR", "Burma": "MMR",
    "Malaysia": "MYS",
    "Indonesia": "IDN",
    "Philippines": "PHL",
    "Singapore": "SGP",
    # Middle East
    "Israel": "ISR",
    "Palestine": "PSE", "Palestinian Territories": "PSE", "Gaza": "PSE", "West Bank": "PSE",
    "Turkey": "TUR", "Turkiye": "TUR",
    "Saudi Arabia": "SAU",
    "United Arab Emirates": "ARE", "UAE": "ARE",
    "Qatar": "QAT",
    "Kuwait": "KWT",
    "Jordan": "JOR",
    "Lebanon": "LBN",
    "Syria": "SYR",
    "Iraq": "IRQ",
    "Yemen": "YEM",
    # Africa
    "Egypt": "EGY",
    "South Africa": "ZAF",
    "Nigeria": "NGA",
    "Ethiopia": "ETH",
    "Kenya": "KEN",
    "Sudan": "SDN",
    "Libya": "LBY",
    "Morocco": "MAR",
    "Algeria": "DZA",
    "Somalia": "SOM",
    "DR Congo": "COD", "Democratic Republic of the Congo": "COD", "DRC": "COD", "Congo": "COD",
    "Mozambique": "MOZ",
    "Uganda": "UGA",
    "Tanzania": "TZA",
    "Tunisia": "TUN",
    # Expanded coverage
    "Mongolia": "MNG",
    "Nepal": "NPL",
    "Sri Lanka": "LKA",
    "Bangladesh": "BGD",
    "Cambodia": "KHM",
    "Laos": "LAO",
    "Kyrgyzstan": "KGZ",
    "Tajikistan": "TJK",
    "Turkmenistan": "TKM",
    "Azerbaijan": "AZE",
    "Armenia": "ARM",
    "Oman": "OMN",
    "Bahrain": "BHR",
    "Cyprus": "CYP",
    "Iceland": "ISL",
    "Luxembourg": "LUX",
    "Malta": "MLT",
    "Montenegro": "MNE",
    "Serbia": "SRB",
    "Bosnia": "BIH", "Bosnia and Herzegovina": "BIH",
    "Albania": "ALB",
    "North Macedonia": "MKD", "Macedonia": "MKD",
    "Slovakia": "SVK",
    "Slovenia": "SVN",
    "Croatia": "HRV",
    "Czech Republic": "CZE", "Czechia": "CZE",
    "Kosovo": "XKX",
    "Angola": "AGO",
    "Ghana": "GHA",
    "Senegal": "SEN",
    "Ivory Coast": "CIV", "Côte d'Ivoire": "CIV", "Cote d'Ivoire": "CIV",
    "Cameroon": "CMR",
    "Zimbabwe": "ZWE",
    "Zambia": "ZMB",
    "Malawi": "MWI",
    "Madagascar": "MDG",
    "Namibia": "NAM",
    "Botswana": "BWA",
    "Eswatini": "SWZ", "Swaziland": "SWZ",
    "Lesotho": "LSO",
    "Gabon": "GAB",
    "Central African Republic": "CAF", "CAR": "CAF",
    "Chad": "TCD",
    "South Sudan": "SSD",
    "Eritrea": "ERI",
    "Djibouti": "DJI",
    "Mauritania": "MRT",
    "Burkina Faso": "BFA",
    "Niger": "NER",
    "Mali": "MLI",
    "Guinea-Bissau": "GNB",
    "Guinea": "GIN",
    "Sierra Leone": "SLE",
    "Liberia": "LBR",
    "Togo": "TGO",
    "Benin": "BEN",
    "Rwanda": "RWA",
    "Burundi": "BDI",
    "Mauritius": "MUS",
    "Ecuador": "ECU",
    "Bolivia": "BOL",
    "Paraguay": "PRY",
    "Uruguay": "URY",
    "Guyana": "GUY",
    "Suriname": "SUR",
    "Panama": "PAN",
    "Honduras": "HND",
    "Guatemala": "GTM",
    "El Salvador": "SLV",
    "Nicaragua": "NIC",
    "Dominican Republic": "DOM",
    "Haiti": "HTI",
    "Jamaica": "JAM",
    "Trinidad and Tobago": "TTO", "Trinidad": "TTO",
    "Fiji": "FJI",
    "Papua New Guinea": "PNG",
    "Brunei": "BRN",
    "Bhutan": "BTN",
    "Maldives": "MDV",
    "Republic of Congo": "COG", "Congo-Brazzaville": "COG",
    "Cape Verde": "CPV",
}

# ---------------------------------------------------------------------------
# Event-type classification keywords
# ---------------------------------------------------------------------------

EVENT_TYPE_KEYWORDS: dict[str, list[str]] = {
    "conflict": [
        "war", "battle", "fighting", "airstrike", "air strike", "bombing",
        "shelling", "military operation", "offensive", "invasion", "casualties",
        "killed", "troops", "armed forces", "ceasefire", "frontline",
    ],
    "terrorism": [
        "terrorist", "terrorism", "extremist", "jihad", "suicide bomb",
        "car bomb", "militant attack", "hostage", "al-qaeda", "isis", "isil",
        "boko haram", "al-shabaab",
    ],
    "protest": [
        "protest", "demonstration", "rally", "riot", "unrest", "uprising",
        "strike action", "civil disobedience", "tear gas", "crackdown",
        "opposition march",
    ],
    "election": [
        "election", "vote", "ballot", "referendum", "polling", "presidential race",
        "parliamentary", "inauguration", "electoral",
    ],
    "diplomatic": [
        "summit", "treaty", "accord", "bilateral", "multilateral", "embassy",
        "diplomat", "foreign minister", "state visit", "negotiations",
        "peace talks", "united nations", "g7", "g20", "nato",
    ],
    "cooperation": [
        "agreement", "cooperation", "partnership", "alliance", "joint",
        "trade deal", "aid package", "humanitarian aid", "pact",
    ],
    "economic_crisis": [
        "recession", "inflation", "currency crisis", "default", "debt crisis",
        "bank collapse", "market crash", "economic collapse", "austerity",
        "hyperinflation", "stagflation",
    ],
    "cyber_attack": [
        "cyber attack", "cyberattack", "hack", "data breach", "ransomware",
        "malware", "phishing", "ddos", "zero-day", "zero day", "vulnerability",
        "exploit", "apt group", "advanced persistent threat",
    ],
    "policy": [
        "sanction", "tariff", "legislation", "regulation", "executive order",
        "law passed", "policy change", "reform", "ban", "embargo",
    ],
    "natural_disaster": [
        "earthquake", "tsunami", "hurricane", "typhoon", "cyclone", "flood",
        "wildfire", "drought", "volcano", "eruption", "landslide", "tornado",
    ],
}

# ---------------------------------------------------------------------------
# Sentiment word lists
# ---------------------------------------------------------------------------

POSITIVE_WORDS = {
    "agreement", "peace", "cooperation", "growth", "recovery", "progress",
    "stability", "alliance", "aid", "support", "partnership", "ceasefire",
    "prosperity", "breakthrough", "reform", "democratic", "humanitarian",
    "resilient", "reconciliation", "resolution", "accord", "constructive",
    "positive", "improved", "gains", "boost", "success", "united", "freed",
    "liberated", "victory", "hope", "optimism", "innovation", "investment",
    "defended", "protected", "restored", "rebuilt", "negotiated", "agreed",
    "calm", "stable", "thriving", "elected", "peaceful", "cooperative",
    "strengthened", "secured", "advancing", "milestone",
}

NEGATIVE_WORDS = {
    "killed", "dead", "attack", "war", "conflict", "crisis", "threat",
    "terrorism", "bomb", "explosion", "casualties", "violence", "destruction",
    "sanctions", "collapse", "protest", "riot", "unrest", "instability",
    "corruption", "fraud", "detained", "arrested", "torture", "repression",
    "famine", "drought", "epidemic", "pandemic", "displacement", "refugees",
    "hostile", "aggressive", "violated", "breach", "hack", "ransomware",
    "failed", "failure", "recession", "inflation", "poverty", "shortage",
    "strike", "blockade", "escalation", "extremist", "militant", "siege",
    "wounded", "shelling", "invasion", "devastation",
}

# Severity-boosting keywords
HIGH_SEVERITY_WORDS = {
    "killed", "dead", "casualties", "massacre", "genocide", "war",
    "invasion", "nuclear", "catastrophe", "emergency", "crisis",
    "devastation", "collapse", "terrorism", "hostage", "epidemic",
    "pandemic", "famine", "assassination",
}
LOW_SEVERITY_WORDS = {
    "talks", "meeting", "conference", "agreement", "cooperation",
    "proposal", "review", "discussion", "dialogue", "consultation",
}

# Category keywords
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "conflict": ["war", "battle", "military", "combat", "troops", "airstrike", "fighting", "killed", "casualties"],
    "economy": ["gdp", "inflation", "recession", "trade", "market", "economic", "finance", "bank", "currency", "debt"],
    "cyber": ["cyber", "hack", "breach", "malware", "ransomware", "vulnerability", "exploit", "phishing", "apt"],
    "diplomacy": ["diplomat", "embassy", "treaty", "summit", "bilateral", "foreign minister", "un ", "nato"],
    "policy": ["sanction", "legislation", "regulation", "executive order", "reform", "policy", "tariff", "law"],
    "terrorism": ["terrorist", "terrorism", "extremist", "militant", "bomb", "hostage", "jihad"],
    "humanitarian": ["refugee", "aid", "humanitarian", "famine", "displacement", "crisis", "drought"],
    "environment": ["climate", "earthquake", "flood", "wildfire", "hurricane", "typhoon", "volcano", "tsunami"],
}


# ---------------------------------------------------------------------------
# Main ingestion entry point
# ---------------------------------------------------------------------------

async def run_news_ingestion():
    """Fetch all RSS feeds, store new articles, then run NLP processing."""
    logger.info("Starting news/RSS ingestion cycle")

    total_new = 0
    headers = {
        "User-Agent": "Vantage-Intel-Platform/0.1 (RSS aggregator)",
        "Accept": "application/rss+xml, application/xml, text/xml, */*",
    }

    async with httpx.AsyncClient(
        timeout=30, follow_redirects=True, headers=headers,
    ) as client:
        for feed_meta in FEEDS:
            try:
                new_count = await _fetch_feed(client, feed_meta)
                total_new += new_count
            except Exception as e:
                logger.error(f"Feed '{feed_meta['name']}' failed: {e}")
                continue

    logger.info(f"RSS ingestion: {total_new} new articles stored")
    logger.info("News ingestion cycle complete")


async def run_news_nlp(max_articles: int = 1000):
    """Run NLP processing, clustering, and embeddings on unprocessed articles.

    Caps processing per run so the event loop stays responsive.
    The scheduled job catches up with remaining articles over time.
    """
    processed = await asyncio.to_thread(process_unprocessed_articles, 100, max_articles)
    logger.info(f"NLP processing complete: {processed} articles enriched")
    await asyncio.to_thread(cluster_articles)
    await asyncio.to_thread(generate_article_embeddings)
    logger.info("News NLP pipeline complete")


async def run_google_news_continuous():
    """Fetch recent articles from Google News search for all geopolitical queries.

    Runs every hour. Each query pulls the latest Google News RSS results (last 24h).
    Much higher volume than RSS feeds alone — ~40 queries × ~20-80 results each.
    """
    from urllib.parse import quote

    logger.info("Starting Google News continuous ingestion")
    total_new = 0
    total_queries = 0

    async with httpx.AsyncClient(
        timeout=30, follow_redirects=True,
        headers={"User-Agent": "Vantage-Intel-Platform/0.1"},
    ) as client:
        for query_text in GOOGLE_NEWS_QUERIES:
            q = quote(query_text)
            url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
            total_queries += 1

            try:
                resp = await client.get(url)
                if resp.status_code != 200:
                    await asyncio.sleep(1)
                    continue

                parsed = feedparser.parse(resp.text)
                if not parsed.entries:
                    await asyncio.sleep(0.5)
                    continue

                db: Session = SessionLocal()
                batch_new = 0
                try:
                    for entry in parsed.entries:
                        art_url = entry.get("link", "")
                        if not art_url:
                            continue

                        existing = db.query(NewsArticle.id).filter(
                            NewsArticle.source_url == art_url
                        ).first()
                        if existing:
                            continue

                        title = entry.get("title", "").strip()
                        if not title:
                            continue

                        content = ""
                        if hasattr(entry, "summary"):
                            content = _strip_html(entry.get("summary", ""))

                        published = None
                        if hasattr(entry, "published_parsed") and entry.published_parsed:
                            try:
                                published = datetime(
                                    *entry.published_parsed[:6], tzinfo=timezone.utc
                                )
                            except Exception:
                                pass

                        source_name = entry.get("source", {})
                        if isinstance(source_name, dict):
                            source_name = source_name.get("title", "Google News")
                        elif hasattr(source_name, "title"):
                            source_name = source_name.title
                        else:
                            source_name = "Google News"

                        category = "general"
                        ql = query_text.lower()
                        if any(w in ql for w in ("war", "conflict", "military", "weapon", "missile")):
                            category = "conflict"
                        elif any(w in ql for w in ("cyber", "ransomware", "hack")):
                            category = "cyber"
                        elif any(w in ql for w in ("economic", "trade", "debt", "oil", "inflation", "bank")):
                            category = "finance"
                        elif any(w in ql for w in ("refugee", "humanitarian", "famine", "food")):
                            category = "humanitarian"

                        article = NewsArticle(
                            source_feed="google_news_continuous",
                            source_name=str(source_name)[:100],
                            source_url=art_url,
                            title=title,
                            content=content or title,
                            summary=(content or title)[:500],
                            published_at=published,
                            language="en",
                            categories=[category],
                            processed=False,
                        )
                        db.add(article)
                        try:
                            db.flush()
                            batch_new += 1
                        except Exception:
                            db.rollback()
                            continue

                    if batch_new:
                        db.commit()
                    total_new += batch_new

                except Exception as e:
                    logger.error(f"Google News continuous DB error: {e}")
                    db.rollback()
                finally:
                    db.close()

                await asyncio.sleep(1)

            except Exception as e:
                logger.error(f"Google News continuous error for '{query_text}': {e}")
                await asyncio.sleep(1)

    logger.info(f"Google News continuous: {total_new} new articles from {total_queries} queries")


async def _fetch_feed(client: httpx.AsyncClient, feed_meta: dict) -> int:
    """Fetch and parse a single RSS feed, insert new articles."""
    url = feed_meta["url"]
    name = feed_meta["name"]
    category = feed_meta.get("category", "general")

    try:
        resp = await client.get(url)
        resp.raise_for_status()
    except httpx.HTTPError as e:
        logger.warning(f"HTTP error fetching {name}: {e}")
        return 0

    parsed = feedparser.parse(resp.text)
    if parsed.bozo and not parsed.entries:
        logger.warning(f"Feed parse error for {name}: {parsed.bozo_exception}")
        return 0

    db: Session = SessionLocal()
    new_count = 0

    try:
        for entry in parsed.entries:
            article_url = entry.get("link", "")
            if not article_url:
                continue

            # Dedup check
            existing = (
                db.query(NewsArticle.id)
                .filter(NewsArticle.source_url == article_url)
                .first()
            )
            if existing:
                continue

            # Extract content — prefer summary/description, fall back to title
            content = ""
            if hasattr(entry, "content") and entry.content:
                content = entry.content[0].get("value", "")
            elif hasattr(entry, "summary"):
                content = entry.get("summary", "")
            elif hasattr(entry, "description"):
                content = entry.get("description", "")

            # Strip HTML tags (basic)
            content = _strip_html(content)

            title = entry.get("title", "")
            summary = content[:500] if content else title[:500]

            # Parse published date
            published = None
            if hasattr(entry, "published_parsed") and entry.published_parsed:
                try:
                    published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                except Exception:
                    pass
            if published is None and hasattr(entry, "updated_parsed") and entry.updated_parsed:
                try:
                    published = datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)
                except Exception:
                    pass

            article = NewsArticle(
                source_feed=url,
                source_name=name,
                source_url=article_url,
                title=title,
                content=content,
                summary=summary,
                published_at=published,
                language="en",
                categories=[category],
                processed=False,
            )
            db.add(article)
            try:
                db.flush()
            except Exception:
                db.rollback()
                continue
            new_count += 1

        if new_count:
            db.commit()
            logger.info(f"{name}: {new_count} new articles")

    except Exception as e:
        logger.error(f"DB error for feed {name}: {e}")
        db.rollback()
    finally:
        db.close()

    return new_count


def _strip_html(text: str) -> str:
    """Remove HTML tags from a string (simple regex-free approach)."""
    import re
    clean = re.sub(r"<[^>]+>", " ", text)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


# ---------------------------------------------------------------------------
# NLP processing
# ---------------------------------------------------------------------------

def process_unprocessed_articles(batch_size: int = 100, max_total: int = 0) -> int:
    """Run NER, classification, sentiment on unprocessed articles."""
    import time
    db: Session = SessionLocal()
    nlp = _get_nlp()
    total_processed = 0

    try:
        while True:
            if max_total > 0 and total_processed >= max_total:
                logger.info(f"NLP cap reached ({max_total}), deferring rest to next cycle")
                break

            articles = (
                db.query(NewsArticle)
                .filter(NewsArticle.processed == False)  # noqa: E712
                .limit(batch_size)
                .all()
            )
            if not articles:
                break

            for article in articles:
                try:
                    _process_single_article(article, nlp, db)
                except Exception as e:
                    logger.error(f"Error processing article {article.id}: {e}")
                    article.processed = True

            db.commit()
            total_processed += len(articles)
            logger.info(f"NLP batch processed: {total_processed} articles so far")
            time.sleep(0.2)

    except Exception as e:
        logger.error(f"Batch processing error: {e}")
        db.rollback()
    finally:
        db.close()

    return total_processed


def _process_single_article(article: NewsArticle, nlp, db: Session) -> None:
    """Enrich a single article with NLP extractions."""
    combined_text = f"{article.title or ''} {article.content or ''}"
    if not combined_text.strip():
        article.processed = True
        return

    # --- NER ---
    doc = nlp(combined_text[:100000])  # cap to avoid OOM on huge text
    target_labels = {"GPE", "ORG", "PERSON", "EVENT", "NORP"}
    entities = []
    for ent in doc.ents:
        if ent.label_ in target_labels:
            entities.append({
                "text": ent.text,
                "label": ent.label_,
                "start": ent.start_char,
                "end": ent.end_char,
            })
    article.entities_extracted = entities

    # --- Country mapping ---
    gpe_entities = [e["text"] for e in entities if e["label"] == "GPE"]
    country_codes = []
    for gpe in gpe_entities:
        code = COUNTRY_NAME_MAP.get(gpe)
        if code and code not in country_codes:
            country_codes.append(code)
    article.country_codes = country_codes if country_codes else None
    article.primary_country = country_codes[0] if country_codes else None

    # --- Event type classification ---
    text_lower = combined_text.lower()
    article.event_type = _classify_event_type(text_lower)

    # --- Sentiment ---
    sentiment, magnitude = _compute_sentiment(text_lower)
    article.sentiment_score = sentiment
    article.magnitude = magnitude

    # --- Severity ---
    article.severity = _compute_severity(text_lower)

    # --- Relevance (simple heuristic: entity density + source weight) ---
    entity_count = len(entities)
    article.relevance_score = min(1.0, entity_count / 20.0 + 0.3)

    # --- Categories ---
    article.categories = _classify_categories(text_lower)

    # --- Pressure tags ---
    article.pressure_tags = _classify_pressures(text_lower)

    article.processed = True

    # --- Create Entity records from NER output ---
    _create_entities_from_article(article, db)


_label_embeddings: dict[str, np.ndarray] | None = None
_category_embeddings: dict[str, np.ndarray] | None = None
_pressure_embeddings: dict[str, np.ndarray] | None = None

EVENT_TYPE_DESCRIPTIONS: dict[str, str] = {
    "conflict": "armed military conflict between nations or groups, involving soldiers, airstrikes, bombardment, ground offensive, ceasefire violation, or battlefield casualties",
    "terrorism": "terrorist attack, suicide bombing, mass shooting by extremists, militant group hostage situation, or violent radicalized extremism targeting civilians",
    "protest": "mass street protest, civil demonstration, political rally, riot, labor strike, or organized opposition movement against government policies",
    "election": "national election, presidential vote, parliamentary ballot, referendum result, voter turnout, or inauguration of elected leader",
    "diplomatic": "diplomatic meeting between foreign leaders, summit, treaty signing, bilateral negotiations, ambassador appointment, or UN Security Council resolution",
    "cooperation": "international cooperation agreement, bilateral partnership, trade deal signed, foreign aid delivery, joint military exercise, or peacekeeping deployment",
    "economic_crisis": "financial recession, currency collapse, sovereign debt default, stock market crash, banking crisis, inflation surge, or economic sanctions impact",
    "cyber_attack": "computer hacking incident, ransomware attack on infrastructure, data breach exposing personal records, state-sponsored cyber espionage, or zero-day exploit",
    "policy": "new government legislation, regulatory reform, executive order, sanctions imposed, tariff policy change, or constitutional amendment",
    "natural_disaster": "earthquake destruction, tsunami wave, hurricane landfall, severe flooding, wildfire devastation, volcanic eruption, or tornado damage",
}

CATEGORY_DESCRIPTIONS: dict[str, str] = {
    "conflict": "armed military conflict, war between nations, battle casualties, ground offensive, bombardment of territory, or ceasefire agreement",
    "economy": "economic news about GDP growth, inflation rates, trade agreements, stock market performance, central bank interest rates, or business financial results",
    "cyber": "cybersecurity incident, computer hacking, ransomware, data breach, malware campaign, state-sponsored cyber operation, or software vulnerability disclosure",
    "diplomacy": "diplomatic relations between countries, foreign minister meetings, embassy activity, United Nations deliberations, NATO summit, or peace negotiations",
    "policy": "government policy change, new legislation passed, regulatory reform, sanctions package, tariff decision, or executive order signed by leader",
    "terrorism": "terrorist attack on civilians, extremist bombing, militant group violence, hostage crisis, or counterterrorism military operation",
    "humanitarian": "humanitarian crisis, refugee displacement, famine emergency, disaster relief aid, UN humanitarian response, or civilian casualties from conflict",
    "environment": "natural disaster impact, climate change effects, earthquake aftermath, flooding damage, wildfire response, or environmental policy agreement",
}

PRESSURE_DESCRIPTIONS: dict[str, str] = {
    "migration": "refugee crisis, mass displacement, border crossing surge, immigration influx, asylum seekers, migrant caravan, internally displaced persons, ethnic cleansing causing flight, humanitarian corridor, refugee camp overwhelmed",
    "fiscal": "sovereign debt crisis, government budget deficit, IMF bailout loan, austerity measures, bond yield spike, credit rating downgrade, currency devaluation, central bank emergency, public spending cuts, fiscal cliff",
    "conflict": "military escalation, troop mobilization, arms buildup, territorial incursion, missile strike, artillery bombardment, military offensive launched, combat casualties reported, ceasefire breakdown, declaration of war",
    "public_sentiment": "anti-government protest, mass demonstration, civil unrest, popular uprising, political dissent crackdown, labor strike action, social media backlash, public anger over corruption, riot police deployed, opposition movement growing",
    "trade": "trade war escalation, import tariff imposed, export ban enacted, economic sanctions tightened, trade embargo, supply chain disruption, retaliatory trade measures, WTO dispute, market access restricted, commercial boycott",
    "political_instability": "military coup attempt, government collapse, constitutional crisis, disputed election results, authoritarian power grab, political assassination, parliament dissolved, opposition leader arrested, regime change, failed state",
    "energy": "energy supply crisis, oil price shock, gas pipeline dispute, power grid failure, fuel shortage, OPEC production cut, renewable energy transition, nuclear plant shutdown, energy embargo, blackout affecting millions",
    "food_security": "food price surge, crop failure, famine warning, grain export ban, agricultural drought, food aid shortfall, starvation threat, harvest devastation, fertilizer shortage, food supply chain collapse",
    "health": "pandemic outbreak, epidemic spread, healthcare system overwhelmed, vaccine shortage, disease surge, hospital capacity crisis, quarantine lockdown, public health emergency declared, infectious disease outbreak, mortality spike",
    "information": "disinformation campaign, state propaganda operation, media censorship, social media manipulation, election interference, fake news targeting, foreign influence operation, journalist imprisonment, internet shutdown, information warfare",
}


def _get_label_embeddings() -> dict[str, np.ndarray]:
    global _label_embeddings
    if _label_embeddings is None:
        embedder = _get_embedder()
        _label_embeddings = {}
        for label, desc in EVENT_TYPE_DESCRIPTIONS.items():
            vec = embedder.encode(desc, show_progress_bar=False)
            _label_embeddings[label] = vec / (np.linalg.norm(vec) + 1e-10)
        logger.info("Cached %d event-type label embeddings", len(_label_embeddings))
    return _label_embeddings


def _get_category_embeddings() -> dict[str, np.ndarray]:
    global _category_embeddings
    if _category_embeddings is None:
        embedder = _get_embedder()
        _category_embeddings = {}
        for cat, desc in CATEGORY_DESCRIPTIONS.items():
            vec = embedder.encode(desc, show_progress_bar=False)
            _category_embeddings[cat] = vec / (np.linalg.norm(vec) + 1e-10)
        logger.info("Cached %d category label embeddings", len(_category_embeddings))
    return _category_embeddings


def _get_pressure_embeddings() -> dict[str, np.ndarray]:
    global _pressure_embeddings
    if _pressure_embeddings is None:
        embedder = _get_embedder()
        _pressure_embeddings = {}
        for tag, desc in PRESSURE_DESCRIPTIONS.items():
            vec = embedder.encode(desc, show_progress_bar=False)
            _pressure_embeddings[tag] = vec / (np.linalg.norm(vec) + 1e-10)
        logger.info("Cached %d pressure tag embeddings", len(_pressure_embeddings))
    return _pressure_embeddings


def _classify_pressures(text_lower: str) -> list[dict]:
    """Multi-label pressure classification. Returns all tags above threshold."""
    try:
        embedder = _get_embedder()
        pressure_embs = _get_pressure_embeddings()
        text_vec = embedder.encode(text_lower[:512], show_progress_bar=False)
        text_norm = text_vec / (np.linalg.norm(text_vec) + 1e-10)

        matches = []
        for tag, tag_vec in pressure_embs.items():
            score = float(np.dot(text_norm, tag_vec))
            if score >= 0.33:
                matches.append({"tag": tag, "score": round(score, 3)})

        matches.sort(key=lambda m: m["score"], reverse=True)
        return matches[:3]
    except Exception:
        logger.warning("Pressure classification failed")
        return []


def _classify_event_type(text_lower: str) -> Optional[str]:
    """Classify event type using embedding cosine similarity."""
    try:
        embedder = _get_embedder()
        label_embs = _get_label_embeddings()
        text_vec = embedder.encode(text_lower[:512], show_progress_bar=False)
        text_norm = text_vec / (np.linalg.norm(text_vec) + 1e-10)

        best_label = None
        best_score = 0.0
        for label, label_vec in label_embs.items():
            score = float(np.dot(text_norm, label_vec))
            if score > best_score:
                best_score = score
                best_label = label

        if best_score >= 0.30:
            return best_label
        return None
    except Exception:
        logger.warning("Embedding classification failed, falling back to keywords")
        scores: dict[str, int] = {}
        for event_type, keywords in EVENT_TYPE_KEYWORDS.items():
            count = sum(1 for kw in keywords if kw in text_lower)
            if count > 0:
                scores[event_type] = count
        if not scores:
            return None
        return max(scores, key=scores.get)


_sentiment_classifier = None


def _get_sentiment_classifier():
    """Lazy-load a lightweight sentiment model for more accurate scoring."""
    global _sentiment_classifier
    if _sentiment_classifier is None:
        try:
            from transformers import pipeline as hf_pipeline
            _sentiment_classifier = hf_pipeline(
                "text-classification",
                model="distilbert-base-uncased-finetuned-sst-2-english",
                device=-1,
                truncation=True,
                max_length=512,
            )
            logger.info("Loaded DistilBERT sentiment model")
        except Exception as e:
            logger.warning(f"Could not load sentiment model, falling back to word-count: {e}")
    return _sentiment_classifier


def _compute_sentiment(text_lower: str) -> tuple[float, float]:
    """
    Sentiment scoring with DistilBERT fallback to word-count heuristic.
    Returns (score, magnitude). score: -1 to 1, magnitude: 0 to 1.
    """
    classifier = _get_sentiment_classifier()
    if classifier is not None:
        try:
            result = classifier(text_lower[:512])[0]
            label = result["label"]
            confidence = result["score"]
            # SST-2 outputs high confidence (~0.99) for most inputs.
            # Map to a more graduated scale: 0.5 = neutral, 1.0 = extreme.
            # Scale: subtract 0.5 baseline, multiply by 2 to get 0-1 range,
            # then apply sqrt to compress extremes.
            raw = max(0.0, (confidence - 0.5) * 2.0)
            calibrated = raw ** 0.5 * 0.8  # cap at ~0.8
            score = calibrated if label == "POSITIVE" else -calibrated
            magnitude = min(1.0, calibrated)
            return round(score, 3), round(magnitude, 3)
        except Exception:
            pass

    words = set(text_lower.split())
    pos_count = len(words & POSITIVE_WORDS)
    neg_count = len(words & NEGATIVE_WORDS)
    total = pos_count + neg_count

    if total == 0:
        return 0.0, 0.0

    score = (pos_count - neg_count) / total
    magnitude = min(1.0, total / 10.0)
    return round(score, 3), round(magnitude, 3)


def _compute_severity(text_lower: str) -> float:
    """Estimate event severity from keyword intensity."""
    high_hits = sum(1 for w in HIGH_SEVERITY_WORDS if w in text_lower)
    low_hits = sum(1 for w in LOW_SEVERITY_WORDS if w in text_lower)

    if high_hits == 0 and low_hits == 0:
        return 0.3  # neutral baseline

    # Weighted: high words push up, low words pull down
    raw = (high_hits * 0.15) - (low_hits * 0.08) + 0.3
    return round(max(0.0, min(1.0, raw)), 3)


def _classify_categories(text_lower: str) -> list[str]:
    """Assign content categories using embedding cosine similarity."""
    try:
        embedder = _get_embedder()
        cat_embs = _get_category_embeddings()
        text_vec = embedder.encode(text_lower[:512], show_progress_bar=False)
        text_norm = text_vec / (np.linalg.norm(text_vec) + 1e-10)

        categories = []
        for cat, cat_vec in cat_embs.items():
            score = float(np.dot(text_norm, cat_vec))
            if score >= 0.30:
                categories.append(cat)

        return categories if categories else ["general"]
    except Exception:
        logger.warning("Embedding category classification failed, falling back to keywords")
        categories = []
        for cat, keywords in CATEGORY_KEYWORDS.items():
            if any(kw in text_lower for kw in keywords):
                categories.append(cat)
        return categories if categories else ["general"]


# ---------------------------------------------------------------------------
# Entity creation from NER output
# ---------------------------------------------------------------------------

_SPACY_LABEL_TO_TYPE = {
    "GPE": "location",
    "ORG": "organization",
    "PERSON": "person",
    "EVENT": "event",
    "NORP": "group",
}

_ENTITY_NOISE = {
    "the", "a", "an", "this", "that", "it", "its", "they", "them", "he",
    "she", "his", "her", "who", "which", "what", "when", "where", "how",
    "new", "said", "says", "reuters", "ap", "afp", "getty", "photo",
}


def _create_entities_from_article(article: NewsArticle, db: Session) -> int:
    """Create or update Entity records from an article's extracted entities."""
    extracted = article.entities_extracted
    if not extracted:
        return 0

    now = datetime.now(timezone.utc)
    created = 0
    seen: set[tuple[str, str]] = set()

    for ent_data in extracted:
        if not isinstance(ent_data, dict):
            continue
        text = (ent_data.get("text") or "").strip()
        label = ent_data.get("label", "")

        if len(text) < 3 or text.lower() in _ENTITY_NOISE:
            continue

        entity_type = _SPACY_LABEL_TO_TYPE.get(label)
        if not entity_type:
            continue

        key = (text.lower(), entity_type)
        if key in seen:
            continue
        seen.add(key)

        existing = (
            db.query(Entity)
            .filter(sa_func.lower(Entity.name) == text.lower(), Entity.entity_type == entity_type)
            .first()
        )

        if existing:
            existing.last_seen = now
        else:
            country_code = COUNTRY_NAME_MAP.get(text) if label == "GPE" else None
            new_entity = Entity(
                name=text,
                entity_type=entity_type,
                country_code=country_code,
                source="news_ner",
                confidence=0.7,
                first_seen=now,
                last_seen=now,
                active=True,
            )
            db.add(new_entity)
            created += 1

    return created


def backfill_entities_from_articles() -> int:
    """One-time backfill: create Entity records from all processed articles."""
    db: Session = SessionLocal()
    total_created = 0

    try:
        articles = (
            db.query(NewsArticle)
            .filter(
                NewsArticle.processed == True,  # noqa: E712
                NewsArticle.entities_extracted.isnot(None),
            )
            .all()
        )
        logger.info("Backfilling entities from %d processed articles", len(articles))

        for article in articles:
            total_created += _create_entities_from_article(article, db)

        db.commit()
        logger.info("Entity backfill complete: %d new entities created", total_created)

    except Exception as e:
        logger.error(f"Entity backfill error: {e}")
        db.rollback()
    finally:
        db.close()

    return total_created


# ---------------------------------------------------------------------------
# Clustering
# ---------------------------------------------------------------------------

def cluster_articles(hours: int = 24, min_cluster_size: int = 2) -> int:
    """Group recent articles into topic clusters using TF-IDF + Agglomerative."""
    db: Session = SessionLocal()
    cluster_count = 0

    try:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        articles = (
            db.query(NewsArticle)
            .filter(NewsArticle.ingested_at >= cutoff)
            .filter(NewsArticle.processed == True)  # noqa: E712
            .all()
        )

        if len(articles) < min_cluster_size:
            logger.info(f"Only {len(articles)} recent articles — skipping clustering")
            return 0

        # Build TF-IDF matrix from title + summary
        texts = [
            f"{a.title or ''} {a.summary or ''}" for a in articles
        ]
        vectorizer = TfidfVectorizer(
            max_features=5000, stop_words="english", max_df=0.9, min_df=1,
        )
        tfidf_matrix = vectorizer.fit_transform(texts)

        # Agglomerative clustering with cosine distance
        n_samples = tfidf_matrix.shape[0]
        if n_samples < 2:
            return 0

        clustering = AgglomerativeClustering(
            n_clusters=None,
            distance_threshold=0.7,
            metric="cosine",
            linkage="average",
        )
        labels = clustering.fit_predict(tfidf_matrix.toarray())

        # Group articles by cluster label
        cluster_map: dict[int, list[int]] = {}
        for idx, label in enumerate(labels):
            cluster_map.setdefault(label, []).append(idx)

        existing_labels = {
            r[0] for r in db.query(NewsCluster.cluster_label).all() if r[0]
        }

        for label, indices in cluster_map.items():
            if len(indices) < min_cluster_size:
                continue

            cluster_articles_list = [articles[i] for i in indices]

            representative = max(cluster_articles_list, key=lambda a: len(a.title or ""))
            candidate_label = (representative.title or "Unlabeled")[:500]
            if candidate_label in existing_labels:
                continue

            all_countries = []
            sentiments = []
            categories_counter: dict[str, int] = {}
            pub_dates = []

            for ca in cluster_articles_list:
                if ca.country_codes:
                    all_countries.extend(ca.country_codes)
                if ca.sentiment_score is not None:
                    sentiments.append(ca.sentiment_score)
                if ca.categories:
                    for cat in ca.categories:
                        categories_counter[cat] = categories_counter.get(cat, 0) + 1
                if ca.published_at:
                    pub_dates.append(ca.published_at)

            unique_countries = list(dict.fromkeys(all_countries))  # dedup preserving order
            avg_sent = float(np.mean(sentiments)) if sentiments else 0.0
            dominant_cat = max(categories_counter, key=categories_counter.get) if categories_counter else "general"

            cluster_record = NewsCluster(
                cluster_label=representative.title[:500] if representative.title else "Unlabeled",
                article_count=len(indices),
                avg_sentiment=round(avg_sent, 3),
                countries_involved=unique_countries if unique_countries else None,
                dominant_category=dominant_cat,
                is_developing=True,
                first_article_date=min(pub_dates) if pub_dates else None,
                latest_article_date=max(pub_dates) if pub_dates else None,
                significance_score=round(min(1.0, len(indices) / 10.0), 3),
            )
            db.add(cluster_record)
            db.flush()  # get cluster_record.id

            # Compute pairwise similarity for link records
            cluster_vectors = tfidf_matrix[indices].toarray()
            centroid = cluster_vectors.mean(axis=0)
            for idx in indices:
                vec = tfidf_matrix[idx].toarray().flatten()
                cos_sim = float(np.dot(vec, centroid) / (np.linalg.norm(vec) * np.linalg.norm(centroid) + 1e-10))
                link = NewsClusterArticle(
                    cluster_id=cluster_record.id,
                    article_id=articles[idx].id,
                    similarity_score=round(cos_sim, 4),
                )
                db.add(link)

            cluster_count += 1

        db.commit()
        logger.info(f"Created {cluster_count} article clusters from {len(articles)} articles")

    except Exception as e:
        logger.error(f"Clustering error: {e}")
        db.rollback()
    finally:
        db.close()

    return cluster_count


# ---------------------------------------------------------------------------
# Embedding generation
# ---------------------------------------------------------------------------

def generate_article_embeddings(batch_size: int = 20) -> int:
    """Generate sentence-transformer embeddings for articles missing them."""
    db: Session = SessionLocal()
    embedder = _get_embedder()
    total = 0

    try:
        while True:
            articles = (
                db.query(NewsArticle)
                .filter(NewsArticle.processed == True)  # noqa: E712
                .filter(NewsArticle.embedding_vector == None)  # noqa: E711
                .limit(batch_size)
                .all()
            )
            if not articles:
                break

            texts = [
                f"{a.title or ''} {a.summary or ''}" for a in articles
            ]
            embeddings = embedder.encode(texts, show_progress_bar=False)

            for article, embedding in zip(articles, embeddings):
                article.embedding_vector = [round(float(v), 6) for v in embedding]

            db.commit()
            total += len(articles)
            logger.info(f"Generated embeddings for {len(articles)} articles (total: {total})")

    except Exception as e:
        logger.error(f"Embedding generation error: {e}")
        db.rollback()
    finally:
        db.close()

    return total


# ---------------------------------------------------------------------------
# Historical backfill — GDELT Doc API + ReliefWeb API
# ---------------------------------------------------------------------------

BACKFILL_QUERIES = [
    ("conflict", ["ukraine war", "syria conflict", "sudan civil war",
                   "israel palestine", "myanmar civil war", "congo conflict",
                   "terrorism attack", "military conflict", "armed conflict",
                   "insurgency combat"]),
    ("political", ["sanctions geopolitical", "political crisis coup",
                    "election interference", "government protest",
                    "diplomatic tensions", "authoritarian crackdown",
                    "political instability"]),
    ("economic", ["inflation crisis economy", "debt crisis sovereign",
                   "trade war tariffs", "currency crisis devaluation",
                   "recession economic downturn", "energy price crisis"]),
    ("humanitarian", ["refugee crisis migration", "famine food crisis",
                       "humanitarian disaster", "displacement crisis",
                       "natural disaster earthquake flood"]),
    ("cyber", ["cyberattack critical infrastructure", "ransomware attack",
                "state sponsored hacking", "cyber espionage",
                "data breach government"]),
    ("regional", ["china taiwan tensions", "north korea missile",
                   "iran nuclear", "sahel security", "horn africa crisis",
                   "venezuela crisis", "kashmir tensions",
                   "south china sea dispute", "yemen war",
                   "afghanistan taliban"]),
]


async def backfill_google_news(
    months_back: int = 12,
) -> dict:
    """Pull historical articles from Google News RSS search."""
    from datetime import date
    from urllib.parse import quote

    stats = {"queried": 0, "new": 0, "skipped": 0, "errors": 0}
    today = date.today()

    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        for m in range(months_back, 0, -1):
            y = today.year
            mo = today.month - m
            while mo <= 0:
                mo += 12
                y -= 1

            after = f"{y}-{mo:02d}-01"
            end_day = 28
            if mo in (1, 3, 5, 7, 8, 10, 12):
                end_day = 31
            elif mo in (4, 6, 9, 11):
                end_day = 30
            before = f"{y}-{mo:02d}-{end_day}"

            for theme_name, queries in BACKFILL_QUERIES:
                for query_text in queries:
                    q = quote(f"{query_text} after:{after} before:{before}")
                    url = (
                        f"https://news.google.com/rss/search?"
                        f"q={q}&hl=en-US&gl=US&ceid=US:en"
                    )
                    stats["queried"] += 1

                    try:
                        resp = await client.get(url)
                        if resp.status_code != 200:
                            stats["errors"] += 1
                            await asyncio.sleep(2)
                            continue

                        parsed = feedparser.parse(resp.text)
                        entries = parsed.entries
                        if not entries:
                            await asyncio.sleep(1)
                            continue

                        db: Session = SessionLocal()
                        batch_new = 0
                        try:
                            for entry in entries:
                                art_url = entry.get("link", "")
                                if not art_url:
                                    continue

                                existing = db.query(NewsArticle.id).filter(
                                    NewsArticle.source_url == art_url
                                ).first()
                                if existing:
                                    stats["skipped"] += 1
                                    continue

                                title = entry.get("title", "").strip()
                                if not title:
                                    continue

                                content = ""
                                if hasattr(entry, "summary"):
                                    content = _strip_html(entry.get("summary", ""))

                                published = None
                                if hasattr(entry, "published_parsed") and entry.published_parsed:
                                    try:
                                        published = datetime(
                                            *entry.published_parsed[:6],
                                            tzinfo=timezone.utc,
                                        )
                                    except Exception:
                                        pass

                                source_name = entry.get("source", {})
                                if isinstance(source_name, dict):
                                    source_name = source_name.get("title", "Google News")
                                elif hasattr(source_name, "title"):
                                    source_name = source_name.title
                                else:
                                    source_name = "Google News"

                                article = NewsArticle(
                                    source_feed="google_news_backfill",
                                    source_name=str(source_name)[:100],
                                    source_url=art_url,
                                    title=title,
                                    content=content or title,
                                    summary=(content or title)[:500],
                                    published_at=published,
                                    language="en",
                                    categories=[theme_name],
                                    processed=False,
                                )
                                db.add(article)
                                try:
                                    db.flush()
                                    batch_new += 1
                                except Exception:
                                    db.rollback()
                                    continue

                            if batch_new:
                                db.commit()
                            stats["new"] += batch_new

                        except Exception as e:
                            logger.error("Google News backfill DB error: %s", e)
                            db.rollback()
                            stats["errors"] += 1
                        finally:
                            db.close()

                        logger.info(
                            "GNews %s/%02d %s '%s': %d new (%d entries)",
                            y, mo, theme_name, query_text[:25], batch_new, len(entries),
                        )
                        await asyncio.sleep(2)

                    except Exception as e:
                        logger.error("Google News backfill error: %s", e)
                        stats["errors"] += 1
                        await asyncio.sleep(2)

    logger.info("Google News backfill complete: %s", stats)
    return stats


async def run_historical_backfill(months: int = 12) -> dict:
    """Run all historical backfill sources then process new articles."""
    logger.info("Starting historical backfill for %d months", months)
    results = {}

    gn_stats = await backfill_google_news(months_back=months)
    results["google_news"] = gn_stats

    total_new = gn_stats["new"]
    results["total_new"] = total_new

    if total_new > 0:
        logger.info("Processing %d new backfilled articles through NLP...", total_new)
        processed = process_unprocessed_articles(batch_size=50)
        results["processed"] = processed

    logger.info("Historical backfill complete: %s", results)
    return results

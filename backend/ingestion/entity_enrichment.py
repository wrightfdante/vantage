"""
Entity enrichment via Wikidata API.

Fills country_code, description, and aliases on Entity records
that were created from NER and have no contextual information.
"""

import logging
import time
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.entities import Entity

logger = logging.getLogger("vantage.entity_enrichment")

WIKIDATA_SEARCH_URL = "https://www.wikidata.org/w/api.php"
WIKIDATA_ENTITY_URL = "https://www.wikidata.org/w/api.php"
WIKIDATA_HEADERS = {"User-Agent": "VantageIntel/1.0 (entity enrichment bot)"}

COUNTRY_PROPS = {
    "P27": "country of citizenship",
    "P17": "country",
    "P159": "headquarters location",
    "P495": "country of origin",
}

COUNTRY_CODE_MAP = {
    "United States of America": "USA", "United Kingdom": "GBR",
    "People's Republic of China": "CHN", "China": "CHN",
    "Russia": "RUS", "Russian Federation": "RUS",
    "France": "FRA", "Germany": "DEU", "Japan": "JPN",
    "India": "IND", "Brazil": "BRA", "Canada": "CAN",
    "Australia": "AUS", "Italy": "ITA", "Spain": "ESP",
    "South Korea": "KOR", "Republic of Korea": "KOR",
    "Mexico": "MEX", "Indonesia": "IDN", "Turkey": "TUR",
    "Saudi Arabia": "SAU", "Netherlands": "NLD",
    "Switzerland": "CHE", "Sweden": "SWE", "Norway": "NOR",
    "Poland": "POL", "Belgium": "BEL", "Austria": "AUT",
    "Denmark": "DNK", "Finland": "FIN", "Ireland": "IRL",
    "Israel": "ISR", "Singapore": "SGP", "Thailand": "THA",
    "South Africa": "ZAF", "Egypt": "EGY", "Nigeria": "NGA",
    "Argentina": "ARG", "Colombia": "COL", "Chile": "CHL",
    "Pakistan": "PAK", "Bangladesh": "BGD", "Vietnam": "VNM",
    "Philippines": "PHL", "Malaysia": "MYS", "Iran": "IRN",
    "Iraq": "IRQ", "Ukraine": "UKR", "Taiwan": "TWN",
    "New Zealand": "NZL", "Portugal": "PRT", "Greece": "GRC",
    "Czech Republic": "CZE", "Romania": "ROU", "Hungary": "HUN",
    "North Korea": "PRK",
    "Democratic People's Republic of Korea": "PRK",
    "United Arab Emirates": "ARE", "Qatar": "QAT",
    "Kuwait": "KWT", "Morocco": "MAR", "Algeria": "DZA",
    "Tunisia": "TUN", "Libya": "LBY", "Sudan": "SDN",
    "Ethiopia": "ETH", "Kenya": "KEN", "Ghana": "GHA",
    "Tanzania": "TZA", "Uganda": "UGA", "Mozambique": "MOZ",
    "Zimbabwe": "ZWE", "Zambia": "ZMB", "Angola": "AGO",
    "Somalia": "SOM", "Syria": "SYR", "Yemen": "YEM",
    "Jordan": "JOR", "Lebanon": "LBN", "Palestine": "PSE",
    "Afghanistan": "AFG", "Myanmar": "MMR", "Cambodia": "KHM",
    "Sri Lanka": "LKA", "Nepal": "NPL", "Venezuela": "VEN",
    "Peru": "PER", "Ecuador": "ECU", "Bolivia": "BOL",
    "Cuba": "CUB", "Haiti": "HTI", "Jamaica": "JAM",
    "Guatemala": "GTM", "Honduras": "HND",
}


def _search_wikidata(name: str, entity_type: str) -> dict[str, Any] | None:
    """Search Wikidata for an entity by name and return the best match."""
    try:
        type_filter = "Q5" if entity_type == "person" else None

        resp = httpx.get(
            WIKIDATA_SEARCH_URL,
            headers=WIKIDATA_HEADERS,
            params={
                "action": "wbsearchentities",
                "search": name,
                "language": "en",
                "format": "json",
                "limit": 3,
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        results = data.get("search", [])
        if not results:
            return None

        best = results[0]
        entity_id = best.get("id")
        if not entity_id:
            return None

        return {
            "wikidata_id": entity_id,
            "description": best.get("description", ""),
            "label": best.get("label", ""),
            "aliases": [r.get("label") for r in results[1:] if r.get("label")],
        }

    except Exception as e:
        logger.debug(f"Wikidata search failed for '{name}': {e}")
        return None


def _get_entity_claims(wikidata_id: str) -> dict[str, Any]:
    """Fetch key claims (properties) for a Wikidata entity."""
    try:
        props = "|".join(COUNTRY_PROPS.keys())
        resp = httpx.get(
            WIKIDATA_ENTITY_URL,
            headers=WIKIDATA_HEADERS,
            params={
                "action": "wbgetclaims",
                "entity": wikidata_id,
                "property": props,
                "format": "json",
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        claims = data.get("claims", {})
        result: dict[str, Any] = {}

        for prop_id in COUNTRY_PROPS:
            prop_claims = claims.get(prop_id, [])
            if prop_claims:
                snak = prop_claims[0].get("mainsnak", {})
                dv = snak.get("datavalue", {})
                if dv.get("type") == "wikibase-entityid":
                    result[prop_id] = dv["value"].get("id")

        return result

    except Exception as e:
        logger.debug(f"Wikidata claims failed for {wikidata_id}: {e}")
        return {}


def _resolve_wikidata_label(entity_id: str) -> str | None:
    """Get the English label for a Wikidata entity ID (e.g., Q30 -> United States)."""
    try:
        resp = httpx.get(
            WIKIDATA_ENTITY_URL,
            headers=WIKIDATA_HEADERS,
            params={
                "action": "wbgetentities",
                "ids": entity_id,
                "props": "labels",
                "languages": "en",
                "format": "json",
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        entities = data.get("entities", {})
        ent = entities.get(entity_id, {})
        labels = ent.get("labels", {})
        en_label = labels.get("en", {})
        return en_label.get("value")
    except Exception:
        return None


def enrich_entities_batch(
    batch_size: int = 50,
    entity_type: str = "person",
    delay: float = 0.5,
) -> int:
    """
    Enrich a batch of entities via Wikidata.
    Prioritizes entities that appear frequently (by last_seen recency).

    Returns count of entities updated.
    """
    db: Session = SessionLocal()
    updated = 0

    try:
        entities = (
            db.query(Entity)
            .filter(
                Entity.entity_type == entity_type,
                Entity.active.is_(True),
                Entity.description.is_(None),
            )
            .order_by(Entity.last_seen.desc().nulls_last())
            .limit(batch_size)
            .all()
        )

        logger.info("Enriching %d %s entities via Wikidata", len(entities), entity_type)

        for ent in entities:
            if len(ent.name) < 4:
                continue

            wd = _search_wikidata(ent.name, entity_type)
            if not wd:
                time.sleep(delay)
                continue

            ent.description = wd["description"][:500] if wd["description"] else None
            if wd["aliases"]:
                ent.aliases = wd["aliases"][:5]

            # Try to get country from claims
            if not ent.country_code and wd.get("wikidata_id"):
                claims = _get_entity_claims(wd["wikidata_id"])
                time.sleep(delay * 0.5)

                for prop_id in ["P27", "P17", "P159", "P495"]:
                    country_qid = claims.get(prop_id)
                    if country_qid:
                        country_name = _resolve_wikidata_label(country_qid)
                        time.sleep(delay * 0.5)
                        if country_name:
                            cc = COUNTRY_CODE_MAP.get(country_name)
                            if cc:
                                ent.country_code = cc
                                break

            if ent.description or ent.country_code:
                updated += 1

            time.sleep(delay)

        db.commit()
        logger.info("Entity enrichment: %d of %d updated", updated, len(entities))

    except Exception:
        logger.exception("Entity enrichment failed")
        db.rollback()
    finally:
        db.close()

    return updated

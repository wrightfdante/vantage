"""
Deep Cyber Intelligence Module for Vantage.

Sources:
  - MITRE ATT&CK Enterprise (groups, techniques, relationships)
  - ransomware.live  (ransomware groups and recent victims)
  - NVD 2.0 API      (CVEs published/modified in the last 7 days)
  - Abuse.ch MalwareBazaar (recent malware samples)
  - VirusTotal Enterprise (livehunt notifications, optional)

All DB work uses sync SessionLocal; all HTTP work uses httpx.AsyncClient.
Each source is wrapped so a single failure does not stop the pipeline.
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import func as sa_func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from backend.database import SessionLocal
from backend.models.cyber import CyberAttribution, CyberThreat
from backend.models.indicators import Alert
from config import settings

logger = logging.getLogger("vantage.cyber_intel")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MITRE_ATTACK_URL = (
    "https://raw.githubusercontent.com/mitre/cti/master/"
    "enterprise-attack/enterprise-attack.json"
)

RANSOMWARE_LIVE_VICTIMS_URL = "https://api.ransomware.live/v1/recentvictims"
RANSOMWARE_LIVE_GROUPS_URL = "https://api.ransomware.live/v1/groups"

NVD_CVE_API_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"

MALWAREBAZAAR_API_URL = "https://mb-api.abuse.ch/api/v1/"

VT_API_BASE = "https://www.virustotal.com/api/v3"

# Well-known APT-to-country mapping (ISO-3166-1 alpha-3).
# Multiple names may map to the same group; during ATT&CK parsing we also
# check aliases so only canonical names need to be listed here.
KNOWN_ATTRIBUTIONS: dict[str, str] = {
    # Russia
    "APT28": "RUS",
    "Fancy Bear": "RUS",
    "APT29": "RUS",
    "Cozy Bear": "RUS",
    "Sandworm Team": "RUS",
    "Sandworm": "RUS",
    "Turla": "RUS",
    "Gamaredon Group": "RUS",
    "Gamaredon": "RUS",
    "FIN7": "RUS",
    "TA505": "RUS",
    "Conti": "RUS",
    "LockBit": "RUS",
    "BlackCat": "RUS",
    "ALPHV": "RUS",
    "REvil": "RUS",
    "DarkSide": "RUS",
    # China
    "APT41": "CHN",
    "APT1": "CHN",
    "Comment Crew": "CHN",
    "HAFNIUM": "CHN",
    "Hafnium": "CHN",
    "Mustang Panda": "CHN",
    "Stone Panda": "CHN",
    "APT10": "CHN",
    "menuPass": "CHN",
    "Volt Typhoon": "CHN",
    "Salt Typhoon": "CHN",
    "Flax Typhoon": "CHN",
    # North Korea
    "Lazarus Group": "PRK",
    "Kimsuky": "PRK",
    # Iran
    "OilRig": "IRN",
    "MuddyWater": "IRN",
    "Charming Kitten": "IRN",
    "APT33": "IRN",
    "Elfin": "IRN",
    # United States
    "Equation Group": "USA",
    # United Kingdom
    "LAPSUS$": "GBR",
    "LAPSUS": "GBR",
}

# Use None for unknown attribution — FK constraint requires valid country code or NULL
_DEFAULT_COUNTRY = None

# NVD public rate-limit: max 5 requests in any rolling 30-second window.
# We play it safe with one request per 6 seconds.
NVD_RATE_LIMIT_SECONDS = 6.0

# ---------------------------------------------------------------------------
# Shared HTTP helpers
# ---------------------------------------------------------------------------

_http_retry = retry(
    retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=4, max=30),
    reraise=True,
)


def _build_client(**kwargs: Any) -> httpx.AsyncClient:
    defaults = {"timeout": 30, "follow_redirects": True}
    defaults.update(kwargs)
    return httpx.AsyncClient(**defaults)


# ---------------------------------------------------------------------------
# 1. MITRE ATT&CK Data Seeding
# ---------------------------------------------------------------------------

_COUNTRY_KEYWORDS = {
    "RUS": ["russia", "russian", "gru", "fsb", "svr"],
    "CHN": ["china", "chinese", "prc", "pla"],
    "IRN": ["iran", "iranian", "irgc"],
    "PRK": ["north korea", "dprk", "pyongyang"],
    "USA": ["united states", "nsa"],
    "ISR": ["israel", "israeli"],
    "IND": ["india", "indian"],
    "PAK": ["pakistan", "pakistani"],
    "VNM": ["vietnam", "vietnamese"],
    "TUR": ["turkey", "turkish"],
    "KOR": ["south korea", "south korean"],
}


def _resolve_country(name: str, aliases: list[str] | None, description: str = "") -> str:
    """Return ISO-3 country code for an actor name, checking aliases and description."""
    if name in KNOWN_ATTRIBUTIONS:
        return KNOWN_ATTRIBUTIONS[name]
    for alias in (aliases or []):
        if alias in KNOWN_ATTRIBUTIONS:
            return KNOWN_ATTRIBUTIONS[alias]
    desc_lower = description.lower()[:500]
    for code, keywords in _COUNTRY_KEYWORDS.items():
        for kw in keywords:
            if f"{kw}-based" in desc_lower or f"attributed to {kw}" in desc_lower or f"{kw} state" in desc_lower or f"{kw}-sponsored" in desc_lower or f"{kw} government" in desc_lower:
                return code
    return _DEFAULT_COUNTRY


def _extract_mitre_id(obj: dict) -> str | None:
    """Pull the first 'mitre-attack' external_id from a STIX object."""
    for ref in obj.get("external_references", []):
        if ref.get("source_name") == "mitre-attack":
            return ref.get("external_id")
    return None


def _extract_mitre_url(obj: dict) -> str | None:
    """Pull the ATT&CK URL from external_references."""
    for ref in obj.get("external_references", []):
        if ref.get("source_name") == "mitre-attack":
            return ref.get("url")
    return None


@_http_retry
async def seed_mitre_attack() -> int:
    """Download MITRE ATT&CK Enterprise bundle, seed CyberAttribution rows.

    Returns the number of groups upserted.
    """
    logger.info("Seeding MITRE ATT&CK data")

    async with _build_client(timeout=90) as client:
        resp = await client.get(MITRE_ATTACK_URL)
        resp.raise_for_status()
        bundle = resp.json()

    objects: list[dict] = bundle.get("objects", [])

    # Index by STIX id for fast relationship lookups
    obj_by_id: dict[str, dict] = {o["id"]: o for o in objects if "id" in o}

    # Collect relationships: source_ref -> list of target objects
    # We care about "uses" relationships (group -> technique, group -> malware/tool)
    group_techniques: dict[str, list[str]] = {}  # group stix-id -> technique ids
    group_malware: dict[str, list[str]] = {}     # group stix-id -> malware names

    for obj in objects:
        if obj.get("type") != "relationship":
            continue
        rel_type = obj.get("relationship_type", "")
        src = obj.get("source_ref", "")
        tgt = obj.get("target_ref", "")

        if rel_type != "uses":
            continue

        target_obj = obj_by_id.get(tgt)
        if target_obj is None:
            continue

        if target_obj.get("type") == "attack-pattern":
            tid = _extract_mitre_id(target_obj)
            if tid:
                group_techniques.setdefault(src, []).append(tid)
        elif target_obj.get("type") in ("malware", "tool"):
            mname = target_obj.get("name")
            if mname:
                group_malware.setdefault(src, []).append(mname)

    # Build group records
    groups = [o for o in objects if o.get("type") == "intrusion-set" and not o.get("revoked")]

    db: Session = SessionLocal()
    count = 0
    try:
        for g in groups:
            stix_id = g["id"]
            name = g.get("name", "")
            aliases = g.get("aliases", [])
            # aliases in ATT&CK include the canonical name as the first entry
            alias_list = [a for a in aliases if a != name]

            mitre_id = _extract_mitre_id(g) or ""
            description = (g.get("description") or "")[:2000]
            url = _extract_mitre_url(g)

            country = _resolve_country(name, alias_list, description)

            # Determine motivation from ATT&CK primary_motivation field if present
            motivation = None
            raw_motivation = g.get("primary_motivation", "")
            if raw_motivation:
                motivation = raw_motivation.replace("-", " ").title()

            techniques = sorted(set(group_techniques.get(stix_id, [])))
            malware = sorted(set(group_malware.get(stix_id, [])))

            # Target sectors from ATT&CK (if available)
            target_sectors = None
            if g.get("sectors"):
                target_sectors = g["sectors"]

            # Target regions
            target_regions = None
            if g.get("regions"):
                target_regions = g["regions"]

            # Last modified as proxy for last_activity
            last_activity = None
            if g.get("modified"):
                try:
                    last_activity = datetime.fromisoformat(
                        g["modified"].replace("Z", "+00:00")
                    )
                except (ValueError, TypeError):
                    pass

            values = {
                "country_code": country,
                "actor_name": name[:255],
                "aliases": alias_list if alias_list else None,
                "mitre_group_id": mitre_id[:20] if mitre_id else None,
                "primary_motivation": motivation[:100] if motivation else None,
                "target_sectors": target_sectors,
                "target_regions": target_regions,
                "known_ttps": techniques if techniques else None,
                "known_malware": malware if malware else None,
                "active": not g.get("revoked", False),
                "last_activity": last_activity,
                "source_url": url,
            }

            # Upsert: match on actor_name (most reliable) or mitre_group_id
            existing = (
                db.query(CyberAttribution)
                .filter(
                    (CyberAttribution.actor_name == name)
                    | (
                        (CyberAttribution.mitre_group_id == mitre_id)
                        & (CyberAttribution.mitre_group_id.isnot(None))
                        & (mitre_id != "")
                    )
                )
                .first()
            )
            if existing:
                for k, v in values.items():
                    if v is not None or getattr(existing, k) is None:
                        setattr(existing, k, v)
            else:
                db.add(CyberAttribution(**values))
            count += 1

        db.commit()
    except Exception as e:
        logger.error(f"MITRE ATT&CK seeding error: {e}", exc_info=True)
        db.rollback()
        raise
    finally:
        db.close()

    logger.info(f"MITRE ATT&CK: {count} groups seeded/updated")
    return count


# ---------------------------------------------------------------------------
# 2. Ransomware Group Tracking
# ---------------------------------------------------------------------------

@_http_retry
async def _fetch_json(client: httpx.AsyncClient, url: str) -> Any:
    resp = await client.get(url)
    resp.raise_for_status()
    return resp.json()


async def ingest_ransomware_groups() -> int:
    """Fetch ransomware group profiles and recent victims from ransomware.live."""
    logger.info("Ingesting ransomware.live data")

    async with _build_client(timeout=45) as client:
        # Fetch groups and victims concurrently
        try:
            groups_data, victims_data = await asyncio.gather(
                _fetch_json(client, RANSOMWARE_LIVE_GROUPS_URL),
                _fetch_json(client, RANSOMWARE_LIVE_VICTIMS_URL),
                return_exceptions=True,
            )
        except Exception as e:
            logger.error(f"ransomware.live fetch failed: {e}")
            return 0

    # Handle partial failures from gather
    if isinstance(groups_data, BaseException):
        logger.warning(f"ransomware.live groups unavailable: {groups_data}")
        groups_data = []
    if isinstance(victims_data, BaseException):
        logger.warning(f"ransomware.live victims unavailable: {victims_data}")
        victims_data = []

    if not isinstance(groups_data, list):
        groups_data = []
    if not isinstance(victims_data, list):
        victims_data = []

    db: Session = SessionLocal()
    count = 0

    try:
        # --- Upsert group profiles as CyberAttribution rows ---
        for grp in groups_data:
            grp_name = (grp.get("name") or "").strip()
            if not grp_name:
                continue

            country = KNOWN_ATTRIBUTIONS.get(grp_name, _DEFAULT_COUNTRY)

            existing = (
                db.query(CyberAttribution)
                .filter(CyberAttribution.actor_name == grp_name)
                .first()
            )

            profile_url = grp.get("profile") or grp.get("url") or None
            locations = grp.get("locations") or []
            target_sectors_raw = grp.get("target_sectors") or []

            values = {
                "country_code": country,
                "actor_name": grp_name[:255],
                "aliases": None,
                "primary_motivation": "financial",
                "target_sectors": target_sectors_raw if target_sectors_raw else None,
                "active": True,
                "source_url": profile_url,
            }

            if existing:
                # Only update fields that make sense; keep MITRE data intact
                existing.primary_motivation = existing.primary_motivation or "financial"
                existing.active = True
                if profile_url:
                    existing.source_url = profile_url
                if target_sectors_raw:
                    existing.target_sectors = target_sectors_raw
            else:
                db.add(CyberAttribution(**values))

        # --- Victims -> CyberThreat records ---
        threat_rows: list[dict] = []
        for victim in victims_data[:500]:  # cap batch size
            group_name = (victim.get("group_name") or victim.get("group") or "").strip()
            victim_name = (victim.get("victim") or victim.get("post_title") or "unknown")[:500]
            discovered = victim.get("discovered") or victim.get("published") or ""

            source_id = f"rw_{group_name}_{victim_name}"[:255]

            first_seen = None
            if discovered:
                try:
                    first_seen = datetime.fromisoformat(discovered)
                except (ValueError, TypeError):
                    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                        try:
                            first_seen = datetime.strptime(discovered[:26], fmt).replace(
                                tzinfo=timezone.utc
                            )
                            break
                        except ValueError:
                            continue

            country_code = KNOWN_ATTRIBUTIONS.get(group_name)

            # Sector from activity field if present
            activity = victim.get("activity") or victim.get("sector") or ""
            sector_list = [activity] if activity else None

            # Country of victim
            victim_country = victim.get("country") or None
            target_countries = [victim_country] if victim_country else None

            raw_desc = (victim.get("description") or "")[:500]
            desc = raw_desc if raw_desc else f"Ransomware group '{group_name}' claimed victim '{victim_name}'"

            threat_rows.append(
                {
                    "source": "ransomware_live",
                    "source_id": source_id,
                    "threat_type": "ransomware",
                    "severity": 0.85,
                    "name": f"Ransomware: {group_name} -> {victim_name}",
                    "description": desc,
                    "attributed_actor": group_name or None,
                    "attributed_country": country_code,
                    "target_sectors": sector_list,
                    "target_countries": target_countries,
                    "malware_family": group_name or None,
                    "first_seen": first_seen,
                    "source_url": victim.get("post_url") or victim.get("website"),
                }
            )

        if threat_rows:
            stmt = insert(CyberThreat).values(threat_rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=["source", "source_id"],
                set_={
                    "first_seen": stmt.excluded.first_seen,
                    "description": stmt.excluded.description,
                    "target_sectors": stmt.excluded.target_sectors,
                    "target_countries": stmt.excluded.target_countries,
                },
            )
            db.execute(stmt)
            count = len(threat_rows)

        db.commit()
    except Exception as e:
        logger.error(f"Ransomware ingestion error: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()

    logger.info(f"Ransomware.live: {count} victim records processed")
    return count


# ---------------------------------------------------------------------------
# 3. NVD CVE Feed (last 7 days)
# ---------------------------------------------------------------------------

async def ingest_cve_feed(days: int = 30) -> int:
    """Fetch recently modified CVEs from NVD 2.0 API (public, rate-limited)."""
    logger.info(f"Ingesting NVD CVE feed (last {days} days)")

    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=min(days, 120))

    # NVD expects ISO-8601 without microseconds, with explicit timezone
    date_fmt = "%Y-%m-%dT%H:%M:%S.000+00:00"
    params = {
        "lastModStartDate": week_ago.strftime(date_fmt),
        "lastModEndDate": now.strftime(date_fmt),
        "resultsPerPage": 200,
        "startIndex": 0,
    }

    all_cves: list[dict] = []
    async with _build_client(timeout=60) as client:
        try:
            while True:
                resp = await client.get(NVD_CVE_API_URL, params=params)

                if resp.status_code == 429:
                    logger.warning("NVD rate-limited, waiting 30 s")
                    await asyncio.sleep(30)
                    continue
                if resp.status_code == 403:
                    logger.warning("NVD returned 403; backing off 60 s")
                    await asyncio.sleep(60)
                    continue

                resp.raise_for_status()
                data = resp.json()

                vulns = data.get("vulnerabilities", [])
                all_cves.extend(vulns)

                total_results = data.get("totalResults", 0)
                fetched = params["startIndex"] + len(vulns)
                if fetched >= total_results or len(vulns) == 0:
                    break

                params["startIndex"] = fetched

                # Respect NVD public rate limit
                await asyncio.sleep(NVD_RATE_LIMIT_SECONDS)

        except httpx.HTTPError as e:
            logger.error(f"NVD CVE fetch failed: {e}")
            if not all_cves:
                return 0

    db: Session = SessionLocal()
    count = 0
    try:
        rows: list[dict] = []
        for item in all_cves:
            cve_obj = item.get("cve", {})
            cve_id = cve_obj.get("id", "")
            if not cve_id:
                continue

            # Description (English preferred)
            desc = ""
            for d in cve_obj.get("descriptions", []):
                if d.get("lang") == "en":
                    desc = d.get("value", "")
                    break
            if not desc:
                descs = cve_obj.get("descriptions", [])
                desc = descs[0].get("value", "") if descs else ""

            # CVSS score: prefer v3.1, fall back to v3.0, then v2
            cvss_score = None
            severity_norm = 0.3
            metrics = cve_obj.get("metrics", {})
            for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
                metric_list = metrics.get(key, [])
                if metric_list:
                    cvss_data = metric_list[0].get("cvssData", {})
                    cvss_score = cvss_data.get("baseScore")
                    if cvss_score is not None:
                        severity_norm = round(min(cvss_score / 10.0, 1.0), 3)
                    break

            # References
            refs = cve_obj.get("references", [])
            source_url = refs[0].get("url") if refs else f"https://nvd.nist.gov/vuln/detail/{cve_id}"

            # Affected products (CPE match strings)
            affected = []
            for config in cve_obj.get("configurations", []):
                for node in config.get("nodes", []):
                    for match in node.get("cpeMatch", []):
                        criteria = match.get("criteria", "")
                        if criteria:
                            parts = criteria.split(":")
                            if len(parts) >= 5:
                                affected.append(f"{parts[3]}:{parts[4]}")
            affected = sorted(set(affected))[:20]

            # Dates
            published = cve_obj.get("published")
            first_seen = None
            if published:
                try:
                    first_seen = datetime.fromisoformat(
                        published.replace("Z", "+00:00")
                    )
                except (ValueError, TypeError):
                    pass

            last_modified = cve_obj.get("lastModified")
            last_seen = None
            if last_modified:
                try:
                    last_seen = datetime.fromisoformat(
                        last_modified.replace("Z", "+00:00")
                    )
                except (ValueError, TypeError):
                    pass

            rows.append(
                {
                    "source": "nvd",
                    "source_id": cve_id,
                    "threat_type": "vulnerability",
                    "severity": severity_norm,
                    "cvss_score": cvss_score,
                    "name": f"{cve_id} — {', '.join(affected[:3]) if affected else 'N/A'}",
                    "description": desc[:2000],
                    "cve_id": cve_id,
                    "ioc_type": "cve",
                    "ioc_value": cve_id,
                    "target_sectors": None,
                    "first_seen": first_seen,
                    "last_seen": last_seen,
                    "source_url": source_url,
                }
            )

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"NVD CVE ingestion error: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()

    logger.info(f"NVD CVE: {count} vulnerabilities processed")
    return count


# ---------------------------------------------------------------------------
# 4. Abuse.ch MalwareBazaar Enhanced
# ---------------------------------------------------------------------------

@_http_retry
async def ingest_malware_bazaar() -> int:
    """Fetch the 100 most recent malware samples from MalwareBazaar."""
    logger.info("Ingesting MalwareBazaar recent samples")

    async with _build_client() as client:
        try:
            resp = await client.post(
                MALWAREBAZAAR_API_URL,
                data={"query": "get_recent", "selector": "100"},
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as e:
            logger.error(f"MalwareBazaar fetch failed: {e}")
            return 0

    if data.get("query_status") != "ok":
        logger.warning(f"MalwareBazaar query_status: {data.get('query_status')}")
        return 0

    samples = data.get("data", [])
    db: Session = SessionLocal()
    count = 0

    try:
        rows: list[dict] = []
        for sample in samples:
            sha256 = sample.get("sha256_hash", "")
            if not sha256:
                continue

            signature = sample.get("signature") or None
            tags = sample.get("tags") or []
            file_type = sample.get("file_type") or sample.get("file_type_mime") or ""
            delivery = sample.get("delivery_method") or ""

            first_seen = None
            if sample.get("first_seen"):
                try:
                    first_seen = datetime.strptime(
                        sample["first_seen"], "%Y-%m-%d %H:%M:%S"
                    ).replace(tzinfo=timezone.utc)
                except ValueError:
                    pass

            # Determine threat_type from signature/tags
            threat_type = "malware"
            severity = 0.7
            tag_str = " ".join(tags).lower() if tags else ""
            if signature:
                sig_lower = signature.lower()
                if "ransom" in sig_lower:
                    threat_type = "ransomware"
                    severity = 0.9
                elif "stealer" in sig_lower or "infostealer" in sig_lower:
                    threat_type = "malware"
                    severity = 0.75
                elif "rat" in sig_lower or "backdoor" in sig_lower:
                    threat_type = "malware"
                    severity = 0.8
                elif "loader" in sig_lower or "dropper" in sig_lower:
                    severity = 0.75
            elif "ransomware" in tag_str:
                threat_type = "ransomware"
                severity = 0.9

            description_parts = [f"File type: {file_type}"]
            if delivery:
                description_parts.append(f"Delivery: {delivery}")
            if tags:
                description_parts.append(f"Tags: {', '.join(tags[:10])}")

            rows.append(
                {
                    "source": "abuse_malware",
                    "source_id": f"mb_{sha256}",
                    "threat_type": threat_type,
                    "severity": severity,
                    "name": f"MalwareBazaar: {signature or sha256[:16]}",
                    "description": "; ".join(description_parts)[:2000],
                    "ioc_type": "hash",
                    "ioc_value": sha256,
                    "malware_family": signature,
                    "first_seen": first_seen,
                    "source_url": f"https://bazaar.abuse.ch/sample/{sha256}/",
                }
            )

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"MalwareBazaar ingestion error: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()

    logger.info(f"MalwareBazaar: {count} samples processed")
    return count


# ---------------------------------------------------------------------------
# 5. VirusTotal Enterprise (optional)
# ---------------------------------------------------------------------------

async def ingest_vt_livehunt() -> int:
    """Fetch VT Livehunt notification files. Skips gracefully if no API key."""
    if not settings.vt_api_key:
        logger.info("VT API key not configured, skipping Livehunt ingestion")
        return 0

    logger.info("Ingesting VirusTotal Livehunt notifications")
    headers = {"x-apikey": settings.vt_api_key}

    async with _build_client(timeout=45) as client:
        try:
            resp = await client.get(
                f"{VT_API_BASE}/intelligence/hunting_notification_files",
                headers=headers,
                params={"limit": 40},
            )
            if resp.status_code == 401:
                logger.warning("VT API key invalid or insufficient privileges")
                return 0
            if resp.status_code == 429:
                logger.warning("VT rate-limited, skipping this cycle")
                return 0
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as e:
            logger.error(f"VT Livehunt fetch failed: {e}")
            return 0

    items = data.get("data", [])
    db: Session = SessionLocal()
    count = 0

    try:
        rows: list[dict] = []
        for item in items:
            attrs = item.get("attributes", {})
            sha256 = attrs.get("sha256", item.get("id", ""))
            if not sha256:
                continue

            # Detection stats
            last_analysis = attrs.get("last_analysis_stats", {})
            malicious = last_analysis.get("malicious", 0)
            total = sum(last_analysis.values()) if last_analysis else 1
            detection_ratio = malicious / max(total, 1)

            severity = round(min(detection_ratio * 1.2, 1.0), 3)

            # Malware family from popular_threat_classification
            family = None
            classification = attrs.get("popular_threat_classification", {})
            suggested_label = classification.get("suggested_threat_label", "")
            if suggested_label:
                family = suggested_label
            elif classification.get("popular_threat_name"):
                names = classification["popular_threat_name"]
                if names:
                    family = names[0].get("value")

            # Tags
            vt_tags = attrs.get("tags", [])

            # Threat type heuristic
            threat_type = "malware"
            tag_str = " ".join(vt_tags).lower()
            if "ransomware" in tag_str or "ransom" in (suggested_label or "").lower():
                threat_type = "ransomware"
            elif "trojan" in tag_str:
                threat_type = "malware"
            elif "exploit" in tag_str:
                threat_type = "vulnerability"

            first_seen = None
            if attrs.get("first_submission_date"):
                try:
                    first_seen = datetime.fromtimestamp(
                        attrs["first_submission_date"], tz=timezone.utc
                    )
                except (ValueError, OSError):
                    pass

            last_seen = None
            if attrs.get("last_analysis_date"):
                try:
                    last_seen = datetime.fromtimestamp(
                        attrs["last_analysis_date"], tz=timezone.utc
                    )
                except (ValueError, OSError):
                    pass

            rows.append(
                {
                    "source": "vt",
                    "source_id": f"vt_{sha256}",
                    "threat_type": threat_type,
                    "severity": severity,
                    "name": f"VT Livehunt: {family or sha256[:16]}",
                    "description": (
                        f"Detection: {malicious}/{total}; "
                        f"Tags: {', '.join(vt_tags[:10])}"
                    )[:2000],
                    "ioc_type": "hash",
                    "ioc_value": sha256,
                    "malware_family": family,
                    "first_seen": first_seen,
                    "last_seen": last_seen,
                    "source_url": f"https://www.virustotal.com/gui/file/{sha256}",
                }
            )

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"VT Livehunt ingestion error: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()

    logger.info(f"VT Livehunt: {count} samples processed")
    return count


# ---------------------------------------------------------------------------
# 7. Threat Novelty Detection
# ---------------------------------------------------------------------------

def detect_novel_threats(days: int = 7) -> int:
    """Score recent CyberThreats for novelty and generate Alerts.

    Novelty rules:
    - malware_family seen for the very first time -> is_novel=True, score=1.0
    - new IOC for an already-known family         -> score=0.5
    - everything else left at defaults
    """
    logger.info(f"Running novelty detection (lookback {days} days)")
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    db: Session = SessionLocal()
    novel_count = 0

    try:
        recent_threats: list[CyberThreat] = (
            db.query(CyberThreat)
            .filter(
                CyberThreat.created_at >= cutoff,
                CyberThreat.malware_family.isnot(None),
                CyberThreat.malware_family != "",
            )
            .all()
        )

        if not recent_threats:
            logger.info("No recent threats with malware_family to evaluate")
            return 0

        # Pre-compute historical counts for each family
        family_counts: dict[str, int] = {}
        for t in recent_threats:
            fam = t.malware_family
            if fam and fam not in family_counts:
                cnt = (
                    db.query(sa_func.count(CyberThreat.id))
                    .filter(
                        CyberThreat.malware_family == fam,
                        CyberThreat.created_at < cutoff,
                    )
                    .scalar()
                )
                family_counts[fam] = cnt or 0

        alerts_to_add: list[Alert] = []

        for threat in recent_threats:
            fam = threat.malware_family
            prior = family_counts.get(fam, 0)

            if prior == 0:
                # Brand-new family
                threat.is_novel = True
                threat.novelty_score = 1.0
                novel_count += 1

                alerts_to_add.append(
                    Alert(
                        alert_type="novel_threat",
                        severity=0.9,
                        domain="cyber",
                        title=f"Novel malware family detected: {fam}",
                        description=(
                            f"First-time observation of malware family '{fam}' "
                            f"via source '{threat.source}'. "
                            f"IOC: {threat.ioc_value or 'N/A'}"
                        ),
                        related_threat_ids=[threat.id],
                        evidence={
                            "malware_family": fam,
                            "source": threat.source,
                            "ioc_type": threat.ioc_type,
                            "ioc_value": threat.ioc_value,
                            "threat_type": threat.threat_type,
                        },
                    )
                )
            else:
                # Known family, new variant/IOC
                threat.novelty_score = 0.5

        if alerts_to_add:
            db.add_all(alerts_to_add)

        db.commit()

    except Exception as e:
        logger.error(f"Novelty detection error: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()

    logger.info(
        f"Novelty detection complete: {novel_count} novel families, "
        f"{len(recent_threats) - novel_count} known-family variants"
    )
    return novel_count


# ---------------------------------------------------------------------------
# 6. Main Orchestrator
# ---------------------------------------------------------------------------

async def run_cyber_intel_ingestion() -> dict[str, int]:
    """Run all deep cyber intelligence ingestion sources.

    Each source is wrapped individually so a single failure does not block
    the rest of the pipeline.  Returns a summary dict of counts.
    """
    logger.info("=== Starting deep cyber intelligence ingestion ===")
    results: dict[str, int] = {}

    # --- MITRE ATT&CK ---
    try:
        results["mitre_attack"] = await seed_mitre_attack()
    except Exception as e:
        logger.error(f"MITRE ATT&CK ingestion failed: {e}")
        results["mitre_attack"] = 0

    # --- Ransomware.live ---
    try:
        results["ransomware_live"] = await ingest_ransomware_groups()
    except Exception as e:
        logger.error(f"Ransomware.live ingestion failed: {e}")
        results["ransomware_live"] = 0

    # --- NVD CVE ---
    try:
        results["nvd_cve"] = await ingest_cve_feed()
    except Exception as e:
        logger.error(f"NVD CVE ingestion failed: {e}")
        results["nvd_cve"] = 0

    # --- MalwareBazaar ---
    try:
        results["malware_bazaar"] = await ingest_malware_bazaar()
    except Exception as e:
        logger.error(f"MalwareBazaar ingestion failed: {e}")
        results["malware_bazaar"] = 0

    # --- VirusTotal (optional) ---
    try:
        results["vt_livehunt"] = await ingest_vt_livehunt()
    except Exception as e:
        logger.error(f"VT Livehunt ingestion failed: {e}")
        results["vt_livehunt"] = 0

    # --- Novelty detection (runs after all ingestion) ---
    try:
        results["novel_threats"] = detect_novel_threats()
    except Exception as e:
        logger.error(f"Novelty detection failed: {e}")
        results["novel_threats"] = 0

    total = sum(results.values())
    logger.info(f"=== Deep cyber intel complete: {total} total records ===")
    for source, cnt in results.items():
        logger.info(f"  {source}: {cnt}")

    return results

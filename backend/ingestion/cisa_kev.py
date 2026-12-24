"""
CISA Known Exploited Vulnerabilities (KEV) catalog integration.

Fetches the KEV JSON feed and cross-references with our CVE data to flag
which vulnerabilities are actively exploited in the wild.
"""

import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import SessionLocal

logger = logging.getLogger("vantage.cisa_kev")

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


def ingest_cisa_kev() -> int:
    """
    Fetch the CISA KEV catalog and mark matching cyber_threats as
    known-exploited by setting is_novel=True, novelty_score=1.0,
    and updating the description.

    Returns count of CVEs matched in our database.
    """
    logger.info("Fetching CISA KEV catalog")

    try:
        resp = httpx.get(KEV_URL, timeout=30, follow_redirects=True)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        logger.error(f"CISA KEV fetch failed: {e}")
        return 0

    vulns = data.get("vulnerabilities", [])
    if not vulns:
        logger.warning("CISA KEV: no vulnerabilities in response")
        return 0

    logger.info("CISA KEV catalog: %d entries", len(vulns))

    kev_map: dict[str, dict] = {}
    for v in vulns:
        cve_id = v.get("cveID", "")
        if cve_id:
            kev_map[cve_id] = {
                "vendor": v.get("vendorProject", ""),
                "product": v.get("product", ""),
                "name": v.get("vulnerabilityName", ""),
                "date_added": v.get("dateAdded", ""),
                "due_date": v.get("requiredAction", ""),
                "action": v.get("requiredAction", ""),
                "ransomware_use": v.get("knownRansomwareCampaignUse", "Unknown"),
                "notes": v.get("notes", ""),
            }

    db: Session = SessionLocal()
    matched = 0

    try:
        # Find all our CVEs that are in the KEV list
        our_cves = db.execute(text("""
            SELECT id, cve_id, description FROM cyber_threats
            WHERE cve_id IS NOT NULL
        """)).fetchall()

        for row in our_cves:
            threat_id, cve_id, existing_desc = row[0], row[1], row[2] or ""
            kev = kev_map.get(cve_id)
            if not kev:
                continue

            kev_note = (
                f" [CISA KEV: {kev['name']}, "
                f"added {kev['date_added']}, "
                f"ransomware: {kev['ransomware_use']}]"
            )

            if "[CISA KEV:" not in existing_desc:
                new_desc = existing_desc + kev_note
            else:
                new_desc = existing_desc

            kev_date = None
            if kev["date_added"]:
                try:
                    kev_date = datetime.strptime(kev["date_added"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                except ValueError:
                    pass

            db.execute(text("""
                UPDATE cyber_threats
                SET is_novel = true, novelty_score = 1.0,
                    description = :desc,
                    severity = GREATEST(severity, 0.85),
                    first_seen = COALESCE(:kev_date, first_seen)
                WHERE id = :id
            """), {"id": threat_id, "desc": new_desc[:2000], "kev_date": kev_date})

            matched += 1

        db.commit()
        logger.info("CISA KEV: %d of our CVEs are known-exploited (of %d KEV entries)",
                     matched, len(kev_map))

    except Exception as e:
        logger.error(f"CISA KEV processing error: {e}")
        db.rollback()
    finally:
        db.close()

    return matched


def get_exploited_vulnerabilities(limit: int = 100) -> list[dict[str, Any]]:
    """Return our CVEs that are flagged as known-exploited (from KEV)."""
    db: Session = SessionLocal()
    results: list[dict[str, Any]] = []

    try:
        rows = db.execute(text("""
            SELECT cve_id, name, cvss_score, severity, description,
                   target_sectors, first_seen, source_url
            FROM cyber_threats
            WHERE is_novel = true AND cve_id IS NOT NULL
            ORDER BY cvss_score DESC NULLS LAST, severity DESC
            LIMIT :limit
        """), {"limit": limit}).fetchall()

        for r in rows:
            desc = r[4] or ""
            ransomware_use = "Unknown"
            if "ransomware: Known" in desc:
                ransomware_use = "Known"
            elif "ransomware: Unknown" in desc:
                ransomware_use = "Unknown"

            results.append({
                "cve_id": r[0],
                "name": r[1],
                "cvss_score": float(r[2]) if r[2] else None,
                "severity": float(r[3]) if r[3] else None,
                "description": desc[:300],
                "sectors": r[5],
                "first_seen": r[6].isoformat() if r[6] else None,
                "source_url": r[7],
                "ransomware_use": ransomware_use,
            })

    except Exception:
        logger.exception("Failed to fetch exploited vulnerabilities")
    finally:
        db.close()

    return results

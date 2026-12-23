import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.cyber import CyberThreat
from config import settings

logger = logging.getLogger("vantage.cyber")


async def ingest_cisa_kev():
    """Ingest CISA Known Exploited Vulnerabilities catalog."""
    logger.info("Ingesting CISA KEV")
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        try:
            resp = await client.get(settings.cisa_kev_url)
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as e:
            logger.error(f"CISA KEV fetch failed: {e}")
            return 0

    vulns = data.get("vulnerabilities", [])
    db: Session = SessionLocal()
    count = 0

    try:
        rows = []
        for v in vulns:
            cve = v.get("cveID", "")
            severity = 0.5
            known_ransomware = v.get("knownRansomwareCampaignUse", "Unknown")
            if known_ransomware == "Known":
                severity = 0.9

            first_seen = None
            if v.get("dateAdded"):
                try:
                    first_seen = datetime.strptime(v["dateAdded"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                except ValueError:
                    pass

            rows.append({
                "source": "cisa_kev",
                "source_id": cve,
                "threat_type": "vulnerability",
                "severity": severity,
                "name": f"{cve} — {v.get('vendorProject', '')} {v.get('product', '')}",
                "description": v.get("shortDescription"),
                "cve_id": cve,
                "ioc_type": "cve",
                "ioc_value": cve,
                "target_sectors": None,
                "first_seen": first_seen,
                "source_url": f"https://nvd.nist.gov/vuln/detail/{cve}",
            })

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"CISA KEV ingestion error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"CISA KEV: {count} vulnerabilities processed")
    return count


async def ingest_abuse_feodo():
    """Ingest Feodo Tracker C2 blocklist."""
    logger.info("Ingesting Abuse.ch Feodo")
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        try:
            resp = await client.get(settings.abuse_feodo_url)
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as e:
            logger.error(f"Feodo fetch failed: {e}")
            return 0

    entries = data if isinstance(data, list) else data.get("data", [])
    db: Session = SessionLocal()
    count = 0

    try:
        rows = []
        for entry in entries:
            ip = entry.get("ip_address", "")
            if not ip:
                continue

            first_seen = None
            if entry.get("first_seen"):
                try:
                    first_seen = datetime.strptime(entry["first_seen"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                except ValueError:
                    pass

            last_seen = None
            if entry.get("last_online"):
                try:
                    last_seen = datetime.strptime(entry["last_online"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                except ValueError:
                    pass

            rows.append({
                "source": "abuse_feodo",
                "source_id": f"feodo_{ip}_{entry.get('port', '')}",
                "threat_type": "c2",
                "severity": 0.8,
                "name": f"Feodo C2: {ip}:{entry.get('port', '')}",
                "description": f"{entry.get('malware', 'Unknown')} C2 server",
                "ioc_type": "ip",
                "ioc_value": ip,
                "malware_family": entry.get("malware"),
                "first_seen": first_seen,
                "last_seen": last_seen,
            })

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"Feodo ingestion error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Feodo: {count} C2 indicators processed")
    return count


async def ingest_abuse_urlhaus():
    """Ingest URLhaus recent malware URLs."""
    logger.info("Ingesting Abuse.ch URLhaus")
    headers = {"User-Agent": "Vantage-ThreatIntel/1.0", "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=headers) as client:
        try:
            resp = await client.post(
                settings.abuse_urlhaus_url,
                data={"urlhaus_api": "urls_recent"}
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                logger.debug("URLhaus requires auth — skipping")
            else:
                logger.error(f"URLhaus fetch failed: {e}")
            return 0
        except httpx.HTTPError as e:
            logger.error(f"URLhaus fetch failed: {e}")
            return 0

    urls = data.get("urls", [])
    db: Session = SessionLocal()
    count = 0

    try:
        rows = []
        for entry in urls[:500]:  # cap to avoid huge batches
            url = entry.get("url", "")
            if not url:
                continue

            first_seen = None
            if entry.get("date_added"):
                try:
                    first_seen = datetime.strptime(entry["date_added"], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc)
                except ValueError:
                    pass

            threat = entry.get("threat", "malware_download")
            severity = 0.7
            if "ransomware" in threat.lower():
                severity = 0.9

            rows.append({
                "source": "abuse_urlhaus",
                "source_id": str(entry.get("id", url[:200])),
                "threat_type": "malware" if "malware" in threat.lower() else threat,
                "severity": severity,
                "name": f"URLhaus: {url[:100]}",
                "description": f"Threat: {threat}, Tags: {entry.get('tags', '')}",
                "ioc_type": "url",
                "ioc_value": url[:1000],
                "malware_family": entry.get("tags"),
                "first_seen": first_seen,
                "source_url": entry.get("urlhaus_reference"),
            })

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"URLhaus ingestion error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"URLhaus: {count} URLs processed")
    return count


async def ingest_otx_pulses():
    """Ingest AlienVault OTX recent pulses."""
    if not settings.otx_api_key:
        logger.warning("OTX API key not configured, skipping")
        return 0

    logger.info("Ingesting OTX pulses")
    headers = {"X-OTX-API-KEY": settings.otx_api_key}
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        try:
            resp = await client.get(
                f"{settings.otx_base_url}/pulses/subscribed",
                headers=headers,
                params={"limit": 50, "modified_since": ""}
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as e:
            logger.error(f"OTX fetch failed: {e}")
            return 0

    pulses = data.get("results", [])
    db: Session = SessionLocal()
    count = 0

    try:
        rows = []
        for pulse in pulses:
            pulse_id = pulse.get("id", "")
            indicators = pulse.get("indicators", [])

            targeted_countries = [c.get("iso_code") for c in pulse.get("targeted_countries", []) if c.get("iso_code")]
            attack_ids = [a.get("id") for a in pulse.get("attack_ids", []) if a.get("id")]

            for ind in indicators[:20]:  # cap per pulse
                ioc_type_map = {
                    "IPv4": "ip", "IPv6": "ip", "domain": "domain",
                    "hostname": "domain", "URL": "url", "FileHash-MD5": "hash",
                    "FileHash-SHA1": "hash", "FileHash-SHA256": "hash",
                    "email": "email", "CVE": "cve",
                }
                ioc_type = ioc_type_map.get(ind.get("type", ""), "other")

                rows.append({
                    "source": "otx",
                    "source_id": f"otx_{pulse_id}_{ind.get('id', '')}",
                    "threat_type": "apt" if pulse.get("adversary") else "threat_intel",
                    "severity": 0.6,
                    "name": pulse.get("name", "")[:500],
                    "description": pulse.get("description", "")[:2000],
                    "attributed_actor": pulse.get("adversary"),
                    "ioc_type": ioc_type,
                    "ioc_value": str(ind.get("indicator", ""))[:1000],
                    "mitre_tactics": attack_ids if attack_ids else None,
                    "target_countries": targeted_countries if targeted_countries else None,
                    "source_url": f"https://otx.alienvault.com/pulse/{pulse_id}",
                })

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"OTX ingestion error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"OTX: {count} indicators processed")
    return count


async def run_cyber_ingestion():
    """Main entry point for scheduled cyber feed ingestion."""
    logger.info("Starting cyber feed ingestion cycle")
    cisa = await ingest_cisa_kev()
    feodo = await ingest_abuse_feodo()
    urlhaus = await ingest_abuse_urlhaus()
    otx = await ingest_otx_pulses()
    total = cisa + feodo + urlhaus + otx
    logger.info(f"Cyber ingestion complete: {total} total indicators")

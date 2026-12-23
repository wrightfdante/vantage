import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import and_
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
                "name": f"{cve} - {v.get('vendorProject', '')} {v.get('product', '')}",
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


async def ingest_nvd_recent():
    """Ingest recent high-severity CVEs from NVD."""
    logger.info("Ingesting NVD recent CVEs")
    headers = {}
    if settings.nvd_api_key:
        headers["apiKey"] = settings.nvd_api_key

    since = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT00:00:00.000")
    params = {
        "pubStartDate": since,
        "pubEndDate": datetime.now(timezone.utc).strftime("%Y-%m-%dT23:59:59.999"),
        "cvssV3Severity": "CRITICAL",
        "resultsPerPage": 200,
    }

    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        try:
            resp = await client.get(settings.nvd_api_url, headers=headers, params=params)
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as e:
            logger.error(f"NVD fetch failed: {e}")
            return 0

    vulns = data.get("vulnerabilities", [])
    db: Session = SessionLocal()
    count = 0

    try:
        rows = []
        for item in vulns:
            cve_data = item.get("cve", {})
            cve_id = cve_data.get("id", "")
            if not cve_id:
                continue

            cvss_score = None
            metrics = cve_data.get("metrics", {})
            for v31 in metrics.get("cvssMetricV31", []):
                if v31.get("type") == "Primary":
                    cvss_score = v31.get("cvssData", {}).get("baseScore")
                    break
            if cvss_score is None:
                for v31 in metrics.get("cvssMetricV31", []):
                    cvss_score = v31.get("cvssData", {}).get("baseScore")
                    break
            if cvss_score is None:
                for v30 in metrics.get("cvssMetricV30", []):
                    cvss_score = v30.get("cvssData", {}).get("baseScore")
                    break

            severity = 0.5
            if cvss_score:
                severity = min(cvss_score / 10.0, 1.0)

            desc_data = cve_data.get("descriptions", [])
            description = next((d["value"] for d in desc_data if d.get("lang") == "en"), "")

            published = None
            if cve_data.get("published"):
                try:
                    published = datetime.fromisoformat(cve_data["published"].replace("Z", "+00:00"))
                except ValueError:
                    pass

            rows.append({
                "source": "nvd",
                "source_id": cve_id,
                "threat_type": "vulnerability",
                "severity": severity,
                "cvss_score": cvss_score,
                "name": cve_id,
                "description": description[:2000] if description else None,
                "cve_id": cve_id,
                "ioc_type": "cve",
                "ioc_value": cve_id,
                "first_seen": published,
                "source_url": f"https://nvd.nist.gov/vuln/detail/{cve_id}",
            })

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=["source", "source_id"],
                set_={"cvss_score": stmt.excluded.cvss_score, "severity": stmt.excluded.severity}
            )
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"NVD ingestion error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"NVD: {count} critical CVEs processed")
    return count


async def enrich_cvss_scores():
    """Enrich existing CVEs that have NULL cvss_score from NVD API."""
    db: Session = SessionLocal()
    try:
        cves = db.query(CyberThreat).filter(
            CyberThreat.threat_type == "vulnerability",
            CyberThreat.cve_id.isnot(None),
            CyberThreat.cvss_score.is_(None),
        ).limit(30).all()

        if not cves:
            logger.info("CVSS enrichment: no CVEs need enrichment")
            return 0

        logger.info(f"CVSS enrichment: enriching {len(cves)} CVEs")
        headers = {}
        if settings.nvd_api_key:
            headers["apiKey"] = settings.nvd_api_key

        delay = 1.0 if settings.nvd_api_key else 6.5
        enriched = 0

        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            for cve in cves:
                try:
                    resp = await client.get(
                        settings.nvd_api_url,
                        headers=headers,
                        params={"cveId": cve.cve_id},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                except httpx.HTTPError as e:
                    logger.debug(f"NVD lookup failed for {cve.cve_id}: {e}")
                    await asyncio.sleep(delay)
                    continue

                vulns = data.get("vulnerabilities", [])
                if not vulns:
                    await asyncio.sleep(delay)
                    continue

                cve_data = vulns[0].get("cve", {})
                metrics = cve_data.get("metrics", {})
                cvss_score = None
                for v31 in metrics.get("cvssMetricV31", []):
                    cvss_score = v31.get("cvssData", {}).get("baseScore")
                    break
                if cvss_score is None:
                    for v30 in metrics.get("cvssMetricV30", []):
                        cvss_score = v30.get("cvssData", {}).get("baseScore")
                        break

                if cvss_score is not None:
                    cve.cvss_score = cvss_score
                    cve.severity = min(cvss_score / 10.0, 1.0)
                    enriched += 1

                await asyncio.sleep(delay)

        db.commit()
        logger.info(f"CVSS enrichment: {enriched}/{len(cves)} CVEs enriched")
        return enriched

    except Exception as e:
        logger.error(f"CVSS enrichment error: {e}")
        db.rollback()
        return 0
    finally:
        db.close()


async def ingest_malwarebazaar():
    """Ingest recent malware samples from MalwareBazaar."""
    logger.info("Ingesting MalwareBazaar")
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        try:
            resp = await client.post(
                settings.abuse_malwarebazaar_url,
                data={"query": "get_recent", "selector": "100"},
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as e:
            logger.debug(f"MalwareBazaar returned {e.response.status_code} - skipping")
            return 0
        except httpx.HTTPError as e:
            logger.warning(f"MalwareBazaar fetch failed: {e}")
            return 0

    if data.get("query_status") != "ok":
        logger.warning(f"MalwareBazaar query status: {data.get('query_status')}")
        return 0

    samples = data.get("data", [])
    db: Session = SessionLocal()
    count = 0

    try:
        rows = []
        for s in samples[:500]:
            sha256 = s.get("sha256_hash", "")
            if not sha256:
                continue

            first_seen = None
            if s.get("first_seen"):
                try:
                    first_seen = datetime.strptime(s["first_seen"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                except ValueError:
                    pass

            tags = s.get("tags") or []
            severity = 0.7
            if any(t.lower() in ("ransomware", "rat", "stealer") for t in tags):
                severity = 0.9

            rows.append({
                "source": "abuse_malwarebazaar",
                "source_id": sha256,
                "threat_type": "malware",
                "severity": severity,
                "name": f"{s.get('signature', 'Unknown')} — {sha256[:16]}",
                "description": f"Type: {s.get('file_type', 'unknown')}, Signature: {s.get('signature', 'N/A')}, Tags: {', '.join(tags)}",
                "ioc_type": "hash",
                "ioc_value": sha256,
                "malware_family": s.get("signature"),
                "first_seen": first_seen,
                "source_url": f"https://bazaar.abuse.ch/sample/{sha256}/",
            })

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"MalwareBazaar ingestion error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"MalwareBazaar: {count} samples processed")
    return count


async def ingest_threatfox():
    """Ingest recent IOCs from ThreatFox."""
    logger.info("Ingesting ThreatFox")
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        try:
            resp = await client.post(
                settings.abuse_threatfox_url,
                json={"query": "get_iocs", "days": 7},
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as e:
            logger.debug(f"ThreatFox returned {e.response.status_code} - skipping")
            return 0
        except httpx.HTTPError as e:
            logger.warning(f"ThreatFox fetch failed: {e}")
            return 0

    if data.get("query_status") != "ok":
        logger.warning(f"ThreatFox query status: {data.get('query_status')}")
        return 0

    iocs = data.get("data", [])
    db: Session = SessionLocal()
    count = 0

    try:
        rows = []
        for ioc in iocs[:1000]:
            ioc_id = str(ioc.get("id", ""))
            ioc_value = ioc.get("ioc", "")
            if not ioc_value:
                continue

            ioc_type_map = {
                "ip:port": "ip", "domain": "domain", "url": "url",
                "md5_hash": "hash", "sha256_hash": "hash",
            }
            ioc_type = ioc_type_map.get(ioc.get("ioc_type", ""), "other")

            threat_type_map = {
                "botnet_cc": "c2", "payload_delivery": "malware",
                "payload": "malware", "cc_url": "c2", "cc_ip": "c2",
            }
            threat_type = threat_type_map.get(ioc.get("threat_type", ""), "threat_intel")

            first_seen = None
            if ioc.get("first_seen_utc"):
                try:
                    first_seen = datetime.strptime(ioc["first_seen_utc"], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc)
                except ValueError:
                    pass

            severity = 0.6
            confidence = ioc.get("confidence_level", 50)
            if confidence >= 90:
                severity = 0.8
            elif confidence >= 75:
                severity = 0.7

            malware = ioc.get("malware_printable", "")
            tags = ioc.get("tags") or []

            rows.append({
                "source": "abuse_threatfox",
                "source_id": f"tf_{ioc_id}",
                "threat_type": threat_type,
                "severity": severity,
                "name": f"ThreatFox: {malware or ioc_value[:80]}",
                "description": f"Malware: {malware}, Type: {ioc.get('threat_type', '')}, Confidence: {confidence}%, Tags: {', '.join(tags)}",
                "ioc_type": ioc_type,
                "ioc_value": ioc_value[:1000],
                "malware_family": malware if malware else None,
                "first_seen": first_seen,
                "source_url": f"https://threatfox.abuse.ch/ioc/{ioc_id}/",
            })

        if rows:
            stmt = insert(CyberThreat).values(rows)
            stmt = stmt.on_conflict_do_nothing(index_elements=["source", "source_id"])
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"ThreatFox ingestion error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"ThreatFox: {count} IOCs processed")
    return count


async def run_cyber_ingestion():
    """Main entry point for scheduled cyber feed ingestion."""
    logger.info("Starting cyber feed ingestion cycle")
    cisa = await ingest_cisa_kev()
    feodo = await ingest_abuse_feodo()
    urlhaus = await ingest_abuse_urlhaus()
    otx = await ingest_otx_pulses()
    nvd = await ingest_nvd_recent()
    bazaar = await ingest_malwarebazaar()
    threatfox = await ingest_threatfox()
    total = cisa + feodo + urlhaus + otx + nvd + bazaar + threatfox
    logger.info(f"Cyber ingestion complete: {total} total indicators")

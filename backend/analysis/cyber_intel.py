"""
Cyber Intelligence Analysis for Vantage.

Provides:
- Threat landscape assessment (grouping, trending, severity distribution)
- TTP-based campaign clustering (Jaccard similarity on MITRE ATT&CK)
- Per-country cyber risk scoring
- Threat actor to observed threat linking
"""

import logging
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import SessionLocal

logger = logging.getLogger("vantage.cyber_intel")

CRITICAL_SECTORS = {
    "government", "energy", "financial services", "healthcare",
    "defense", "telecommunications", "transportation", "water",
    "critical infrastructure", "nuclear",
}


def build_threat_landscape(days: int = 30) -> dict[str, Any]:
    """
    Comprehensive cyber threat assessment combining threats, attributions,
    and geopolitical correlation.
    """
    db: Session = SessionLocal()
    result: dict[str, Any] = {
        "threat_summary": {},
        "severity_distribution": {},
        "active_groups": [],
        "sector_risk_matrix": [],
        "geo_cyber_correlations": [],
        "temporal_trends": [],
        "top_cves": [],
    }

    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        # --- Threat summary by type ---
        type_counts = db.execute(text("""
            SELECT threat_type, COUNT(*), ROUND(AVG(severity)::numeric, 3),
                   ROUND(MAX(severity)::numeric, 3)
            FROM cyber_threats
            WHERE created_at >= :cutoff
            GROUP BY threat_type ORDER BY COUNT(*) DESC
        """), {"cutoff": cutoff}).fetchall()

        result["threat_summary"] = [
            {"type": r[0], "count": r[1], "avg_severity": float(r[2] or 0),
             "max_severity": float(r[3] or 0)}
            for r in type_counts
        ]

        # --- Severity distribution (all threats) ---
        sev_buckets = db.execute(text("""
            SELECT
                CASE
                    WHEN severity >= 0.9 THEN 'critical'
                    WHEN severity >= 0.7 THEN 'high'
                    WHEN severity >= 0.4 THEN 'medium'
                    ELSE 'low'
                END as sev_level,
                COUNT(*)
            FROM cyber_threats
            WHERE created_at >= :cutoff
            GROUP BY sev_level ORDER BY COUNT(*) DESC
        """), {"cutoff": cutoff}).fetchall()

        result["severity_distribution"] = {r[0]: r[1] for r in sev_buckets}

        # --- Top critical CVEs (CVSS >= 9) ---
        top_cves = db.execute(text("""
            SELECT cve_id, name, cvss_score, description, target_sectors, first_seen
            FROM cyber_threats
            WHERE cve_id IS NOT NULL AND cvss_score >= 9.0
            ORDER BY cvss_score DESC, first_seen DESC
            LIMIT 20
        """)).fetchall()

        result["top_cves"] = [
            {"cve_id": r[0], "name": r[1], "cvss": float(r[2]),
             "description": (r[3] or "")[:200],
             "sectors": r[4], "first_seen": r[5].isoformat() if r[5] else None}
            for r in top_cves
        ]

        # --- Active threat groups (link attributions to observed threats) ---
        attributions = db.execute(text("""
            SELECT id, actor_name, country_code, known_ttps, target_sectors,
                   target_regions, known_malware, aliases, primary_motivation
            FROM cyber_attributions WHERE active = true
        """)).fetchall()

        actor_name_map = {}
        for a in attributions:
            actor_name_map[a[1].lower()] = a
            aliases = a[7] or []
            for alias in aliases:
                if isinstance(alias, str):
                    actor_name_map[alias.lower()] = a

        # Match actors to observed threats
        actor_threats = db.execute(text("""
            SELECT attributed_actor, COUNT(*), ROUND(AVG(severity)::numeric, 3),
                   MAX(first_seen), array_agg(DISTINCT threat_type)
            FROM cyber_threats
            WHERE attributed_actor IS NOT NULL AND created_at >= :cutoff
            GROUP BY attributed_actor ORDER BY COUNT(*) DESC
        """), {"cutoff": cutoff}).fetchall()

        groups = []
        for at in actor_threats:
            actor_name = at[0]
            attr = actor_name_map.get(actor_name.lower())

            group_info = {
                "actor": actor_name,
                "observed_threats": at[1],
                "avg_severity": float(at[2] or 0),
                "last_seen": at[3].isoformat() if at[3] else None,
                "threat_types": [t for t in (at[4] or []) if t],
                "country_code": None,
                "ttps": [],
                "target_sectors": [],
                "malware": [],
                "motivation": None,
            }

            if attr:
                group_info["country_code"] = attr[2]
                group_info["ttps"] = (attr[3] or [])[:20]
                group_info["target_sectors"] = attr[4] or []
                group_info["malware"] = (attr[6] or [])[:10]
                group_info["motivation"] = attr[8]

            groups.append(group_info)

        # Also add high-profile attributed groups that have no observed threats
        observed_names = {g["actor"].lower() for g in groups}
        for a in attributions:
            if a[1].lower() not in observed_names and a[2]:  # has country
                groups.append({
                    "actor": a[1], "observed_threats": 0,
                    "avg_severity": 0, "last_seen": None,
                    "threat_types": [], "country_code": a[2],
                    "ttps": (a[3] or [])[:20],
                    "target_sectors": a[4] or [],
                    "malware": (a[6] or [])[:10],
                    "motivation": a[8],
                })

        result["active_groups"] = sorted(
            groups, key=lambda g: (g["observed_threats"], len(g["ttps"])), reverse=True
        )[:50]

        # --- Sector risk matrix ---
        sector_rows = db.execute(text("""
            SELECT target_sectors, severity, threat_type
            FROM cyber_threats
            WHERE target_sectors IS NOT NULL AND created_at >= :cutoff
        """), {"cutoff": cutoff}).fetchall()

        sector_agg: dict[str, dict] = {}
        for r in sector_rows:
            sectors = r[0] if isinstance(r[0], list) else []
            for sector in sectors:
                if not isinstance(sector, str) or not sector:
                    continue
                s = sector.lower().strip()
                if s not in sector_agg:
                    sector_agg[s] = {
                        "sector": sector, "total_threats": 0,
                        "avg_severity": 0, "severity_sum": 0,
                        "threat_types": Counter(), "is_critical": s in CRITICAL_SECTORS,
                    }
                sector_agg[s]["total_threats"] += 1
                sector_agg[s]["severity_sum"] += float(r[1] or 0)
                sector_agg[s]["threat_types"][r[2]] += 1

        for s in sector_agg.values():
            s["avg_severity"] = round(s["severity_sum"] / max(s["total_threats"], 1), 3)
            s["threat_types"] = dict(s["threat_types"].most_common(5))
            del s["severity_sum"]

        result["sector_risk_matrix"] = sorted(
            sector_agg.values(),
            key=lambda s: (s["is_critical"], s["total_threats"]),
            reverse=True
        )[:30]

        # --- Geo-cyber correlations ---
        # Build cyber counts per country from attributed_country
        cyber_by_cc: dict[str, dict] = {}
        cc_rows = db.execute(text("""
            SELECT attributed_country, COUNT(*), ROUND(AVG(severity)::numeric, 3)
            FROM cyber_threats
            WHERE attributed_country IS NOT NULL AND created_at >= :cutoff
            GROUP BY attributed_country
        """), {"cutoff": cutoff}).fetchall()
        for r in cc_rows:
            cyber_by_cc[r[0]] = {"count": r[1], "avg_sev": float(r[2] or 0)}

        # Also count from target_countries JSON
        tc_rows = db.execute(text("""
            SELECT target_countries, severity FROM cyber_threats
            WHERE target_countries IS NOT NULL AND created_at >= :cutoff
        """), {"cutoff": cutoff}).fetchall()
        for r in tc_rows:
            targets = r[0] if isinstance(r[0], list) else []
            for cc in targets:
                if isinstance(cc, str) and len(cc) == 3:
                    if cc not in cyber_by_cc:
                        cyber_by_cc[cc] = {"count": 0, "avg_sev": 0}
                    cyber_by_cc[cc]["count"] += 1

        # Get geopolitical tension per country
        geo_tension = db.execute(text("""
            SELECT actor1_country, COUNT(*),
                   ROUND(AVG(CASE WHEN goldstein_scale < 0
                             THEN ABS(goldstein_scale) ELSE 0 END)::numeric, 2)
            FROM geopolitical_events
            WHERE event_date >= :cutoff AND actor1_country IS NOT NULL
            GROUP BY actor1_country
        """), {"cutoff": cutoff}).fetchall()
        geo_map = {r[0]: {"events": r[1], "tension": float(r[2] or 0)} for r in geo_tension}

        geo_cyber_list = []
        for cc, cyber in cyber_by_cc.items():
            geo = geo_map.get(cc)
            if not geo:
                continue
            score = min(1.0, (cyber["count"] / 100.0) * geo["tension"] / 5.0)
            geo_cyber_list.append({
                "country": cc, "cyber_threats": cyber["count"],
                "avg_severity": cyber["avg_sev"],
                "geo_events": geo["events"], "geo_tension": geo["tension"],
                "correlation_score": round(score, 3),
            })

        geo_cyber_list.sort(key=lambda x: x["correlation_score"], reverse=True)
        result["geo_cyber_correlations"] = geo_cyber_list[:20]

        # --- Temporal trends (weekly buckets) ---
        trends = db.execute(text("""
            SELECT date_trunc('week', COALESCE(first_seen, created_at)) as week,
                   threat_type, COUNT(*)
            FROM cyber_threats
            WHERE COALESCE(first_seen, created_at) >= :cutoff
            GROUP BY week, threat_type
            ORDER BY week
        """), {"cutoff": cutoff}).fetchall()

        week_data: dict[str, dict] = {}
        for r in trends:
            w = r[0].isoformat() if r[0] else "unknown"
            if w not in week_data:
                week_data[w] = {"week": w, "total": 0, "by_type": {}}
            week_data[w]["total"] += r[2]
            week_data[w]["by_type"][r[1]] = r[2]

        result["temporal_trends"] = list(week_data.values())

    except Exception:
        logger.exception("Threat landscape build failed")
    finally:
        db.close()

    return result


def cluster_attack_campaigns(days: int = 60) -> list[dict[str, Any]]:
    """
    Cluster threat actors into campaigns using TTP Jaccard similarity.
    Groups with overlapping MITRE techniques likely share tooling or operators.
    """
    db: Session = SessionLocal()
    campaigns: list[dict[str, Any]] = []

    try:
        # Get all groups with TTPs
        groups = db.execute(text("""
            SELECT id, actor_name, country_code, known_ttps, target_sectors,
                   known_malware, primary_motivation, aliases
            FROM cyber_attributions
            WHERE known_ttps IS NOT NULL AND active = true
        """)).fetchall()

        if len(groups) < 2:
            return campaigns

        # Compute Jaccard similarity between all pairs
        group_data = []
        for g in groups:
            ttps = set(g[3]) if isinstance(g[3], list) else set()
            if len(ttps) < 3:
                continue
            group_data.append({
                "id": g[0], "name": g[1], "country": g[2],
                "ttps": ttps, "sectors": g[4] or [],
                "malware": g[5] or [], "motivation": g[6],
                "aliases": g[7] or [],
            })

        # Build clusters via single-linkage with threshold
        threshold = 0.3
        clusters: list[set[int]] = []
        assigned: set[int] = set()

        for i, g1 in enumerate(group_data):
            if i in assigned:
                continue

            cluster = {i}
            assigned.add(i)

            for j, g2 in enumerate(group_data):
                if j <= i or j in assigned:
                    continue

                intersection = g1["ttps"] & g2["ttps"]
                union = g1["ttps"] | g2["ttps"]
                jaccard = len(intersection) / len(union) if union else 0

                if jaccard >= threshold:
                    cluster.add(j)
                    assigned.add(j)

            if len(cluster) >= 2:
                clusters.append(cluster)

        # Build campaign records
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        for cluster_indices in clusters:
            members = [group_data[i] for i in cluster_indices]
            all_ttps = set()
            all_sectors = set()
            all_malware = set()
            countries = set()

            for m in members:
                all_ttps.update(m["ttps"])
                for s in m["sectors"]:
                    if isinstance(s, str):
                        all_sectors.add(s)
                for mw in m["malware"]:
                    if isinstance(mw, str):
                        all_malware.add(mw)
                if m["country"]:
                    countries.add(m["country"])

            # Count observed threats from these actors
            actor_names = [m["name"] for m in members]
            for m in members:
                actor_names.extend(m["aliases"])

            threat_count = 0
            for name in actor_names:
                cnt = db.execute(text("""
                    SELECT COUNT(*) FROM cyber_threats
                    WHERE attributed_actor = :name AND created_at >= :cutoff
                """), {"name": name, "cutoff": cutoff}).scalar()
                threat_count += cnt or 0

            # Compute shared TTP ratio for campaign coherence
            shared_ttps = set.intersection(*[m["ttps"] for m in members])
            coherence = len(shared_ttps) / len(all_ttps) if all_ttps else 0

            campaigns.append({
                "actors": [m["name"] for m in members],
                "countries": sorted(countries),
                "shared_ttps": sorted(shared_ttps)[:20],
                "total_ttps": len(all_ttps),
                "shared_ttp_count": len(shared_ttps),
                "coherence": round(coherence, 3),
                "target_sectors": sorted(all_sectors)[:10],
                "malware_families": sorted(all_malware)[:10],
                "observed_threats": threat_count,
                "severity": round(0.5 + 0.3 * coherence + 0.2 * min(1.0, threat_count / 20.0), 3),
            })

        campaigns.sort(key=lambda c: (c["severity"], c["observed_threats"]), reverse=True)

    except Exception:
        logger.exception("Campaign clustering failed")
    finally:
        db.close()

    logger.info("Campaign clustering: %d campaigns from %d groups", len(campaigns), len(groups))
    return campaigns


def compute_cyber_risk_by_country() -> list[dict[str, Any]]:
    """
    Per-country cyber risk score combining threat volume, severity,
    attribution data, and sector exposure.
    """
    db: Session = SessionLocal()
    results: list[dict[str, Any]] = []

    try:
        # Threats by attributed country
        by_country: dict[str, dict] = {}

        # From attributed_country on threats
        rows = db.execute(text("""
            SELECT attributed_country, COUNT(*),
                   ROUND(AVG(severity)::numeric, 3),
                   ROUND(MAX(severity)::numeric, 3),
                   array_agg(DISTINCT threat_type),
                   array_agg(DISTINCT attributed_actor) FILTER (WHERE attributed_actor IS NOT NULL)
            FROM cyber_threats
            WHERE attributed_country IS NOT NULL
            GROUP BY attributed_country
        """)).fetchall()

        for r in rows:
            cc = r[0]
            by_country[cc] = {
                "source_threats": r[1], "avg_sev": float(r[2] or 0),
                "max_sev": float(r[3] or 0),
                "threat_types": [t for t in (r[4] or []) if t],
                "actors": [a for a in (r[5] or []) if a][:10],
                "target_threats": 0, "sectors": set(),
            }

        # From actors in threats linked back to attributions with country
        actor_cc = db.execute(text("""
            SELECT ca.country_code, ct.attributed_actor, COUNT(*),
                   ROUND(AVG(ct.severity)::numeric, 3)
            FROM cyber_threats ct
            JOIN cyber_attributions ca ON LOWER(ct.attributed_actor) = LOWER(ca.actor_name)
            WHERE ct.attributed_actor IS NOT NULL AND ca.country_code IS NOT NULL
            GROUP BY ca.country_code, ct.attributed_actor
        """)).fetchall()
        for r in actor_cc:
            cc = r[0]
            if cc not in by_country:
                by_country[cc] = {
                    "source_threats": 0, "avg_sev": 0, "max_sev": 0,
                    "threat_types": ["ransomware"], "actors": [],
                    "target_threats": 0, "sectors": set(),
                }
            by_country[cc]["source_threats"] += r[2]
            by_country[cc]["actors"].append(r[1])

        # Seed from attribution table countries even with no observed threats
        attr_countries = db.execute(text("""
            SELECT country_code, array_agg(actor_name), COUNT(*)
            FROM cyber_attributions
            WHERE country_code IS NOT NULL AND active = true
            GROUP BY country_code
        """)).fetchall()
        for r in attr_countries:
            cc = r[0]
            if cc not in by_country:
                by_country[cc] = {
                    "source_threats": 0, "avg_sev": 0, "max_sev": 0,
                    "threat_types": [], "actors": r[1] or [],
                    "target_threats": 0, "sectors": set(),
                }

        # From target_countries
        target_rows = db.execute(text("""
            SELECT target_countries, threat_type, severity, target_sectors
            FROM cyber_threats
            WHERE target_countries IS NOT NULL
        """)).fetchall()

        for r in target_rows:
            targets = r[0] if isinstance(r[0], list) else []
            for cc in targets:
                if not isinstance(cc, str) or len(cc) != 3:
                    continue
                if cc not in by_country:
                    by_country[cc] = {
                        "source_threats": 0, "avg_sev": 0, "max_sev": 0,
                        "threat_types": [], "actors": [],
                        "target_threats": 0, "sectors": set(),
                    }
                by_country[cc]["target_threats"] += 1
                sectors = r[3] if isinstance(r[3], list) else []
                for s in sectors:
                    if isinstance(s, str):
                        by_country[cc]["sectors"].add(s.lower())

        # Attribution groups per country
        attr_groups = db.execute(text("""
            SELECT country_code, array_agg(actor_name), COUNT(*)
            FROM cyber_attributions
            WHERE country_code IS NOT NULL AND active = true
            GROUP BY country_code
        """)).fetchall()

        attr_map = {r[0]: {"actors": r[1] or [], "count": r[2]} for r in attr_groups}

        # Compute composite risk
        for cc, data in by_country.items():
            total_threats = data["source_threats"] + data["target_threats"]
            threat_signal = min(1.0, total_threats / 50.0)
            severity_signal = data["avg_sev"]

            crit_sectors = data["sectors"] & CRITICAL_SECTORS
            sector_signal = min(1.0, len(crit_sectors) / 3.0)

            attr_data = attr_map.get(cc, {})
            attr_signal = min(1.0, attr_data.get("count", 0) / 5.0)

            risk_score = (
                0.35 * threat_signal
                + 0.25 * severity_signal
                + 0.20 * sector_signal
                + 0.20 * attr_signal
            )

            all_actors = list(set(data["actors"] + attr_data.get("actors", [])))

            results.append({
                "country_code": cc,
                "risk_score": round(risk_score, 3),
                "source_threats": data["source_threats"],
                "target_threats": data["target_threats"],
                "total_threats": total_threats,
                "avg_severity": data["avg_sev"],
                "top_actors": all_actors[:8],
                "top_sectors": sorted(data["sectors"])[:8],
                "critical_sectors": sorted(crit_sectors),
                "threat_types": data["threat_types"],
                "attribution_groups": attr_data.get("count", 0),
            })

        results.sort(key=lambda r: r["risk_score"], reverse=True)

    except Exception:
        logger.exception("Cyber risk scoring failed")
    finally:
        db.close()

    logger.info("Cyber risk by country: %d countries scored", len(results))
    return results

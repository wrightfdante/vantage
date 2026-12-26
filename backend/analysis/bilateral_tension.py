"""
Bilateral Tension Index — compound geopolitical score between country pairs.

Combines CAMEO event codes, Goldstein scale, news sentiment, conflict events,
trade dependency, and sanctions pressure into a single bilateral tension metric.
"""

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import SessionLocal

logger = logging.getLogger("vantage.bilateral_tension")

# CAMEO root codes → tension multiplier
# Negative codes indicate hostile actions, positive indicate cooperation
CAMEO_TENSION: dict[str, float] = {
    "01": -0.3,   # Make public statement
    "02": -0.2,   # Appeal
    "03": -0.4,   # Express intent to cooperate
    "04": -0.3,   # Consult
    "05": -0.5,   # Engage in diplomatic cooperation
    "06": -0.6,   # Engage in material cooperation
    "07": -0.4,   # Provide aid
    "08": -0.3,   # Yield
    "09": 0.0,    # Investigate
    "10": 0.3,    # Demand
    "11": 0.4,    # Disapprove
    "12": 0.5,    # Reject
    "13": 0.6,    # Threaten
    "14": 0.7,    # Protest
    "15": 0.8,    # Exhibit military posture
    "16": 0.7,    # Reduce relations
    "17": 0.85,   # Coerce
    "18": 0.9,    # Assault
    "19": 1.0,    # Fight / Use conventional military force
    "20": 1.0,    # Use unconventional mass violence
}

_alliance_cache: dict[str, set[str]] = {}
_alliance_cache_ts: float = 0


def _load_alliance_members() -> dict[str, set[str]]:
    import time
    global _alliance_cache, _alliance_cache_ts
    if _alliance_cache and time.time() - _alliance_cache_ts < 3600:
        return _alliance_cache

    from backend.database import SessionLocal
    from sqlalchemy import text
    db = SessionLocal()
    try:
        rows = db.execute(text(
            "SELECT DISTINCT country_a, country_b, alliance_name FROM military_alliances WHERE active = true"
        )).fetchall()
        members: dict[str, set[str]] = {}
        for a, b, name in rows:
            members.setdefault(name, set()).update([a, b])
        _alliance_cache = members
        _alliance_cache_ts = time.time()
        return members
    except Exception:
        return {
            "NATO": {'USA','GBR','FRA','DEU','ITA','ESP','CAN','NLD','BEL','NOR','DNK','PRT','ISL','LUX','TUR','GRC','POL','CZE','HUN','SVK','SVN','EST','LVA','LTU','HRV','BGR','ROU','MNE','MKD','ALB','FIN','SWE'},
            "European Union": {'FRA','DEU','ITA','ESP','NLD','BEL','LUX','AUT','PRT','GRC','IRL','FIN','SWE','DNK','POL','CZE','SVK','HUN','SVN','EST','LVA','LTU','HRV','BGR','ROU','CYP','MLT'},
        }
    finally:
        db.close()


_FIVE_EYES = {'USA','GBR','CAN','AUS','NZL'}


def _alliance_bias(c1: str, c2: str) -> float:
    pair = {c1, c2}
    if pair <= _FIVE_EYES:
        return -0.25
    alliances = _load_alliance_members()
    nato = alliances.get("NATO", set())
    eu = alliances.get("European Union", set())
    if pair <= nato:
        return -0.20
    if pair <= eu:
        return -0.18
    return 0.0


def build_bilateral_tension_index(days: int = 90) -> list[dict[str, Any]]:
    """
    Compute bilateral tension index for all country pairs with interactions.

    Components (weighted):
    - CAMEO event analysis (30%): parsed event codes for escalation signals
    - Goldstein scale (25%): average negativity of bilateral interactions
    - News sentiment (20%): average sentiment of articles mentioning both countries
    - Conflict events (15%): count and severity of hostile interactions
    - Sanctions pressure (10%): active sanctions between pair
    """
    db: Session = SessionLocal()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    pairs: dict[tuple[str, str], dict] = defaultdict(lambda: {
        "cameo_scores": [], "goldstein_scores": [], "event_count": 0,
        "hostile_count": 0, "cooperative_count": 0, "conflict_events": 0,
        "news_sentiments": [], "sanctions": 0, "trade_dep": 0.0,
        "cameo_distribution": defaultdict(int),
    })

    try:
        # --- Stage 1: CAMEO + Goldstein from geopolitical events ---
        events = db.execute(text("""
            SELECT actor1_country, actor2_country, event_code, goldstein_scale,
                   num_mentions, source_url, event_date
            FROM geopolitical_events
            WHERE actor1_country IS NOT NULL AND actor2_country IS NOT NULL
              AND actor1_country != actor2_country
              AND event_date >= :cutoff
            ORDER BY event_date DESC
        """), {"cutoff": cutoff}).fetchall()

        for ev in events:
            a1, a2 = ev[0], ev[1]
            pair_key = tuple(sorted([a1, a2]))
            p = pairs[pair_key]
            p["event_count"] += 1

            code = str(ev[2] or "")
            root = code[:2] if len(code) >= 2 else code
            goldstein = float(ev[3]) if ev[3] is not None else 0.0

            # CAMEO tension
            tension = CAMEO_TENSION.get(root, 0.0)
            p["cameo_scores"].append(tension)
            p["cameo_distribution"][root] += 1

            # Track hostile vs cooperative
            if goldstein < -2:
                p["hostile_count"] += 1
            elif goldstein > 2:
                p["cooperative_count"] += 1

            # Conflict events (CAMEO 18-20)
            if root in ("18", "19", "20"):
                p["conflict_events"] += 1

            p["goldstein_scores"].append(goldstein)

        # --- Stage 2: News sentiment for country pairs ---
        sentiment_rows = db.execute(text("""
            SELECT n.sentiment_score, n.country_codes
            FROM news_articles n
            WHERE n.published_at >= :cutoff
              AND n.sentiment_score IS NOT NULL
              AND n.country_codes IS NOT NULL
              AND CASE WHEN json_typeof(n.country_codes) = 'array'
                       THEN json_array_length(n.country_codes) >= 2
                       ELSE false END
        """), {"cutoff": cutoff}).fetchall()

        for row in sentiment_rows:
            sentiment = float(row[0])
            codes = row[1]
            if isinstance(codes, str):
                import json as _json
                codes = _json.loads(codes)
            if not isinstance(codes, list):
                continue
            cc_list = sorted(set(codes))
            for i in range(len(cc_list)):
                for j in range(i + 1, len(cc_list)):
                    pair_key = tuple(sorted([cc_list[i], cc_list[j]]))
                    if pair_key in pairs:
                        pairs[pair_key]["news_sentiments"].append(sentiment)

        # --- Stage 3: Sanctions pressure ---
        sanction_rows = db.execute(text("""
            SELECT country_code, source, COUNT(*)
            FROM sanction_entries
            WHERE country_code IS NOT NULL AND source IS NOT NULL
            GROUP BY country_code, source
        """)).fetchall()

        SOURCE_COUNTRY = {
            "ofac_sdn": "USA",
            "eu": "EUR",
            "ofsi": "GBR", "hmt": "GBR",
            "un": "UNO",
        }
        # Country-specific OFAC programs indicate real bilateral tension.
        # Generic programs (SDGT, GLOMAG, TCO, NPWMD) target individuals,
        # not states, so weight them much lower.
        COUNTRY_PROGRAMS = {
            "RUSSIA", "IRAN", "CUBA", "VENEZUELA", "BELARUS", "BURMA",
            "NICARAGUA", "DPRK", "UKRAINE", "SUDAN", "SOMALIA", "YEMEN",
            "LIBYA", "IRAQ", "MALI", "BALKANS", "CAR", "DRCONGO",
            "SOUTH SUDAN", "DARFUR", "LEBANON", "SSIDES", "PAARSSR",
            "PEESA", "CAATSA", "MAGNIT", "ICC",
        }
        sanction_detail = db.execute(text("""
            SELECT country_code, source, program, COUNT(*)
            FROM sanction_entries
            WHERE country_code IS NOT NULL AND source IS NOT NULL
            GROUP BY country_code, source, program
        """)).fetchall()
        for row in sanction_detail:
            target = row[0]
            source_str = (row[1] or "").lower()
            program = row[2] or ""
            count = row[3]
            source_cc = None
            for key, cc in SOURCE_COUNTRY.items():
                if key in source_str:
                    source_cc = cc
                    break
            if source_cc and target != source_cc:
                # Weight: country-targeted programs count fully,
                # generic programs count at 5%
                is_targeted = any(cp in program for cp in COUNTRY_PROGRAMS)
                weight = count if is_targeted else int(count * 0.05)
                if weight > 0:
                    pair_key = tuple(sorted([target, source_cc]))
                    pairs[pair_key]["sanctions"] += weight

        # --- Stage 4: Trade dependency ---
        trade_rows = db.execute(text("""
            SELECT reporter_code, partner_code,
                   SUM(total_trade), AVG(COALESCE(export_dependency, 0) + COALESCE(import_dependency, 0))
            FROM trade_flows
            WHERE reporter_code IS NOT NULL AND partner_code IS NOT NULL
            GROUP BY reporter_code, partner_code
        """)).fetchall()

        for row in trade_rows:
            pair_key = tuple(sorted([row[0], row[1]]))
            dep = float(row[3]) if row[3] else 0.0
            if pair_key in pairs:
                pairs[pair_key]["trade_dep"] = max(pairs[pair_key]["trade_dep"], dep)

        # --- Compute composite tension index ---
        results = []
        for (c1, c2), data in pairs.items():
            if data["event_count"] < 10 and data["sanctions"] < 20 and len(data["news_sentiments"]) < 5:
                continue

            # CAMEO tension score (0-1): average of CAMEO tension values, shifted to 0-1
            cameo_avg = sum(data["cameo_scores"]) / len(data["cameo_scores"]) if data["cameo_scores"] else 0
            cameo_score = max(0, min(1.0, (cameo_avg + 1) / 2))

            # Goldstein tension (0-1): invert and normalize (-10 hostile → 1.0, +10 cooperative → 0.0)
            goldstein_avg = sum(data["goldstein_scores"]) / len(data["goldstein_scores"]) if data["goldstein_scores"] else 0
            goldstein_score = max(0, min(1.0, (5 - goldstein_avg) / 10))

            # News sentiment (0-1): negative sentiment → higher tension
            # Geopolitical news skews negative, so only flag strongly negative
            if data["news_sentiments"]:
                sent_avg = sum(data["news_sentiments"]) / len(data["news_sentiments"])
                if sent_avg < -0.3:
                    sentiment_score = min(1.0, abs(sent_avg) * 1.2)
                elif sent_avg < -0.1:
                    sentiment_score = 0.3 + (abs(sent_avg) - 0.1) * 1.5
                else:
                    sentiment_score = max(0, 0.3 - sent_avg * 0.3)
            else:
                sentiment_score = 0.35

            # Conflict intensity (0-1)
            conflict_score = min(1.0, data["conflict_events"] / 10.0)

            # Sanctions pressure (0-1)
            sanctions_score = min(1.0, data["sanctions"] / 50.0)

            # Composite with weights
            tension_index = (
                0.30 * cameo_score +
                0.25 * goldstein_score +
                0.20 * sentiment_score +
                0.15 * conflict_score +
                0.10 * sanctions_score
            )

            tension_index += _alliance_bias(c1, c2)
            tension_index = max(0.0, min(1.0, tension_index))

            if data["event_count"] < 15:
                tension_index = min(0.5, tension_index)

            # Classify relationship
            if tension_index >= 0.6:
                relationship = "hostile"
            elif tension_index >= 0.48:
                relationship = "strained"
            elif tension_index >= 0.35:
                relationship = "neutral"
            elif tension_index >= 0.2:
                relationship = "cooperative"
            else:
                relationship = "allied"

            # Dominant CAMEO category
            cameo_dist = dict(data["cameo_distribution"])
            dominant_cameo = max(cameo_dist, key=cameo_dist.get) if cameo_dist else "00"

            # Escalation trend: compare first half vs second half Goldstein
            gs = data["goldstein_scores"]
            if len(gs) >= 4:
                first_half = sum(gs[:len(gs)//2]) / (len(gs)//2)
                second_half = sum(gs[len(gs)//2:]) / (len(gs) - len(gs)//2)
                trend = "escalating" if second_half < first_half - 1 else (
                    "de-escalating" if second_half > first_half + 1 else "stable"
                )
            else:
                trend = "insufficient_data"

            results.append({
                "country_a": c1,
                "country_b": c2,
                "tension_index": round(tension_index, 3),
                "relationship": relationship,
                "trend": trend,
                "event_count": data["event_count"],
                "hostile_events": data["hostile_count"],
                "cooperative_events": data["cooperative_count"],
                "conflict_events": data["conflict_events"],
                "sanctions_count": data["sanctions"],
                "components": {
                    "cameo": round(cameo_score, 3),
                    "goldstein": round(goldstein_score, 3),
                    "sentiment": round(sentiment_score, 3),
                    "conflict": round(conflict_score, 3),
                    "sanctions": round(sanctions_score, 3),
                },
                "dominant_interaction": dominant_cameo,
                "trade_dependency": round(data["trade_dep"], 2),
            })

        results.sort(key=lambda x: x["tension_index"], reverse=True)

    except Exception:
        logger.exception("Bilateral tension index build failed")
        return []
    finally:
        db.close()

    logger.info("Bilateral tension index: %d country pairs", len(results))
    return results


def get_sanctions_impact(country_code: str = None) -> list[dict[str, Any]]:
    """
    Link sanctions to economic indicators to measure economic impact.
    """
    db: Session = SessionLocal()
    results = []

    try:
        query = """
            SELECT se.country_code,
                   COUNT(DISTINCT se.id) as sanction_count,
                   array_agg(DISTINCT se.source) as authorities,
                   array_agg(DISTINCT se.entry_type) FILTER (WHERE se.entry_type IS NOT NULL) as types
            FROM sanction_entries se
            WHERE se.country_code IS NOT NULL
        """
        params: dict = {}
        if country_code:
            query += " AND se.country_code = :cc"
            params["cc"] = country_code
        query += " GROUP BY se.country_code ORDER BY COUNT(*) DESC"

        sanction_data = db.execute(text(query), params).fetchall()

        for row in sanction_data:
            cc = row[0]
            # Get economic indicators for this country
            econ = db.execute(text("""
                SELECT indicator_name, value, year
                FROM economic_indicators
                WHERE country_code = :cc
                ORDER BY year DESC
                LIMIT 20
            """), {"cc": cc}).fetchall()

            econ_data = {}
            for e in econ:
                name = e[0]
                if name not in econ_data:
                    econ_data[name] = {"value": float(e[1]) if e[1] else None,
                                       "year": e[2]}

            # Get trade flows
            trade = db.execute(text("""
                SELECT SUM(total_trade), AVG(COALESCE(export_dependency, 0) + COALESCE(import_dependency, 0)),
                       COUNT(DISTINCT partner_code)
                FROM trade_flows WHERE reporter_code = :cc
            """), {"cc": cc}).fetchone()

            results.append({
                "country_code": cc,
                "sanction_count": row[1],
                "authorities": [a for a in (row[2] or []) if a][:5],
                "sanction_types": [t for t in (row[3] or []) if t][:5],
                "economic_indicators": econ_data,
                "total_trade": float(trade[0]) if trade and trade[0] else 0,
                "avg_trade_dependency": float(trade[1]) if trade and trade[1] else 0,
                "trade_partners": trade[2] if trade else 0,
            })

    except Exception:
        logger.exception("Sanctions impact analysis failed")
    finally:
        db.close()

    return results

"""
Geopolitical Intelligence Engine for the Vantage platform.

Provides:
- CAMEO event-sequence escalation detection
"""

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import SessionLocal

logger = logging.getLogger("vantage.geopolitical_intel")

# CAMEO root-code classification
_CAMEO_COOPERATIVE = {"01", "02", "03", "04", "05", "06", "07", "08"}
_CAMEO_HOSTILE_VERBAL = {"09", "10", "11", "12", "13", "14"}
_CAMEO_HOSTILE_ACTION = {"15", "16", "17", "18", "19", "20"}

_CAMEO_SEVERITY = {
    "01": 0.0, "02": -0.1, "03": -0.15, "04": -0.1, "05": -0.2,
    "06": -0.15, "07": -0.2, "08": -0.2,
    "09": 0.1, "10": 0.2, "11": 0.15, "12": 0.25,
    "13": 0.35, "14": 0.3,
    "15": 0.6, "16": 0.4, "17": 0.35, "18": 0.8, "19": 1.0, "20": 1.0,
}

_CAMEO_LABEL = {
    "01": "Make public statement", "02": "Appeal", "03": "Express intent to cooperate",
    "04": "Consult", "05": "Engage in diplomatic cooperation", "06": "Engage in material cooperation",
    "07": "Provide aid", "08": "Yield", "09": "Investigate",
    "10": "Demand", "11": "Disapprove", "12": "Reject",
    "13": "Threaten", "14": "Protest", "15": "Exhibit military posture",
    "16": "Reduce relations", "17": "Coerce", "18": "Assault", "19": "Fight",
    "20": "Unconventional mass violence",
}


def _pair_key(a: str, b: str) -> tuple[str, str]:
    return (min(a, b), max(a, b))


# ===================================================================
# CAMEO Escalation Sequence Detection
# ===================================================================

def detect_escalation_sequences(days: int = 60) -> list[dict[str, Any]]:
    """
    Analyse CAMEO event-code sequences between country pairs to detect
    escalation, de-escalation, sustained hostility, and volatility.
    """
    db: Session = SessionLocal()
    results: list[dict[str, Any]] = []

    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        window_size = max(3, days // 10)

        rows = db.execute(text("""
            SELECT actor1_country, actor2_country, event_root_code,
                   goldstein_scale, event_date,
                   LEFT(actor1_name, 50) as a1, LEFT(actor2_name, 50) as a2
            FROM geopolitical_events
            WHERE actor1_country IS NOT NULL AND actor2_country IS NOT NULL
              AND actor1_country != actor2_country
              AND event_root_code IS NOT NULL
              AND event_date >= :cutoff
            ORDER BY event_date
        """), {"cutoff": cutoff}).fetchall()

        pair_sequences: dict[tuple, list] = defaultdict(list)
        for row in rows:
            pk = _pair_key(row[0], row[1])
            pair_sequences[pk].append({
                "code": row[2],
                "goldstein": float(row[3]) if row[3] is not None else 0,
                "date": row[4],
                "severity": _CAMEO_SEVERITY.get(row[2], 0.3),
                "actor1": row[5], "actor2": row[6],
            })

        for (ca, cb), events in pair_sequences.items():
            if len(events) < 8:
                continue

            unique_days = len({e["date"].date() if hasattr(e["date"], "date") else e["date"] for e in events})
            if unique_days < 3:
                continue

            severities = [e["severity"] for e in events]
            n = len(severities)

            # Sliding window averages
            win = min(window_size, n // 2)
            if win < 2:
                continue

            early_window = severities[:win]
            late_window = severities[-win:]
            mid_window = severities[n // 3: 2 * n // 3] if n >= 6 else severities

            early_avg = float(np.mean(early_window))
            late_avg = float(np.mean(late_window))
            mid_avg = float(np.mean(mid_window))
            overall_avg = float(np.mean(severities))

            velocity = late_avg - early_avg
            acceleration = (late_avg - mid_avg) - (mid_avg - early_avg) if n >= 6 else 0

            # Volatility: std of severity changes
            diffs = [abs(severities[i] - severities[i - 1]) for i in range(1, n)]
            volatility = float(np.std(diffs)) if diffs else 0

            # Phase classification
            hostile_recent = sum(1 for e in events[-win:] if e["code"] in _CAMEO_HOSTILE_ACTION)
            coop_recent = sum(1 for e in events[-win:] if e["code"] in _CAMEO_COOPERATIVE)

            if hostile_recent / win > 0.5:
                current_phase = "hostile_action"
            elif sum(1 for e in events[-win:] if e["code"] in _CAMEO_HOSTILE_VERBAL) / win > 0.4:
                current_phase = "hostile_verbal"
            elif coop_recent / win > 0.5:
                current_phase = "cooperative"
            else:
                current_phase = "mixed"

            has_kinetic = any(e["code"] in {"15", "18", "19", "20"} for e in events[-win:])

            # Pattern classification
            if velocity > 0.15 and late_avg > 0.5 and has_kinetic:
                pattern = "escalating"
                esc_prob = min(0.95, 0.3 + velocity * 0.5 + acceleration * 0.3)
            elif velocity > 0.15 and late_avg > 0.35:
                pattern = "escalating"
                esc_prob = min(0.7, 0.2 + velocity * 0.4)
            elif velocity < -0.15 and late_avg < early_avg:
                pattern = "de-escalating"
                esc_prob = max(0, 0.2 - abs(velocity))
            elif overall_avg > 0.5 and has_kinetic and volatility < 0.15:
                pattern = "sustained_hostility"
                esc_prob = min(0.85, overall_avg * 0.8)
            elif volatility > 0.25:
                pattern = "volatile"
                esc_prob = min(0.6, 0.2 + volatility * 0.5)
            elif overall_avg < 0.15:
                pattern = "cooperative"
                esc_prob = max(0, overall_avg * 0.5)
            else:
                pattern = "stable"
                esc_prob = max(0, min(0.4, overall_avg * 0.3 + velocity * 0.2))

            # Code sequence (last 15 events)
            code_sequence = [e["code"] for e in events[-15:]]

            # Recent key events
            recent_events = [
                {
                    "code": e["code"],
                    "action": _CAMEO_LABEL.get(e["code"], e["code"]),
                    "goldstein": e["goldstein"],
                    "date": e["date"].isoformat() if hasattr(e["date"], "isoformat") else str(e["date"]),
                    "actors": f"{e['actor1']} → {e['actor2']}",
                }
                for e in events[-5:]
            ]

            results.append({
                "country_a": ca, "country_b": cb,
                "pattern": pattern,
                "escalation_probability": round(esc_prob, 3),
                "current_phase": current_phase,
                "velocity": round(velocity, 3),
                "acceleration": round(acceleration, 3),
                "volatility": round(volatility, 3),
                "event_count": n,
                "severity_avg": round(overall_avg, 3),
                "severity_early": round(early_avg, 3),
                "severity_late": round(late_avg, 3),
                "code_sequence": code_sequence,
                "recent_events": recent_events,
            })

        results.sort(key=lambda x: x["escalation_probability"], reverse=True)
        logger.info("Escalation sequences: %d pairs analysed", len(results))

    except Exception:
        logger.exception("Escalation sequence detection failed")
    finally:
        db.close()

    return results

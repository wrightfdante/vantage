import logging
from datetime import datetime, timedelta, timezone

import numpy as np
from scipy import stats
from sklearn.ensemble import IsolationForest
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.events import GeopoliticalEvent
from backend.models.cyber import CyberThreat
from backend.models.indicators import Alert

logger = logging.getLogger("vantage.anomaly")


def detect_event_volume_anomalies():
    """
    Flag countries where event volume deviates significantly from their baseline.
    Uses z-score against a 30-day rolling window.
    """
    db: Session = SessionLocal()
    alerts = []

    try:
        now = datetime.now(timezone.utc)
        window_30d = now - timedelta(days=30)

        # Get 30-day daily event counts per country
        daily_counts = db.execute(text("""
            SELECT country_code,
                   DATE(event_date) as event_day,
                   COUNT(*) as cnt
            FROM geopolitical_events
            WHERE event_date >= :start
              AND country_code IS NOT NULL
            GROUP BY country_code, DATE(event_date)
            ORDER BY country_code, event_day
        """), {"start": window_30d}).fetchall()

        # Group by country
        country_data = {}
        for row in daily_counts:
            code = row[0]
            if code not in country_data:
                country_data[code] = []
            country_data[code].append({"day": row[1], "count": row[2]})

        for country_code, daily in country_data.items():
            if len(daily) < 7:
                continue

            counts = np.array([d["count"] for d in daily])
            mean = np.mean(counts[:-1]) if len(counts) > 1 else counts[0]
            std = np.std(counts[:-1]) if len(counts) > 1 else 1.0

            if std == 0:
                std = 1.0

            latest = counts[-1]
            z_score = (latest - mean) / std

            if abs(z_score) >= 2.5:
                direction = "spike" if z_score > 0 else "drop"
                severity = float(min(1.0, abs(z_score) / 5.0))

                alerts.append({
                    "alert_type": "anomaly",
                    "severity": severity,
                    "domain": "geopolitical",
                    "title": f"Event volume {direction} in {country_code}: {latest:.0f} events (z={z_score:.1f})",
                    "description": f"Today's event count ({latest:.0f}) is {abs(z_score):.1f} standard deviations from the 30-day mean ({mean:.0f}). This is a statistically significant {direction}.",
                    "country_code": country_code,
                    "evidence": {
                        "z_score": round(z_score, 2),
                        "today_count": int(latest),
                        "mean_30d": round(mean, 1),
                        "std_30d": round(std, 1),
                    },
                })

        # Insert alerts
        for alert_data in alerts:
            alert = Alert(**alert_data)
            db.add(alert)
        db.commit()

    except Exception as e:
        logger.error(f"Event volume anomaly detection error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Event volume anomaly detection: {len(alerts)} alerts generated")
    return alerts


def detect_goldstein_anomalies():
    """
    Detect sudden shifts in Goldstein scale (conflict/cooperation) for a country.
    A country that's normally cooperative suddenly showing conflict events is flagged.
    """
    db: Session = SessionLocal()
    alerts = []

    try:
        now = datetime.now(timezone.utc)
        window_30d = now - timedelta(days=30)
        window_7d = now - timedelta(days=7)

        # Get 30-day average Goldstein per country
        baselines = db.execute(text("""
            SELECT country_code,
                   AVG(goldstein_scale) as avg_gold,
                   STDDEV(goldstein_scale) as std_gold,
                   COUNT(*) as cnt
            FROM geopolitical_events
            WHERE event_date >= :start AND event_date < :recent
              AND country_code IS NOT NULL
              AND goldstein_scale IS NOT NULL
            GROUP BY country_code
            HAVING COUNT(*) >= 20
        """), {"start": window_30d, "recent": window_7d}).fetchall()

        baseline_map = {row[0]: {"mean": row[1], "std": row[2] or 1.0, "count": row[3]} for row in baselines}

        # Get last 7-day averages
        recent = db.execute(text("""
            SELECT country_code,
                   AVG(goldstein_scale) as avg_gold,
                   COUNT(*) as cnt
            FROM geopolitical_events
            WHERE event_date >= :start
              AND country_code IS NOT NULL
              AND goldstein_scale IS NOT NULL
            GROUP BY country_code
            HAVING COUNT(*) >= 5
        """), {"start": window_7d}).fetchall()

        for row in recent:
            code, recent_avg, recent_cnt = row[0], row[1], row[2]
            if code not in baseline_map:
                continue

            base = baseline_map[code]
            std = base["std"] if base["std"] > 0 else 1.0
            shift = recent_avg - base["mean"]
            z_score = shift / std

            if abs(z_score) >= 2.0:
                if shift < 0:
                    direction = "deterioration"
                    alert_type = "escalation"
                else:
                    direction = "improvement"
                    alert_type = "de_escalation"

                severity = float(min(1.0, abs(z_score) / 4.0))

                alerts.append({
                    "alert_type": alert_type,
                    "severity": severity,
                    "domain": "geopolitical",
                    "title": f"Goldstein {direction} in {code}: {recent_avg:.1f} vs baseline {base['mean']:.1f}",
                    "description": f"7-day average Goldstein score ({recent_avg:.1f}) has shifted significantly from the 30-day baseline ({base['mean']:.1f}). Z-score: {z_score:.1f}. This indicates a measurable {direction} in conflict/cooperation dynamics.",
                    "country_code": code,
                    "evidence": {
                        "z_score": round(z_score, 2),
                        "recent_avg": round(recent_avg, 2),
                        "baseline_avg": round(base["mean"], 2),
                        "baseline_std": round(std, 2),
                        "shift": round(shift, 2),
                    },
                })

        for alert_data in alerts:
            alert = Alert(**alert_data)
            db.add(alert)
        db.commit()

    except Exception as e:
        logger.error(f"Goldstein anomaly detection error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Goldstein anomaly detection: {len(alerts)} alerts generated")
    return alerts


def detect_cyber_anomalies():
    """
    Flag spikes in cyber threat activity — new malware families, CVE surges,
    or unusual targeting patterns.
    """
    db: Session = SessionLocal()
    alerts = []

    try:
        now = datetime.now(timezone.utc)
        window_7d = now - timedelta(days=7)
        window_1d = now - timedelta(days=1)

        # Check for new malware families in the last 24 hours
        recent_families = db.execute(text("""
            SELECT malware_family, COUNT(*) as cnt
            FROM cyber_threats
            WHERE created_at >= :recent
              AND malware_family IS NOT NULL
            GROUP BY malware_family
        """), {"recent": window_1d}).fetchall()

        known_families = db.execute(text("""
            SELECT DISTINCT malware_family
            FROM cyber_threats
            WHERE created_at < :recent
              AND malware_family IS NOT NULL
        """), {"recent": window_1d}).fetchall()

        known_set = {row[0] for row in known_families}

        for row in recent_families:
            family, count = row[0], row[1]
            if family not in known_set:
                alerts.append({
                    "alert_type": "novel_threat",
                    "severity": 0.7,
                    "domain": "cyber",
                    "title": f"New malware family detected: {family} ({count} indicators)",
                    "description": f"Malware family '{family}' appeared for the first time in the last 24 hours with {count} associated indicators. This was not seen in historical data.",
                    "evidence": {
                        "family": family,
                        "indicator_count": count,
                        "first_seen": now.isoformat(),
                    },
                })

        # Check for daily threat volume spike
        daily_counts = db.execute(text("""
            SELECT DATE(created_at) as day, COUNT(*) as cnt
            FROM cyber_threats
            WHERE created_at >= :start
            GROUP BY DATE(created_at)
            ORDER BY day
        """), {"start": window_7d}).fetchall()

        if len(daily_counts) >= 3:
            counts = np.array([row[1] for row in daily_counts])
            mean = np.mean(counts[:-1])
            std = np.std(counts[:-1]) if np.std(counts[:-1]) > 0 else 1.0
            latest = counts[-1]
            z = (latest - mean) / std

            if z >= 2.5:
                alerts.append({
                    "alert_type": "anomaly",
                    "severity": min(1.0, z / 5.0),
                    "domain": "cyber",
                    "title": f"Cyber threat volume spike: {latest:.0f} indicators today (z={z:.1f})",
                    "description": f"Today's threat indicator count ({latest:.0f}) is {z:.1f} standard deviations above the 7-day mean ({mean:.0f}).",
                    "evidence": {
                        "z_score": round(z, 2),
                        "today_count": int(latest),
                        "mean_7d": round(mean, 1),
                    },
                })

        for alert_data in alerts:
            alert = Alert(**alert_data)
            db.add(alert)
        db.commit()

    except Exception as e:
        logger.error(f"Cyber anomaly detection error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Cyber anomaly detection: {len(alerts)} alerts generated")
    return alerts


def detect_multivariate_anomalies():
    """
    Use IsolationForest to detect countries with anomalous combinations of
    event volume, Goldstein shift, tone, and source diversity.
    """
    db: Session = SessionLocal()
    alerts = []

    try:
        now = datetime.now(timezone.utc)
        window_7d = now - timedelta(days=7)

        rows = db.execute(text("""
            SELECT country_code,
                   COUNT(*) as event_count,
                   AVG(goldstein_scale) as avg_goldstein,
                   STDDEV(goldstein_scale) as std_goldstein,
                   AVG(avg_tone) as avg_tone,
                   COUNT(DISTINCT event_category) as category_diversity,
                   SUM(CASE WHEN event_category IN ('armed_conflict', 'mass_violence') THEN 1 ELSE 0 END) as conflict_count
            FROM geopolitical_events
            WHERE event_date >= :start
              AND country_code IS NOT NULL
              AND goldstein_scale IS NOT NULL
            GROUP BY country_code
            HAVING COUNT(*) >= 10
        """), {"start": window_7d}).fetchall()

        if len(rows) < 5:
            return alerts

        country_codes = [r[0] for r in rows]
        features = np.array([
            [r[1], r[2] or 0, r[3] or 0, r[4] or 0, r[5], r[6]]
            for r in rows
        ], dtype=np.float64)

        from sklearn.preprocessing import StandardScaler
        scaler = StandardScaler()
        features_scaled = scaler.fit_transform(features)

        iso_forest = IsolationForest(
            n_estimators=100, contamination=0.1, random_state=42
        )
        predictions = iso_forest.fit_predict(features_scaled)
        scores = iso_forest.decision_function(features_scaled)

        for i, (pred, score) in enumerate(zip(predictions, scores)):
            if pred == -1:
                cc = country_codes[i]
                r = rows[i]
                severity = float(min(1.0, max(0.3, -score)))

                alerts.append({
                    "alert_type": "multivariate_anomaly",
                    "severity": round(severity, 2),
                    "domain": "geopolitical",
                    "title": f"Anomalous activity pattern in {cc}",
                    "description": (
                        f"{cc} shows an unusual combination of signals: "
                        f"{r[1]} events, avg Goldstein {r[2]:.1f}, "
                        f"{r[6]} conflict events, {r[5]} event categories active. "
                        f"Isolation score: {score:.3f}"
                    ),
                    "country_code": cc,
                    "evidence": {
                        "isolation_score": round(float(score), 4),
                        "event_count": int(r[1]),
                        "avg_goldstein": round(float(r[2] or 0), 2),
                        "conflict_events": int(r[6]),
                        "category_diversity": int(r[5]),
                    },
                })

        for alert_data in alerts:
            alert = Alert(**alert_data)
            db.add(alert)
        db.commit()

    except Exception as e:
        logger.error(f"Multivariate anomaly detection error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Multivariate anomaly detection: {len(alerts)} alerts generated")
    return alerts


async def run_anomaly_detection():
    """Main entry point for all anomaly detection."""
    logger.info("Starting anomaly detection cycle")
    event_alerts = detect_event_volume_anomalies()
    goldstein_alerts = detect_goldstein_anomalies()
    cyber_alerts = detect_cyber_anomalies()
    multivariate_alerts = detect_multivariate_anomalies()
    total = len(event_alerts) + len(goldstein_alerts) + len(cyber_alerts) + len(multivariate_alerts)
    logger.info(f"Anomaly detection complete: {total} total alerts")

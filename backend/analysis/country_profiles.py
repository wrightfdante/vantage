import logging
from datetime import datetime, timedelta, timezone
from collections import defaultdict

import numpy as np
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.countries import CountryProfile, CountryRelationship

logger = logging.getLogger("vantage.profiles")


def _safe_query(db, sql, params=None):
    try:
        return db.execute(text(sql), params or {}).fetchall()
    except Exception as e:
        logger.warning(f"Query failed (table may not exist yet): {e}")
        return []


def _load_alliance_members(db) -> dict[str, set[str]]:
    """Load alliance memberships from military_alliances table."""
    try:
        rows = db.execute(text(
            "SELECT DISTINCT country_a, country_b, alliance_name "
            "FROM military_alliances WHERE active = true"
        )).fetchall()
        members: dict[str, set[str]] = {}
        for a, b, name in rows:
            members.setdefault(name, set()).update([a, b])
        return members
    except Exception:
        return {}


def _compute_coping_capacity(country_code: str, econ: dict, alliances: dict[str, set[str]]) -> float:
    """Structural coping capacity score (0-1). Higher = better ability to absorb shocks.
    Based on INFORM Risk Index methodology: GDP, governance, alliance membership."""
    components = []
    weights = []

    gdp = econ.get("NY.GDP.MKTP.CD")
    pop = econ.get("SP.POP.TOTL")
    if gdp and pop and pop > 0:
        gdp_pc = gdp / pop
        components.append(min(1.0, gdp_pc / 50000))
        weights.append(0.30)

    alliance_score = 0.0
    for name in ("NATO", "European Union"):
        if country_code in alliances.get(name, set()):
            alliance_score += 0.5
    components.append(min(1.0, alliance_score))
    weights.append(0.25)

    inflation = econ.get("FP.CPI.TOTL.ZG")
    if inflation is not None:
        components.append(max(0.0, min(1.0, 1.0 - abs(inflation) / 50)))
        weights.append(0.15)

    # WGI governance indicators (if ingested)
    wgi_codes = ["GOV_WGI_GE.EST", "GOV_WGI_RL.EST", "GOV_WGI_CC.EST", "GOV_WGI_PV.EST"]
    wgi_vals = [econ.get(c) for c in wgi_codes if econ.get(c) is not None]
    if wgi_vals:
        avg_wgi = sum(wgi_vals) / len(wgi_vals)
        components.append(max(0.0, min(1.0, (avg_wgi + 2.5) / 5.0)))
        weights.append(0.20)

    debt = econ.get("GC.DOD.TOTL.GD.ZS")
    if debt is not None:
        components.append(max(0.0, min(1.0, 1.0 - debt / 150)))
        weights.append(0.10)

    if not components:
        return 0.0
    total_w = sum(weights)
    return sum(c * w for c, w in zip(components, weights)) / total_w


def rebuild_country_profiles():
    db: Session = SessionLocal()

    try:
        now = datetime.now(timezone.utc)
        d7 = now - timedelta(days=7)
        d30 = now - timedelta(days=30)

        all_country_codes = {r[0] for r in db.execute(text("SELECT code FROM countries")).fetchall()}

        # Alliance memberships for coping capacity
        alliance_members = _load_alliance_members(db)

        # ---------------------------------------------------------------
        # 1. GDELT metrics
        # ---------------------------------------------------------------
        gdelt_map = {}
        all_volumes = []
        for row in _safe_query(db, """
            SELECT country_code,
                   AVG(CASE WHEN event_date >= :d7 THEN goldstein_scale END) as gold_7d,
                   AVG(goldstein_scale) as gold_30d,
                   AVG(CASE WHEN event_date >= :d7 THEN avg_tone END) as tone_7d,
                   COUNT(CASE WHEN event_date >= :d7 THEN 1 END) as vol_7d,
                   COUNT(*) as vol_30d,
                   COUNT(CASE WHEN event_category IN ('armed_conflict','mass_violence') THEN 1 END) as conflicts_30d,
                   SUM(CASE WHEN event_category IN ('armed_conflict','mass_violence') THEN severity ELSE 0 END) as conflict_intensity
            FROM geopolitical_events
            WHERE event_date >= :d30 AND country_code IS NOT NULL
            GROUP BY country_code
        """, {"d7": d7, "d30": d30}):
            gdelt_map[row[0]] = {
                "gold_7d": row[1], "gold_30d": row[2], "tone_7d": row[3],
                "vol_7d": row[4], "vol_30d": row[5],
                "conflicts": row[6], "conflict_intensity": row[7],
            }
            all_volumes.append(row[5])

        vol_mean = float(np.mean(all_volumes)) if all_volumes else 1.0
        vol_std = max(float(np.std(all_volumes)), 1.0) if all_volumes else 1.0

        # ---------------------------------------------------------------
        # 2. Cyber threat metrics (threats per targeted / attributed country)
        # ---------------------------------------------------------------
        cyber_threat_map = defaultdict(int)
        for row in _safe_query(db, """
            SELECT attributed_country, COUNT(*) as cnt
            FROM cyber_threats
            WHERE created_at >= :d30 AND attributed_country IS NOT NULL
            GROUP BY attributed_country
        """, {"d30": d30}):
            cyber_threat_map[row[0]] = row[1]

        # Cyber attributions (APT groups per sponsoring country)
        cyber_attr_map = defaultdict(list)
        for row in _safe_query(db, """
            SELECT country_code, actor_name, primary_motivation,
                   known_ttps, known_malware
            FROM cyber_attributions
            WHERE active = true AND country_code IS NOT NULL
        """):
            cyber_attr_map[row[0]].append({
                "name": row[1], "motivation": row[2],
                "ttps": row[3], "malware": row[4],
            })

        # ---------------------------------------------------------------
        # 3. Economic indicators
        # ---------------------------------------------------------------
        econ_map = defaultdict(dict)
        for row in _safe_query(db, """
            SELECT country_code, indicator_code, value, year
            FROM economic_indicators
            WHERE year >= 2022
            ORDER BY country_code, indicator_code, year DESC
        """):
            code, indicator, value = row[0], row[1], row[2]
            if indicator not in econ_map[code]:
                econ_map[code][indicator] = value

        # ---------------------------------------------------------------
        # 4. Market index performance (recent 30-day returns)
        # ---------------------------------------------------------------
        market_map = {}
        for row in _safe_query(db, """
            SELECT country_code,
                   AVG(daily_return_pct) as avg_ret,
                   MIN(daily_return_pct) as worst_day,
                   STDDEV(daily_return_pct) as volatility
            FROM market_indices
            WHERE date >= :d30
            GROUP BY country_code
        """, {"d30": d30}):
            market_map[row[0]] = {
                "avg_ret": row[1] or 0,
                "worst_day": row[2] or 0,
                "volatility": row[3] or 0,
            }

        # ---------------------------------------------------------------
        # 5. Sanctions per country (program-aware: only count entries under
        #    programs that target this specific country, not entries for
        #    sanctioned individuals who happen to live there)
        # ---------------------------------------------------------------
        sanctions_map = defaultdict(int)
        sanction_rows = _safe_query(db, """
            SELECT program, country_code, COUNT(*) as cnt
            FROM sanction_entries
            WHERE active = true AND program IS NOT NULL AND country_code IS NOT NULL
            GROUP BY program, country_code
        """)
        _prog_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        _prog_totals: dict[str, int] = defaultdict(int)
        for prog, cc, cnt in sanction_rows:
            _prog_counts[prog][cc] += cnt
            _prog_totals[prog] += cnt
        for prog, cc_counts in _prog_counts.items():
            total = _prog_totals[prog]
            if total < 5:
                continue
            for cc, cnt in cc_counts.items():
                if cnt / total > 0.5:
                    sanctions_map[cc] += total
                    break

        # ---------------------------------------------------------------
        # 6. Conflict zones
        # ---------------------------------------------------------------
        conflict_zone_map = defaultdict(list)
        for row in _safe_query(db, """
            SELECT name, countries_involved, primary_country, status,
                   conflict_type, total_fatalities, civilian_fatalities,
                   displaced_persons, intensity_score, trend
            FROM conflict_zones
        """):
            zone = {
                "name": row[0], "countries": row[1] or [], "primary": row[2],
                "status": row[3], "type": row[4],
                "fatalities": row[5] or 0, "civilians": row[6] or 0,
                "displaced": row[7] or 0, "intensity": row[8] or 0,
                "trend": row[9],
            }
            if zone["primary"]:
                conflict_zone_map[zone["primary"]].append(zone)
            for cc in (zone["countries"] or []):
                if cc != zone["primary"]:
                    conflict_zone_map[cc].append(zone)

        # ---------------------------------------------------------------
        # 7. News sentiment & event types per country
        # ---------------------------------------------------------------
        news_map = defaultdict(lambda: {
            "count": 0, "avg_sent": 0, "neg_count": 0,
            "conflict_count": 0, "cyber_count": 0,
            "unrest_count": 0, "political_count": 0,
            "max_severity": 0,
        })
        for row in _safe_query(db, """
            SELECT primary_country,
                   COUNT(*) as cnt,
                   AVG(sentiment_score) as avg_sent,
                   COUNT(CASE WHEN sentiment_score < -0.3 THEN 1 END) as neg,
                   COUNT(CASE WHEN event_type = 'conflict' THEN 1 END) as conflict_n,
                   COUNT(CASE WHEN event_type IN ('cyber_attack','cyber') THEN 1 END) as cyber_n,
                   COUNT(CASE WHEN event_type IN ('protest','unrest') THEN 1 END) as unrest_n,
                   COUNT(CASE WHEN event_type IN ('policy','election','diplomatic') THEN 1 END) as political_n,
                   MAX(severity) as max_sev
            FROM news_articles
            WHERE published_at >= :d30 AND primary_country IS NOT NULL AND processed = true
            GROUP BY primary_country
        """, {"d30": d30}):
            news_map[row[0]] = {
                "count": row[1], "avg_sent": row[2] or 0, "neg_count": row[3],
                "conflict_count": row[4], "cyber_count": row[5],
                "unrest_count": row[6], "political_count": row[7],
                "max_severity": row[8] or 0,
            }

        # ---------------------------------------------------------------
        # Build profiles for ALL seeded countries
        # ---------------------------------------------------------------
        built = 0
        for country_code in all_country_codes:
            g = gdelt_map.get(country_code, {})
            e = econ_map.get(country_code, {})
            m = market_map.get(country_code, {})
            n = news_map.get(country_code, news_map.default_factory())
            zones = conflict_zone_map.get(country_code, [])
            apt_groups = cyber_attr_map.get(country_code, [])
            sanction_count = sanctions_map.get(country_code, 0)
            threat_count = cyber_threat_map.get(country_code, 0)

            # Data-availability baseline: countries with data but benign
            # indicators should score higher than countries with zero data.
            has_econ = bool(e)
            has_news = n["count"] > 0
            has_gdelt = bool(g)

            # === CONFLICT RISK (0-100) ===
            conflict_risk = 0.0

            # Conflict zones contribution (kinetic only — cyber goes to cyber_risk)
            for z in zones:
                if z["type"] in ("cyber_conflict", "cyber"):
                    continue
                status_scores = {
                    "active_combat": 40, "escalating": 35,
                    "ceasefire": 15, "frozen": 10, "resolved": 2,
                    "tensions": 8, "stalemate": 25, "active": 30,
                }
                conflict_risk += status_scores.get(z["status"], 5)
                conflict_risk += min(20, z["intensity"] * 20)
                if z["fatalities"] > 100000:
                    conflict_risk += 15
                elif z["fatalities"] > 10000:
                    conflict_risk += 10
                elif z["fatalities"] > 1000:
                    conflict_risk += 5
                if z["trend"] == "escalating":
                    conflict_risk += 10

            # GDELT conflict events
            gold = g.get("gold_30d")
            if gold is not None and gold < 0:
                conflict_risk += min(15, abs(gold) * 3)
            gdelt_conflicts = g.get("conflicts", 0)
            if gdelt_conflicts > 0:
                conflict_risk += min(10, gdelt_conflicts * 0.5)

            # News conflict articles (volume-normalized)
            n_total = max(n["count"], 1)
            if n["conflict_count"] > 0:
                conflict_rate = n["conflict_count"] / n_total
                if conflict_rate > 0.15:
                    conflict_risk += 10
                else:
                    conflict_risk += min(8, conflict_rate * 50)

            conflict_risk = min(100, conflict_risk)

            # === CYBER RISK (0-100) ===
            cyber_risk = 0.0

            # Cyber conflict zones (from kinetic conflict_risk exclusion)
            for z in zones:
                if z["type"] in ("cyber_conflict", "cyber"):
                    cyber_risk += min(15, z["intensity"] * 20)

            # APT groups attributed to this country
            apt_count = len(apt_groups)
            if apt_count > 10:
                cyber_risk += 40
            elif apt_count > 5:
                cyber_risk += 25
            elif apt_count > 0:
                cyber_risk += apt_count * 4

            # Cyber threats targeting/attributed
            if threat_count > 50:
                cyber_risk += 30
            elif threat_count > 10:
                cyber_risk += 20
            elif threat_count > 0:
                cyber_risk += min(15, threat_count * 2)

            # News cyber articles (volume-normalized)
            if n["cyber_count"] > 0:
                cyber_rate = n["cyber_count"] / n_total
                if cyber_rate > 0.10:
                    cyber_risk += 15
                else:
                    cyber_risk += min(12, cyber_rate * 100)

            # State-sponsored motivation bumps
            espionage_groups = [a for a in apt_groups if a.get("motivation") in ("espionage", "sabotage")]
            if len(espionage_groups) > 3:
                cyber_risk += 15

            cyber_risk = min(100, cyber_risk)

            # === ECONOMIC RISK (0-100) ===
            economic_risk = 0.0

            if has_econ:
                economic_risk += 3  # baseline: economy exists, inherent risk

            gdp_growth = e.get("NY.GDP.MKTP.KD.ZG")
            if gdp_growth is not None:
                if gdp_growth < -5:
                    economic_risk += 40
                elif gdp_growth < 0:
                    economic_risk += 30
                elif gdp_growth < 1:
                    economic_risk += 15
                elif gdp_growth < 3:
                    economic_risk += 5

            debt_gdp = e.get("GC.DOD.TOTL.GD.ZS")
            if debt_gdp is not None:
                if debt_gdp > 150:
                    economic_risk += 25
                elif debt_gdp > 100:
                    economic_risk += 20
                elif debt_gdp > 60:
                    economic_risk += 10

            inflation = e.get("FP.CPI.TOTL.ZG")
            if inflation is not None:
                if inflation > 50:
                    economic_risk += 30
                elif inflation > 20:
                    economic_risk += 25
                elif inflation > 10:
                    economic_risk += 15
                elif inflation > 5:
                    economic_risk += 5

            # Market volatility / drawdown
            if m.get("worst_day", 0) < -5:
                economic_risk += 10
            if m.get("volatility", 0) > 3:
                economic_risk += 5

            # Sanctions economic pressure
            if sanction_count > 500:
                economic_risk += 20
            elif sanction_count > 100:
                economic_risk += 15
            elif sanction_count > 10:
                economic_risk += 8
            elif sanction_count > 0:
                economic_risk += 3

            economic_risk = min(100, economic_risk)

            # === POLITICAL RISK (0-100) ===
            political_risk = 0.0

            if has_news:
                political_risk += 2  # baseline: country in the news cycle

            # News sentiment (negative media = political instability signal)
            if n["count"] > 0:
                neg_ratio = n["neg_count"] / max(n["count"], 1)
                if neg_ratio > 0.6:
                    political_risk += 25
                elif neg_ratio > 0.3:
                    political_risk += 15
                if n["avg_sent"] < -0.5:
                    political_risk += 15
                elif n["avg_sent"] < -0.2:
                    political_risk += 8

            # Sanctions programs = political isolation
            if sanction_count > 200:
                political_risk += 25
            elif sanction_count > 50:
                political_risk += 15
            elif sanction_count > 0:
                political_risk += 5

            # Political-category news (volume-normalized)
            if n["political_count"] > 0:
                political_rate = n["political_count"] / n_total
                if political_rate > 0.15:
                    political_risk += 10
                else:
                    political_risk += min(8, political_rate * 50)

            # Event tone signal
            tone = g.get("tone_7d")
            if tone is not None and tone < -3:
                political_risk += 15
            elif tone is not None and tone < -1:
                political_risk += 5
            vol_anomaly = 0.0
            if g.get("vol_30d") and vol_std > 0:
                vol_anomaly = (g["vol_30d"] - vol_mean) / vol_std

            political_risk = min(100, political_risk)

            # === CIVIL UNREST RISK (0-100) ===
            civil_unrest = 0.0

            # Civil war / insurgency conflict zones
            for z in zones:
                if z["type"] in ("civil_war", "insurgency", "ethnic_conflict", "separatist"):
                    civil_unrest += 30
                    if z["displaced"] > 1000000:
                        civil_unrest += 20
                    elif z["displaced"] > 100000:
                        civil_unrest += 10

            # News protest / unrest articles (volume-normalized)
            if n["unrest_count"] > 0:
                unrest_rate = n["unrest_count"] / n_total
                if unrest_rate > 0.10:
                    civil_unrest += 20
                else:
                    civil_unrest += min(15, unrest_rate * 150)

            # GDELT proxy
            if gdelt_conflicts > 5:
                civil_unrest += 10

            civil_unrest = min(100, civil_unrest)

            # === OVERALL COMPOSITE ===
            overall = (
                conflict_risk * 0.25 +
                economic_risk * 0.22 +
                political_risk * 0.22 +
                civil_unrest * 0.18 +
                cyber_risk * 0.13
            )

            # === COPING CAPACITY DAMPENER (INFORM methodology) ===
            # Countries with high structural coping (GDP, alliances, governance)
            # absorb event-based signals better — reduces noise from news volume
            coping = _compute_coping_capacity(country_code, e, alliance_members)
            overall = overall * (1.0 - coping * 0.4)

            # === ASSESSMENT TEXT ===
            parts = []
            if conflict_risk >= 60:
                zone_names = [z["name"] for z in zones if z["status"] in ("active_combat", "escalating")]
                if zone_names:
                    parts.append(f"Active conflict zones: {', '.join(zone_names[:3])}")
                else:
                    parts.append("Elevated conflict indicators")

            if cyber_risk >= 40:
                parts.append(f"{apt_count} attributed APT groups, {threat_count} threat indicators (30d)")

            if economic_risk >= 50:
                econ_detail = []
                if inflation and inflation > 10:
                    econ_detail.append(f"inflation {inflation:.1f}%")
                if debt_gdp and debt_gdp > 80:
                    econ_detail.append(f"debt/GDP {debt_gdp:.0f}%")
                if sanction_count > 50:
                    econ_detail.append(f"{sanction_count} active sanctions")
                parts.append("Economic stress: " + ", ".join(econ_detail) if econ_detail else "Economic stress signals")

            if political_risk >= 40:
                if n["count"] > 0 and n["avg_sent"] < -0.3:
                    parts.append(f"Negative media sentiment ({n['avg_sent']:.2f} avg)")
                elif sanction_count > 100:
                    parts.append(f"Politically isolated ({sanction_count} sanctions)")

            if civil_unrest >= 40:
                civil_zones = [z for z in zones if z["type"] in ("civil_war", "insurgency")]
                displaced_total = sum(z["displaced"] for z in zones)
                if civil_zones:
                    parts.append(f"Internal conflict ({civil_zones[0]['type'].replace('_',' ')})")
                if displaced_total > 100000:
                    disp_str = f"{displaced_total/1e6:.1f}M" if displaced_total >= 1e6 else f"{displaced_total/1e3:.0f}K"
                    parts.append(f"{disp_str} displaced persons")

            if vol_anomaly > 2:
                parts.append(f"Event volume {vol_anomaly:.1f}σ above baseline")

            assessment = ". ".join(parts) + "." if parts else "Within normal parameters."

            # Collect APT group names and merged TTPs
            apt_names = [a["name"] for a in apt_groups[:20]]
            all_ttps = []
            for a in apt_groups:
                if a.get("ttps"):
                    all_ttps.extend(a["ttps"] if isinstance(a["ttps"], list) else [])
            ttp_counts = defaultdict(int)
            for t in all_ttps:
                ttp_counts[t] += 1
            top_ttps = sorted(ttp_counts, key=ttp_counts.get, reverse=True)[:10]

            active_conflict_count = len([z for z in zones if z["status"] in ("active_combat", "escalating")])

            profile_data = {
                "country_code": country_code,
                "overall_risk": round(overall, 1),
                "conflict_risk": round(conflict_risk, 1),
                "cyber_risk": round(cyber_risk, 1),
                "economic_risk": round(economic_risk, 1),
                "political_risk": round(political_risk, 1),
                "civil_unrest_risk": round(civil_unrest, 1),
                "goldstein_avg_7d": round(g.get("gold_7d", 0) or 0, 2),
                "goldstein_avg_30d": round(g.get("gold_30d", 0) or 0, 2),
                "event_volume_7d": g.get("vol_7d", 0),
                "event_volume_30d": g.get("vol_30d", 0),
                "event_volume_anomaly": round(vol_anomaly, 2),
                "tone_avg_7d": round(g.get("tone_7d", 0) or 0, 2),
                "active_conflicts": active_conflict_count,
                "conflict_intensity": round(max((z["intensity"] for z in zones), default=0), 2),
                "gdp_current": e.get("NY.GDP.MKTP.CD"),
                "debt_to_gdp": debt_gdp,
                "inflation_latest": inflation,
                "sanctions_active": sanction_count,
                "cyber_attacks_30d": threat_count,
                "known_apt_groups": apt_names or None,
                "primary_ttps": top_ttps or None,
                "assessment": assessment,
            }

            stmt = insert(CountryProfile).values(**profile_data)
            stmt = stmt.on_conflict_do_update(
                index_elements=["country_code"],
                set_={k: v for k, v in profile_data.items() if k != "country_code"}
            )
            db.execute(stmt)
            built += 1

        db.commit()
        logger.info(f"Rebuilt profiles for {built} countries")

    except Exception as e:
        logger.error(f"Profile rebuild error: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()


def rebuild_relationships():
    """
    Build country-to-country relationship scores from GDELT event data.
    Uses Goldstein scale to measure cooperation vs conflict between pairs.
    """
    db: Session = SessionLocal()

    try:
        d30 = datetime.now(timezone.utc) - timedelta(days=30)

        pairs = db.execute(text("""
            SELECT actor1_country, actor2_country,
                   AVG(CASE WHEN goldstein_scale > 0 THEN goldstein_scale ELSE 0 END) as coop,
                   AVG(CASE WHEN goldstein_scale < 0 THEN ABS(goldstein_scale) ELSE 0 END) as conflict,
                   AVG(goldstein_scale) as net,
                   COUNT(*) as volume
            FROM geopolitical_events
            WHERE event_date >= :d30
              AND actor1_country IS NOT NULL
              AND actor2_country IS NOT NULL
              AND actor1_country != actor2_country
            GROUP BY actor1_country, actor2_country
            HAVING COUNT(*) >= 5
        """), {"d30": d30}).fetchall()

        for row in pairs:
            a, b = sorted([row[0], row[1]])
            coop, conflict, net, volume = row[2], row[3], row[4], row[5]

            if net > 2:
                rel_type = "allied"
            elif net > 0:
                rel_type = "cooperative"
            elif net > -2:
                rel_type = "neutral"
            elif net > -5:
                rel_type = "tense"
            else:
                rel_type = "adversarial"

            rel_data = {
                "country_a": a,
                "country_b": b,
                "cooperation_score": round(coop, 2),
                "conflict_score": round(conflict, 2),
                "net_score": round(net, 2),
                "interaction_volume": volume,
                "relationship_type": rel_type,
            }

            stmt = insert(CountryRelationship).values(**rel_data)
            stmt = stmt.on_conflict_do_update(
                index_elements=["country_a", "country_b"],
                set_={k: v for k, v in rel_data.items() if k not in ("country_a", "country_b")}
            )
            db.execute(stmt)

        db.commit()
        logger.info(f"Rebuilt {len(pairs)} country relationships")

    except Exception as e:
        logger.error(f"Relationship rebuild error: {e}")
        db.rollback()
    finally:
        db.close()


async def run_profile_rebuild():
    """Main entry point for profile and relationship rebuild."""
    logger.info("Starting country profile rebuild")
    rebuild_country_profiles()
    rebuild_relationships()
    logger.info("Country profile rebuild complete")

import logging
import math
from datetime import datetime, timedelta, timezone
from collections import defaultdict

import numpy as np
from scipy import stats
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import SessionLocal
import backend.models  # noqa: F401 — ensure all SQLAlchemy mappers are loaded
from backend.models.countries import Country, CountryProfile
from backend.models.indicators import Correlation, Alert, EconomicIndicator

logger = logging.getLogger("vantage.correlation")


def correlate_conflict_cyber(window_days: int = 30):
    """
    Detect statistical correlation between geopolitical conflict escalation
    and cyber threat activity for the same country or country pair.

    Looks for temporal patterns: does a spike in conflict events for country X
    precede or coincide with a spike in cyber threats attributed to country X?
    """
    db: Session = SessionLocal()
    correlations = []

    try:
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=window_days)

        # Daily conflict intensity per country (sum of negative Goldstein events)
        conflict_daily = db.execute(text("""
            SELECT country_code,
                   DATE(event_date) as day,
                   SUM(CASE WHEN goldstein_scale < 0 THEN ABS(goldstein_scale) ELSE 0 END) as conflict_intensity,
                   COUNT(*) as event_count
            FROM geopolitical_events
            WHERE event_date >= :start
              AND country_code IS NOT NULL
            GROUP BY country_code, DATE(event_date)
            ORDER BY country_code, day
        """), {"start": start}).fetchall()

        # Daily cyber threat volume per attributed country
        cyber_daily = db.execute(text("""
            SELECT attributed_country,
                   DATE(created_at) as day,
                   COUNT(*) as threat_count
            FROM cyber_threats
            WHERE created_at >= :start
              AND attributed_country IS NOT NULL
            GROUP BY attributed_country, DATE(created_at)
            ORDER BY attributed_country, day
        """), {"start": start}).fetchall()

        # Build time series per country
        conflict_series = defaultdict(dict)
        for row in conflict_daily:
            conflict_series[row[0]][str(row[1])] = row[2]

        cyber_series = defaultdict(dict)
        for row in cyber_daily:
            cyber_series[row[0]][str(row[1])] = row[2]

        # Find countries that appear in both datasets
        common_countries = set(conflict_series.keys()) & set(cyber_series.keys())

        for country in common_countries:
            conf = conflict_series[country]
            cyb = cyber_series[country]

            # Align time series to same dates
            all_dates = sorted(set(conf.keys()) | set(cyb.keys()))
            if len(all_dates) < 7:
                continue

            conf_values = np.array([conf.get(d, 0) for d in all_dates], dtype=float)
            cyb_values = np.array([cyb.get(d, 0) for d in all_dates], dtype=float)

            # Skip if either series is flat
            if np.std(conf_values) == 0 or np.std(cyb_values) == 0:
                continue

            # Same-day correlation
            r, p_value = stats.pearsonr(conf_values, cyb_values)

            if abs(r) >= 0.5 and p_value < 0.05:
                correlations.append({
                    "domain_a": "geopolitical",
                    "domain_b": "cyber",
                    "country_code": country,
                    "correlation_type": "temporal",
                    "strength": abs(round(r, 3)),
                    "confidence": round(1 - p_value, 3),
                    "lag_hours": 0,
                    "description": f"Conflict intensity and cyber threat volume are {'positively' if r > 0 else 'inversely'} correlated (r={r:.2f}, p={p_value:.4f}) for {country} over the last {window_days} days.",
                    "evidence_a": {"type": "conflict_intensity", "data_points": len(all_dates)},
                    "evidence_b": {"type": "cyber_threats", "data_points": len(all_dates)},
                })

            # Lagged correlation (conflict leads cyber by 1-3 days)
            for lag in [1, 2, 3]:
                if len(conf_values) <= lag:
                    continue
                conf_lagged = conf_values[:-lag]
                cyb_lagged = cyb_values[lag:]

                if np.std(conf_lagged) == 0 or np.std(cyb_lagged) == 0:
                    continue

                r_lag, p_lag = stats.pearsonr(conf_lagged, cyb_lagged)

                if abs(r_lag) >= 0.5 and p_lag < 0.05 and abs(r_lag) > abs(r):
                    correlations.append({
                        "domain_a": "geopolitical",
                        "domain_b": "cyber",
                        "country_code": country,
                        "correlation_type": "causal_candidate",
                        "strength": abs(round(r_lag, 3)),
                        "confidence": round(1 - p_lag, 3),
                        "lag_hours": lag * 24,
                        "description": f"Conflict escalation in {country} appears to precede cyber threat activity by {lag} day(s) (r={r_lag:.2f}, p={p_lag:.4f}). Possible operational indicator.",
                        "evidence_a": {"type": "conflict_intensity", "lag_days": lag},
                        "evidence_b": {"type": "cyber_threats"},
                    })

        # Save correlations
        for corr_data in correlations:
            corr = Correlation(**corr_data)
            db.add(corr)

        # Generate alerts for strong correlations
        for corr_data in correlations:
            if corr_data["strength"] >= 0.7:
                alert = Alert(
                    alert_type="correlation",
                    severity=corr_data["strength"],
                    domain="cross_domain",
                    title=f"Strong conflict-cyber correlation detected for {corr_data['country_code']}",
                    description=corr_data["description"],
                    country_code=corr_data["country_code"],
                    evidence=corr_data,
                )
                db.add(alert)

        db.commit()

    except Exception as e:
        logger.error(f"Conflict-cyber correlation error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Conflict-cyber correlation: {len(correlations)} correlations found")
    return correlations


def correlate_economic_conflict(window_days: int = 90):
    """
    Detect correlation between economic deterioration and conflict escalation.
    Countries with declining GDP growth + rising military spending + rising event
    volume are flagged as compound risk.
    """
    db: Session = SessionLocal()
    alerts = []
    correlations_created = []

    try:
        db.execute(text("DELETE FROM alerts WHERE alert_type = 'correlation' AND domain = 'cross_domain' AND title LIKE 'Compound economic risk%'"))
        db.execute(text("DELETE FROM correlations WHERE domain_a = 'economic' AND domain_b = 'geopolitical' AND correlation_type = 'compound_risk'"))
        db.commit()

        # Get countries with declining economic indicators
        economic_flags = db.execute(text("""
            SELECT e1.country_code,
                   e1.indicator_code,
                   e1.value as recent_value,
                   e2.value as prior_value
            FROM economic_indicators e1
            JOIN economic_indicators e2
              ON e1.country_code = e2.country_code
              AND e1.indicator_code = e2.indicator_code
              AND e1.year = e2.year + 1
            WHERE e1.indicator_code IN ('NY.GDP.MKTP.KD.ZG', 'GC.DOD.TOTL.GD.ZS', 'MS.MIL.XPND.GD.ZS')
              AND e1.year >= 2022
            ORDER BY e1.country_code
        """)).fetchall()

        # Group flags by country
        country_flags = defaultdict(list)
        for row in economic_flags:
            code, indicator, recent, prior = row[0], row[1], row[2], row[3]
            if recent is None or prior is None:
                continue

            flagged = False
            if indicator == "NY.GDP.MKTP.KD.ZG" and recent < prior and recent < -0.5:
                flagged = True
                country_flags[code].append(("gdp_declining", recent, prior))
            elif indicator == "GC.DOD.TOTL.GD.ZS" and recent > prior * 1.15 and recent > 40:
                flagged = True
                country_flags[code].append(("debt_rising", recent, prior))
            elif indicator == "MS.MIL.XPND.GD.ZS" and recent > prior * 1.1 and recent > 2.0:
                flagged = True
                country_flags[code].append(("military_spending_rising", recent, prior))

        # Deduplicate flags by type per country (keep most recent value)
        for code in list(country_flags.keys()):
            seen_types = {}
            for f in country_flags[code]:
                if f[0] not in seen_types:
                    seen_types[f[0]] = f
            country_flags[code] = list(seen_types.values())

        # Countries with 2+ economic warning signals get a compound risk alert
        for code, flags in country_flags.items():
            if len(flags) >= 2:
                flag_descriptions = []
                for f in flags:
                    if f[0] == "gdp_declining":
                        flag_descriptions.append(f"GDP declining ({f[1]:.1f}%)")
                    elif f[0] == "debt_rising":
                        flag_descriptions.append(f"debt surging ({f[1]:.1f}% of GDP)")
                    elif f[0] == "military_spending_rising":
                        flag_descriptions.append(f"military spending up ({f[1]:.1f}% of GDP)")
                title = f"{code}: {' while '.join(flag_descriptions)}"

                alert = Alert(
                    alert_type="correlation",
                    severity=min(1.0, 0.3 * len(flags)),
                    domain="cross_domain",
                    title=title,
                    description=f"{code} shows {len(flags)} concurrent economic warning signals: {title}. These patterns have historically preceded instability.",
                    country_code=code,
                    evidence={"flags": [{"type": f[0], "current": f[1], "prior": f[2]} for f in flags]},
                )
                db.add(alert)
                alerts.append(alert)

                corr = Correlation(
                    domain_a="economic",
                    domain_b="geopolitical",
                    country_code=code,
                    correlation_type="compound_risk",
                    strength=min(1.0, 0.3 * len(flags)),
                    confidence=0.6,
                    lag_hours=0,
                    description=title,
                    evidence_a={"flags": [{"type": f[0], "current": f[1], "prior": f[2]} for f in flags]},
                    evidence_b={"signal_count": len(flags)},
                )
                db.add(corr)
                correlations_created.append(corr)

        db.commit()

    except Exception as e:
        logger.error(f"Economic-conflict correlation error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Economic-conflict correlation: {len(alerts)} alerts, {len(correlations_created)} correlations")
    return correlations_created


def correlate_cyber_sanctions(window_days: int = 90):
    """Countries under heavy sanctions showing elevated cyber activity."""
    db = SessionLocal()
    correlations_created = []
    try:
        # Count cyber threats per country
        cyber_counts = db.execute(text("""
            SELECT attributed_country, COUNT(*) as cnt
            FROM cyber_threats
            WHERE attributed_country IS NOT NULL
            GROUP BY attributed_country
            ORDER BY cnt DESC
        """)).fetchall()

        cyber_map = {row[0]: row[1] for row in cyber_counts}

        # Check which high-cyber countries also have sanctions
        sanctioned_countries = set()
        try:
            sanc_data = db.execute(text("""
                SELECT DISTINCT country_code FROM sanction_entries WHERE active = true AND country_code IS NOT NULL
            """)).fetchall()
            for row in sanc_data:
                if row[0]:
                    sanctioned_countries.add(row[0].upper())
        except Exception:
            pass

        for country, cyber_count in cyber_map.items():
            if country in sanctioned_countries and cyber_count >= 5:
                strength = min(1.0, cyber_count / 50.0)
                corr = Correlation(
                    domain_a="cyber",
                    domain_b="sanctions",
                    country_code=country,
                    correlation_type="sanctions_cyber_nexus",
                    strength=round(strength, 3),
                    confidence=0.7,
                    lag_hours=0,
                    description=f"{country}: {cyber_count} cyber threat indicators linked to sanctioned entity operations",
                    evidence_a={"cyber_threats": cyber_count},
                    evidence_b={"sanctioned": True},
                )
                db.add(corr)
                correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Cyber-sanctions correlation error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Cyber-sanctions correlation: {len(correlations_created)} found")
    return correlations_created


def correlate_market_conflict():
    """Market drops coinciding with conflict zones."""
    db = SessionLocal()
    correlations_created = []
    try:
        # Find countries with active conflicts
        conflict_countries = db.execute(text("""
            SELECT DISTINCT primary_country FROM conflict_zones
            WHERE status IN ('active_combat', 'escalating') AND primary_country IS NOT NULL
        """)).fetchall()
        conflict_set = {row[0] for row in conflict_countries}

        # Check market indices for those countries
        for country in conflict_set:
            market = db.execute(text("""
                SELECT AVG(daily_return_pct) as avg_return, COUNT(*) as days
                FROM market_indices
                WHERE country_code = :code AND date >= CURRENT_DATE - INTERVAL '30 days'
            """), {"code": country}).fetchone()

            if market and market[0] is not None and market[1] >= 5:
                avg_return = float(market[0])
                if avg_return < -0.5:  # Negative average daily return
                    corr = Correlation(
                        domain_a="financial",
                        domain_b="conflict",
                        country_code=country,
                        correlation_type="conflict_market_impact",
                        strength=min(1.0, abs(avg_return) / 2.0),
                        confidence=0.65,
                        lag_hours=0,
                        description=f"{country}: Market avg daily return {avg_return:.2f}% during active conflict period",
                        evidence_a={"avg_daily_return": round(avg_return, 3), "trading_days": int(market[1])},
                        evidence_b={"conflict_status": "active"},
                    )
                    db.add(corr)
                    correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Market-conflict correlation error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Market-conflict correlation: {len(correlations_created)} found")
    return correlations_created


def correlate_news_sentiment():
    """Negative news sentiment clusters correlating with country risk."""
    db = SessionLocal()
    correlations_created = []
    try:
        from backend.models.news import NewsArticle

        d7 = datetime.now(timezone.utc) - timedelta(days=7)

        # Get average sentiment per country from recent news
        articles = db.query(NewsArticle).filter(
            NewsArticle.published_at >= d7,
            NewsArticle.sentiment_score.isnot(None),
            NewsArticle.country_codes.isnot(None),
        ).all()

        country_sentiments = defaultdict(list)
        for art in articles:
            codes = art.country_codes if isinstance(art.country_codes, list) else []
            for code in codes:
                if code:
                    country_sentiments[code].append(art.sentiment_score)

        for country, sentiments in country_sentiments.items():
            if len(sentiments) < 3:
                continue
            avg_sent = float(np.mean(sentiments))
            if avg_sent < -0.3:
                corr = Correlation(
                    domain_a="media",
                    domain_b="geopolitical",
                    country_code=country,
                    correlation_type="negative_sentiment_cluster",
                    strength=min(1.0, abs(avg_sent)),
                    confidence=min(1.0, len(sentiments) / 10.0),
                    lag_hours=0,
                    description=f"{country}: Persistent negative media sentiment (avg {avg_sent:.2f}) across {len(sentiments)} articles in 7 days",
                    evidence_a={"avg_sentiment": round(avg_sent, 3), "article_count": len(sentiments)},
                    evidence_b={"period": "7d"},
                )
                db.add(corr)
                correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"News sentiment correlation error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"News sentiment correlation: {len(correlations_created)} found")
    return correlations_created


def _get_sanctioned_countries(db) -> set:
    """Return countries that are actual sanctions targets, not countries where
    sanctioned individuals happen to live. A country is a target if >50% of
    a sanctions program's entries share that country_code."""
    try:
        from collections import defaultdict
        rows = db.execute(text(
            "SELECT program, country_code, COUNT(*) FROM sanction_entries "
            "WHERE active = true AND program IS NOT NULL AND country_code IS NOT NULL "
            "GROUP BY program, country_code"
        )).fetchall()
        prog_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        prog_totals: dict[str, int] = defaultdict(int)
        for prog, cc, cnt in rows:
            prog_counts[prog][cc] += cnt
            prog_totals[prog] += cnt
        targets: set = set()
        for prog, cc_counts in prog_counts.items():
            total = prog_totals[prog]
            if total < 5:
                continue
            for cc, cnt in cc_counts.items():
                if cnt / total > 0.5:
                    targets.add(cc)
                    break
        if targets:
            return targets
    except Exception:
        pass
    return {"RUS", "IRN", "PRK", "SYR", "CUB", "VEN", "BLR", "MMR", "SDN", "LBY", "AFG"}


def correlate_trade_impact():
    """Trace how trade dependency and treasury holdings create vulnerability chains."""
    db = SessionLocal()
    correlations_created = []
    try:
        sanctioned_countries = _get_sanctioned_countries(db)

        high_deps = db.execute(text("""
            SELECT reporter_code, partner_code, export_dependency, import_dependency,
                   export_value_usd, import_value_usd, total_trade, year
            FROM trade_flows
            WHERE (export_dependency > 5 OR import_dependency > 5)
              AND year >= 2020
            ORDER BY total_trade DESC
        """)).fetchall()

        from backend.models.countries import CountryProfile
        profiles = {p.country_code: p for p in db.query(CountryProfile).all()}

        seen_pairs = set()
        for row in high_deps:
            reporter, partner, exp_dep, imp_dep, exp_val, imp_val, total, year = row
            exp_dep = exp_dep or 0
            imp_dep = imp_dep or 0
            exp_val = exp_val or 0
            imp_val = imp_val or 0
            pair_key = (reporter, partner)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)

            partner_profile = profiles.get(partner)
            partner_risk = partner_profile.overall_risk if partner_profile else 0
            is_sanctioned = partner in sanctioned_countries

            dep_type = "export" if exp_dep > imp_dep else "import"
            dep_pct = max(exp_dep, imp_dep)
            dep_val = exp_val if dep_type == "export" else imp_val

            should_flag = False
            risk_factors = []

            if is_sanctioned and dep_pct > 3:
                should_flag = True
                risk_factors.append(f"sanctioned state")
            if partner_risk > 65 and dep_pct > 10:
                should_flag = True
                risk_factors.append(f"high-risk (score {partner_risk:.0f})")
            if dep_pct > 25:
                should_flag = True
                risk_factors.append(f"concentration risk")

            if not should_flag:
                continue

            risk_label = ", ".join(risk_factors)
            desc = f"{reporter} has {dep_pct:.1f}% {dep_type} dependency on {partner} ({risk_label})"
            if is_sanctioned:
                desc += f". Active sanctions threaten ${dep_val/1e9:.1f}B in trade flows"

            confidence = 0.85 if is_sanctioned else (0.70 if partner_risk > 65 else 0.60)

            corr = Correlation(
                domain_a="trade",
                domain_b="geopolitical",
                country_code=reporter,
                correlation_type="trade_vulnerability",
                strength=min(1.0, dep_pct / 40.0),
                confidence=confidence,
                lag_hours=0,
                description=desc,
                evidence_a={"dependency_pct": round(dep_pct, 1), "type": dep_type, "partner": partner,
                            "trade_usd": dep_val, "total_bilateral": total},
                evidence_b={"partner_risk": partner_risk, "sanctioned": is_sanctioned,
                            "risk_factors": risk_factors},
            )
            db.add(corr)
            correlations_created.append(corr)

        debt_rows = db.execute(text("""
            SELECT holder_code, issuer_code, holdings_usd, holdings_pct_of_total,
                   holder_gdp_pct, year
            FROM debt_exposures
            WHERE holdings_pct_of_total > 5
              AND year >= 2020
            ORDER BY holdings_usd DESC
        """)).fetchall()

        seen_debt = set()
        for row in debt_rows:
            holder, issuer, holdings, pct_total, gdp_pct, year = row
            holdings = holdings or 0
            pct_total = pct_total or 0
            gdp_pct = gdp_pct or 0
            dkey = (holder, issuer)
            if dkey in seen_debt:
                continue
            seen_debt.add(dkey)

            if pct_total > 5:
                desc = (f"{holder} holds {pct_total:.1f}% of {issuer}'s foreign-held debt "
                        f"(${holdings/1e9:.1f}B, {gdp_pct:.1f}% of holder GDP). "
                        f"A sell-off would pressure {issuer}'s bond yields and currency.")

                corr = Correlation(
                    domain_a="financial",
                    domain_b="economic",
                    country_code=issuer,
                    correlation_type="treasury_exposure",
                    strength=min(1.0, pct_total / 30.0),
                    confidence=0.8,
                    lag_hours=0,
                    description=desc,
                    evidence_a={"holder": holder, "holdings_usd": holdings, "pct_of_total": pct_total},
                    evidence_b={"issuer": issuer, "holder_gdp_pct": gdp_pct},
                )
                db.add(corr)
                correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Trade impact correlation error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Trade impact correlation: {len(correlations_created)} found")
    return correlations_created


def build_causal_chains():
    """
    Build multi-hop causal chains by tracing interdependencies across domains.

    Example chain: Russia sanctions → oil supply disruption → energy price spike →
    European manufacturing costs → GDP impact → market downturn

    Returns list of chain dicts with steps, affected countries, and severity.
    """
    db = SessionLocal()
    chains = []

    try:
        from backend.models.countries import CountryProfile
        from backend.models.relationships import TradeFlow, DebtExposure

        profiles = {p.country_code: p for p in db.query(CountryProfile).all()}
        countries_map = {}
        try:
            from backend.models.countries import Country
            countries_map = {c.code: c.name for c in db.query(Country).all()}
        except Exception:
            pass

        # Get sanctions data
        sanction_programs = defaultdict(set)
        try:
            rows = db.execute(text("""
                SELECT country_code, program FROM sanction_entries
                WHERE active = true AND country_code IS NOT NULL AND program IS NOT NULL
            """)).fetchall()
            for code, prog in rows:
                sanction_programs[code].add(prog)
        except Exception:
            pass

        # Get trade dependencies
        trade_deps = defaultdict(list)
        try:
            rows = db.execute(text("""
                SELECT reporter_code, partner_code, import_dependency, export_dependency,
                       total_trade
                FROM trade_flows
                WHERE year >= 2020 AND (import_dependency > 5 OR export_dependency > 5)
            """)).fetchall()
            for rep, part, imp_d, exp_d, total in rows:
                trade_deps[part].append({
                    "country": rep, "import_dep": imp_d or 0, "export_dep": exp_d or 0,
                    "trade_usd": total or 0
                })
        except Exception:
            pass

        # Get energy dependencies
        energy_deps = defaultdict(list)
        try:
            rows = db.execute(text("""
                SELECT importer_code, exporter_code, commodity, pct_of_importer_demand, value_usd
                FROM energy_dependencies
                WHERE pct_of_importer_demand > 10 AND year >= 2020
            """)).fetchall()
            for imp, exp, commodity, pct, val in rows:
                energy_deps[exp].append({
                    "importer": imp, "commodity": commodity,
                    "pct_demand": pct or 0, "value_usd": val or 0
                })
        except Exception:
            pass

        # Get market data for affected countries
        market_returns = {}
        try:
            rows = db.execute(text("""
                SELECT country_code, AVG(daily_return_pct) as avg_ret
                FROM market_indices
                WHERE date >= CURRENT_DATE - INTERVAL '30 days'
                GROUP BY country_code
            """)).fetchall()
            market_returns = {r[0]: float(r[1]) for r in rows if r[1] is not None}
        except Exception:
            pass

        # Build chains starting from sanctioned countries with high risk
        for country, programs in sanction_programs.items():
            if country not in profiles:
                continue
            profile = profiles[country]
            if (profile.overall_risk or 0) < 30:
                continue

            chain = {
                "trigger_country": country,
                "trigger_country_name": countries_map.get(country, country),
                "trigger_type": "sanctions",
                "trigger_detail": f"{len(programs)} active sanction programs: {', '.join(list(programs)[:3])}",
                "steps": [],
                "affected_countries": set(),
                "severity": 0,
            }

            # Step 1: Direct trade impact on dependent countries
            dependents = trade_deps.get(country, [])
            for dep in sorted(dependents, key=lambda x: x["import_dep"], reverse=True)[:5]:
                step = {
                    "order": 1,
                    "type": "trade_disruption",
                    "from": country,
                    "to": dep["country"],
                    "description": (f"Trade disruption: {dep['country']} imports {dep['import_dep']:.1f}% "
                                   f"from sanctioned {country} (${dep['trade_usd']/1e9:.1f}B total trade)"),
                    "impact": min(1.0, dep["import_dep"] / 30.0),
                }
                chain["steps"].append(step)
                chain["affected_countries"].add(dep["country"])

            # Step 2: Energy supply disruption
            e_deps = energy_deps.get(country, [])
            for ed in sorted(e_deps, key=lambda x: x["pct_demand"], reverse=True)[:5]:
                step = {
                    "order": 2,
                    "type": "energy_disruption",
                    "from": country,
                    "to": ed["importer"],
                    "description": (f"Energy supply risk: {ed['importer']} gets {ed['pct_demand']:.1f}% "
                                   f"of {ed['commodity']} from {country}"),
                    "impact": min(1.0, ed["pct_demand"] / 40.0),
                }
                chain["steps"].append(step)
                chain["affected_countries"].add(ed["importer"])

            # Step 3: Market impact on affected countries
            for affected in chain["affected_countries"].copy():
                ret = market_returns.get(affected)
                if ret is not None and ret < -0.3:
                    step = {
                        "order": 3,
                        "type": "market_contagion",
                        "from": affected,
                        "to": affected,
                        "description": f"Market stress: {affected} avg daily return {ret:.2f}% amid disruption",
                        "impact": min(1.0, abs(ret) / 2.0),
                    }
                    chain["steps"].append(step)

            if chain["steps"]:
                chain["severity"] = float(np.mean([s["impact"] for s in chain["steps"]]))
                chain["affected_countries"] = sorted(chain["affected_countries"])
                chains.append(chain)

        # Build chains from conflict zones
        try:
            conflict_countries = db.execute(text("""
                SELECT DISTINCT primary_country FROM conflict_zones
                WHERE status IN ('active_combat', 'escalating') AND primary_country IS NOT NULL
            """)).fetchall()
            conflict_set = {r[0] for r in conflict_countries}

            for country in conflict_set:
                chain = {
                    "trigger_country": country,
                    "trigger_country_name": countries_map.get(country, country),
                    "trigger_type": "active_conflict",
                    "trigger_detail": f"Active combat/escalating conflict in {countries_map.get(country, country)}",
                    "steps": [],
                    "affected_countries": set(),
                    "severity": 0,
                }

                # Trade disruption from conflict
                dependents = trade_deps.get(country, [])
                for dep in sorted(dependents, key=lambda x: x["import_dep"], reverse=True)[:3]:
                    step = {
                        "order": 1,
                        "type": "conflict_trade_disruption",
                        "from": country,
                        "to": dep["country"],
                        "description": (f"Conflict disrupts {dep['country']}'s trade with {country} "
                                       f"({dep['import_dep']:.1f}% import dependency)"),
                        "impact": min(1.0, dep["import_dep"] / 25.0),
                    }
                    chain["steps"].append(step)
                    chain["affected_countries"].add(dep["country"])

                # Energy disruption from conflict
                e_deps = energy_deps.get(country, [])
                for ed in e_deps[:3]:
                    step = {
                        "order": 2,
                        "type": "conflict_energy_disruption",
                        "from": country,
                        "to": ed["importer"],
                        "description": (f"Conflict threatens {ed['commodity']} supply to {ed['importer']} "
                                       f"({ed['pct_demand']:.1f}% of demand)"),
                        "impact": min(1.0, ed["pct_demand"] / 30.0),
                    }
                    chain["steps"].append(step)
                    chain["affected_countries"].add(ed["importer"])

                if chain["steps"]:
                    chain["severity"] = float(np.mean([s["impact"] for s in chain["steps"]]))
                    chain["affected_countries"] = sorted(chain["affected_countries"])
                    chains.append(chain)
        except Exception:
            pass

        # Sort chains by severity
        chains.sort(key=lambda c: c["severity"], reverse=True)

        # Store high-severity chains as correlations
        for chain in chains[:20]:
            if chain["severity"] > 0.3:
                corr = Correlation(
                    domain_a=chain["trigger_type"],
                    domain_b="cascading_impact",
                    country_code=chain["trigger_country"],
                    correlation_type="causal_chain",
                    strength=round(float(chain["severity"]), 3),
                    confidence=0.7,
                    lag_hours=0,
                    description=(f"Causal chain from {chain['trigger_country_name']}: "
                                f"{chain['trigger_detail']}. "
                                f"Affects {len(chain['affected_countries'])} countries through "
                                f"{len(chain['steps'])} transmission paths."),
                    evidence_a={"trigger": chain["trigger_type"], "steps": len(chain["steps"])},
                    evidence_b={"affected": chain["affected_countries"]},
                )
                db.add(corr)

        db.commit()

    except Exception as e:
        logger.error(f"Causal chain analysis error: {e}")
        db.rollback()
    finally:
        db.close()

    logger.info(f"Causal chain analysis: {len(chains)} chains built")
    return chains


def correlate_cyber_business_impact():
    """Cyber attacks on major companies/infrastructure → economic impact."""
    db = SessionLocal()
    correlations_created = []
    try:
        d14 = datetime.now(timezone.utc) - timedelta(days=14)
        cyber_articles = db.execute(text("""
            SELECT primary_country, title, sentiment_score, severity, source_name
            FROM news_articles
            WHERE event_type IN ('cyber_attack', 'cyber')
              AND published_at >= :d14
              AND primary_country IS NOT NULL
              AND processed = true
        """), {"d14": d14}).fetchall()

        country_cyber_news = defaultdict(list)
        for row in cyber_articles:
            country_cyber_news[row[0]].append({
                "title": row[1], "sentiment": row[2], "severity": row[3], "source": row[4]
            })

        for country, attacks in country_cyber_news.items():
            if len(attacks) < 2:
                continue
            avg_severity = float(np.mean([a["severity"] or 0 for a in attacks]))
            if avg_severity > 0.4 or len(attacks) >= 3:
                strength = min(1.0, avg_severity * 0.6 + 0.15 * math.log1p(len(attacks)))
                top_attack = sorted(attacks, key=lambda x: x["severity"] or 0, reverse=True)[0]
                desc = f"{country}: {len(attacks)} cyber incidents in 14d, avg severity {avg_severity:.2f}. Top: {top_attack['title'][:80]}"
                corr = Correlation(
                    domain_a="cyber", domain_b="economic",
                    country_code=country, correlation_type="cyber_business_impact",
                    strength=round(strength, 3), confidence=0.6, lag_hours=0,
                    description=desc,
                    evidence_a={"attack_count": len(attacks), "avg_severity": round(avg_severity, 3)},
                    evidence_b={"avg_sentiment": round(float(np.mean([a["sentiment"] or 0 for a in attacks if a["sentiment"] is not None]) if any(a["sentiment"] is not None for a in attacks) else 0), 3)},
                )
                db.add(corr)
                correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Cyber-business correlation error: {e}")
        db.rollback()
    finally:
        db.close()
    logger.info(f"Cyber-business correlation: {len(correlations_created)} found")
    return correlations_created


def correlate_political_stability():
    """Political events/leadership changes → economic and security impact."""
    db = SessionLocal()
    correlations_created = []
    try:
        events = db.execute(text("""
            SELECT country_code, event_type, title, severity, event_date
            FROM political_events
            WHERE severity >= 0.6
            ORDER BY event_date DESC
            LIMIT 50
        """)).fetchall()

        for row in events:
            country, etype, title, severity, edate = row
            market = db.execute(text("""
                SELECT AVG(daily_return_pct) as avg_ret
                FROM market_indices
                WHERE country_code = :code
                  AND date >= CAST(:edate AS date) - INTERVAL '3 days'
                  AND date <= CAST(:edate AS date) + INTERVAL '7 days'
            """), {"code": country, "edate": edate}).fetchone()

            strength = min(1.0, (severity or 0.5) * 0.7)
            desc = f"{country}: {title[:100]}"
            if market and market[0] is not None:
                avg_ret = float(market[0])
                if avg_ret < -0.3:
                    desc += f" — market impact: avg {avg_ret:.2f}% daily return"
                    strength = min(1.0, strength + abs(avg_ret) * 0.05)

            corr = Correlation(
                domain_a="political", domain_b="economic",
                country_code=country, correlation_type="political_stability",
                strength=round(strength, 3), confidence=0.65, lag_hours=0,
                description=desc,
                evidence_a={"event_type": etype, "severity": severity},
                evidence_b={"market_impact": float(market[0]) if market and market[0] else None},
            )
            db.add(corr)
            correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Political stability correlation error: {e}")
        db.rollback()
    finally:
        db.close()
    logger.info(f"Political stability correlation: {len(correlations_created)} found")
    return correlations_created


def generate_trending_topics():
    """Algorithmically calculate trending topics from all data crunching."""
    db = SessionLocal()
    try:
        d3 = datetime.now(timezone.utc) - timedelta(days=3)
        d7 = datetime.now(timezone.utc) - timedelta(days=7)

        recent = db.execute(text("""
            SELECT primary_country, event_type, COUNT(*) as cnt,
                   AVG(severity) as avg_sev, AVG(sentiment_score) as avg_sent
            FROM news_articles
            WHERE published_at >= :d3 AND processed = true
              AND primary_country IS NOT NULL
              AND event_type IS NOT NULL AND event_type != ''
            GROUP BY primary_country, event_type
            HAVING COUNT(*) >= 2
            ORDER BY cnt DESC
            LIMIT 30
        """), {"d3": d3}).fetchall()

        prev = db.execute(text("""
            SELECT primary_country, event_type, COUNT(*) as cnt
            FROM news_articles
            WHERE published_at >= :d7 AND published_at < :d3
              AND processed = true AND primary_country IS NOT NULL
              AND event_type IS NOT NULL AND event_type != ''
            GROUP BY primary_country, event_type
        """), {"d3": d3, "d7": d7}).fetchall()

        prev_map = {(r[0], r[1]): r[2] for r in prev}

        for row in recent:
            country, etype, cnt, avg_sev, avg_sent = row
            if not etype or etype.strip().lower() in ('none', ''):
                continue
            prev_cnt = prev_map.get((country, etype), 0)
            growth = (cnt - prev_cnt) / prev_cnt if prev_cnt > 0 else cnt

            if growth > 0.5 or cnt >= 4:
                strength = min(1.0, 0.2 + 0.2 * math.log1p(min(growth, 20.0)) + (avg_sev or 0) * 0.1)
                trend_arrow = '↑' if growth > 0 else '↓'
                desc = f"Trending: {etype} in {country} — {cnt} articles (3d), {trend_arrow}{abs(growth)*100:.0f}% vs prior 4d"
                corr = Correlation(
                    domain_a=etype, domain_b="trending",
                    country_code=country, correlation_type="trending_topic",
                    strength=round(strength, 3), confidence=min(1.0, cnt / 10.0), lag_hours=0,
                    description=desc,
                    evidence_a={"article_count": cnt, "avg_severity": round(float(avg_sev or 0), 3)},
                    evidence_b={"growth_pct": round(growth * 100, 1), "prev_count": prev_cnt},
                )
                db.add(corr)

        db.commit()
        logger.info("Trending topics generated")
    except Exception as e:
        logger.error(f"Trending topics error: {e}")
        db.rollback()
    finally:
        db.close()


def correlate_leader_events():
    """Person-to-event correlations: link leaders to events in their countries."""
    db = SessionLocal()
    correlations_created = []
    try:
        from backend.models.political import PoliticalLeader, PoliticalEvent
        from backend.models.news import NewsArticle

        leaders = db.query(PoliticalLeader).filter(PoliticalLeader.is_current == True).all()
        d14 = datetime.now(timezone.utc) - timedelta(days=14)

        for leader in leaders:
            # Count news mentions
            last_name = leader.name.split()[-1] if leader.name else ""
            mentions = db.query(NewsArticle).filter(
                NewsArticle.published_at >= d14,
                (NewsArticle.title.ilike(f"%{leader.name}%")) |
                (NewsArticle.title.ilike(f"%{last_name}%") if len(last_name) > 2 else False)
            ).all()

            if len(mentions) < 2:
                continue

            sentiments = [m.sentiment_score for m in mentions if m.sentiment_score is not None]
            avg_sent = float(np.mean(sentiments)) if sentiments else 0
            severities = [m.severity for m in mentions if m.severity is not None]
            avg_sev = float(np.mean(severities)) if severities else 0.5

            # Get political events in their country
            events = db.query(PoliticalEvent).filter(
                PoliticalEvent.country_code == leader.country_code,
                PoliticalEvent.event_date >= d14,
            ).all()

            category_label = (leader.category or 'head_of_state').replace('_', ' ').title()
            mention_signal = min(1.0, len(mentions) / 100.0)
            sentiment_signal = max(0, min(1.0, abs(avg_sent)))
            event_signal = min(1.0, len(events) / 5.0) if events else 0
            strength = 0.4 * mention_signal + 0.3 * sentiment_signal + 0.3 * event_signal

            desc = (f"{leader.name} ({category_label}, {leader.country_code}): "
                    f"{len(mentions)} media mentions in 14d, avg sentiment {avg_sent:.2f}, "
                    f"{len(events)} political events in country")

            corr = Correlation(
                domain_a="political_leader",
                domain_b="media_impact",
                country_code=leader.country_code,
                correlation_type="leader_influence",
                strength=round(strength, 3),
                confidence=min(1.0, len(mentions) / 20.0),
                lag_hours=0,
                description=desc,
                evidence_a={"leader": leader.name, "category": leader.category,
                            "mentions": len(mentions), "events": len(events)},
                evidence_b={"avg_sentiment": round(avg_sent, 3), "avg_severity": round(avg_sev, 3)},
            )
            db.add(corr)
            correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Leader-events correlation error: {e}")
        db.rollback()
    finally:
        db.close()
    logger.info(f"Leader-events correlation: {len(correlations_created)} found")
    return correlations_created


def correlate_business_impact():
    """Business/tech leader mentions cross-referenced with economic events."""
    db = SessionLocal()
    correlations_created = []
    try:
        from backend.models.political import PoliticalLeader
        from backend.models.news import NewsArticle

        biz_leaders = db.query(PoliticalLeader).filter(
            PoliticalLeader.is_current == True,
            PoliticalLeader.category.in_(['business', 'tech_leader']),
        ).all()

        d14 = datetime.now(timezone.utc) - timedelta(days=14)

        for leader in biz_leaders:
            last_name = leader.name.split()[-1] if leader.name else ""
            company = (leader.party or "").split()[0] if leader.party else ""

            mentions = db.query(NewsArticle).filter(
                NewsArticle.published_at >= d14,
                (NewsArticle.title.ilike(f"%{leader.name}%")) |
                (NewsArticle.title.ilike(f"%{last_name}%") if len(last_name) > 2 else False) |
                (NewsArticle.title.ilike(f"%{company}%") if len(company) > 2 else False)
            ).all()

            if len(mentions) < 1:
                continue

            sentiments = [m.sentiment_score for m in mentions if m.sentiment_score is not None]
            avg_sent = float(np.mean(sentiments)) if sentiments else 0

            # Classify business impact type
            impact_types = []
            for m in mentions:
                t = (m.title or '').lower()
                if any(w in t for w in ['tariff', 'trade', 'export', 'import']):
                    impact_types.append('trade')
                if any(w in t for w in ['regulat', 'antitrust', 'law', 'ban']):
                    impact_types.append('regulation')
                if any(w in t for w in ['market', 'stock', 'share', 'invest', 'ipo']):
                    impact_types.append('market')
                if any(w in t for w in ['ai', 'artificial intelligence', 'tech']):
                    impact_types.append('technology')
                if any(w in t for w in ['cyber', 'hack', 'breach', 'security']):
                    impact_types.append('cyber')

            impact_summary = ", ".join(list(set(impact_types))[:3]) if impact_types else "general"
            mention_signal = min(1.0, len(mentions) / 80.0)
            sentiment_signal = max(0, min(1.0, abs(avg_sent)))
            type_signal = min(1.0, len(set(impact_types)) / 4.0) if impact_types else 0
            strength = 0.4 * mention_signal + 0.3 * sentiment_signal + 0.3 * type_signal

            desc = (f"{leader.name} ({leader.party}): {len(mentions)} mentions in 14d, "
                    f"sentiment {avg_sent:.2f}, impact areas: {impact_summary}")

            corr = Correlation(
                domain_a="business_leader",
                domain_b="economic",
                country_code=leader.country_code,
                correlation_type="business_influence",
                strength=round(strength, 3),
                confidence=min(1.0, len(mentions) / 15.0),
                lag_hours=0,
                description=desc,
                evidence_a={"leader": leader.name, "company": leader.party,
                            "mentions": len(mentions)},
                evidence_b={"impact_types": list(set(impact_types)),
                            "avg_sentiment": round(avg_sent, 3)},
            )
            db.add(corr)
            correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Business impact correlation error: {e}")
        db.rollback()
    finally:
        db.close()
    logger.info(f"Business impact correlation: {len(correlations_created)} found")
    return correlations_created


def correlate_power_networks():
    """Co-mention network: who appears together in news = relationship signal."""
    db = SessionLocal()
    correlations_created = []
    try:
        from backend.models.political import PoliticalLeader
        from backend.models.news import NewsArticle

        leaders = db.query(PoliticalLeader).filter(PoliticalLeader.is_current == True).all()
        d7 = datetime.now(timezone.utc) - timedelta(days=7)

        articles = db.query(NewsArticle).filter(
            NewsArticle.published_at >= d7,
            NewsArticle.processed == True,
        ).all()

        # Build leader mention map per article
        leader_lookup = {}
        for l in leaders:
            leader_lookup[l.name.lower()] = l
            last = l.name.split()[-1].lower() if l.name else ""
            if len(last) > 2:
                leader_lookup[last] = l

        co_mentions = defaultdict(int)
        for art in articles:
            text = ((art.title or '') + ' ' + (art.content or '')[:300]).lower()
            found = set()
            for name, leader in leader_lookup.items():
                if name in text:
                    found.add(leader.id)
            found = sorted(found)
            for i in range(len(found)):
                for j in range(i + 1, len(found)):
                    co_mentions[(found[i], found[j])] += 1

        leader_map = {l.id: l for l in leaders}
        seen = set()
        for (id_a, id_b), count in sorted(co_mentions.items(), key=lambda x: x[1], reverse=True)[:50]:
            if count < 2:
                continue
            la, lb = leader_map.get(id_a), leader_map.get(id_b)
            if not la or not lb:
                continue
            pair = tuple(sorted([la.name, lb.name]))
            if pair in seen:
                continue
            seen.add(pair)

            strength = min(1.0, count / 30.0)
            desc = (f"Power network: {la.name} ({la.category}) and {lb.name} ({lb.category}) "
                    f"co-mentioned {count} times in 7d news")

            corr = Correlation(
                domain_a="power_network",
                domain_b="power_network",
                country_code=la.country_code,
                correlation_type="power_network",
                strength=round(strength, 3),
                confidence=min(1.0, count / 5.0),
                lag_hours=0,
                description=desc,
                evidence_a={"person_a": la.name, "category_a": la.category, "country_a": la.country_code},
                evidence_b={"person_b": lb.name, "category_b": lb.category, "country_b": lb.country_code,
                            "co_mention_count": count},
            )
            db.add(corr)
            correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Power network correlation error: {e}")
        db.rollback()
    finally:
        db.close()
    logger.info(f"Power network correlation: {len(correlations_created)} found")
    return correlations_created


def correlate_social_sentiment():
    """Social media sentiment vs traditional media divergence detection."""
    db = SessionLocal()
    correlations_created = []
    try:
        from backend.models.news import NewsArticle

        d7 = datetime.now(timezone.utc) - timedelta(days=7)

        # Social media articles
        social = db.query(NewsArticle).filter(
            NewsArticle.published_at >= d7,
            NewsArticle.source_name.like('Social:%'),
            NewsArticle.sentiment_score.isnot(None),
            NewsArticle.primary_country.isnot(None),
        ).all()

        # Traditional media articles
        traditional = db.query(NewsArticle).filter(
            NewsArticle.published_at >= d7,
            ~NewsArticle.source_name.like('Social:%'),
            NewsArticle.sentiment_score.isnot(None),
            NewsArticle.primary_country.isnot(None),
        ).all()

        social_by_country = defaultdict(list)
        trad_by_country = defaultdict(list)

        for art in social:
            social_by_country[art.primary_country].append(art.sentiment_score)
        for art in traditional:
            trad_by_country[art.primary_country].append(art.sentiment_score)

        common = set(social_by_country.keys()) & set(trad_by_country.keys())

        for country in common:
            s_sents = social_by_country[country]
            t_sents = trad_by_country[country]
            if len(s_sents) < 3 or len(t_sents) < 3:
                continue

            s_avg = float(np.mean(s_sents))
            t_avg = float(np.mean(t_sents))
            divergence = abs(s_avg - t_avg)

            if divergence > 0.15:
                direction = "more negative" if s_avg < t_avg else "more positive"
                desc = (f"{country}: Social media sentiment ({s_avg:.2f}) is {direction} than "
                        f"traditional media ({t_avg:.2f}) — divergence {divergence:.2f}")

                corr = Correlation(
                    domain_a="social_media",
                    domain_b="traditional_media",
                    country_code=country,
                    correlation_type="sentiment_divergence",
                    strength=min(1.0, divergence * 2),
                    confidence=min(1.0, (len(s_sents) + len(t_sents)) / 20.0),
                    lag_hours=0,
                    description=desc,
                    evidence_a={"social_avg": round(s_avg, 3), "social_count": len(s_sents)},
                    evidence_b={"traditional_avg": round(t_avg, 3), "traditional_count": len(t_sents)},
                )
                db.add(corr)
                correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Social sentiment correlation error: {e}")
        db.rollback()
    finally:
        db.close()
    logger.info(f"Social sentiment correlation: {len(correlations_created)} found")
    return correlations_created


def correlate_geopolitical_cascades():
    """Multi-country cascading events: Country A event → Country B impact within 48h."""
    db = SessionLocal()
    correlations_created = []
    try:
        d7 = datetime.now(timezone.utc) - timedelta(days=7)

        # Get recent significant events
        events = db.execute(text("""
            SELECT country_code, event_date, event_category, goldstein_scale, severity
            FROM geopolitical_events
            WHERE event_date >= :d7
              AND country_code IS NOT NULL
              AND severity > 0.5
            ORDER BY event_date
        """), {"d7": d7}).fetchall()

        if len(events) < 2:
            return correlations_created

        # Get trade dependencies
        trade_deps = {}
        try:
            rows = db.execute(text("""
                SELECT reporter_code, partner_code, import_dependency
                FROM trade_flows
                WHERE import_dependency > 10 AND year >= 2020
            """)).fetchall()
            for rep, part, dep in rows:
                trade_deps.setdefault(part, set()).add(rep)
        except Exception:
            pass

        # Look for cascades: event in A → dependent country B sees events within 48h
        # Aggregate per country pair to avoid massive duplication
        pair_cascades = defaultdict(lambda: {"count": 0, "types_a": set(), "types_b": set(),
                                              "max_sev": 0, "min_lag": 999, "max_lag": 0})
        for i, ev_a in enumerate(events):
            country_a = ev_a[0]
            date_a = ev_a[1]
            if not country_a or not date_a:
                continue

            dependents = trade_deps.get(country_a, set())
            if not dependents:
                continue

            for j in range(i + 1, min(i + 50, len(events))):
                ev_b = events[j]
                country_b = ev_b[0]
                date_b = ev_b[1]
                if not country_b or not date_b or country_b == country_a:
                    continue
                if country_b not in dependents:
                    continue

                hours_diff = (date_b - date_a).total_seconds() / 3600
                if 0 < hours_diff <= 48:
                    pair_key = tuple(sorted([country_a, country_b]))
                    p = pair_cascades[pair_key]
                    p["count"] += 1
                    p["types_a"].add(ev_a[2] or "unknown")
                    p["types_b"].add(ev_b[2] or "unknown")
                    sev = min(1.0, (ev_a[4] or 0.5) * 0.6 + (ev_b[4] or 0.5) * 0.4)
                    p["max_sev"] = max(p["max_sev"], sev)
                    p["min_lag"] = min(p["min_lag"], hours_diff)
                    p["max_lag"] = max(p["max_lag"], hours_diff)
                    p["country_a"] = country_a
                    p["country_b"] = country_b

        for pair_key, p in sorted(pair_cascades.items(), key=lambda x: x[1]["max_sev"], reverse=True)[:15]:
            types_a = ", ".join(sorted(p["types_a"])[:3])
            types_b = ", ".join(sorted(p["types_b"])[:3])
            desc = (f"Cascade: {p['country_a']} ({types_a}) → {p['country_b']} ({types_b}) — "
                    f"{p['count']} event pairs within {p['min_lag']:.0f}-{p['max_lag']:.0f}h, trade-dependent")

            corr = Correlation(
                domain_a="geopolitical",
                domain_b="geopolitical",
                country_code=p["country_a"],
                correlation_type="cascade_event",
                strength=round(p["max_sev"], 3),
                confidence=min(1.0, p["count"] / 10.0),
                lag_hours=int(p["min_lag"]),
                description=desc,
                evidence_a={"country": p["country_a"], "event_types": sorted(p["types_a"]),
                            "pair_count": p["count"]},
                evidence_b={"country": p["country_b"], "event_types": sorted(p["types_b"]),
                            "hours_lag_range": [round(p["min_lag"], 1), round(p["max_lag"], 1)]},
            )
            db.add(corr)
            correlations_created.append(corr)

        db.commit()
    except Exception as e:
        logger.error(f"Cascade correlation error: {e}")
        db.rollback()
    finally:
        db.close()
    logger.info(f"Cascade correlation: {len(correlations_created)} found")
    return correlations_created


async def run_correlation_analysis():
    """Main entry point for all cross-domain correlation."""
    import time
    logger.info("Starting cross-domain correlation analysis")
    start_time = time.time()

    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM correlations"))
        db.commit()
        logger.info("Cleared all correlations for fresh rebuild")
    except Exception:
        db.rollback()
    finally:
        db.close()

    conflict_cyber = correlate_conflict_cyber()
    econ_conflict = correlate_economic_conflict()
    cyber_sanctions = correlate_cyber_sanctions()
    market_conflict = correlate_market_conflict()
    news_sentiment = correlate_news_sentiment()
    trade_impact = correlate_trade_impact()
    causal = build_causal_chains()
    cyber_biz = correlate_cyber_business_impact()
    political = correlate_political_stability()
    leader_events = correlate_leader_events()
    business = correlate_business_impact()
    power_net = correlate_power_networks()
    social_sent = correlate_social_sentiment()
    cascades = correlate_geopolitical_cascades()
    generate_trending_topics()

    total = (len(conflict_cyber) + len(econ_conflict) + len(cyber_sanctions) +
             len(market_conflict) + len(news_sentiment) + len(trade_impact) +
             len(causal) + len(cyber_biz) + len(political) +
             len(leader_events) + len(business) + len(power_net) +
             len(social_sent) + len(cascades))
    elapsed = time.time() - start_time
    logger.info(f"Correlation analysis complete: {total} total in {elapsed:.1f}s")

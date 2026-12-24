"""
Economic intelligence engine for Vantage.

Provides:
- Sanctions impact analysis (linking OFAC/UN sanctions to economic indicators + trade)
- Trade disruption modeling (cascade effects through trade network)
- Composite economic stress index per country
"""

import logging
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import SessionLocal

logger = logging.getLogger("vantage.economic_intel")

# Sanctions program severity tiers
_PROGRAM_SEVERITY = {
    "SDGT": 1.0, "SDNTK": 1.0, "IRAN": 0.9, "IRAN-EO13902": 0.9,
    "IRAN-EO13846": 0.9, "RUSSIA-EO14024": 0.9, "SYR": 0.85,
    "DPRK": 0.85, "CUBA": 0.8, "BLR": 0.8, "GLOMAG": 0.75,
    "ILLICIT-DRUGS-EO14059": 0.7, "TCO": 0.7, "UKR": 0.65,
    "IFSR": 0.6, "NPWMD": 0.6,
}

# Map sanctions program prefixes to country codes
_PROGRAM_COUNTRY = {
    "RUSSIA": "RUS", "IRAN": "IRN", "SYR": "SYR", "DPRK": "PRK",
    "CUBA": "CUB", "BLR": "BLR", "UKR": "UKR", "UKRAINE": "UKR",
    "VENEZUELA": "VEN", "BURMA": "MMR", "ZIMBABWE": "ZWE",
    "SOMALIA": "SOM", "YEMEN": "YEM", "LIBYA": "LBY",
    "MALI": "MLI", "NICARAGUA": "NIC", "ETHIOPIA": "ETH",
    "LEBANON": "LBN", "IRAQ": "IRQ", "AFGHAN": "AFG",
    "SUDAN": "SDN", "SOUTH-SUDAN": "SSD",
}


def _program_to_country(program: str) -> str | None:
    if not program:
        return None
    upper = program.upper()
    for prefix, cc in _PROGRAM_COUNTRY.items():
        if prefix in upper:
            return cc
    return None


def _program_severity(program: str) -> float:
    if not program:
        return 0.3
    upper = program.upper()
    for key, sev in _PROGRAM_SEVERITY.items():
        if key in upper:
            return sev
    return 0.4


def analyze_sanctions_impact(days: int = 90) -> list[dict[str, Any]]:
    """
    Analyse the economic impact of sanctions on target countries.

    Links sanction_entries → economic_indicators + trade_flows to compute
    a composite sanctions pressure score per country.
    """
    db: Session = SessionLocal()
    results: list[dict] = []

    try:
        # 1. Get all active sanctions grouped by target country
        sanctions_rows = db.execute(text("""
            SELECT id, name, country_code, program, designation_date, entry_type
            FROM sanction_entries
            WHERE active = true
        """)).fetchall()

        country_sanctions: dict[str, list[dict]] = defaultdict(list)
        for row in sanctions_rows:
            cc = row[2]
            if not cc:
                cc = _program_to_country(row[3])
            if not cc:
                continue
            country_sanctions[cc].append({
                "name": row[1],
                "program": row[3],
                "entry_type": row[4],
                "severity": _program_severity(row[3]),
            })

        if not country_sanctions:
            return results

        # 2. Get latest economic indicators per country
        econ_rows = db.execute(text("""
            SELECT DISTINCT ON (country_code, indicator_code)
                country_code, indicator_code, indicator_name, value, year
            FROM economic_indicators
            ORDER BY country_code, indicator_code, year DESC
        """)).fetchall()

        country_econ: dict[str, dict[str, dict]] = defaultdict(dict)
        for row in econ_rows:
            country_econ[row[0]][row[1]] = {
                "name": row[2], "value": row[3], "year": row[4],
            }

        # 3. Get trade flows for each sanctioned country
        trade_rows = db.execute(text("""
            SELECT reporter_code, partner_code, export_value_usd, import_value_usd,
                   total_trade, export_dependency, import_dependency
            FROM trade_flows
        """)).fetchall()

        country_trade: dict[str, list[dict]] = defaultdict(list)
        for row in trade_rows:
            country_trade[row[0]].append({
                "partner": row[1], "exports": row[2], "imports": row[3],
                "total": row[4], "export_dep": row[5], "import_dep": row[6],
            })
            country_trade[row[1]].append({
                "partner": row[0], "exports": row[3], "imports": row[2],
                "total": row[4], "export_dep": row[6], "import_dep": row[5],
            })

        # 4. Get energy dependencies
        energy_rows = db.execute(text("""
            SELECT importer_code, exporter_code, commodity,
                   pct_of_importer_demand
            FROM energy_dependencies
        """)).fetchall()

        country_energy: dict[str, list[dict]] = defaultdict(list)
        for row in energy_rows:
            country_energy[row[0]].append({
                "partner": row[1], "commodity": row[2],
                "pct_demand": row[3],
            })

        # 5. Compute sanctions pressure per country
        for cc, sanctions in sorted(country_sanctions.items(),
                                     key=lambda x: len(x[1]), reverse=True):
            programs = list(set(s["program"] for s in sanctions if s["program"]))
            avg_severity = sum(s["severity"] for s in sanctions) / len(sanctions)

            # Sanctions volume signal (log-scaled)
            volume_signal = min(1.0, math.log1p(len(sanctions)) / math.log1p(500))

            # Program diversity signal
            diversity_signal = min(1.0, len(programs) / 5.0)

            # SDN designation signal (highest severity entity on list)
            has_sdn = any(s["severity"] >= 0.9 for s in sanctions)
            sdn_signal = 1.0 if has_sdn else 0.5

            pressure_score = (
                0.3 * volume_signal
                + 0.25 * avg_severity
                + 0.2 * diversity_signal
                + 0.25 * sdn_signal
            )

            # Economic indicators
            econ = country_econ.get(cc, {})
            econ_summary = {}
            for code, data in econ.items():
                short = {
                    "NY.GDP.MKTP.KD.ZG": "gdp_growth",
                    "FP.CPI.TOTL.ZG": "inflation",
                    "SL.UEM.TOTL.ZS": "unemployment",
                    "GC.DOD.TOTL.GD.ZS": "debt_to_gdp",
                    "BN.CAB.XOKA.GD.ZS": "current_account",
                    "MS.MIL.XPND.GD.ZS": "military_spending",
                    "NY.GDP.MKTP.CD": "gdp_usd",
                }.get(code)
                if short:
                    econ_summary[short] = round(data["value"], 2) if data["value"] else None

            # Trade exposure
            trade = country_trade.get(cc, [])
            total_trade = sum(t["total"] or 0 for t in trade)
            top_partners = sorted(trade, key=lambda t: t["total"] or 0, reverse=True)[:5]

            # Energy exposure
            energy = country_energy.get(cc, [])

            results.append({
                "country_code": cc,
                "sanctions_count": len(sanctions),
                "programs": programs[:10],
                "avg_severity": round(avg_severity, 3),
                "pressure_score": round(pressure_score, 3),
                "has_sdn_designations": has_sdn,
                "economic_indicators": econ_summary,
                "trade_exposure": {
                    "total_trade_usd": total_trade,
                    "top_partners": [
                        {"partner": t["partner"], "total_usd": t["total"],
                         "export_dep": t.get("export_dep"), "import_dep": t.get("import_dep")}
                        for t in top_partners
                    ],
                },
                "energy_exposure": [
                    {"from": e["partner"], "commodity": e["commodity"],
                     "pct_demand": e["pct_demand"]}
                    for e in energy
                ],
            })

        results.sort(key=lambda r: r["pressure_score"], reverse=True)

    except Exception:
        logger.exception("Sanctions impact analysis failed")
    finally:
        db.close()

    logger.info("Sanctions impact: %d countries analysed", len(results))
    return results


def model_trade_disruption(source_country: str,
                           target_country: str | None = None) -> dict[str, Any]:
    """
    Model cascading trade disruption from severing trade with source_country.

    If target_country is given, models disruption of that specific bilateral
    relationship only. Otherwise models what happens if source_country is cut
    off from all trade.
    """
    db: Session = SessionLocal()
    result: dict[str, Any] = {
        "source": source_country,
        "target": target_country,
        "affected_countries": [],
        "total_trade_at_risk_usd": 0,
        "cascade_paths": [],
        "vulnerability_ranking": [],
    }

    try:
        source = source_country.strip().upper()

        # Load full trade network
        rows = db.execute(text("""
            SELECT reporter_code, partner_code, export_value_usd, import_value_usd,
                   total_trade, export_dependency, import_dependency
            FROM trade_flows
        """)).fetchall()

        # Build adjacency: country -> list of {partner, dep%, trade_usd}
        network: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            network[row[0]].append({
                "partner": row[1], "exports": row[2] or 0, "imports": row[3] or 0,
                "total": row[4] or 0, "export_dep": row[5] or 0,
                "import_dep": row[6] or 0,
            })
            network[row[1]].append({
                "partner": row[0], "exports": row[3] or 0, "imports": row[2] or 0,
                "total": row[4] or 0, "export_dep": row[6] or 0,
                "import_dep": row[5] or 0,
            })

        # Energy dependencies add to the network
        energy_rows = db.execute(text("""
            SELECT importer_code, exporter_code, commodity,
                   pct_of_importer_demand
            FROM energy_dependencies
        """)).fetchall()

        energy_links: dict[str, list[dict]] = defaultdict(list)
        for row in energy_rows:
            energy_links[row[0]].append({
                "partner": row[1], "commodity": row[2], "pct_demand": row[3] or 0,
            })

        # Tier 1: direct partners of source_country
        affected: dict[str, dict] = {}
        direct_partners = network.get(source, [])
        if target_country:
            tc = target_country.strip().upper()
            direct_partners = [p for p in direct_partners if p["partner"] == tc]

        total_risk = 0
        for partner in direct_partners:
            pc = partner["partner"]
            # Direct impact = how dependent this country is on source
            dep = max(partner["export_dep"], partner["import_dep"])
            impact = min(1.0, dep / 30.0)

            # Energy amplifier
            energy_amp = 0
            for elink in energy_links.get(pc, []):
                if elink["partner"] == source:
                    energy_amp = max(energy_amp, elink["pct_demand"])

            if energy_amp > 0:
                impact = min(1.0, impact + energy_amp * 0.5)

            affected[pc] = {
                "country_code": pc,
                "impact_score": round(impact, 3),
                "trade_at_risk_usd": partner["total"],
                "export_dependency": partner["export_dep"],
                "import_dependency": partner["import_dep"],
                "energy_dependency": round(energy_amp, 3),
                "cascade_depth": 1,
            }
            total_risk += partner["total"]

        # Tier 2: countries dependent on tier-1 affected countries
        tier1_countries = list(affected.keys())
        for t1_cc in tier1_countries:
            t1_impact = affected[t1_cc]["impact_score"]
            if t1_impact < 0.3:
                continue

            for partner in network.get(t1_cc, []):
                pc = partner["partner"]
                if pc == source or pc in affected:
                    continue

                dep = max(partner["export_dep"], partner["import_dep"])
                cascaded_impact = t1_impact * min(1.0, dep / 30.0) * 0.5
                if cascaded_impact < 0.05:
                    continue

                affected[pc] = {
                    "country_code": pc,
                    "impact_score": round(cascaded_impact, 3),
                    "trade_at_risk_usd": partner["total"],
                    "export_dependency": partner["export_dep"],
                    "import_dependency": partner["import_dep"],
                    "energy_dependency": 0,
                    "cascade_depth": 2,
                    "cascaded_from": t1_cc,
                }
                total_risk += partner["total"]

                result["cascade_paths"].append({
                    "path": [source, t1_cc, pc],
                    "impact": round(cascaded_impact, 3),
                })

        # Sort by impact
        ranked = sorted(affected.values(), key=lambda a: a["impact_score"], reverse=True)
        result["affected_countries"] = ranked
        result["total_trade_at_risk_usd"] = total_risk
        result["vulnerability_ranking"] = [
            {"country_code": a["country_code"], "impact_score": a["impact_score"]}
            for a in ranked[:20]
        ]

    except Exception:
        logger.exception("Trade disruption modeling failed")
    finally:
        db.close()

    return result


def compute_economic_stress_index() -> list[dict[str, Any]]:
    """
    Composite per-country economic stress score combining GDP, inflation,
    unemployment, debt, current account, trade concentration, sanctions
    pressure, and market performance.
    """
    db: Session = SessionLocal()
    results: list[dict] = []

    try:
        # 1. Latest economic indicators per country
        econ_rows = db.execute(text("""
            SELECT DISTINCT ON (country_code, indicator_code)
                country_code, indicator_code, value
            FROM economic_indicators
            ORDER BY country_code, indicator_code, year DESC
        """)).fetchall()

        country_econ: dict[str, dict[str, float]] = defaultdict(dict)
        for row in econ_rows:
            country_econ[row[0]][row[1]] = row[2] if row[2] is not None else 0

        # 2. Market performance (30d avg return)
        market_rows = db.execute(text("""
            SELECT country_code, AVG(daily_return_pct) as avg_return
            FROM market_indices
            WHERE date >= NOW() - INTERVAL '30 days'
            GROUP BY country_code
        """)).fetchall()
        market_perf = {row[0]: row[1] for row in market_rows}

        # 3. Trade concentration (max dependency on single partner)
        trade_rows = db.execute(text("""
            SELECT reporter_code, MAX(export_dependency) as max_exp_dep,
                   MAX(import_dependency) as max_imp_dep
            FROM trade_flows
            GROUP BY reporter_code
        """)).fetchall()
        trade_conc = {
            row[0]: max(row[1] or 0, row[2] or 0)
            for row in trade_rows
        }

        # 4. Sanctions pressure (pre-computed)
        sanctions_data = analyze_sanctions_impact()
        sanctions_pressure = {
            s["country_code"]: s["pressure_score"]
            for s in sanctions_data
        }

        # 5. All countries from profiles
        profile_rows = db.execute(text(
            "SELECT country_code FROM country_profiles"
        )).fetchall()
        all_countries = [row[0] for row in profile_rows]

        for cc in all_countries:
            econ = country_econ.get(cc, {})

            gdp_growth = econ.get("NY.GDP.MKTP.KD.ZG", 0)
            inflation = econ.get("FP.CPI.TOTL.ZG", 0)
            unemployment = econ.get("SL.UEM.TOTL.ZS", 0)
            debt_gdp = econ.get("GC.DOD.TOTL.GD.ZS", 0)
            current_acct = econ.get("BN.CAB.XOKA.GD.ZS", 0)

            # GDP stress: negative growth is bad, low growth is mild stress
            gdp_signal = max(0, min(1.0, (-gdp_growth + 2) / 10.0))

            # Inflation stress: >5% starts to hurt, >15% is severe
            inflation_signal = max(0, min(1.0, (inflation - 3) / 20.0))

            # Unemployment stress: >8% is concerning, >20% is severe
            unemp_signal = max(0, min(1.0, (unemployment - 4) / 20.0))

            # Debt stress: >60% is concerning, >120% is severe
            debt_signal = max(0, min(1.0, (debt_gdp - 40) / 100.0))

            # Current account deficit stress
            ca_signal = max(0, min(1.0, (-current_acct) / 10.0))

            # Trade concentration stress
            trade_signal = min(1.0, trade_conc.get(cc, 0) / 40.0)

            # Sanctions pressure
            sanc_signal = sanctions_pressure.get(cc, 0)

            # Market performance: negative returns = stress
            mkt_ret = market_perf.get(cc, 0) or 0
            market_signal = max(0, min(1.0, (-mkt_ret) / 2.0))

            stress_score = (
                0.20 * gdp_signal
                + 0.15 * inflation_signal
                + 0.12 * unemp_signal
                + 0.12 * debt_signal
                + 0.08 * ca_signal
                + 0.10 * trade_signal
                + 0.13 * sanc_signal
                + 0.10 * market_signal
            )

            factors = {
                "gdp_growth": round(gdp_growth, 2),
                "gdp_signal": round(gdp_signal, 3),
                "inflation": round(inflation, 2),
                "inflation_signal": round(inflation_signal, 3),
                "unemployment": round(unemployment, 2),
                "unemployment_signal": round(unemp_signal, 3),
                "debt_to_gdp": round(debt_gdp, 2),
                "debt_signal": round(debt_signal, 3),
                "current_account": round(current_acct, 2),
                "ca_signal": round(ca_signal, 3),
                "trade_concentration": round(trade_conc.get(cc, 0), 2),
                "trade_signal": round(trade_signal, 3),
                "sanctions_pressure": round(sanc_signal, 3),
                "market_return_30d": round(mkt_ret, 3) if mkt_ret else None,
                "market_signal": round(market_signal, 3),
            }

            results.append({
                "country_code": cc,
                "stress_score": round(stress_score, 3),
                "factors": factors,
            })

        results.sort(key=lambda r: r["stress_score"], reverse=True)

    except Exception:
        logger.exception("Economic stress index failed")
    finally:
        db.close()

    logger.info("Economic stress index: %d countries scored", len(results))
    return results

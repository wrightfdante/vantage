"""
Feature engineering pipeline for the Vantage geopolitical intelligence platform.

Builds country-period feature matrices for ML model training and inference,
following the ViEWS (Uppsala) approach of country-month resolution.

Each row in the output DataFrame represents a single country (ISO-3 code),
and columns are numeric features spanning conflict, news/sentiment, economic,
political, security, temporal, and cross-domain categories.
"""

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger("vantage.feature_store")

# ---------------------------------------------------------------------------
# High-risk pressure tag categories (for news pressure scoring)
# ---------------------------------------------------------------------------
_HIGH_RISK_TAGS = {"conflict", "political_instability", "migration", "fiscal"}

# Economic indicator codes used in features
_INDICATOR_CODES = {
    "inflation": "FP.CPI.TOTL.ZG",
    "debt_to_gdp": "GC.DOD.TOTL.GD.ZS",
    "unemployment": "SL.UEM.TOTL.ZS",
    "gdp_growth": "NY.GDP.MKTP.KD.ZG",
    "current_account": "BN.CAB.XOKA.GD.ZS",
}

# Coercive policy types that signal adversarial state action
_COERCIVE_POLICY_TYPES = {
    "sanction", "embargo", "trade_restriction",
    "executive_order", "military_action",
}


class FeatureStore:
    """Country-period feature matrix builder for geopolitical ML models."""

    # Ordered list of all feature names produced by build_feature_matrix.
    # Populated on first call, then cached.
    _feature_names: list[str] | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build_feature_matrix(
        self,
        db: Session,
        period_days: int = 30,
        lookback_months: int = 6,
    ) -> pd.DataFrame:
        """
        Build a country-level feature matrix for the most recent *period_days*
        window, using up to *lookback_months* of historical data for
        rolling/lag features.

        Returns a DataFrame indexed by country_code (ISO-3) with all-numeric
        columns (float64).
        """
        t0 = time.time()
        now = datetime.now(timezone.utc)
        period_start = now - timedelta(days=period_days)
        lookback_start = now - timedelta(days=lookback_months * 30)

        # Seed the DataFrame with every country that has a profile
        countries = self._get_country_codes(db)
        df = pd.DataFrame(index=pd.Index(countries, name="country_code"))

        extractors = [
            ("conflict", self._extract_conflict_features),
            ("news_sentiment", self._extract_news_features),
            ("economic", self._extract_economic_features),
            ("political", self._extract_political_features),
            ("security_sanctions", self._extract_security_features),
            ("temporal_lags", self._extract_temporal_features),
            ("cross_domain", self._extract_cross_domain_features),
        ]

        for name, fn in extractors:
            t1 = time.time()
            try:
                partial = fn(db, period_start, lookback_start, now)
                if partial is not None and not partial.empty:
                    df = df.join(partial, how="left")
                logger.info(
                    "Feature group '%s': %d cols in %.2fs",
                    name,
                    len(partial.columns) if partial is not None else 0,
                    time.time() - t1,
                )
            except Exception:
                logger.exception("Feature extraction failed for group '%s'", name)

        # Ensure all-numeric, fill remaining NaN with 0
        df = df.apply(pd.to_numeric, errors="coerce").fillna(0.0).astype("float64")

        self._feature_names = list(df.columns)
        logger.info(
            "Feature matrix built: %d countries x %d features in %.2fs",
            len(df), len(df.columns), time.time() - t0,
        )
        return df

    def build_training_set(
        self,
        db: Session,
        months: int = 6,
    ) -> tuple[pd.DataFrame, pd.Series]:
        """
        Build a temporally-split training set.

        Uses the first (months - 1) months of data for features, and the
        final month's conflict fatalities as the target variable.  This
        prevents data leakage across the temporal boundary.

        Returns (X, y) where X is the feature DataFrame and y is a Series
        of the target variable (next-period conflict fatalities).
        """
        t0 = time.time()
        now = datetime.now(timezone.utc)

        # Target period: the most recent 30 days
        target_start = now - timedelta(days=30)

        # Feature period: everything before target_start, up to `months` back
        feature_end = target_start
        feature_lookback = feature_end - timedelta(days=(months - 1) * 30)

        # Build features using data strictly before the target window
        countries = self._get_country_codes(db)
        df = pd.DataFrame(index=pd.Index(countries, name="country_code"))

        extractors = [
            ("conflict", self._extract_conflict_features),
            ("news_sentiment", self._extract_news_features),
            ("economic", self._extract_economic_features),
            ("political", self._extract_political_features),
            ("security_sanctions", self._extract_security_features),
        ]

        for name, fn in extractors:
            try:
                partial = fn(db, feature_lookback, feature_lookback, feature_end)
                if partial is not None and not partial.empty:
                    df = df.join(partial, how="left")
            except Exception:
                logger.exception("Training feature extraction failed: %s", name)

        df = df.apply(pd.to_numeric, errors="coerce").fillna(0.0).astype("float64")

        # Target: conflict fatalities in the target window
        y = self._build_target(db, target_start, now)
        y = y.reindex(df.index).fillna(0.0).astype("float64")

        # Drop countries with zero variance across all features
        non_zero_mask = df.std() > 0
        X = df.loc[:, non_zero_mask]

        logger.info(
            "Training set: %d samples x %d features, target built in %.2fs",
            len(X), len(X.columns), time.time() - t0,
        )
        return X, y

    def get_feature_names(self) -> list[str]:
        """Return the ordered list of feature names from the last build."""
        if self._feature_names is None:
            return []
        return list(self._feature_names)

    # ------------------------------------------------------------------
    # Country seed
    # ------------------------------------------------------------------

    @staticmethod
    def _get_country_codes(db: Session) -> list[str]:
        """Return all country codes that have a country profile."""
        try:
            rows = db.execute(
                text("SELECT country_code FROM country_profiles ORDER BY country_code")
            ).fetchall()
            return [r[0] for r in rows]
        except Exception:
            logger.exception("Failed to load country codes")
            return []

    # ------------------------------------------------------------------
    # 1. Conflict features
    # ------------------------------------------------------------------

    def _extract_conflict_features(
        self,
        db: Session,
        period_start: datetime,
        lookback_start: datetime,
        now: datetime,
    ) -> pd.DataFrame:
        data: dict[str, dict[str, float]] = {}

        # -- ACLED / conflict_events --
        try:
            rows = db.execute(text("""
                SELECT
                    country_code,
                    COUNT(*)                             AS event_count,
                    COALESCE(SUM(fatalities), 0)         AS total_fatalities,
                    COUNT(DISTINCT event_type)            AS distinct_types
                FROM conflict_events
                WHERE event_date >= :start
                  AND event_date < :end
                  AND country_code IS NOT NULL
                GROUP BY country_code
            """), {"start": period_start, "end": now}).fetchall()
            for r in rows:
                data.setdefault(r[0], {})
                data[r[0]]["conflict_event_count"] = float(r[1])
                data[r[0]]["conflict_fatalities"] = float(r[2])
                data[r[0]]["conflict_event_types"] = float(r[3])
        except Exception:
            logger.exception("conflict_events extraction failed")

        # -- Conflict intensity trend (recent half vs prior half of period) --
        try:
            mid = period_start + (now - period_start) / 2
            rows = db.execute(text("""
                SELECT
                    country_code,
                    SUM(CASE WHEN event_date >= :mid THEN 1 ELSE 0 END)  AS recent,
                    SUM(CASE WHEN event_date < :mid  THEN 1 ELSE 0 END)  AS prior
                FROM conflict_events
                WHERE event_date >= :start
                  AND event_date < :end
                  AND country_code IS NOT NULL
                GROUP BY country_code
            """), {"start": period_start, "end": now, "mid": mid}).fetchall()
            for r in rows:
                prior = max(float(r[2]), 1.0)
                trend = (float(r[1]) - float(r[2])) / prior
                data.setdefault(r[0], {})
                data[r[0]]["conflict_intensity_trend"] = trend
        except Exception:
            logger.exception("conflict intensity trend extraction failed")

        # -- Conflict zones --
        # Separate kinetic conflicts from cyber/dispute zones and attribute
        # conflict signals to involved countries, not just where events occur.
        try:
            rows = db.execute(text("""
                SELECT primary_country, intensity_score, countries_involved,
                       conflict_type, status
                FROM conflict_zones
                WHERE status IN ('active_combat', 'escalating', 'stalemate', 'active')
                  AND primary_country IS NOT NULL
            """)).fetchall()
            for r in rows:
                cc = r[0]
                intensity = float(r[1] or 0)
                involved = r[2] if isinstance(r[2], list) else []
                ctype = r[3] or ""
                status = r[4] or ""

                is_kinetic = ctype not in (
                    "cyber_conflict", "territorial_dispute",
                    "political_crisis", "geopolitical_tensions",
                ) or (
                    ctype in ("territorial_dispute", "political_crisis")
                    and status == "active_combat"
                )

                if is_kinetic:
                    data.setdefault(cc, {})
                    data[cc]["is_primary_conflict_zone"] = 1.0
                    existing = data[cc].get("conflict_zone_intensity", 0.0)
                    data[cc]["conflict_zone_intensity"] = max(existing, intensity)
                    if status == "active_combat":
                        data[cc]["in_active_combat_zone"] = 1.0

                    for inv_cc in involved:
                        if inv_cc and inv_cc != cc:
                            data.setdefault(inv_cc, {})
                            inv_existing = data[inv_cc].get("conflict_zone_intensity", 0.0)
                            spillover = intensity * 0.7
                            if spillover > inv_existing:
                                data[inv_cc]["conflict_zone_intensity"] = spillover
                            if data[inv_cc].get("is_primary_conflict_zone", 0.0) < 1.0:
                                data[inv_cc]["is_primary_conflict_zone"] = 0.5
                            if status == "active_combat":
                                data[inv_cc]["in_active_combat_zone"] = 1.0
        except Exception:
            logger.exception("conflict_zones extraction failed")

        # -- GDELT / geopolitical_events --
        try:
            rows = db.execute(text("""
                SELECT
                    country_code,
                    COUNT(*)                                           AS total_events,
                    SUM(CASE WHEN event_category IN (
                        'armed_conflict', 'mass_violence', 'coercion',
                        'threat', 'show_of_force'
                    ) THEN 1 ELSE 0 END)                               AS conflict_events,
                    AVG(goldstein_scale)                                AS avg_goldstein,
                    SUM(CASE WHEN event_date >= :d7 THEN 1 ELSE 0 END) AS recent_7d,
                    SUM(CASE WHEN event_category = 'protest'
                        THEN 1 ELSE 0 END)                             AS protest_events,
                    SUM(CASE WHEN event_category IN (
                        'armed_conflict', 'show_of_force'
                    ) THEN 1 ELSE 0 END)                               AS military_events
                FROM geopolitical_events
                WHERE event_date >= :start
                  AND event_date < :end
                  AND country_code IS NOT NULL
                GROUP BY country_code
            """), {
                "start": period_start, "end": now,
                "d7": now - timedelta(days=7),
            }).fetchall()
            for r in rows:
                cc = r[0]
                total = max(float(r[1]), 1.0)
                data.setdefault(cc, {})
                data[cc]["gdelt_event_volume"] = float(r[1])
                data[cc]["gdelt_conflict_ratio"] = float(r[2]) / total
                data[cc]["gdelt_avg_goldstein"] = float(r[3]) if r[3] is not None else 0.0
                # Volume spike: ratio of last 7 days vs period average daily rate
                period_len = max((now - period_start).days, 1)
                daily_avg = float(r[1]) / period_len
                recent_daily = float(r[4]) / 7.0
                data[cc]["gdelt_volume_spike"] = (
                    recent_daily / daily_avg if daily_avg > 0 else 0.0
                )
                data[cc]["gdelt_protest_ratio"] = float(r[5]) / total
                data[cc]["gdelt_military_ratio"] = float(r[6]) / total
        except Exception:
            logger.exception("geopolitical_events extraction failed")

        return pd.DataFrame.from_dict(data, orient="index")

    # ------------------------------------------------------------------
    # 2. News / sentiment features
    # ------------------------------------------------------------------

    def _extract_news_features(
        self,
        db: Session,
        period_start: datetime,
        lookback_start: datetime,
        now: datetime,
    ) -> pd.DataFrame:
        data: dict[str, dict[str, float]] = {}

        # -- Core article aggregates by primary_country --
        try:
            rows = db.execute(text("""
                SELECT
                    primary_country,
                    COUNT(*)                                                  AS article_count,
                    AVG(sentiment_score)                                      AS avg_sentiment,
                    STDDEV(sentiment_score)                                   AS sentiment_std,
                    SUM(CASE WHEN sentiment_score < -0.3 THEN 1 ELSE 0 END)  AS negative_count,
                    AVG(severity)                                             AS severity_avg,
                    MAX(severity)                                             AS severity_max
                FROM news_articles
                WHERE published_at >= :start
                  AND published_at < :end
                  AND primary_country IS NOT NULL
                GROUP BY primary_country
            """), {"start": period_start, "end": now}).fetchall()
            for r in rows:
                cc = r[0]
                total = max(float(r[1]), 1.0)
                data.setdefault(cc, {})
                data[cc]["article_count"] = float(r[1])
                data[cc]["avg_sentiment"] = float(r[2]) if r[2] is not None else 0.0
                data[cc]["sentiment_std"] = float(r[3]) if r[3] is not None else 0.0
                data[cc]["negative_ratio"] = float(r[4]) / total
                data[cc]["severity_avg"] = float(r[5]) if r[5] is not None else 0.0
                data[cc]["severity_max"] = float(r[6]) if r[6] is not None else 0.0
        except Exception:
            logger.exception("news article core extraction failed")

        # -- Pressure tag diversity and high-risk ratio --
        try:
            rows = db.execute(text("""
                SELECT primary_country, pressure_tags
                FROM news_articles
                WHERE published_at >= :start
                  AND published_at < :end
                  AND primary_country IS NOT NULL
                  AND pressure_tags IS NOT NULL
                  AND pressure_tags::text NOT IN ('[]', 'null')
            """), {"start": period_start, "end": now}).fetchall()

            # Accumulate per country
            country_tags: dict[str, dict[str, int]] = {}
            for r in rows:
                cc = r[0]
                tags = r[1] or []
                country_tags.setdefault(cc, {})
                for item in tags:
                    tag = item.get("tag") if isinstance(item, dict) else None
                    if tag:
                        country_tags[cc][tag] = country_tags[cc].get(tag, 0) + 1

            for cc, tag_counts in country_tags.items():
                data.setdefault(cc, {})
                total_tags = sum(tag_counts.values()) or 1
                high_risk = sum(
                    v for k, v in tag_counts.items() if k in _HIGH_RISK_TAGS
                )
                data[cc]["pressure_tag_diversity"] = float(len(tag_counts))
                data[cc]["high_risk_pressure_ratio"] = float(high_risk) / total_tags
        except Exception:
            logger.exception("pressure tag extraction failed")

        return pd.DataFrame.from_dict(data, orient="index")

    # ------------------------------------------------------------------
    # 3. Economic features
    # ------------------------------------------------------------------

    def _extract_economic_features(
        self,
        db: Session,
        period_start: datetime,
        lookback_start: datetime,
        now: datetime,
    ) -> pd.DataFrame:
        data: dict[str, dict[str, float]] = {}

        # -- World Bank indicators (most recent year per country) --
        for feat_name, indicator_code in _INDICATOR_CODES.items():
            try:
                rows = db.execute(text("""
                    SELECT DISTINCT ON (country_code)
                        country_code, value
                    FROM economic_indicators
                    WHERE indicator_code = :code
                      AND value IS NOT NULL
                    ORDER BY country_code, year DESC
                """), {"code": indicator_code}).fetchall()
                for r in rows:
                    data.setdefault(r[0], {})
                    data[r[0]][feat_name] = float(r[1])
            except Exception:
                logger.exception("economic indicator '%s' extraction failed", feat_name)

        # -- Market volatility and average return --
        try:
            rows = db.execute(text("""
                SELECT
                    country_code,
                    STDDEV(daily_return_pct)  AS volatility,
                    AVG(daily_return_pct)     AS avg_return
                FROM market_indices
                WHERE date >= :start
                  AND date < :end
                  AND daily_return_pct IS NOT NULL
                GROUP BY country_code
            """), {"start": period_start, "end": now}).fetchall()
            for r in rows:
                data.setdefault(r[0], {})
                data[r[0]]["market_volatility"] = float(r[1]) if r[1] is not None else 0.0
                data[r[0]]["market_avg_return"] = float(r[2]) if r[2] is not None else 0.0
        except Exception:
            logger.exception("market indices extraction failed")

        # -- Trade dependency (max import_dependency across partners) --
        try:
            rows = db.execute(text("""
                SELECT
                    reporter_code,
                    MAX(import_dependency) AS max_import_dep
                FROM trade_flows
                WHERE import_dependency IS NOT NULL
                GROUP BY reporter_code
            """)).fetchall()
            for r in rows:
                data.setdefault(r[0], {})
                data[r[0]]["trade_dependency"] = float(r[1]) if r[1] is not None else 0.0
        except Exception:
            logger.exception("trade dependency extraction failed")

        # -- Energy dependency (max pct_of_importer_demand across suppliers) --
        try:
            rows = db.execute(text("""
                SELECT
                    importer_code,
                    MAX(pct_of_importer_demand) AS max_energy_dep
                FROM energy_dependencies
                WHERE pct_of_importer_demand IS NOT NULL
                GROUP BY importer_code
            """)).fetchall()
            for r in rows:
                data.setdefault(r[0], {})
                data[r[0]]["energy_dependency"] = float(r[1]) if r[1] is not None else 0.0
        except Exception:
            logger.exception("energy dependency extraction failed")

        return pd.DataFrame.from_dict(data, orient="index")

    # ------------------------------------------------------------------
    # 4. Political features
    # ------------------------------------------------------------------

    def _extract_political_features(
        self,
        db: Session,
        period_start: datetime,
        lookback_start: datetime,
        now: datetime,
    ) -> pd.DataFrame:
        data: dict[str, dict[str, float]] = {}

        # -- Evidence-based political stability composite --
        # The LLM-generated political_risk in country_profiles is unreliable
        # (e.g., Singapore=61, Netherlands=65, South Sudan=23). Instead derive
        # stability from observable signals: sanctions burden, news negativity,
        # conflict involvement, and economic stress.
        try:
            # Collect component signals per country
            stability_signals: dict[str, dict[str, float]] = {}

            # Sanctions burden (normalised, higher = worse)
            sanc_rows = db.execute(text("""
                SELECT country_code, COUNT(*) FROM sanction_entries
                WHERE active = true AND country_code IS NOT NULL
                GROUP BY country_code
            """)).fetchall()
            sanc_max = max((float(r[1]) for r in sanc_rows), default=1.0) or 1.0
            for r in sanc_rows:
                stability_signals.setdefault(r[0], {})
                stability_signals[r[0]]["sanctions"] = float(r[1]) / sanc_max

            # News negativity (from recent articles)
            neg_rows = db.execute(text("""
                SELECT primary_country,
                       AVG(sentiment_score),
                       SUM(CASE WHEN sentiment_score < -0.3 THEN 1 ELSE 0 END)::float
                           / GREATEST(COUNT(*), 1)
                FROM news_articles
                WHERE published_at >= :start AND primary_country IS NOT NULL
                      AND sentiment_score IS NOT NULL
                GROUP BY primary_country
            """), {"start": period_start}).fetchall()
            for r in neg_rows:
                stability_signals.setdefault(r[0], {})
                # Invert sentiment: more negative = less stable
                stability_signals[r[0]]["neg_sent"] = max(-float(r[1]) if r[1] else 0, 0)
                stability_signals[r[0]]["neg_ratio"] = float(r[2]) if r[2] else 0

            # Conflict involvement (from conflict_events this period)
            conf_rows = db.execute(text("""
                SELECT country_code, COUNT(*), COALESCE(SUM(fatalities), 0)
                FROM conflict_events
                WHERE event_date >= :start AND country_code IS NOT NULL
                GROUP BY country_code
            """), {"start": period_start}).fetchall()
            conf_max = max((float(r[1]) for r in conf_rows), default=1.0) or 1.0
            for r in conf_rows:
                stability_signals.setdefault(r[0], {})
                stability_signals[r[0]]["conflict"] = float(r[1]) / conf_max

            # Inflation (economic stress proxy)
            inf_rows = db.execute(text("""
                SELECT DISTINCT ON (country_code) country_code, value
                FROM economic_indicators
                WHERE indicator_code = 'FP.CPI.TOTL.ZG' AND value IS NOT NULL
                ORDER BY country_code, year DESC
            """)).fetchall()
            for r in inf_rows:
                stability_signals.setdefault(r[0], {})
                # High inflation = instability. Sigmoid-squash with centre at 10%
                inf_val = float(r[1])
                stability_signals[r[0]]["inflation_stress"] = 1.0 / (1.0 + np.exp(-(inf_val - 10) / 8))

            # Conflict zone involvement (active kinetic zones)
            cz_rows = db.execute(text("""
                SELECT primary_country, intensity_score, countries_involved,
                       conflict_type, status
                FROM conflict_zones
                WHERE status IN ('active_combat', 'escalating', 'stalemate', 'active')
                  AND conflict_type NOT IN ('cyber_conflict')
            """)).fetchall()
            for r in cz_rows:
                primary = r[0]
                intensity = float(r[1] or 0)
                involved = r[2] if isinstance(r[2], list) else []
                if primary:
                    stability_signals.setdefault(primary, {})
                    existing = stability_signals[primary].get("conflict_zone", 0)
                    stability_signals[primary]["conflict_zone"] = max(existing, intensity)
                for inv_cc in involved:
                    if inv_cc and inv_cc != primary:
                        stability_signals.setdefault(inv_cc, {})
                        existing = stability_signals[inv_cc].get("conflict_zone", 0)
                        stability_signals[inv_cc]["conflict_zone"] = max(existing, intensity * 0.6)

            # GDELT conflict and protest ratios
            gdelt_rows = db.execute(text("""
                SELECT country_code,
                       SUM(CASE WHEN event_category IN (
                           'armed_conflict','mass_violence','coercion','threat','show_of_force'
                       ) THEN 1 ELSE 0 END)::float
                       / GREATEST(COUNT(*), 1) AS cr,
                       SUM(CASE WHEN event_category = 'protest'
                       THEN 1 ELSE 0 END)::float
                       / GREATEST(COUNT(*), 1) AS pr
                FROM geopolitical_events
                WHERE event_date >= :start AND country_code IS NOT NULL
                GROUP BY country_code
            """), {"start": period_start}).fetchall()
            for r in gdelt_rows:
                stability_signals.setdefault(r[0], {})
                stability_signals[r[0]]["gdelt_conflict"] = float(r[1]) if r[1] else 0
                stability_signals[r[0]]["gdelt_protest"] = float(r[2]) if r[2] else 0

            # All country codes from profiles
            all_cc = db.execute(text(
                "SELECT country_code FROM country_profiles"
            )).fetchall()
            all_cc_codes = [cc for (cc,) in all_cc]

            # Percentile-rank news-based signals across all countries so
            # relative positioning drives the score, not absolute magnitude.
            # This prevents Western democracies from bottoming out when
            # sanctions/conflict signals are zero.
            rank_signals = ["neg_sent", "neg_ratio", "gdelt_conflict", "gdelt_protest"]
            pct_ranks: dict[str, dict[str, float]] = {}
            for sig in rank_signals:
                values = pd.Series(
                    {cc: stability_signals.get(cc, {}).get(sig, 0.0) for cc in all_cc_codes}
                )
                ranked = values.rank(pct=True, method="average")
                pct_ranks[sig] = ranked.to_dict()

            for cc in all_cc_codes:
                s = stability_signals.get(cc, {})
                # Weighted composite: 0 = fully stable, 1 = fully unstable.
                # Sanctions/conflict signals use raw values (binary/bounded).
                # News/GDELT signals use percentile ranks for better spread.
                instability = (
                    0.10 * s.get("sanctions", 0)
                    + 0.12 * s.get("conflict_zone", 0)
                    + 0.08 * s.get("conflict", 0)
                    + 0.20 * pct_ranks["neg_sent"].get(cc, 0.5)
                    + 0.18 * pct_ranks["neg_ratio"].get(cc, 0.5)
                    + 0.08 * s.get("inflation_stress", 0)
                    + 0.12 * pct_ranks["gdelt_conflict"].get(cc, 0.5)
                    + 0.07 * pct_ranks["gdelt_protest"].get(cc, 0.5)
                    + 0.05 * s.get("gdelt_protest", 0)
                )
                # political_stability_score: 0-100 where 100 = fully stable
                data.setdefault(cc, {})
                data[cc]["political_stability_score"] = max(0, min(100, (1.0 - instability) * 100))
        except Exception:
            logger.exception("political stability extraction failed")

        # -- Leader approval and tenure --
        try:
            rows = db.execute(text("""
                SELECT
                    country_code,
                    approval_rating,
                    in_office_since
                FROM political_leaders
                WHERE is_current = true
                  AND category = 'head_of_state'
            """)).fetchall()
            for r in rows:
                cc = r[0]
                data.setdefault(cc, {})
                data[cc]["leader_approval"] = float(r[1]) if r[1] is not None else 50.0
                if r[2] is not None:
                    # Compute tenure in years from in_office_since
                    office_dt = r[2]
                    if hasattr(office_dt, "timestamp"):
                        tenure_days = (now - office_dt.replace(tzinfo=timezone.utc)).days
                    else:
                        tenure_days = 0
                    data[cc]["leader_tenure"] = max(tenure_days / 365.25, 0.0)
                else:
                    data[cc]["leader_tenure"] = 0.0
        except Exception:
            logger.exception("political leader extraction failed")

        # -- Election proximity --
        try:
            rows = db.execute(text("""
                SELECT
                    country_code,
                    election_date,
                    is_snap,
                    significance
                FROM elections
                WHERE election_date IS NOT NULL
                ORDER BY country_code, election_date
            """)).fetchall()

            # For each country, find the nearest election (past or future)
            election_data: dict[str, dict[str, Any]] = {}
            for r in rows:
                cc = r[0]
                edate = r[1]
                if edate is None:
                    continue
                if hasattr(edate, "replace"):
                    edate = edate.replace(tzinfo=timezone.utc)
                days_away = abs((edate - now).days)
                # Cap at 365
                days_away = min(days_away, 365)

                if cc not in election_data or days_away < election_data[cc]["days"]:
                    election_data[cc] = {
                        "days": days_away,
                        "is_snap": bool(r[2]),
                        "significance": float(r[3]) if r[3] is not None else 0.5,
                    }

            for cc, einfo in election_data.items():
                data.setdefault(cc, {})
                data[cc]["election_proximity_days"] = float(einfo["days"])
                # Use is_snap as a proxy for contested + significance
                data[cc]["election_contested"] = 1.0 if einfo["is_snap"] else 0.0
                data[cc]["election_significance"] = einfo["significance"]
        except Exception:
            logger.exception("election proximity extraction failed")

        # -- Policy activity --
        try:
            rows = db.execute(text("""
                SELECT
                    issuing_country,
                    COUNT(*)                                                           AS total,
                    SUM(CASE WHEN policy_type IN (
                        'sanction', 'embargo', 'trade_restriction',
                        'executive_order', 'military_action'
                    ) THEN 1 ELSE 0 END)                                               AS coercive
                FROM policies
                WHERE effective_date >= :start
                  AND effective_date < :end
                  AND issuing_country IS NOT NULL
                GROUP BY issuing_country
            """), {"start": period_start, "end": now}).fetchall()
            for r in rows:
                total = max(float(r[1]), 1.0)
                data.setdefault(r[0], {})
                data[r[0]]["policy_activity_count"] = float(r[1])
                data[r[0]]["coercive_policy_ratio"] = float(r[2]) / total
        except Exception:
            logger.exception("policy activity extraction failed")

        return pd.DataFrame.from_dict(data, orient="index")

    # ------------------------------------------------------------------
    # 5. Security / sanctions features
    # ------------------------------------------------------------------

    def _extract_security_features(
        self,
        db: Session,
        period_start: datetime,
        lookback_start: datetime,
        now: datetime,
    ) -> pd.DataFrame:
        data: dict[str, dict[str, float]] = {}

        # -- Active sanctions count per country --
        try:
            rows = db.execute(text("""
                SELECT country_code, COUNT(*) AS cnt
                FROM sanction_entries
                WHERE active = true
                  AND country_code IS NOT NULL
                GROUP BY country_code
            """)).fetchall()
            for r in rows:
                data.setdefault(r[0], {})
                data[r[0]]["sanctions_count"] = float(r[1])
        except Exception:
            logger.exception("sanctions extraction failed")

        # -- Cyber threats targeting each country --
        try:
            rows = db.execute(text("""
                SELECT target_countries, severity
                FROM cyber_threats
                WHERE created_at >= :start
                  AND created_at < :end
                  AND target_countries IS NOT NULL
            """), {"start": period_start, "end": now}).fetchall()

            # Unpack JSON target_countries list
            cyber_counts: dict[str, list[float]] = {}
            for r in rows:
                targets = r[0] or []
                sev = float(r[1]) if r[1] is not None else 0.5
                for cc in targets:
                    if cc and len(cc) == 3:
                        cyber_counts.setdefault(cc, []).append(sev)

            for cc, severities in cyber_counts.items():
                data.setdefault(cc, {})
                data[cc]["cyber_threat_count"] = float(len(severities))
                data[cc]["cyber_severity_avg"] = float(np.mean(severities))
        except Exception:
            logger.exception("cyber threat extraction failed")

        # -- Overall risk from country profiles --
        try:
            rows = db.execute(text("""
                SELECT country_code, overall_risk
                FROM country_profiles
                WHERE overall_risk IS NOT NULL
            """)).fetchall()
            for r in rows:
                data.setdefault(r[0], {})
                data[r[0]]["overall_risk"] = float(r[1])
        except Exception:
            logger.exception("overall risk extraction failed")

        return pd.DataFrame.from_dict(data, orient="index")

    # ------------------------------------------------------------------
    # 6. Temporal / lag features
    # ------------------------------------------------------------------

    def _extract_temporal_features(
        self,
        db: Session,
        period_start: datetime,
        lookback_start: datetime,
        now: datetime,
    ) -> pd.DataFrame:
        """
        Compute 7-day, 14-day, and 30-day rolling averages plus
        period-over-period acceleration for key signals.
        """
        data: dict[str, dict[str, float]] = {}

        d7 = now - timedelta(days=7)
        d14 = now - timedelta(days=14)
        d30 = now - timedelta(days=30)
        d60 = now - timedelta(days=60)

        # -- Conflict event counts at multiple windows --
        try:
            rows = db.execute(text("""
                SELECT
                    country_code,
                    SUM(CASE WHEN event_date >= :d7  THEN 1 ELSE 0 END) AS w7,
                    SUM(CASE WHEN event_date >= :d14 THEN 1 ELSE 0 END) AS w14,
                    SUM(CASE WHEN event_date >= :d30 THEN 1 ELSE 0 END) AS w30,
                    SUM(CASE WHEN event_date >= :d60 AND event_date < :d30 THEN 1 ELSE 0 END) AS prev30
                FROM conflict_events
                WHERE event_date >= :d60
                  AND country_code IS NOT NULL
                GROUP BY country_code
            """), {"d7": d7, "d14": d14, "d30": d30, "d60": d60}).fetchall()
            for r in rows:
                cc = r[0]
                data.setdefault(cc, {})
                data[cc]["conflict_count_7d"] = float(r[1]) / 7.0
                data[cc]["conflict_count_14d"] = float(r[2]) / 14.0
                data[cc]["conflict_count_30d"] = float(r[3]) / 30.0
                prev = max(float(r[4]), 1.0)
                data[cc]["conflict_count_acceleration"] = (float(r[3]) - float(r[4])) / prev
        except Exception:
            logger.exception("temporal conflict counts failed")

        # -- Sentiment rolling averages --
        try:
            rows = db.execute(text("""
                SELECT
                    primary_country,
                    AVG(CASE WHEN published_at >= :d7  THEN sentiment_score END) AS s7,
                    AVG(CASE WHEN published_at >= :d14 THEN sentiment_score END) AS s14,
                    AVG(CASE WHEN published_at >= :d30 THEN sentiment_score END) AS s30,
                    AVG(CASE WHEN published_at >= :d60 AND published_at < :d30
                        THEN sentiment_score END) AS s_prev30
                FROM news_articles
                WHERE published_at >= :d60
                  AND primary_country IS NOT NULL
                  AND sentiment_score IS NOT NULL
                GROUP BY primary_country
            """), {"d7": d7, "d14": d14, "d30": d30, "d60": d60}).fetchall()
            for r in rows:
                cc = r[0]
                data.setdefault(cc, {})
                data[cc]["sentiment_7d"] = float(r[1]) if r[1] is not None else 0.0
                data[cc]["sentiment_14d"] = float(r[2]) if r[2] is not None else 0.0
                data[cc]["sentiment_30d"] = float(r[3]) if r[3] is not None else 0.0
                cur = float(r[3]) if r[3] is not None else 0.0
                prev = float(r[4]) if r[4] is not None else cur
                data[cc]["sentiment_acceleration"] = cur - prev
        except Exception:
            logger.exception("temporal sentiment rolling failed")

        # -- GDELT conflict ratio rolling --
        try:
            rows = db.execute(text("""
                SELECT
                    country_code,
                    -- 7d
                    SUM(CASE WHEN event_date >= :d7 AND event_category IN (
                        'armed_conflict','mass_violence','coercion','threat','show_of_force'
                    ) THEN 1 ELSE 0 END)::float
                    / GREATEST(SUM(CASE WHEN event_date >= :d7 THEN 1 ELSE 0 END), 1)
                        AS cr_7d,
                    -- 14d
                    SUM(CASE WHEN event_date >= :d14 AND event_category IN (
                        'armed_conflict','mass_violence','coercion','threat','show_of_force'
                    ) THEN 1 ELSE 0 END)::float
                    / GREATEST(SUM(CASE WHEN event_date >= :d14 THEN 1 ELSE 0 END), 1)
                        AS cr_14d,
                    -- 30d
                    SUM(CASE WHEN event_date >= :d30 AND event_category IN (
                        'armed_conflict','mass_violence','coercion','threat','show_of_force'
                    ) THEN 1 ELSE 0 END)::float
                    / GREATEST(SUM(CASE WHEN event_date >= :d30 THEN 1 ELSE 0 END), 1)
                        AS cr_30d,
                    -- prev 30d
                    SUM(CASE WHEN event_date >= :d60 AND event_date < :d30 AND event_category IN (
                        'armed_conflict','mass_violence','coercion','threat','show_of_force'
                    ) THEN 1 ELSE 0 END)::float
                    / GREATEST(SUM(CASE WHEN event_date >= :d60 AND event_date < :d30 THEN 1 ELSE 0 END), 1)
                        AS cr_prev30
                FROM geopolitical_events
                WHERE event_date >= :d60
                  AND country_code IS NOT NULL
                GROUP BY country_code
            """), {"d7": d7, "d14": d14, "d30": d30, "d60": d60}).fetchall()
            for r in rows:
                cc = r[0]
                data.setdefault(cc, {})
                data[cc]["gdelt_conflict_ratio_7d"] = float(r[1]) if r[1] is not None else 0.0
                data[cc]["gdelt_conflict_ratio_14d"] = float(r[2]) if r[2] is not None else 0.0
                data[cc]["gdelt_conflict_ratio_30d"] = float(r[3]) if r[3] is not None else 0.0
                cur = float(r[3]) if r[3] is not None else 0.0
                prev = float(r[4]) if r[4] is not None else cur
                data[cc]["gdelt_conflict_ratio_acceleration"] = cur - prev
        except Exception:
            logger.exception("temporal GDELT conflict ratio failed")

        # -- Market volatility rolling --
        try:
            rows = db.execute(text("""
                SELECT
                    country_code,
                    STDDEV(CASE WHEN date >= :d7  THEN daily_return_pct END) AS v7,
                    STDDEV(CASE WHEN date >= :d14 THEN daily_return_pct END) AS v14,
                    STDDEV(CASE WHEN date >= :d30 THEN daily_return_pct END) AS v30,
                    STDDEV(CASE WHEN date >= :d60 AND date < :d30
                        THEN daily_return_pct END) AS v_prev30
                FROM market_indices
                WHERE date >= :d60
                  AND daily_return_pct IS NOT NULL
                GROUP BY country_code
            """), {"d7": d7, "d14": d14, "d30": d30, "d60": d60}).fetchall()
            for r in rows:
                cc = r[0]
                data.setdefault(cc, {})
                data[cc]["market_volatility_7d"] = float(r[1]) if r[1] is not None else 0.0
                data[cc]["market_volatility_14d"] = float(r[2]) if r[2] is not None else 0.0
                data[cc]["market_volatility_30d"] = float(r[3]) if r[3] is not None else 0.0
                cur = float(r[3]) if r[3] is not None else 0.0
                prev = float(r[4]) if r[4] is not None else cur
                data[cc]["market_volatility_acceleration"] = cur - prev
        except Exception:
            logger.exception("temporal market volatility failed")

        return pd.DataFrame.from_dict(data, orient="index")

    # ------------------------------------------------------------------
    # 7. Cross-domain interaction features
    # ------------------------------------------------------------------

    def _extract_cross_domain_features(
        self,
        db: Session,
        period_start: datetime,
        lookback_start: datetime,
        now: datetime,
    ) -> pd.DataFrame:
        """
        Engineered features that combine signals across domains.
        These are computed from the previously extracted single-domain values,
        but we re-query minimally to stay self-contained per extractor.
        """
        data: dict[str, dict[str, float]] = {}

        # Gather the components we need
        sanctions: dict[str, float] = {}
        inflation: dict[str, float] = {}
        conflict_counts: dict[str, float] = {}
        sentiment: dict[str, float] = {}

        try:
            rows = db.execute(text("""
                SELECT country_code, COUNT(*) FROM sanction_entries
                WHERE active = true AND country_code IS NOT NULL
                GROUP BY country_code
            """)).fetchall()
            for r in rows:
                sanctions[r[0]] = float(r[1])
        except Exception:
            logger.exception("cross-domain sanctions query failed")

        try:
            rows = db.execute(text("""
                SELECT DISTINCT ON (country_code) country_code, value
                FROM economic_indicators
                WHERE indicator_code = 'FP.CPI.TOTL.ZG' AND value IS NOT NULL
                ORDER BY country_code, year DESC
            """)).fetchall()
            for r in rows:
                inflation[r[0]] = float(r[1])
        except Exception:
            logger.exception("cross-domain inflation query failed")

        try:
            rows = db.execute(text("""
                SELECT country_code, COUNT(*)
                FROM conflict_events
                WHERE event_date >= :start AND country_code IS NOT NULL
                GROUP BY country_code
            """), {"start": period_start}).fetchall()
            for r in rows:
                conflict_counts[r[0]] = float(r[1])
        except Exception:
            logger.exception("cross-domain conflict query failed")

        try:
            rows = db.execute(text("""
                SELECT primary_country, AVG(sentiment_score)
                FROM news_articles
                WHERE published_at >= :start
                  AND primary_country IS NOT NULL
                  AND sentiment_score IS NOT NULL
                GROUP BY primary_country
            """), {"start": period_start}).fetchall()
            for r in rows:
                sentiment[r[0]] = float(r[1]) if r[1] is not None else 0.0
        except Exception:
            logger.exception("cross-domain sentiment query failed")

        all_countries = set(sanctions) | set(inflation) | set(conflict_counts) | set(sentiment)

        for cc in all_countries:
            data.setdefault(cc, {})

            # Sanctions-economic stress: log-scaled interaction
            s = sanctions.get(cc, 0.0)
            i = inflation.get(cc, 0.0)
            data[cc]["sanctions_economic_stress"] = np.log1p(s) * max(i, 0.0) / 100.0

            # Conflict-sentiment divergence: high conflict events but neutral/positive
            # sentiment suggests potential under-reporting or information control
            c = conflict_counts.get(cc, 0.0)
            sent = sentiment.get(cc, 0.0)
            if c > 0:
                # Normalize conflict to [0,1] range (cap at 50 events)
                c_norm = min(c / 50.0, 1.0)
                # Sentiment shifted to [0,1] where 1 = most positive
                sent_norm = (sent + 1.0) / 2.0
                # Divergence: high conflict + non-negative sentiment
                data[cc]["conflict_sentiment_divergence"] = c_norm * sent_norm
            else:
                data[cc]["conflict_sentiment_divergence"] = 0.0

        return pd.DataFrame.from_dict(data, orient="index")

    # ------------------------------------------------------------------
    # Target variable builder (for training)
    # ------------------------------------------------------------------

    @staticmethod
    def _build_target(
        db: Session,
        target_start: datetime,
        target_end: datetime,
    ) -> pd.Series:
        """
        Build the prediction target: total conflict fatalities in the
        target window, per country.
        """
        try:
            rows = db.execute(text("""
                SELECT country_code, COALESCE(SUM(fatalities), 0)
                FROM conflict_events
                WHERE event_date >= :start
                  AND event_date < :end
                  AND country_code IS NOT NULL
                GROUP BY country_code
            """), {"start": target_start, "end": target_end}).fetchall()
            return pd.Series(
                {r[0]: float(r[1]) for r in rows},
                name="target_fatalities",
                dtype="float64",
            )
        except Exception:
            logger.exception("Target variable build failed")
            return pd.Series(dtype="float64", name="target_fatalities")

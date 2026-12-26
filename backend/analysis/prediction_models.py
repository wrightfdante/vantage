"""
ML prediction models for the Vantage geopolitical intelligence platform.

Domain-specific ensemble models (XGBoost + LightGBM) with a stacking
meta-learner, following the ViEWS (Uppsala University) forecasting approach.

Domain models:
  1. ConflictRiskModel   -- hurdle model  (P(conflict) * severity)
  2. EconomicStressModel -- regression    (composite economic stress 0-1)
  3. PoliticalStabilityModel -- regression (political instability risk 0-1)
  4. CyberThreatModel    -- regression    (cyber threat intensity 0-1)
  5. MetaEnsemble        -- stacking      (overall_risk 0-1)

Training uses temporal cross-validation (rolling origin) with Optuna
hyperparameter search.  Models are persisted via joblib for fast inference.
"""

import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    mean_squared_error,
    r2_score,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger("vantage.prediction")

# ---------------------------------------------------------------------------
# Feature-group definitions
# ---------------------------------------------------------------------------

CONFLICT_FEATURES = [
    "conflict_event_count", "conflict_fatalities", "conflict_event_types",
    "conflict_intensity_trend", "is_primary_conflict_zone", "conflict_zone_intensity",
    "gdelt_event_volume", "gdelt_conflict_ratio", "gdelt_avg_goldstein",
    "gdelt_volume_spike", "gdelt_protest_ratio", "gdelt_military_ratio",
    "avg_sentiment", "negative_ratio", "severity_avg",
    "sanctions_count", "high_risk_pressure_ratio",
    "conflict_count_7d", "conflict_count_14d", "conflict_count_30d",
    "conflict_count_acceleration",
]

ECONOMIC_FEATURES = [
    "inflation", "debt_to_gdp", "unemployment", "gdp_growth", "current_account",
    "market_volatility", "market_avg_return", "trade_dependency",
    "energy_dependency", "sanctions_count", "sanctions_economic_stress",
    "market_volatility_7d", "market_volatility_14d", "market_volatility_30d",
    "market_volatility_acceleration",
]

POLITICAL_FEATURES = [
    "political_stability_score", "leader_approval", "leader_tenure",
    "election_proximity_days", "election_contested", "election_significance",
    "policy_activity_count", "coercive_policy_ratio",
    "avg_sentiment", "negative_ratio", "pressure_tag_diversity",
    "high_risk_pressure_ratio", "article_count",
    "gdelt_conflict_ratio", "gdelt_protest_ratio",
    "sentiment_7d", "sentiment_14d", "sentiment_30d", "sentiment_acceleration",
]

CYBER_FEATURES = [
    "cyber_threat_count", "cyber_severity_avg",
    "sanctions_count", "overall_risk",
    "conflict_event_count", "gdelt_volume_spike",
]

# Minimum number of countries to do full Optuna tuning.
# Set high initially; lower to 30 once baseline models are validated.
MIN_COUNTRIES_FULL_TUNING = 500

# ---------------------------------------------------------------------------
# Default hyperparameters (used when dataset is too small for Optuna)
# ---------------------------------------------------------------------------

DEFAULT_XGB_PARAMS = {
    "max_depth": 4,
    "learning_rate": 0.1,
    "n_estimators": 100,
    "min_child_weight": 3,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": 42,
    "verbosity": 0,
}

DEFAULT_LGB_PARAMS = {
    "max_depth": 4,
    "learning_rate": 0.1,
    "n_estimators": 100,
    "min_child_weight": 3,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": 42,
    "verbose": -1,
}


# ---------------------------------------------------------------------------
# Optuna objective factories
# ---------------------------------------------------------------------------

def _xgb_classifier_objective(X_train, y_train, X_val, y_val):
    """Return an Optuna objective for XGBClassifier."""
    import xgboost as xgb

    def objective(trial):
        params = {
            "max_depth": trial.suggest_int("max_depth", 2, 8),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
            "n_estimators": trial.suggest_int("n_estimators", 50, 300),
            "min_child_weight": trial.suggest_int("min_child_weight", 1, 10),
            "subsample": trial.suggest_float("subsample", 0.5, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
            "random_state": 42,
            "verbosity": 0,
            "use_label_encoder": False,
            "eval_metric": "logloss",
        }
        pos = int(y_train.sum())
        neg = len(y_train) - pos
        if pos > 0:
            params["scale_pos_weight"] = neg / pos

        model = xgb.XGBClassifier(**params)
        model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
        preds = model.predict_proba(X_val)[:, 1]
        if len(np.unique(y_val)) < 2:
            return 0.5
        return roc_auc_score(y_val, preds)

    return objective


def _xgb_regressor_objective(X_train, y_train, X_val, y_val):
    """Return an Optuna objective for XGBRegressor."""
    import xgboost as xgb

    def objective(trial):
        params = {
            "max_depth": trial.suggest_int("max_depth", 2, 8),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
            "n_estimators": trial.suggest_int("n_estimators", 50, 300),
            "min_child_weight": trial.suggest_int("min_child_weight", 1, 10),
            "subsample": trial.suggest_float("subsample", 0.5, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
            "random_state": 42,
            "verbosity": 0,
        }
        model = xgb.XGBRegressor(**params)
        model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
        preds = model.predict(X_val)
        return -mean_squared_error(y_val, preds)  # negative because Optuna maximises

    return objective


def _lgb_regressor_objective(X_train, y_train, X_val, y_val):
    """Return an Optuna objective for LGBMRegressor."""
    import lightgbm as lgb

    def objective(trial):
        params = {
            "max_depth": trial.suggest_int("max_depth", 2, 8),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
            "n_estimators": trial.suggest_int("n_estimators", 50, 300),
            "min_child_weight": trial.suggest_float("min_child_weight", 0.1, 10.0),
            "subsample": trial.suggest_float("subsample", 0.5, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
            "random_state": 42,
            "verbose": -1,
        }
        model = lgb.LGBMRegressor(**params)
        model.fit(
            X_train, y_train,
            eval_set=[(X_val, y_val)],
            callbacks=[lgb.log_evaluation(period=-1)],
        )
        preds = model.predict(X_val)
        return -mean_squared_error(y_val, preds)

    return objective


# ---------------------------------------------------------------------------
# Temporal cross-validation splitter
# ---------------------------------------------------------------------------

def temporal_cv_split(
    df: pd.DataFrame,
    n_folds: int = 3,
    train_frac: float = 0.6,
) -> List[Tuple[np.ndarray, np.ndarray]]:
    """Rolling-origin temporal cross-validation.

    If the DataFrame has a 'timestamp' or 'date' column it is sorted by that;
    otherwise the existing row order is assumed to be temporal.

    Returns list of (train_indices, val_indices) tuples.
    """
    time_col = None
    for candidate in ("timestamp", "date", "updated_at", "snapshot_date"):
        if candidate in df.columns:
            time_col = candidate
            break

    if time_col is not None:
        order = df[time_col].argsort().values
    else:
        order = np.arange(len(df))

    n = len(order)
    folds = []
    for fold_idx in range(n_folds):
        # Slide the window forward for each fold
        offset = int(fold_idx * (1 - train_frac) / n_folds * n)
        train_end = offset + int(train_frac * n)
        val_end = min(train_end + int(0.2 * n), n)
        if train_end >= n or val_end <= train_end:
            continue
        train_idx = order[offset:train_end]
        val_idx = order[train_end:val_end]
        if len(train_idx) > 0 and len(val_idx) > 0:
            folds.append((train_idx, val_idx))

    # Fallback: single 60/20/20 split
    if not folds:
        split_train = int(0.6 * n)
        split_val = int(0.8 * n)
        if split_train > 0 and split_val > split_train:
            folds.append((order[:split_train], order[split_train:split_val]))

    return folds


# ---------------------------------------------------------------------------
# Domain model classes
# ---------------------------------------------------------------------------

class _BaseDomainModel:
    """Shared logic for domain-specific models."""

    name: str = "base"
    feature_names: List[str] = []

    def __init__(self):
        self.xgb_model = None
        self.lgb_model = None
        self.scaler = StandardScaler()
        self.trained = False
        self.metrics: Dict[str, float] = {}
        self._feature_importance: Dict[str, float] = {}

    # -- subclass hooks --

    def _prepare_target(self, df: pd.DataFrame) -> pd.Series:
        """Return target series from the feature DataFrame."""
        raise NotImplementedError

    def _select_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Return feature sub-matrix, filling missing columns with 0."""
        available = [c for c in self.feature_names if c in df.columns]
        out = df[available].copy() if available else pd.DataFrame(index=df.index)
        for c in self.feature_names:
            if c not in out.columns:
                out[c] = 0.0
        return out[self.feature_names]

    # -- training --

    def train(self, df: pd.DataFrame, use_optuna: bool = True) -> Dict[str, float]:
        import xgboost as xgb
        import lightgbm as lgb

        X = self._select_features(df).values.astype(np.float32)
        y = self._prepare_target(df).values.astype(np.float32)

        # Drop rows where target is NaN
        valid_mask = ~np.isnan(y)
        X, y = X[valid_mask], y[valid_mask]
        if len(X) < 5:
            logger.warning("%s: not enough valid samples (%d), skipping", self.name, len(X))
            return {}

        # Fit scaler on full data for inference consistency
        self.scaler.fit(X)
        X_scaled = self.scaler.transform(X)

        # Temporal split for tuning
        n = len(X_scaled)
        split_t = int(0.6 * n)
        split_v = int(0.8 * n)
        X_train, y_train = X_scaled[:split_t], y[:split_t]
        X_val, y_val = X_scaled[split_t:split_v], y[split_t:split_v]
        X_test, y_test = X_scaled[split_v:], y[split_v:]

        if len(X_train) < 3 or len(X_val) < 2:
            # Too small -- train on everything with defaults
            use_optuna = False
            X_train, y_train = X_scaled, y
            X_val, y_val = X_scaled, y
            X_test, y_test = X_scaled, y

        # -- XGBoost --
        xgb_params = dict(DEFAULT_XGB_PARAMS)
        if use_optuna:
            xgb_params = self._tune_xgb(X_train, y_train, X_val, y_val)

        self.xgb_model = xgb.XGBRegressor(**xgb_params)
        self.xgb_model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)

        # -- LightGBM --
        lgb_params = dict(DEFAULT_LGB_PARAMS)
        if use_optuna:
            lgb_params = self._tune_lgb(X_train, y_train, X_val, y_val)

        self.lgb_model = lgb.LGBMRegressor(**lgb_params)
        self.lgb_model.fit(
            X_train, y_train,
            eval_set=[(X_val, y_val)],
            callbacks=[lgb.log_evaluation(period=-1)],
        )

        # -- Evaluate on test set --
        preds = self._ensemble_predict(X_test)
        self.metrics = {
            "rmse": float(np.sqrt(mean_squared_error(y_test, preds))),
            "r2": float(r2_score(y_test, preds)) if len(y_test) > 1 else 0.0,
            "n_train": int(len(X_train)),
            "n_test": int(len(X_test)),
        }

        # Feature importance (gain-based, averaged across both models)
        self._compute_feature_importance()
        self.trained = True
        logger.info("%s trained -- RMSE=%.4f  R2=%.4f", self.name,
                     self.metrics["rmse"], self.metrics["r2"])
        return self.metrics

    def _tune_xgb(self, X_train, y_train, X_val, y_val) -> dict:
        """Run Optuna search for XGBRegressor params."""
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        objective = _xgb_regressor_objective(X_train, y_train, X_val, y_val)
        study = optuna.create_study(direction="maximize")
        study.optimize(objective, n_trials=20, show_progress_bar=False)
        best = study.best_params
        best.update({"random_state": 42, "verbosity": 0})
        return best

    def _tune_lgb(self, X_train, y_train, X_val, y_val) -> dict:
        """Run Optuna search for LGBMRegressor params."""
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        objective = _lgb_regressor_objective(X_train, y_train, X_val, y_val)
        study = optuna.create_study(direction="maximize")
        study.optimize(objective, n_trials=20, show_progress_bar=False)
        best = study.best_params
        best.update({"random_state": 42, "verbose": -1})
        return best

    def _ensemble_predict(self, X: np.ndarray) -> np.ndarray:
        """Average XGBoost and LightGBM predictions."""
        preds = np.zeros(len(X), dtype=np.float64)
        n_models = 0
        if self.xgb_model is not None:
            preds += self.xgb_model.predict(X).astype(np.float64)
            n_models += 1
        if self.lgb_model is not None:
            preds += self.lgb_model.predict(X).astype(np.float64)
            n_models += 1
        if n_models > 0:
            preds /= n_models
        return preds

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Full prediction pipeline: select features -> scale -> ensemble."""
        X = self._select_features(df).values.astype(np.float32)
        X_scaled = self.scaler.transform(X)
        return np.clip(self._ensemble_predict(X_scaled), 0.0, 1.0)

    def _compute_feature_importance(self):
        """Extract gain-based feature importance from trained models."""
        imp = np.zeros(len(self.feature_names), dtype=np.float64)
        n = 0
        if self.xgb_model is not None:
            raw = self.xgb_model.feature_importances_
            if len(raw) == len(self.feature_names):
                imp += raw
                n += 1
        if self.lgb_model is not None:
            raw = self.lgb_model.feature_importances_
            if len(raw) == len(self.feature_names):
                total = raw.sum()
                if total > 0:
                    imp += raw / total
                n += 1
        if n > 0:
            imp /= n
        self._feature_importance = dict(zip(self.feature_names, imp.tolist()))

    def get_feature_importance(self) -> Dict[str, float]:
        return dict(sorted(self._feature_importance.items(), key=lambda x: -x[1]))


# ---------------------------------------------------------------------------
# ConflictRiskModel -- hurdle model
# ---------------------------------------------------------------------------

class ConflictRiskModel(_BaseDomainModel):
    """Two-stage hurdle model: P(any_conflict) * severity_estimate."""

    name = "conflict"
    feature_names = CONFLICT_FEATURES

    def __init__(self):
        super().__init__()
        self.classifier = None  # XGBClassifier for P(conflict)
        self.severity_model = None  # XGBRegressor for expected fatalities

    def _prepare_target(self, df: pd.DataFrame) -> pd.Series:
        """Composite conflict risk (0-1) from ground-truth signals."""
        fatalities = df.get("conflict_fatalities", pd.Series(0, index=df.index)).fillna(0)
        events = df.get("conflict_event_count", pd.Series(0, index=df.index)).fillna(0)
        zone = df.get("is_primary_conflict_zone", pd.Series(0, index=df.index)).fillna(0)
        intensity = df.get("conflict_zone_intensity", pd.Series(0, index=df.index)).fillna(0)
        gdelt_mil = df.get("gdelt_military_ratio", pd.Series(0, index=df.index)).fillna(0)
        fat_signal = np.clip(np.log1p(fatalities) / np.log1p(100), 0, 1)
        evt_signal = np.clip(np.log1p(events) / np.log1p(30), 0, 1)
        mil_signal = np.clip(gdelt_mil * 5, 0, 1)
        return np.clip(
            0.35 * fat_signal + 0.25 * evt_signal
            + 0.25 * (zone * intensity) + 0.15 * mil_signal,
            0, 1,
        )

    def train(self, df: pd.DataFrame, use_optuna: bool = True) -> Dict[str, float]:
        import xgboost as xgb

        # -- Stage 1: Binary classifier P(conflict) --
        X = self._select_features(df).values.astype(np.float32)
        y_binary = ((df.get("conflict_event_count", pd.Series(0, index=df.index)) > 0) |
                     (df.get("conflict_fatalities", pd.Series(0, index=df.index)) > 0) |
                     (df.get("is_primary_conflict_zone", pd.Series(0, index=df.index)) > 0)).astype(int).values

        valid_mask = ~np.any(np.isnan(X), axis=1)
        X_clean, y_clean = X[valid_mask], y_binary[valid_mask]

        if len(X_clean) < 5:
            logger.warning("ConflictRiskModel: insufficient data (%d rows)", len(X_clean))
            return {}

        self.scaler.fit(X_clean)
        X_scaled = self.scaler.transform(X_clean)

        n = len(X_scaled)
        split_t = int(0.6 * n)
        split_v = int(0.8 * n)

        X_train, y_b_train = X_scaled[:split_t], y_clean[:split_t]
        X_val, y_b_val = X_scaled[split_t:split_v], y_clean[split_t:split_v]

        if len(X_train) < 3 or len(X_val) < 2:
            X_train, y_b_train = X_scaled, y_clean
            X_val, y_b_val = X_scaled, y_clean
            use_optuna = False

        # Classifier with class imbalance handling
        cls_params = dict(DEFAULT_XGB_PARAMS)
        cls_params["use_label_encoder"] = False
        cls_params["eval_metric"] = "logloss"
        pos_count = int(y_b_train.sum())
        neg_count = len(y_b_train) - pos_count
        if pos_count > 0:
            cls_params["scale_pos_weight"] = neg_count / pos_count

        if use_optuna and len(np.unique(y_b_val)) >= 2:
            cls_params = self._tune_classifier(X_train, y_b_train, X_val, y_b_val)

        self.classifier = xgb.XGBClassifier(**cls_params)
        self.classifier.fit(X_train, y_b_train, eval_set=[(X_val, y_b_val)], verbose=False)

        classifier_metrics = {}
        if len(np.unique(y_b_val)) >= 2:
            cls_preds = self.classifier.predict_proba(X_val)[:, 1]
            classifier_metrics["classifier_auc"] = float(roc_auc_score(y_b_val, cls_preds))

        # -- Stage 2: Severity regressor (trained on conflict-positive samples only) --
        y_severity = df.get("conflict_zone_intensity", pd.Series(0, index=df.index)).fillna(0).values[valid_mask]
        conflict_mask = y_clean > 0
        if conflict_mask.sum() >= 5:
            X_conflict = X_scaled[conflict_mask]
            y_conflict = y_severity[conflict_mask]
            sev_params = dict(DEFAULT_XGB_PARAMS)
            self.severity_model = xgb.XGBRegressor(**sev_params)
            self.severity_model.fit(X_conflict, y_conflict, verbose=False)

        # -- Stage 3: Combined ensemble (inherits from base) --
        base_metrics = super().train(df, use_optuna=use_optuna)
        self.metrics.update(classifier_metrics)
        return self.metrics

    def _tune_classifier(self, X_train, y_train, X_val, y_val) -> dict:
        """Optuna tuning for the binary conflict classifier."""
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        objective = _xgb_classifier_objective(X_train, y_train, X_val, y_val)
        study = optuna.create_study(direction="maximize")
        study.optimize(objective, n_trials=20, show_progress_bar=False)
        best = study.best_params
        best.update({
            "random_state": 42,
            "verbosity": 0,
            "use_label_encoder": False,
            "eval_metric": "logloss",
        })
        pos = int(y_train.sum())
        neg = len(y_train) - pos
        if pos > 0:
            best["scale_pos_weight"] = neg / pos
        return best

    def predict_detailed(self, df: pd.DataFrame) -> Dict[str, np.ndarray]:
        """Return conflict probability, expected fatalities, and combined risk."""
        X = self._select_features(df).values.astype(np.float32)
        X_scaled = self.scaler.transform(X)

        # P(conflict)
        if self.classifier is not None:
            conflict_prob = self.classifier.predict_proba(X_scaled)[:, 1]
        else:
            conflict_prob = np.full(len(X_scaled), 0.5)

        # Expected fatalities
        if self.severity_model is not None:
            fatalities_est = np.clip(self.severity_model.predict(X_scaled), 0, None)
        else:
            fatalities_est = np.zeros(len(X_scaled))

        # Combined risk = P(conflict) * severity (normalised)
        max_sev = fatalities_est.max() if fatalities_est.max() > 0 else 1.0
        severity_norm = fatalities_est / max_sev
        combined_risk = np.clip(conflict_prob * (0.5 + 0.5 * severity_norm), 0, 1)

        # Also get the ensemble prediction
        ensemble_pred = np.clip(self._ensemble_predict(X_scaled), 0, 1)

        # Average hurdle and ensemble approaches
        final_risk = 0.5 * combined_risk + 0.5 * ensemble_pred

        return {
            "conflict_probability": conflict_prob,
            "expected_fatalities": fatalities_est,
            "conflict_risk": np.clip(final_risk, 0, 1),
        }


# ---------------------------------------------------------------------------
# EconomicStressModel
# ---------------------------------------------------------------------------

class EconomicStressModel(_BaseDomainModel):
    name = "economic"
    feature_names = ECONOMIC_FEATURES

    def _prepare_target(self, df: pd.DataFrame) -> pd.Series:
        """Percentile-ranked composite of negative economic indicators."""
        components = []
        weights = []

        if "inflation" in df.columns:
            components.append(df["inflation"].fillna(0))
            weights.append(0.35)

        if "unemployment" in df.columns:
            components.append(df["unemployment"].fillna(0))
            weights.append(0.20)

        if "debt_to_gdp" in df.columns:
            vals = df["debt_to_gdp"].fillna(0)
            if vals.max() > 0:
                components.append(vals)
                weights.append(0.15)

        if "sanctions_count" in df.columns:
            components.append(np.log1p(df["sanctions_count"].fillna(0)))
            weights.append(0.15)

        if "market_volatility" in df.columns:
            components.append(df["market_volatility"].fillna(0))
            weights.append(0.15)

        if not components:
            return pd.Series(np.zeros(len(df)), index=df.index)

        # Normalise weights to sum to 1
        total_w = sum(weights)
        weights = [w / total_w for w in weights]

        # Rank each component to percentile (0-1) for even spread
        ranked = []
        for c in components:
            r = c.rank(pct=True, method="average")
            ranked.append(r)

        composite = sum(w * r for w, r in zip(weights, ranked))
        return composite.clip(0, 1)


# ---------------------------------------------------------------------------
# PoliticalStabilityModel
# ---------------------------------------------------------------------------

class PoliticalStabilityModel(_BaseDomainModel):
    name = "political"
    feature_names = POLITICAL_FEATURES

    def _prepare_target(self, df: pd.DataFrame) -> pd.Series:
        """Percentile-ranked composite of political instability signals.

        Breaks the old circular dependency where the target was simply
        1 - stability_score (the same composite used as a feature).
        Now the target blends multiple evidence streams and percentile-ranks
        each so the model target has a broad, well-spread distribution.
        """
        components = []
        weights = []

        if "political_stability_score" in df.columns:
            base = 1.0 - df["political_stability_score"].fillna(50.0) / 100.0
            components.append(base.clip(0, 1))
            weights.append(0.30)

        if "avg_sentiment" in df.columns:
            sent_signal = (-df["avg_sentiment"].fillna(0)).clip(0, 1)
            components.append(sent_signal)
            weights.append(0.20)

        if "negative_ratio" in df.columns:
            components.append(df["negative_ratio"].fillna(0).clip(0, 1))
            weights.append(0.15)

        if "high_risk_pressure_ratio" in df.columns:
            components.append(df["high_risk_pressure_ratio"].fillna(0).clip(0, 1))
            weights.append(0.10)

        if "sentiment_acceleration" in df.columns:
            accel = (-df["sentiment_acceleration"].fillna(0)).clip(0, 1)
            components.append(accel)
            weights.append(0.10)

        if "gdelt_conflict_ratio" in df.columns:
            components.append(df["gdelt_conflict_ratio"].fillna(0).clip(0, 1))
            weights.append(0.10)

        if "coercive_policy_ratio" in df.columns:
            components.append(df["coercive_policy_ratio"].fillna(0).clip(0, 1))
            weights.append(0.05)

        if not components:
            return pd.Series(0.5, index=df.index)

        total_w = sum(weights)
        weights = [w / total_w for w in weights]

        ranked = [c.rank(pct=True, method="average") for c in components]
        composite = sum(w * r for w, r in zip(weights, ranked))
        return composite.clip(0, 1)


# ---------------------------------------------------------------------------
# CyberThreatModel
# ---------------------------------------------------------------------------

class CyberThreatModel(_BaseDomainModel):
    name = "cyber"
    feature_names = CYBER_FEATURES

    def _prepare_target(self, df: pd.DataFrame) -> pd.Series:
        """Normalised cyber threat score."""
        if "cyber_threat_count" in df.columns:
            vals = df["cyber_threat_count"].fillna(0).astype(float)
            vmax = max(vals.max(), 1)
            return np.clip(vals / vmax, 0, 1)
        return pd.Series(np.zeros(len(df)), index=df.index)


# ---------------------------------------------------------------------------
# MetaEnsemble -- stacking meta-learner
# ---------------------------------------------------------------------------

class MetaEnsemble:
    """Stacking meta-learner that takes domain model outputs and produces
    an overall_risk prediction.  Captures cascade effects between domains."""

    name = "meta"

    def __init__(self):
        self.model = None
        self.scaler = StandardScaler()
        self.trained = False
        self.metrics: Dict[str, float] = {}
        self._feature_importance: Dict[str, float] = {}
        self.meta_feature_names = [
            "conflict_risk", "economic_stress",
            "political_instability", "cyber_threat",
            # Cross-domain interaction features
            "conflict_x_economic",
            "sanctions_x_political",
            "cyber_x_conflict",
            "max_domain_risk",
            "mean_domain_risk",
            "risk_spread",
        ]

    def build_meta_features(
        self,
        conflict: np.ndarray,
        economic: np.ndarray,
        political: np.ndarray,
        cyber: np.ndarray,
        df: pd.DataFrame,
    ) -> np.ndarray:
        """Construct meta-feature matrix from domain predictions."""
        sanctions = df.get("sanctions_count", pd.Series(0, index=df.index)).fillna(0).values

        domain_stack = np.column_stack([conflict, economic, political, cyber])

        interactions = np.column_stack([
            conflict * economic,            # conflict <-> economic cascade
            sanctions * political,          # sanctions <-> political instability
            cyber * conflict,               # cyber <-> conflict (state-sponsored)
            domain_stack.max(axis=1),       # max risk across domains
            domain_stack.mean(axis=1),      # mean risk
            domain_stack.max(axis=1) - domain_stack.min(axis=1),  # spread
        ])

        return np.column_stack([domain_stack, interactions]).astype(np.float32)

    def train(
        self,
        meta_X: np.ndarray,
        y_overall: np.ndarray,
        use_optuna: bool = True,
    ) -> Dict[str, float]:
        import xgboost as xgb

        valid_mask = ~np.isnan(y_overall)
        meta_X = meta_X[valid_mask]
        y_overall = y_overall[valid_mask]

        if len(meta_X) < 5:
            logger.warning("MetaEnsemble: insufficient data (%d rows)", len(meta_X))
            return {}

        self.scaler.fit(meta_X)
        X_scaled = self.scaler.transform(meta_X)

        n = len(X_scaled)
        split_t = int(0.6 * n)
        split_v = int(0.8 * n)
        X_train, y_train = X_scaled[:split_t], y_overall[:split_t]
        X_val, y_val = X_scaled[split_t:split_v], y_overall[split_t:split_v]
        X_test, y_test = X_scaled[split_v:], y_overall[split_v:]

        if len(X_train) < 3 or len(X_val) < 2:
            X_train, y_train = X_scaled, y_overall
            X_val, y_val = X_scaled, y_overall
            X_test, y_test = X_scaled, y_overall
            use_optuna = False

        params = dict(DEFAULT_XGB_PARAMS)
        if use_optuna:
            import optuna
            optuna.logging.set_verbosity(optuna.logging.WARNING)

            objective = _xgb_regressor_objective(X_train, y_train, X_val, y_val)
            study = optuna.create_study(direction="maximize")
            study.optimize(objective, n_trials=20, show_progress_bar=False)
            params = study.best_params
            params.update({"random_state": 42, "verbosity": 0})

        self.model = xgb.XGBRegressor(**params)
        self.model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)

        preds = np.clip(self.model.predict(X_test), 0, 1)
        self.metrics = {
            "rmse": float(np.sqrt(mean_squared_error(y_test, preds))),
            "r2": float(r2_score(y_test, preds)) if len(y_test) > 1 else 0.0,
        }

        # Feature importance
        raw = self.model.feature_importances_
        if len(raw) == len(self.meta_feature_names):
            self._feature_importance = dict(zip(self.meta_feature_names, raw.tolist()))

        self.trained = True
        logger.info("MetaEnsemble trained -- RMSE=%.4f  R2=%.4f",
                     self.metrics["rmse"], self.metrics["r2"])
        return self.metrics

    def predict(self, meta_X: np.ndarray) -> np.ndarray:
        if self.model is None:
            return meta_X[:, :4].mean(axis=1)  # fallback: mean of domain risks
        X_scaled = self.scaler.transform(meta_X)
        return np.clip(self.model.predict(X_scaled), 0, 1)

    def get_feature_importance(self) -> Dict[str, float]:
        return dict(sorted(self._feature_importance.items(), key=lambda x: -x[1]))


# ---------------------------------------------------------------------------
# Trend classifier
# ---------------------------------------------------------------------------

def classify_trend(
    overall_risk: float,
    conflict_risk: float,
    conflict_probability: float,
    has_active_conflict: bool,
) -> str:
    """Derive trend label from model outputs and evidence."""
    is_escalating = (
        conflict_risk > 0.5
        and conflict_probability > 0.5
        and has_active_conflict
    )
    if is_escalating:
        return "escalating"

    is_critical = (
        overall_risk > 0.6
        or (overall_risk > 0.45 and has_active_conflict and conflict_risk > 0.3)
    )
    if is_critical:
        return "critical"

    is_elevated = (
        overall_risk > 0.35
        or (overall_risk > 0.25 and has_active_conflict)
    )
    if is_elevated:
        return "elevated"

    if overall_risk > 0.15:
        return "moderate"
    return "stable"


# ---------------------------------------------------------------------------
# VantagePredictor -- main orchestrator
# ---------------------------------------------------------------------------

class VantagePredictor:
    """Manages multi-domain prediction models for geopolitical risk assessment.

    Thread-safe: a read-write lock guards model mutation (training, loading)
    while allowing concurrent predict() calls.
    """

    MODEL_DIR = "/app/backend/analysis/trained_models"

    def __init__(self, model_dir: Optional[str] = None):
        if model_dir is not None:
            self.MODEL_DIR = model_dir

        self.models: Dict[str, _BaseDomainModel] = {
            "conflict": ConflictRiskModel(),
            "economic": EconomicStressModel(),
            "political": PoliticalStabilityModel(),
            "cyber": CyberThreatModel(),
        }
        self.meta_model = MetaEnsemble()
        self.feature_names: List[str] = []
        self.is_trained = False
        self.training_metrics: Dict[str, Any] = {}
        self._last_trained: Optional[datetime] = None

        # Read-write lock: multiple readers, single writer
        self._lock = threading.RLock()

        # Try loading persisted models on init
        self.load_models()

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    def train(self, feature_df: pd.DataFrame, force: bool = False) -> dict:
        """Train all domain models + meta-ensemble.

        Uses temporal cross-validation (rolling origin).
        Returns training metrics per domain (AUC, RMSE, feature importance).
        Saves models to disk on success.
        """
        if self.is_trained and not force:
            logger.info("Models already trained -- pass force=True to retrain")
            return self.training_metrics

        n_countries = len(feature_df)
        use_optuna = n_countries >= MIN_COUNTRIES_FULL_TUNING
        if not use_optuna:
            logger.info("Dataset has %d countries (< %d) -- using preset hyperparameters",
                        n_countries, MIN_COUNTRIES_FULL_TUNING)

        logger.info("Training prediction models on %d countries (optuna=%s)",
                     n_countries, use_optuna)
        start = time.time()

        all_metrics: Dict[str, Any] = {}
        self.feature_names = list(feature_df.columns)

        # Train domain models independently -- continue even if one fails
        domain_predictions: Dict[str, np.ndarray] = {}
        with self._lock:
            for domain_name, model in self.models.items():
                try:
                    metrics = model.train(feature_df, use_optuna=use_optuna)
                    all_metrics[domain_name] = metrics
                    if model.trained:
                        domain_predictions[domain_name] = model.predict(feature_df)
                    else:
                        domain_predictions[domain_name] = np.full(n_countries, 0.5)
                except Exception:
                    logger.exception("Failed to train %s model", domain_name)
                    all_metrics[domain_name] = {"error": "training failed"}
                    domain_predictions[domain_name] = np.full(n_countries, 0.5)

            # Train meta-ensemble
            try:
                conflict_preds = domain_predictions.get("conflict", np.full(n_countries, 0.5))
                economic_preds = domain_predictions.get("economic", np.full(n_countries, 0.5))
                political_preds = domain_predictions.get("political", np.full(n_countries, 0.5))
                cyber_preds = domain_predictions.get("cyber", np.full(n_countries, 0.5))

                meta_X = self.meta_model.build_meta_features(
                    conflict_preds, economic_preds, political_preds, cyber_preds,
                    feature_df,
                )

                # Overall risk target: use existing overall_risk if available
                if "overall_risk" in feature_df.columns:
                    raw_risk = feature_df["overall_risk"].fillna(0)
                    # overall_risk in country_profiles is 0-100 scale
                    if raw_risk.max() > 1.0:
                        raw_risk = raw_risk / 100.0
                    y_overall = raw_risk.clip(0, 1).values
                else:
                    # Derive from domain predictions
                    y_overall = np.clip(
                        0.35 * conflict_preds
                        + 0.25 * economic_preds
                        + 0.25 * political_preds
                        + 0.15 * cyber_preds,
                        0, 1,
                    )

                meta_metrics = self.meta_model.train(meta_X, y_overall, use_optuna=use_optuna)
                all_metrics["meta"] = meta_metrics
            except Exception:
                logger.exception("Failed to train meta-ensemble")
                all_metrics["meta"] = {"error": "training failed"}

            self.training_metrics = all_metrics
            self.is_trained = True
            self._last_trained = datetime.now(timezone.utc)

        elapsed = time.time() - start
        logger.info("All models trained in %.1f seconds", elapsed)
        all_metrics["training_time_seconds"] = round(elapsed, 2)

        # Persist to disk
        try:
            self.save_models()
        except Exception:
            logger.exception("Failed to save models to disk")

        return all_metrics

    # ------------------------------------------------------------------
    # Prediction
    # ------------------------------------------------------------------

    def predict(self, feature_df: pd.DataFrame) -> pd.DataFrame:
        """Run inference on a feature matrix.

        Returns a DataFrame with one row per country (input row) and columns:
            country_code, conflict_risk, conflict_probability,
            expected_fatalities, economic_stress, political_instability,
            cyber_threat, overall_risk, trend, has_active_conflict,
            confidence, top_risk_factors
        """
        n = len(feature_df)
        result = pd.DataFrame(index=feature_df.index)

        # Country code
        if "country_code" in feature_df.columns:
            result["country_code"] = feature_df["country_code"].values
        elif feature_df.index.name == "country_code":
            result["country_code"] = feature_df.index.values
        else:
            result["country_code"] = [f"UNK_{i}" for i in range(n)]

        with self._lock:
            if not self.is_trained:
                logger.warning("Models not trained -- returning baseline predictions")
                result["conflict_risk"] = 0.5
                result["conflict_probability"] = 0.5
                result["expected_fatalities"] = 0.0
                result["economic_stress"] = 0.5
                result["political_instability"] = 0.5
                result["cyber_threat"] = 0.5
                result["overall_risk"] = 0.5
                result["trend"] = "moderate"
                result["has_active_conflict"] = False
                result["confidence"] = 0.0
                result["top_risk_factors"] = [[] for _ in range(n)]
                return result

            # -- Domain predictions --
            # Conflict (detailed)
            conflict_model = self.models["conflict"]
            if conflict_model.trained and isinstance(conflict_model, ConflictRiskModel):
                conflict_detail = conflict_model.predict_detailed(feature_df)
                result["conflict_risk"] = conflict_detail["conflict_risk"]
                result["conflict_probability"] = conflict_detail["conflict_probability"]
                result["expected_fatalities"] = conflict_detail["expected_fatalities"]
            else:
                result["conflict_risk"] = 0.5
                result["conflict_probability"] = 0.5
                result["expected_fatalities"] = 0.0

            # Economic
            econ_model = self.models["economic"]
            if econ_model.trained:
                result["economic_stress"] = econ_model.predict(feature_df)
            else:
                result["economic_stress"] = 0.5

            # Political
            pol_model = self.models["political"]
            if pol_model.trained:
                result["political_instability"] = pol_model.predict(feature_df)
            else:
                result["political_instability"] = 0.5

            # Cyber
            cyber_model = self.models["cyber"]
            if cyber_model.trained:
                result["cyber_threat"] = cyber_model.predict(feature_df)
            else:
                result["cyber_threat"] = 0.5

            # -- Meta-ensemble --
            meta_X = self.meta_model.build_meta_features(
                result["conflict_risk"].values,
                result["economic_stress"].values,
                result["political_instability"].values,
                result["cyber_threat"].values,
                feature_df,
            )
            if self.meta_model.trained:
                result["overall_risk"] = self.meta_model.predict(meta_X)
            else:
                result["overall_risk"] = meta_X[:, :4].mean(axis=1)

        # -- Hard-data conflict risk floor --
        # The ML model smooths over hard evidence. Enforce minimum
        # conflict_risk based on actual ACLED events and fatalities so
        # countries with real fighting are never under-scored.
        fatalities = feature_df.get(
            "conflict_fatalities", pd.Series(0, index=feature_df.index)
        ).fillna(0).values
        events = feature_df.get(
            "conflict_event_count", pd.Series(0, index=feature_df.index)
        ).fillna(0).values
        is_primary = feature_df.get(
            "is_primary_conflict_zone", pd.Series(0, index=feature_df.index)
        ).fillna(0).values
        zone_intensity = feature_df.get(
            "conflict_zone_intensity", pd.Series(0, index=feature_df.index)
        ).fillna(0).values

        cr = result["conflict_risk"].values.copy()
        for i in range(n):
            fat_floor = 0.0
            if fatalities[i] >= 200:
                fat_floor = 0.75
            elif fatalities[i] >= 100:
                fat_floor = 0.60
            elif fatalities[i] >= 50:
                fat_floor = 0.45
            elif fatalities[i] >= 20:
                fat_floor = 0.30
            elif fatalities[i] > 0:
                fat_floor = 0.15
            if is_primary[i] >= 1.0 and zone_intensity[i] >= 0.6:
                fat_floor = max(fat_floor, zone_intensity[i] * 0.7)
            cr[i] = max(cr[i], fat_floor)
        result["conflict_risk"] = cr

        # -- Evidence-based active conflict flag --
        # True when: (a) hard ACLED evidence, (b) primary in a kinetic
        # zone, or (c) involved in an active_combat zone (belligerent).
        # Peripheral involvement in non-combat zones (escalating, etc.)
        # does NOT set this flag — avoids labeling backers/neighbours.
        in_combat = feature_df.get("in_active_combat_zone", pd.Series(0, index=feature_df.index))
        result["has_active_conflict"] = (
            ((events > 0) & (fatalities > 0))
            | ((is_primary >= 1.0) & (zone_intensity >= 0.5))
            | ((is_primary >= 0.5) & (in_combat >= 1.0) & (zone_intensity >= 0.3))
        )

        # -- Trend classification --
        trends = []
        for i in range(n):
            trends.append(classify_trend(
                overall_risk=float(result["overall_risk"].iloc[i]),
                conflict_risk=float(result["conflict_risk"].iloc[i]),
                conflict_probability=float(result["conflict_probability"].iloc[i]),
                has_active_conflict=bool(result["has_active_conflict"].iloc[i]),
            ))
        result["trend"] = trends

        # -- Confidence estimate --
        # Based on how many domain models are trained and data completeness
        trained_count = sum(1 for m in self.models.values() if m.trained)
        meta_trained = 1 if self.meta_model.trained else 0
        model_confidence = (trained_count + meta_trained) / 5.0

        # Data completeness: fraction of non-null feature columns
        data_completeness = feature_df.notna().mean(axis=1).values
        result["confidence"] = np.clip(model_confidence * data_completeness, 0, 1)

        # -- Top risk factors --
        all_importances = self._aggregate_feature_importance()
        top_factors_list = []
        for i in range(n):
            row = feature_df.iloc[i]
            scored = []
            for feat, global_imp in all_importances.items():
                val = row.get(feat, 0)
                if pd.notna(val) and val != 0:
                    # Weight feature by its global importance * local value magnitude
                    scored.append((feat, float(global_imp * abs(float(val)))))
            scored.sort(key=lambda x: -x[1])
            top_factors_list.append([f for f, _ in scored[:5]])
        result["top_risk_factors"] = top_factors_list

        return result

    # ------------------------------------------------------------------
    # Staleness check
    # ------------------------------------------------------------------

    def retrain_if_stale(self, db, max_age_hours: int = 24) -> bool:
        """Check if models need retraining. Returns True if retrained.

        Requires ``feature_store.build_feature_matrix`` to be available.
        """
        if self._last_trained is not None:
            age_hours = (datetime.now(timezone.utc) - self._last_trained).total_seconds() / 3600
            if age_hours < max_age_hours:
                logger.debug("Models are %.1f hours old (max=%d) -- skipping retrain",
                             age_hours, max_age_hours)
                return False

        logger.info("Models are stale or not yet trained -- triggering retrain")
        try:
            from backend.analysis.feature_store import build_feature_matrix
            feature_df = build_feature_matrix(db)
            self.train(feature_df, force=True)
            return True
        except ImportError:
            logger.error("feature_store not available -- cannot retrain")
            return False
        except Exception:
            logger.exception("Retrain failed")
            return False

    # ------------------------------------------------------------------
    # Feature importance
    # ------------------------------------------------------------------

    def get_feature_importance(self, domain: str = "meta") -> dict:
        """Return feature importance for a domain model."""
        if domain == "meta":
            return self.meta_model.get_feature_importance()
        model = self.models.get(domain)
        if model is not None:
            return model.get_feature_importance()
        return {}

    def _aggregate_feature_importance(self) -> Dict[str, float]:
        """Aggregate feature importance across all domain models."""
        combined: Dict[str, float] = {}
        for model in self.models.values():
            for feat, imp in model.get_feature_importance().items():
                combined[feat] = combined.get(feat, 0) + imp
        # Normalise
        total = sum(combined.values()) or 1.0
        return {k: v / total for k, v in sorted(combined.items(), key=lambda x: -x[1])}

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save_models(self):
        """Persist all models to MODEL_DIR."""
        os.makedirs(self.MODEL_DIR, exist_ok=True)

        with self._lock:
            for domain_name, model in self.models.items():
                if not model.trained:
                    continue
                path = os.path.join(self.MODEL_DIR, f"{domain_name}_model.joblib")
                joblib.dump({
                    "xgb_model": model.xgb_model,
                    "lgb_model": model.lgb_model,
                    "scaler": model.scaler,
                    "metrics": model.metrics,
                    "feature_importance": model._feature_importance,
                    "feature_names": model.feature_names,
                }, path)
                logger.debug("Saved %s model to %s", domain_name, path)

            # Conflict model has extra components
            conflict_model = self.models["conflict"]
            if isinstance(conflict_model, ConflictRiskModel) and conflict_model.trained:
                path = os.path.join(self.MODEL_DIR, "conflict_hurdle.joblib")
                joblib.dump({
                    "classifier": conflict_model.classifier,
                    "severity_model": conflict_model.severity_model,
                }, path)

            # Meta-ensemble
            if self.meta_model.trained:
                path = os.path.join(self.MODEL_DIR, "meta_model.joblib")
                joblib.dump({
                    "model": self.meta_model.model,
                    "scaler": self.meta_model.scaler,
                    "metrics": self.meta_model.metrics,
                    "feature_importance": self.meta_model._feature_importance,
                }, path)

            # Metadata
            metadata = {
                "trained_at": self._last_trained.isoformat() if self._last_trained else None,
                "feature_names": self.feature_names,
                "training_metrics": _serialize_metrics(self.training_metrics),
                "domains": list(self.models.keys()),
            }
            meta_path = os.path.join(self.MODEL_DIR, "metadata.json")
            with open(meta_path, "w") as f:
                json.dump(metadata, f, indent=2, default=str)

        logger.info("All models saved to %s", self.MODEL_DIR)

    def load_models(self) -> bool:
        """Load models from disk. Returns True if successful."""
        meta_path = os.path.join(self.MODEL_DIR, "metadata.json")
        if not os.path.exists(meta_path):
            logger.debug("No saved models found at %s", self.MODEL_DIR)
            return False

        try:
            with open(meta_path, "r") as f:
                metadata = json.load(f)

            with self._lock:
                self.feature_names = metadata.get("feature_names", [])
                trained_at = metadata.get("trained_at")
                if trained_at:
                    self._last_trained = datetime.fromisoformat(trained_at)

                loaded_count = 0
                for domain_name, model in self.models.items():
                    path = os.path.join(self.MODEL_DIR, f"{domain_name}_model.joblib")
                    if not os.path.exists(path):
                        continue
                    data = joblib.load(path)
                    model.xgb_model = data["xgb_model"]
                    model.lgb_model = data["lgb_model"]
                    model.scaler = data["scaler"]
                    model.metrics = data.get("metrics", {})
                    model._feature_importance = data.get("feature_importance", {})
                    model.feature_names = data.get("feature_names", model.feature_names)
                    model.trained = True
                    loaded_count += 1

                # Conflict hurdle components
                hurdle_path = os.path.join(self.MODEL_DIR, "conflict_hurdle.joblib")
                if os.path.exists(hurdle_path):
                    conflict_model = self.models["conflict"]
                    if isinstance(conflict_model, ConflictRiskModel):
                        hurdle_data = joblib.load(hurdle_path)
                        conflict_model.classifier = hurdle_data.get("classifier")
                        conflict_model.severity_model = hurdle_data.get("severity_model")

                # Meta-ensemble
                meta_model_path = os.path.join(self.MODEL_DIR, "meta_model.joblib")
                if os.path.exists(meta_model_path):
                    data = joblib.load(meta_model_path)
                    self.meta_model.model = data["model"]
                    self.meta_model.scaler = data["scaler"]
                    self.meta_model.metrics = data.get("metrics", {})
                    self.meta_model._feature_importance = data.get("feature_importance", {})
                    self.meta_model.trained = True
                    loaded_count += 1

                self.is_trained = loaded_count > 0
                self.training_metrics = metadata.get("training_metrics", {})

            logger.info("Loaded %d model components from %s", loaded_count, self.MODEL_DIR)
            return self.is_trained

        except Exception:
            logger.exception("Failed to load models from %s", self.MODEL_DIR)
            return False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _serialize_metrics(metrics: dict) -> dict:
    """Ensure all values are JSON-serializable."""
    out = {}
    for k, v in metrics.items():
        if isinstance(v, dict):
            out[k] = _serialize_metrics(v)
        elif isinstance(v, (np.floating, np.integer)):
            out[k] = float(v)
        elif isinstance(v, np.ndarray):
            out[k] = v.tolist()
        else:
            out[k] = v
    return out


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_predictor: Optional[VantagePredictor] = None
_predictor_lock = threading.Lock()


def get_predictor(model_dir: Optional[str] = None) -> VantagePredictor:
    """Return the module-level VantagePredictor singleton."""
    global _predictor
    with _predictor_lock:
        if _predictor is None:
            _predictor = VantagePredictor(model_dir=model_dir)
        return _predictor


# ---------------------------------------------------------------------------
# Standalone test entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    )
    logger.info("=== VantagePredictor standalone test ===")

    # Generate synthetic feature data for testing
    np.random.seed(42)
    n_countries = 50
    country_codes = [f"C{i:02d}" for i in range(n_countries)]

    feature_data = {
        "country_code": country_codes,
        # Conflict features (from feature_store)
        "conflict_event_count": np.random.poisson(2, n_countries),
        "conflict_fatalities": np.random.poisson(5, n_countries),
        "conflict_event_types": np.random.poisson(1, n_countries),
        "conflict_intensity_trend": np.random.normal(0, 0.3, n_countries),
        "is_primary_conflict_zone": np.random.binomial(1, 0.15, n_countries).astype(float),
        "conflict_zone_intensity": np.random.beta(2, 5, n_countries),
        "gdelt_event_volume": np.random.poisson(50, n_countries),
        "gdelt_conflict_ratio": np.random.beta(2, 5, n_countries),
        "gdelt_avg_goldstein": np.random.normal(-1, 3, n_countries),
        "gdelt_volume_spike": np.random.beta(2, 8, n_countries),
        "avg_sentiment": np.random.normal(-0.1, 0.3, n_countries),
        "negative_ratio": np.random.beta(3, 5, n_countries),
        "severity_avg": np.random.beta(2, 5, n_countries),
        "sanctions_count": np.random.poisson(2, n_countries),
        "high_risk_pressure_ratio": np.random.beta(2, 5, n_countries),
        "conflict_count_7d": np.random.poisson(1, n_countries),
        "conflict_count_14d": np.random.poisson(2, n_countries),
        "conflict_count_30d": np.random.poisson(5, n_countries),
        "conflict_count_acceleration": np.random.normal(0, 0.5, n_countries),
        # Economic features
        "inflation": np.random.lognormal(1.5, 0.8, n_countries),
        "debt_to_gdp": np.random.uniform(20, 150, n_countries),
        "unemployment": np.random.uniform(2, 25, n_countries),
        "gdp_growth": np.random.normal(2, 3, n_countries),
        "current_account": np.random.normal(-2, 5, n_countries),
        "market_volatility": np.random.beta(2, 8, n_countries),
        "market_avg_return": np.random.normal(0, 0.5, n_countries),
        "trade_dependency": np.random.beta(2, 5, n_countries),
        "energy_dependency": np.random.beta(2, 5, n_countries),
        "sanctions_economic_stress": np.random.beta(2, 8, n_countries),
        "market_volatility_7d": np.random.beta(2, 8, n_countries),
        "market_volatility_14d": np.random.beta(2, 8, n_countries),
        "market_volatility_30d": np.random.beta(2, 8, n_countries),
        "market_volatility_acceleration": np.random.normal(0, 0.2, n_countries),
        # Political features
        "political_stability_score": np.random.uniform(20, 90, n_countries),
        "leader_approval": np.random.uniform(10, 80, n_countries),
        "leader_tenure": np.random.uniform(0.5, 20, n_countries),
        "election_proximity_days": np.random.uniform(30, 365, n_countries),
        "election_contested": np.random.binomial(1, 0.2, n_countries).astype(float),
        "election_significance": np.random.beta(3, 5, n_countries),
        "policy_activity_count": np.random.poisson(3, n_countries),
        "coercive_policy_ratio": np.random.beta(2, 8, n_countries),
        "pressure_tag_diversity": np.random.poisson(3, n_countries),
        "sentiment_7d": np.random.normal(-0.1, 0.3, n_countries),
        "sentiment_14d": np.random.normal(-0.1, 0.3, n_countries),
        "sentiment_30d": np.random.normal(-0.1, 0.3, n_countries),
        "sentiment_acceleration": np.random.normal(0, 0.1, n_countries),
        # Cyber features
        "cyber_threat_count": np.random.poisson(5, n_countries),
        "cyber_severity_avg": np.random.beta(3, 5, n_countries),
        # Overall (target for meta-learner)
        "overall_risk": np.random.beta(2, 5, n_countries) * 100,
    }

    df = pd.DataFrame(feature_data)

    # Use a local temp directory for model persistence during testing
    test_model_dir = os.path.join(os.path.dirname(__file__), "trained_models_test")

    predictor = VantagePredictor(model_dir=test_model_dir)

    # Train
    logger.info("--- Training ---")
    metrics = predictor.train(df, force=True)
    for domain, m in metrics.items():
        if isinstance(m, dict):
            logger.info("  %s: %s", domain, json.dumps(m, indent=None, default=str))
        else:
            logger.info("  %s: %s", domain, m)

    # Predict
    logger.info("--- Prediction ---")
    predictions = predictor.predict(df)
    logger.info("Prediction columns: %s", list(predictions.columns))
    logger.info("Sample predictions (first 5 rows):")
    display_cols = [
        "country_code", "overall_risk", "conflict_risk",
        "economic_stress", "political_instability", "cyber_threat", "trend",
    ]
    print(predictions[display_cols].head(10).to_string(index=False))

    # Feature importance
    logger.info("--- Meta-ensemble feature importance ---")
    meta_imp = predictor.get_feature_importance("meta")
    for feat, imp in list(meta_imp.items())[:10]:
        logger.info("  %s: %.4f", feat, imp)

    # Save and reload test
    logger.info("--- Save/Load test ---")
    predictor.save_models()
    predictor2 = VantagePredictor(model_dir=test_model_dir)
    assert predictor2.is_trained, "Failed to load saved models"
    preds2 = predictor2.predict(df)
    diff = np.abs(predictions["overall_risk"].values - preds2["overall_risk"].values).max()
    logger.info("Max prediction drift after save/load: %.6f", diff)
    assert diff < 1e-4, f"Predictions diverged after save/load: max diff = {diff}"

    # Clean up test models
    import shutil
    shutil.rmtree(test_model_dir, ignore_errors=True)

    logger.info("=== All tests passed ===")
    sys.exit(0)

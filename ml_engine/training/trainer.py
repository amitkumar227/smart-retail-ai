from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from typing import Any

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd

from ml_engine.feature_engineering.demand_features import (
    FEATURE_COLUMNS,
    add_time_series_features,
    build_daily_calendar_grid,
)


def compute_wmape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Weighted Mean Absolute Percentage Error (safe for zero-sale days)."""
    denom = float(np.sum(np.abs(y_true)))
    if denom == 0.0:
        return 0.0
    return float(np.sum(np.abs(y_true - y_pred)) / denom)


def compute_mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    if len(y_true) == 0:
        return 0.0
    return float(np.mean(np.abs(y_true - y_pred)))


@dataclass
class TrainedForecastBundle:
    model_name: str
    model_version: str
    confidence_level: str
    history_days: int
    wmape: float | None
    mae: float | None
    product_code_map: dict[str, int]
    p50_model: Any | None
    p90_model: Any | None
    fallback_stats: dict[str, dict[str, Any]]

    def to_bytes(self) -> bytes:
        buf = BytesIO()
        joblib.dump(self, buf)
        return buf.getvalue()

    @staticmethod
    def from_bytes(data: bytes) -> "TrainedForecastBundle":
        return joblib.load(BytesIO(data))


def train_business_forecaster(sales_df: pd.DataFrame) -> TrainedForecastBundle:
    """
    Train a tenant-isolated forecasting bundle using a data-sufficiency router:
      - < 14 days: moving_average (low confidence)
      - 14 - 59 days: seasonal_naive (medium confidence)
      - 60+ days: LightGBM quantile P50 + P90 (high confidence)
    """
    version = datetime.now(timezone.utc).strftime("v%Y%m%d%H%M%S")
    grid_df = build_daily_calendar_grid(sales_df)

    if grid_df.empty:
        return TrainedForecastBundle(
            model_name="moving_average",
            model_version=version,
            confidence_level="low",
            history_days=0,
            wmape=None,
            mae=None,
            product_code_map={},
            p50_model=None,
            p90_model=None,
            fallback_stats={},
        )

    total_days = int((grid_df["sale_date"].max() - grid_df["sale_date"].min()).days) + 1

    # Always compute per-product statistical summaries (also used for cold-start / sparse SKUs)
    fallback_stats: dict[str, dict[str, Any]] = {}
    for pid, grp in grid_df.groupby("product_id"):
        grp = grp.sort_values("sale_date")
        recent_14 = grp.tail(14)["quantity"].to_numpy(dtype=float)
        mean_val = float(np.mean(recent_14)) if len(recent_14) else 0.0
        std_val = float(np.std(recent_14)) if len(recent_14) else 0.0
        dow_means = grp.groupby(pd.to_datetime(grp["sale_date"]).dt.day_of_week)["quantity"].mean().to_dict()
        dow_stds = grp.groupby(pd.to_datetime(grp["sale_date"]).dt.day_of_week)["quantity"].std().fillna(std_val).to_dict()
        fallback_stats[str(pid)] = {
            "mean": mean_val,
            "std": std_val,
            "dow_means": {int(k): float(v) for k, v in dow_means.items()},
            "dow_stds": {int(k): float(v) for k, v in dow_stds.items()},
            "last_price": float(grp["unit_price"].iloc[-1]),
            "history_days": int(len(grp)),
        }

    if total_days < 14:
        return TrainedForecastBundle(
            model_name="moving_average",
            model_version=version,
            confidence_level="low",
            history_days=total_days,
            wmape=None,
            mae=None,
            product_code_map={},
            p50_model=None,
            p90_model=None,
            fallback_stats=fallback_stats,
        )

    if total_days < 60:
        # Evaluate seasonal naive on the last 7 days as a quick backtest
        val_true: list[float] = []
        val_pred: list[float] = []
        for pid, grp in grid_df.groupby("product_id"):
            if len(grp) <= 7:
                continue
            train_part = grp.iloc[:-7]
            val_part = grp.iloc[-7:]
            dow_map = train_part.groupby(pd.to_datetime(train_part["sale_date"]).dt.day_of_week)["quantity"].mean().to_dict()
            overall_mean = float(train_part["quantity"].mean())
            for _, row in val_part.iterrows():
                dow = int(pd.Timestamp(row["sale_date"]).day_of_week)
                val_true.append(float(row["quantity"]))
                val_pred.append(float(dow_map.get(dow, overall_mean)))

        y_t = np.array(val_true, dtype=float)
        y_p = np.array(val_pred, dtype=float)
        return TrainedForecastBundle(
            model_name="seasonal_naive",
            model_version=version,
            confidence_level="medium",
            history_days=total_days,
            wmape=round(compute_wmape(y_t, y_p), 4) if len(y_t) else None,
            mae=round(compute_mae(y_t, y_p), 4) if len(y_t) else None,
            product_code_map={},
            p50_model=None,
            p90_model=None,
            fallback_stats=fallback_stats,
        )

    # 60+ days: LightGBM quantile models (P50 & P90)
    feat_df = add_time_series_features(grid_df)
    product_code_map = {
        str(pid): int(code)
        for pid, code in zip(feat_df["product_id"].astype(str), feat_df["product_code"])
    }

    max_date = feat_df["sale_date"].max()
    cutoff = max_date - pd.Timedelta(days=14)
    train_df = feat_df[feat_df["sale_date"] <= cutoff]
    val_df = feat_df[feat_df["sale_date"] > cutoff]

    X_train = train_df[FEATURE_COLUMNS]
    y_train = train_df["quantity"].to_numpy(dtype=float)

    common_params = {
        "n_estimators": 120,
        "learning_rate": 0.05,
        "num_leaves": 15,
        "min_child_samples": 5,
        "random_state": 42,
        "verbose": -1,
    }

    val_p50 = lgb.LGBMRegressor(objective="quantile", alpha=0.5, **common_params)
    val_p50.fit(X_train, y_train)
    val_preds = np.clip(val_p50.predict(val_df[FEATURE_COLUMNS]), 0.0, None)
    y_val = val_df["quantity"].to_numpy(dtype=float)
    wmape = round(compute_wmape(y_val, val_preds), 4)
    mae = round(compute_mae(y_val, val_preds), 4)

    # Refit on full dataset for production forecasts
    X_full = feat_df[FEATURE_COLUMNS]
    y_full = feat_df["quantity"].to_numpy(dtype=float)

    p50_model = lgb.LGBMRegressor(objective="quantile", alpha=0.5, **common_params)
    p50_model.fit(X_full, y_full)

    p90_model = lgb.LGBMRegressor(objective="quantile", alpha=0.9, **common_params)
    p90_model.fit(X_full, y_full)

    return TrainedForecastBundle(
        model_name="lightgbm_quantile",
        model_version=version,
        confidence_level="high",
        history_days=total_days,
        wmape=wmape,
        mae=mae,
        product_code_map=product_code_map,
        p50_model=p50_model,
        p90_model=p90_model,
        fallback_stats=fallback_stats,
    )

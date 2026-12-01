from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from ml_engine.feature_engineering.demand_features import FEATURE_COLUMNS, build_daily_calendar_grid
from ml_engine.training.trainer import TrainedForecastBundle


def generate_forecasts(
    bundle: TrainedForecastBundle,
    sales_df: pd.DataFrame,
    horizon_days: int = 7,
    start_date: date | None = None,
) -> list[dict[str, Any]]:
    """Generate recursive multi-step P50 and P90 daily forecasts per product."""
    grid_df = build_daily_calendar_grid(sales_df)
    if grid_df.empty:
        return []

    last_hist_date = pd.Timestamp(grid_df["sale_date"].max()).date()
    forecast_start = start_date or (last_hist_date + timedelta(days=1))
    predictions: list[dict[str, Any]] = []

    for pid, grp in grid_df.groupby("product_id"):
        pid_str = str(pid)
        stats = bundle.fallback_stats.get(pid_str, {"mean": 0.0, "std": 0.0, "dow_means": {}, "dow_stds": {}, "last_price": 0.0, "history_days": len(grp)})
        sku_history_days = int(stats.get("history_days", len(grp)))

        # Use statistical baseline if model is non-ML or this specific SKU lacks enough history
        use_lgbm = (
            bundle.model_name == "lightgbm_quantile"
            and bundle.p50_model is not None
            and bundle.p90_model is not None
            and pid_str in bundle.product_code_map
            and sku_history_days >= 30
        )

        if not use_lgbm:
            model_used = "moving_average" if sku_history_days < 14 else "seasonal_naive"
            confidence = "low" if sku_history_days < 14 else "medium"
            if bundle.model_name == "moving_average":
                confidence = "low"
            for step in range(horizon_days):
                f_date = forecast_start + timedelta(days=step)
                dow = f_date.weekday()
                if model_used == "moving_average":
                    p50 = max(0.0, float(stats.get("mean", 0.0)))
                    std = float(stats.get("std", 0.0))
                else:
                    p50 = max(0.0, float(stats.get("dow_means", {}).get(dow, stats.get("mean", 0.0))))
                    std = float(stats.get("dow_stds", {}).get(dow, stats.get("std", 0.0)))
                p90 = max(p50, p50 + 1.28 * std)
                predictions.append(
                    {
                        "product_id": pid_str,
                        "forecast_date": f_date,
                        "predicted_p50": round(p50, 2),
                        "predicted_p90": round(p90, 2),
                        "model_name": model_used,
                        "model_version": bundle.model_version,
                        "horizon_days": horizon_days,
                        "wmape": bundle.wmape,
                        "mae": bundle.mae,
                        "history_days_used": sku_history_days,
                        "confidence_level": confidence,
                    }
                )
            continue

        # Recursive multi-step LightGBM forecast
        history = grp.sort_values("sale_date")["quantity"].to_list()
        unit_price = float(stats.get("last_price", 0.0))
        product_code = bundle.product_code_map[pid_str]

        for step in range(horizon_days):
            f_date = forecast_start + timedelta(days=step)
            ts = pd.Timestamp(f_date)
            dow = ts.day_of_week
            lag_1 = history[-1] if len(history) >= 1 else 0.0
            lag_7 = history[-7] if len(history) >= 7 else lag_1
            lag_14 = history[-14] if len(history) >= 14 else lag_7
            roll_7_slice = history[-7:] if len(history) >= 1 else [0.0]
            roll_14_slice = history[-14:] if len(history) >= 1 else [0.0]

            row_df = pd.DataFrame(
                [
                    {
                        "product_code": product_code,
                        "unit_price": unit_price,
                        "day_of_week": dow,
                        "is_weekend": int(dow >= 5),
                        "day_of_month": ts.day,
                        "month": ts.month,
                        "is_month_start": int(ts.is_month_start),
                        "is_month_end": int(ts.is_month_end),
                        "dow_sin": float(np.sin(2 * np.pi * dow / 7.0)),
                        "dow_cos": float(np.cos(2 * np.pi * dow / 7.0)),
                        "lag_1": float(lag_1),
                        "lag_7": float(lag_7),
                        "lag_14": float(lag_14),
                        "roll_mean_7": float(np.mean(roll_7_slice)),
                        "roll_mean_14": float(np.mean(roll_14_slice)),
                        "roll_std_7": float(np.std(roll_7_slice)) if len(roll_7_slice) > 1 else 0.0,
                    }
                ],
                columns=FEATURE_COLUMNS,
            )

            p50 = max(0.0, float(bundle.p50_model.predict(row_df)[0]))
            p90 = max(p50, float(bundle.p90_model.predict(row_df)[0]))
            history.append(p50)

            predictions.append(
                {
                    "product_id": pid_str,
                    "forecast_date": f_date,
                    "predicted_p50": round(p50, 2),
                    "predicted_p90": round(p90, 2),
                    "model_name": bundle.model_name,
                    "model_version": bundle.model_version,
                    "horizon_days": horizon_days,
                    "wmape": bundle.wmape,
                    "mae": bundle.mae,
                    "history_days_used": sku_history_days,
                    "confidence_level": bundle.confidence_level,
                }
            )

    return predictions

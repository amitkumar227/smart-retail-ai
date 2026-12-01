from datetime import date, timedelta
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ml_engine.feature_engineering import build_daily_calendar_grid  # noqa: E402
from ml_engine.forecasting import generate_forecasts  # noqa: E402
from ml_engine.inventory import compute_inventory_recommendation  # noqa: E402
from ml_engine.training import train_business_forecaster  # noqa: E402


def _make_sales_history(days: int) -> pd.DataFrame:
    start = date(2026, 8, 1)
    rows = []
    for d in range(days):
        cur = start + timedelta(days=d)
        # Skip occasional interior days to verify zero-filling
        if d > 0 and d % 11 == 0:
            continue
        weekend_boost = 6 if cur.weekday() >= 5 else 0
        rows.append(
            {
                "product_id": "prod-rice-5kg",
                "sale_date": cur,
                "quantity": float(10 + weekend_boost + (d % 3)),
                "unit_price": 450.0,
            }
        )
    return pd.DataFrame(rows)


def test_zero_filled_calendar_grid():
    df = _make_sales_history(30)
    grid = build_daily_calendar_grid(df)
    assert len(grid) == 30  # continuous days even though d % 11 == 0 were missing
    assert (grid["quantity"] == 0.0).any()


def test_data_sufficiency_router_selects_correct_models():
    # < 14 days -> moving_average
    short_df = _make_sales_history(10)
    b_short = train_business_forecaster(short_df)
    assert b_short.model_name == "moving_average"
    assert b_short.confidence_level == "low"

    # 14 - 59 days -> seasonal_naive
    med_df = _make_sales_history(35)
    b_med = train_business_forecaster(med_df)
    assert b_med.model_name == "seasonal_naive"
    assert b_med.confidence_level == "medium"

    # 60+ days -> lightgbm_quantile
    long_df = _make_sales_history(75)
    b_long = train_business_forecaster(long_df)
    assert b_long.model_name == "lightgbm_quantile"
    assert b_long.confidence_level == "high"
    assert b_long.wmape is not None

    preds = generate_forecasts(b_long, long_df, horizon_days=7)
    assert len(preds) == 7
    assert all(p["predicted_p90"] >= p["predicted_p50"] >= 0 for p in preds)


def test_inventory_reorder_point_and_alerts():
    rec = compute_inventory_recommendation(
        product_id="prod-rice-5kg",
        product_name="Rice 5kg",
        current_stock=25.0,
        outstanding_po_qty=0.0,
        lead_time_days=4,
        configured_safety_stock=10.0,
        forecast_7d_p50=95.0,
        forecast_7d_p90=120.0,
        recent_30d_units=380.0,
    )
    assert rec["status"] == "reorder_soon"
    assert rec["reorder_point"] > 25.0
    assert rec["recommended_order_qty"] > 0
    assert rec["alert_type"] in {"low_stock", "reorder_now"}

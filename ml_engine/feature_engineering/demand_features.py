import numpy as np
import pandas as pd


def build_daily_calendar_grid(sales_df: pd.DataFrame) -> pd.DataFrame:
    """
    Expand sparse product sales into a continuous zero-filled daily calendar grid per product_id.
    Prevents upward bias caused by missing zero-sale days.
    Expects columns: ['product_id', 'sale_date', 'quantity', 'unit_price'].
    """
    if sales_df.empty:
        return pd.DataFrame(columns=["product_id", "sale_date", "quantity", "unit_price"])

    df = sales_df.copy()
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce").fillna(0.0)
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce").fillna(0.0)

    daily = (
        df.groupby(["product_id", "sale_date"], as_index=False)
        .agg(quantity=("quantity", "sum"), unit_price=("unit_price", "mean"))
    )

    global_max_date = daily["sale_date"].max()
    grids: list[pd.DataFrame] = []

    for product_id, group in daily.groupby("product_id"):
        min_date = group["sale_date"].min()
        full_dates = pd.date_range(min_date, global_max_date, freq="D")
        reindexed = (
            group.set_index("sale_date")
            .reindex(full_dates)
            .rename_axis("sale_date")
            .reset_index()
        )
        reindexed["product_id"] = product_id
        reindexed["quantity"] = reindexed["quantity"].fillna(0.0)
        reindexed["unit_price"] = reindexed["unit_price"].ffill().bfill().fillna(0.0)
        grids.append(reindexed)

    result = pd.concat(grids, ignore_index=True)
    return result.sort_values(["product_id", "sale_date"]).reset_index(drop=True)


def add_time_series_features(grid_df: pd.DataFrame) -> pd.DataFrame:
    """Generate calendar, lag, and rolling features on a zero-filled daily SKU grid."""
    if grid_df.empty:
        return grid_df

    df = grid_df.copy().sort_values(["product_id", "sale_date"]).reset_index(drop=True)
    dt = pd.to_datetime(df["sale_date"])
    df["day_of_week"] = dt.dt.day_of_week
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    df["day_of_month"] = dt.dt.day
    df["month"] = dt.dt.month
    df["is_month_start"] = dt.dt.is_month_start.astype(int)
    df["is_month_end"] = dt.dt.is_month_end.astype(int)

    # Cyclical encoding helps tree and linear models capture weekly periodicity
    df["dow_sin"] = np.sin(2 * np.pi * df["day_of_week"] / 7.0)
    df["dow_cos"] = np.cos(2 * np.pi * df["day_of_week"] / 7.0)

    grouped = df.groupby("product_id")["quantity"]
    df["lag_1"] = grouped.shift(1).fillna(0.0)
    df["lag_7"] = grouped.shift(7).fillna(df["lag_1"])
    df["lag_14"] = grouped.shift(14).fillna(df["lag_7"])

    shifted = grouped.shift(1)
    df["roll_mean_7"] = shifted.groupby(df["product_id"]).transform(lambda s: s.rolling(7, min_periods=1).mean()).fillna(0.0)
    df["roll_mean_14"] = shifted.groupby(df["product_id"]).transform(lambda s: s.rolling(14, min_periods=1).mean()).fillna(0.0)
    df["roll_std_7"] = shifted.groupby(df["product_id"]).transform(lambda s: s.rolling(7, min_periods=1).std()).fillna(0.0)

    df["product_code"] = df["product_id"].astype("category").cat.codes
    return df


FEATURE_COLUMNS = [
    "product_code",
    "unit_price",
    "day_of_week",
    "is_weekend",
    "day_of_month",
    "month",
    "is_month_start",
    "is_month_end",
    "dow_sin",
    "dow_cos",
    "lag_1",
    "lag_7",
    "lag_14",
    "roll_mean_7",
    "roll_mean_14",
    "roll_std_7",
]

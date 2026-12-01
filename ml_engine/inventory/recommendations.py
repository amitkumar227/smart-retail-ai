from typing import Any


def compute_inventory_recommendation(
    *,
    product_id: str,
    product_name: str,
    current_stock: float,
    outstanding_po_qty: float,
    lead_time_days: int,
    configured_safety_stock: float,
    forecast_7d_p50: float,
    forecast_7d_p90: float,
    recent_30d_units: float,
) -> dict[str, Any]:
    """Compute Reorder Point, Safety Stock, Days Remaining, and actionable alerts."""
    avg_daily_demand = forecast_7d_p50 / 7.0 if forecast_7d_p50 > 0 else (recent_30d_units / 30.0)
    daily_p90_spread = max(0.0, (forecast_7d_p90 - forecast_7d_p50) / 7.0)
    dynamic_safety_stock = max(configured_safety_stock, round(daily_p90_spread * max(lead_time_days, 1), 2))

    reorder_point = round((avg_daily_demand * max(lead_time_days, 1)) + dynamic_safety_stock, 2)
    net_available = current_stock + outstanding_po_qty

    if avg_daily_demand > 0:
        days_remaining = round(current_stock / avg_daily_demand, 1)
    else:
        days_remaining = 999.0 if current_stock > 0 else 0.0

    # Cover target = 14 days of demand + safety stock
    target_stock = (avg_daily_demand * 14.0) + dynamic_safety_stock
    recommended_order_qty = max(0.0, round(target_stock - net_available, 0))

    status = "healthy"
    alert_type: str | None = None
    severity = "info"
    recommendation = "Stock levels are healthy relative to expected demand."

    if current_stock <= 0:
        status = "out_of_stock"
        alert_type = "reorder_now"
        severity = "critical"
        recommendation = f"Out of stock. Order {int(max(recommended_order_qty, 1))} units immediately (expected 7-day demand: {round(forecast_7d_p50, 1)})."
    elif net_available <= reorder_point:
        status = "reorder_soon"
        alert_type = "low_stock" if current_stock > 0 else "reorder_now"
        severity = "critical" if days_remaining <= max(lead_time_days, 1) else "warning"
        recommendation = (
            f"Reorder soon: net stock ({round(net_available, 1)}) is at or below reorder point "
            f"({reorder_point}). Suggested order: {int(max(recommended_order_qty, 1))} units."
        )
    elif avg_daily_demand > 0 and days_remaining > 90 and current_stock > reorder_point * 3:
        status = "overstock"
        alert_type = "overstock"
        severity = "info"
        recommendation = f"Overstocked ({days_remaining} days of cover). Pause reorders or run a promotion."
    elif recent_30d_units <= 2 and current_stock > 0:
        status = "slow_mover"
        alert_type = "slow_mover"
        severity = "info"
        recommendation = f"Slow-moving SKU ({recent_30d_units} units sold in last 30 days). Review pricing or bundle offers."

    return {
        "product_id": product_id,
        "product_name": product_name,
        "current_stock": round(current_stock, 2),
        "outstanding_po_qty": round(outstanding_po_qty, 2),
        "avg_daily_demand": round(avg_daily_demand, 2),
        "expected_7d_demand": round(forecast_7d_p50, 2),
        "upper_7d_demand_p90": round(forecast_7d_p90, 2),
        "safety_stock": round(dynamic_safety_stock, 2),
        "reorder_point": reorder_point,
        "days_of_stock_remaining": days_remaining,
        "recommended_order_qty": recommended_order_qty,
        "status": status,
        "alert_type": alert_type,
        "severity": severity,
        "recommendation": recommendation,
    }

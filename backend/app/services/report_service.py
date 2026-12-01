from io import BytesIO
import uuid

import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.storage import get_storage
from app.models.entities import Business, Forecast, Inventory, Product, Report
from app.services.analytics_service import compute_dashboard_analytics


def generate_report_file(
    db: Session,
    *,
    business: Business,
    user_id: uuid.UUID,
    report_type: str,
    fmt: str,
    store_id: uuid.UUID | None = None,
) -> Report:
    rows: list[dict] = []
    title = f"{business.name} - {report_type.replace('_', ' ').title()} Report"

    if report_type in {"sales_summary", "monthly"}:
        analytics = compute_dashboard_analytics(db, business_id=business.id, store_id=store_id)
        for p in analytics.best_sellers:
            rows.append(
                {
                    "Product": p.product_name,
                    "Category": p.category,
                    "Units Sold": p.units_sold,
                    f"Revenue ({business.currency})": p.revenue,
                    "Current Stock": p.current_stock if p.current_stock is not None else "N/A",
                }
            )
    elif report_type == "inventory":
        prods = {p.id: p for p in db.execute(select(Product).where(Product.business_id == business.id)).scalars().all()}
        inv_stmt = select(Inventory).where(Inventory.business_id == business.id)
        if store_id:
            inv_stmt = inv_stmt.where(Inventory.store_id == store_id)
        for inv in db.execute(inv_stmt).scalars().all():
            prod = prods.get(inv.product_id)
            if prod:
                rows.append(
                    {
                        "Product": prod.name,
                        "Current Stock": float(inv.current_stock),
                        "Reorder Point": float(inv.reorder_point),
                        "Lead Time (days)": prod.lead_time_days,
                        "Status": "Reorder Soon" if inv.current_stock <= inv.reorder_point else "Healthy",
                    }
                )
    elif report_type == "forecast":
        prods = {p.id: p for p in db.execute(select(Product).where(Product.business_id == business.id)).scalars().all()}
        f_stmt = select(Forecast).where(Forecast.business_id == business.id).order_by(Forecast.forecast_date)
        if store_id:
            f_stmt = f_stmt.where(Forecast.store_id == store_id)
        for f in db.execute(f_stmt).scalars().all():
            prod = prods.get(f.product_id)
            if prod:
                rows.append(
                    {
                        "Date": f.forecast_date.isoformat(),
                        "Product": prod.name,
                        "Expected Demand (P50)": float(f.predicted_p50),
                        "Upper Demand (P90)": float(f.predicted_p90),
                        "Model": f.model_name,
                        "Confidence": f.confidence_level,
                    }
                )

    df = pd.DataFrame(rows) if rows else pd.DataFrame([{"Notice": "No records available for this report yet."}])

    if fmt == "csv":
        data_bytes = df.to_csv(index=False).encode("utf-8")
        content_type = "text/csv"
    elif fmt == "xlsx":
        buf = BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Report")
        data_bytes = buf.getvalue()
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        buf = BytesIO()
        pdf = canvas.Canvas(buf, pagesize=letter)
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawString(40, 750, title)
        pdf.setFont("Helvetica", 10)
        y = 720
        headers = " | ".join(str(c) for c in df.columns)
        pdf.drawString(40, y, headers[:105])
        y -= 18
        for _, row in df.head(32).iterrows():
            line = " | ".join(str(v) for v in row.values)
            pdf.drawString(40, y, line[:105])
            y -= 16
            if y < 50:
                pdf.showPage()
                pdf.setFont("Helvetica", 10)
                y = 750
        pdf.save()
        data_bytes = buf.getvalue()
        content_type = "application/pdf"

    report_id = uuid.uuid4()
    s3_key = f"{business.id}/reports/{report_id}_{report_type}.{fmt}"
    settings = get_settings()
    get_storage().put_bytes(settings.S3_UPLOADS_BUCKET, s3_key, data_bytes, content_type=content_type)

    report = Report(
        id=report_id,
        business_id=business.id,
        store_id=store_id,
        report_type=report_type,
        format=fmt,
        s3_key=s3_key,
        created_by_user_id=user_id,
    )
    db.add(report)
    db.flush()
    return report

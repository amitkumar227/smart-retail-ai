from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.storage import get_storage
from app.models.entities import (
    Category,
    Inventory,
    MappingTemplate,
    Product,
    Sale,
    SaleItem,
    StockMovement,
    Upload,
)
from ml_engine.preprocessing import detect_columns, load_tabular_bytes, validate_and_normalize


def stage_upload_preview(
    db: Session,
    *,
    business_id: uuid.UUID,
    store_id: uuid.UUID,
    user_id: uuid.UUID,
    filename: str,
    file_bytes: bytes,
) -> dict:
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(file_bytes) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.")

    lower = filename.lower()
    if not (lower.endswith(".csv") or lower.endswith(".xlsx")):
        raise ValueError("Unsupported file type. Only .csv and .xlsx files are accepted.")

    df = load_tabular_bytes(file_bytes, filename)
    detection = detect_columns(df)

    upload_id = uuid.uuid4()
    s3_key = f"{business_id}/uploads/{upload_id}/{filename}"
    content_type = "text/csv" if lower.endswith(".csv") else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    get_storage().put_bytes(settings.S3_UPLOADS_BUCKET, s3_key, file_bytes, content_type=content_type)

    upload = Upload(
        id=upload_id,
        business_id=business_id,
        store_id=store_id,
        uploaded_by_user_id=user_id,
        filename=filename,
        file_size_bytes=len(file_bytes),
        s3_key=s3_key,
        granularity=detection["suggested_granularity"],
        status="pending_mapping",
        row_count=detection["row_count"],
    )
    db.add(upload)
    db.flush()

    templates = db.execute(
        select(MappingTemplate).where(MappingTemplate.business_id == business_id).order_by(MappingTemplate.created_at.desc())
    ).scalars().all()

    return {
        "upload_id": upload.id,
        "filename": filename,
        "file_size_bytes": len(file_bytes),
        **detection,
        "saved_templates": [
            {
                "id": str(t.id),
                "name": t.name,
                "granularity": t.granularity,
                "date_format": t.date_format,
                "column_map": t.column_map,
            }
            for t in templates
        ],
    }


def validate_upload_mapping(
    db: Session,
    *,
    business_id: uuid.UUID,
    upload: Upload,
    column_map: dict[str, str],
    granularity: str,
    date_format: str,
) -> dict:
    settings = get_settings()
    raw_bytes = get_storage().get_bytes(settings.S3_UPLOADS_BUCKET, upload.s3_key)
    df = load_tabular_bytes(raw_bytes, upload.filename)
    result = validate_and_normalize(df, column_map, granularity=granularity, date_format=date_format)
    return {
        "is_valid": result["is_valid"],
        "has_partial_valid": result.get("has_partial_valid", False),
        "errors": result["errors"],
        "total_error_count": result.get("total_error_count", len(result["errors"])),
        "warnings": result["warnings"],
        "blocked_pii_columns": result["blocked_pii_columns"],
        "valid_row_count": len(result["valid_rows"]),
        "duplicate_in_file_count": result["duplicate_in_file_count"],
        "has_cost_price": result["has_cost_price"],
    }


def commit_upload(
    db: Session,
    *,
    business_id: uuid.UUID,
    upload: Upload,
    column_map: dict[str, str],
    granularity: str,
    date_format: str,
    replace_overlapping_dates: bool = False,
    save_template_name: str | None = None,
) -> Upload:
    settings = get_settings()
    raw_bytes = get_storage().get_bytes(settings.S3_UPLOADS_BUCKET, upload.s3_key)
    df = load_tabular_bytes(raw_bytes, upload.filename)
    result = validate_and_normalize(df, column_map, granularity=granularity, date_format=date_format)

    valid_rows = result["valid_rows"]
    if not valid_rows:
        upload.status = "failed"
        upload.error_summary = {"errors": result["errors"], "warnings": result["warnings"]}
        db.flush()
        return upload

    if save_template_name:
        db.add(
            MappingTemplate(
                business_id=business_id,
                name=save_template_name.strip(),
                granularity=granularity,
                date_format=date_format,
                column_map=column_map,
            )
        )

    # Optional date-window replacement for daily summary re-uploads
    if replace_overlapping_dates and granularity == "daily_summary":
        dates = {r["sale_date"] for r in valid_rows}
        if dates:
            min_d, max_d = min(dates), max(dates)
            existing_sales = db.execute(
                select(Sale.id).where(
                    Sale.business_id == business_id,
                    Sale.store_id == upload.store_id,
                    Sale.granularity == "daily_summary",
                    Sale.sale_date >= min_d,
                    Sale.sale_date <= max_d,
                )
            ).scalars().all()
            if existing_sales:
                db.execute(delete(SaleItem).where(SaleItem.business_id == business_id, SaleItem.sale_id.in_(existing_sales)))
                db.execute(delete(Sale).where(Sale.business_id == business_id, Sale.id.in_(existing_sales)))

    # Cache categories and products for fast batch resolution
    categories_by_name: dict[str, Category] = {
        c.name.lower(): c
        for c in db.execute(select(Category).where(Category.business_id == business_id)).scalars().all()
    }
    products_by_name: dict[str, Product] = {
        p.name.lower(): p
        for p in db.execute(select(Product).where(Product.business_id == business_id)).scalars().all()
    }
    inventories_by_product: dict[uuid.UUID, Inventory] = {
        inv.product_id: inv
        for inv in db.execute(
            select(Inventory).where(Inventory.business_id == business_id, Inventory.store_id == upload.store_id)
        ).scalars().all()
    }

    existing_hashes = set(
        db.execute(select(SaleItem.row_hash).where(SaleItem.business_id == business_id)).scalars().all()
    )

    sales_cache: dict[tuple[date, str], Sale] = {}
    inserted = 0
    duplicates = result["duplicate_in_file_count"]
    now = datetime.now(timezone.utc)

    for row in valid_rows:
        cat_name = row["category"]
        cat_key = cat_name.lower()
        category = categories_by_name.get(cat_key)
        if category is None:
            category = Category(business_id=business_id, name=cat_name)
            db.add(category)
            db.flush()
            categories_by_name[cat_key] = category

        prod_name = row["product_name"]
        prod_key = prod_name.lower()
        product = products_by_name.get(prod_key)
        if product is None:
            product = Product(
                business_id=business_id,
                category_id=category.id,
                sku=row["sku"],
                name=prod_name,
                unit_price=row["unit_price"],
                cost_price=row["cost_price"],
                lead_time_days=row["lead_time_days"] or 4,
            )
            db.add(product)
            db.flush()
            products_by_name[prod_key] = product
        else:
            if row["unit_price"] > 0:
                product.unit_price = row["unit_price"]
            if row["cost_price"] is not None:
                product.cost_price = row["cost_price"]
            if row["lead_time_days"] is not None:
                product.lead_time_days = row["lead_time_days"]

        # Update inventory snapshot if stock column was present
        if row["current_stock"] is not None:
            inv = inventories_by_product.get(product.id)
            if inv is None:
                inv = Inventory(
                    business_id=business_id,
                    store_id=upload.store_id,
                    product_id=product.id,
                    current_stock=row["current_stock"],
                    stock_snapshot_at=now,
                )
                db.add(inv)
                db.flush()
                inventories_by_product[product.id] = inv
            else:
                inv.current_stock = row["current_stock"]
                inv.stock_snapshot_at = now
            db.add(
                StockMovement(
                    business_id=business_id,
                    store_id=upload.store_id,
                    product_id=product.id,
                    upload_id=upload.id,
                    movement_type="snapshot",
                    quantity_delta=row["current_stock"],
                    reference_date=row["sale_date"],
                    note=f"Snapshot from {upload.filename}",
                )
            )

        if granularity == "inventory_snapshot":
            inserted += 1
            continue

        if row["row_hash"] in existing_hashes:
            duplicates += 1
            continue
        existing_hashes.add(row["row_hash"])

        order_key = row["order_id"] or f"__daily_{row['sale_date'].isoformat()}"
        cache_key = (row["sale_date"], order_key)
        sale = sales_cache.get(cache_key)
        if sale is None:
            sale = Sale(
                business_id=business_id,
                store_id=upload.store_id,
                upload_id=upload.id,
                external_order_id=row["order_id"],
                granularity=granularity,
                sale_date=row["sale_date"],
                total_amount=Decimal("0.00"),
                discount_amount=Decimal("0.00"),
            )
            db.add(sale)
            db.flush()
            sales_cache[cache_key] = sale

        sale.total_amount = (sale.total_amount or Decimal("0.00")) + row["line_total"]
        sale.discount_amount = (sale.discount_amount or Decimal("0.00")) + row["discount_amount"]

        db.add(
            SaleItem(
                business_id=business_id,
                sale_id=sale.id,
                store_id=upload.store_id,
                product_id=product.id,
                upload_id=upload.id,
                sale_date=row["sale_date"],
                quantity=row["quantity"],
                unit_price=row["unit_price"],
                cost_price=row["cost_price"],
                discount_amount=row["discount_amount"],
                line_total=row["line_total"],
                row_hash=row["row_hash"],
            )
        )

        # Deduct stock only if no snapshot was provided in this row and sale_date >= snapshot date
        if row["current_stock"] is None and product.id in inventories_by_product:
            inv = inventories_by_product[product.id]
            snap_date = inv.stock_snapshot_at.date() if inv.stock_snapshot_at else date.min
            if row["sale_date"] >= snap_date:
                inv.current_stock = max(Decimal("0.00"), inv.current_stock - row["quantity"])
                db.add(
                    StockMovement(
                        business_id=business_id,
                        store_id=upload.store_id,
                        product_id=product.id,
                        upload_id=upload.id,
                        movement_type="sale_deduction",
                        quantity_delta=-row["quantity"],
                        reference_date=row["sale_date"],
                        note=f"Deducted from {upload.filename}",
                    )
                )

        inserted += 1

    upload.granularity = granularity
    upload.date_format = date_format
    upload.status = "completed"
    upload.inserted_rows = inserted
    upload.duplicate_rows = duplicates
    upload.error_summary = {
        "warnings": result["warnings"],
        "errors": result["errors"],
        "total_error_count": result.get("total_error_count", 0),
    }
    upload.completed_at = now
    db.flush()
    return upload


def rollback_upload(db: Session, *, business_id: uuid.UUID, upload: Upload) -> Upload:
    db.execute(delete(SaleItem).where(SaleItem.business_id == business_id, SaleItem.upload_id == upload.id))
    db.execute(delete(Sale).where(Sale.business_id == business_id, Sale.upload_id == upload.id))
    db.execute(delete(StockMovement).where(StockMovement.business_id == business_id, StockMovement.upload_id == upload.id))
    upload.status = "rolled_back"
    db.flush()
    return upload

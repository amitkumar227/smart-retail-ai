from datetime import datetime, timezone
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import TenantContext, get_tenant_context, record_audit_log, require_min_role
from app.models.entities import Category, Inventory, Product, StockMovement, Store
from app.schemas.inventory import ProductResponse, StockUpdateRequest

router = APIRouter(prefix="/products", tags=["Products & Categories"])


@router.get("", response_model=list[ProductResponse])
def list_products(
    store_id: uuid.UUID | None = Query(default=None),
    category: str | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[ProductResponse]:
    categories = {
        c.id: c.name for c in ctx.db.execute(select(Category).where(Category.business_id == ctx.business.id)).scalars().all()
    }
    products = ctx.db.execute(
        select(Product).where(Product.business_id == ctx.business.id).order_by(Product.name)
    ).scalars().all()

    inv_stmt = select(Inventory).where(Inventory.business_id == ctx.business.id)
    if store_id:
        inv_stmt = inv_stmt.where(Inventory.store_id == store_id)
    stock_map: dict[uuid.UUID, float] = {}
    for inv in ctx.db.execute(inv_stmt).scalars().all():
        stock_map[inv.product_id] = stock_map.get(inv.product_id, 0.0) + float(inv.current_stock)

    result: list[ProductResponse] = []
    for p in products:
        cat_name = categories.get(p.category_id, "Uncategorized")
        if category and cat_name.lower() != category.lower():
            continue
        result.append(
            ProductResponse(
                id=p.id,
                business_id=p.business_id,
                category_id=p.category_id,
                category_name=cat_name,
                sku=p.sku,
                name=p.name,
                unit_price=float(p.unit_price),
                cost_price=float(p.cost_price) if p.cost_price is not None else None,
                lead_time_days=p.lead_time_days,
                safety_stock=p.safety_stock,
                current_stock=stock_map.get(p.id),
                is_active=p.is_active,
            )
        )
    return result


@router.get("/categories", response_model=list[str])
def list_categories(ctx: TenantContext = Depends(get_tenant_context)) -> list[str]:
    cats = ctx.db.execute(
        select(Category.name).where(Category.business_id == ctx.business.id).order_by(Category.name)
    ).scalars().all()
    return list(cats)


@router.patch("/{product_id}/stock", response_model=ProductResponse)
def update_product_stock(
    product_id: uuid.UUID,
    payload: StockUpdateRequest,
    ctx: TenantContext = Depends(require_min_role("staff")),
) -> ProductResponse:
    product = ctx.db.execute(
        select(Product).where(Product.id == product_id, Product.business_id == ctx.business.id)
    ).scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    store_id = payload.store_id
    if store_id is None:
        primary = ctx.db.execute(
            select(Store).where(Store.business_id == ctx.business.id).order_by(Store.is_primary.desc())
        ).scalars().first()
        if primary is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No store configured")
        store_id = primary.id

    if payload.lead_time_days is not None:
        product.lead_time_days = payload.lead_time_days
    if payload.safety_stock is not None:
        product.safety_stock = payload.safety_stock

    inv = ctx.db.execute(
        select(Inventory).where(
            Inventory.business_id == ctx.business.id,
            Inventory.store_id == store_id,
            Inventory.product_id == product.id,
        )
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if inv is None:
        inv = Inventory(
            business_id=ctx.business.id,
            store_id=store_id,
            product_id=product.id,
            current_stock=Decimal(str(payload.current_stock)),
            stock_snapshot_at=now,
        )
        ctx.db.add(inv)
    else:
        inv.current_stock = Decimal(str(payload.current_stock))
        inv.stock_snapshot_at = now

    ctx.db.add(
        StockMovement(
            business_id=ctx.business.id,
            store_id=store_id,
            product_id=product.id,
            movement_type="adjustment",
            quantity_delta=Decimal(str(payload.current_stock)),
            reference_date=now.date(),
            note=payload.note or "Manual stock update",
        )
    )
    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="inventory.stock_update",
        resource_type="product",
        resource_id=str(product.id),
        metadata={"current_stock": payload.current_stock},
    )

    cat = ctx.db.get(Category, product.category_id) if product.category_id else None
    return ProductResponse(
        id=product.id,
        business_id=product.business_id,
        category_id=product.category_id,
        category_name=cat.name if cat else "Uncategorized",
        sku=product.sku,
        name=product.name,
        unit_price=float(product.unit_price),
        cost_price=float(product.cost_price) if product.cost_price is not None else None,
        lead_time_days=product.lead_time_days,
        safety_stock=product.safety_stock,
        current_stock=float(inv.current_stock),
        is_active=product.is_active,
    )

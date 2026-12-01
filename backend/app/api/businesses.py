import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    TenantContext,
    get_current_user,
    get_tenant_context,
    record_audit_log,
    require_min_role,
)
from app.database.session import apply_tenant_rls, get_db
from app.models.entities import Business, BusinessMember, Store, User
from app.schemas.business import (
    BusinessCreate,
    BusinessResponse,
    BusinessUpdate,
    MemberInvite,
    MemberResponse,
    StoreCreate,
    StoreResponse,
)

router = APIRouter(prefix="/businesses", tags=["Businesses & Stores"])


def _serialize_business(db: Session, biz: Business, role: str) -> BusinessResponse:
    stores = db.execute(select(Store).where(Store.business_id == biz.id).order_by(Store.is_primary.desc(), Store.created_at)).scalars().all()
    return BusinessResponse(
        id=biz.id,
        name=biz.name,
        category=biz.category,
        address=biz.address,
        currency=biz.currency,
        country_code=biz.country_code,
        owner_user_id=biz.owner_user_id,
        role=role,
        created_at=biz.created_at,
        stores=[StoreResponse.model_validate(s) for s in stores],
    )


@router.get("", response_model=list[BusinessResponse])
def list_my_businesses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BusinessResponse]:
    memberships = db.execute(
        select(BusinessMember).where(BusinessMember.user_id == current_user.id)
    ).scalars().all()

    results: list[BusinessResponse] = []
    for member in memberships:
        biz = db.get(Business, member.business_id)
        if biz is not None:
            apply_tenant_rls(db, biz.id)
            results.append(_serialize_business(db, biz, member.role))
    return results


@router.post("", response_model=BusinessResponse, status_code=status.HTTP_201_CREATED)
def create_business(
    payload: BusinessCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessResponse:
    biz = Business(
        name=payload.name.strip(),
        category=payload.category,
        address=payload.address,
        currency=payload.currency.upper(),
        country_code=payload.country_code.upper(),
        owner_user_id=current_user.id,
    )
    db.add(biz)
    db.flush()

    member = BusinessMember(business_id=biz.id, user_id=current_user.id, role="owner")
    db.add(member)

    apply_tenant_rls(db, biz.id)
    primary_store = Store(
        business_id=biz.id,
        name=payload.primary_store_name.strip(),
        location=payload.address,
        is_primary=True,
    )
    db.add(primary_store)
    db.flush()

    record_audit_log(
        db,
        business_id=biz.id,
        user_id=current_user.id,
        action="business.create",
        resource_type="business",
        resource_id=str(biz.id),
        metadata={"category": biz.category, "currency": biz.currency},
    )
    return _serialize_business(db, biz, "owner")


@router.get("/current", response_model=BusinessResponse)
def get_current_business(ctx: TenantContext = Depends(get_tenant_context)) -> BusinessResponse:
    return _serialize_business(ctx.db, ctx.business, ctx.membership.role)


@router.patch("/current", response_model=BusinessResponse)
def update_current_business(
    payload: BusinessUpdate,
    ctx: TenantContext = Depends(require_min_role("manager")),
) -> BusinessResponse:
    if payload.name is not None:
        ctx.business.name = payload.name.strip()
    if payload.category is not None:
        ctx.business.category = payload.category
    if payload.address is not None:
        ctx.business.address = payload.address
    if payload.currency is not None:
        ctx.business.currency = payload.currency.upper()
    if payload.country_code is not None:
        ctx.business.country_code = payload.country_code.upper()

    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="business.update",
        resource_type="business",
        resource_id=str(ctx.business.id),
    )
    return _serialize_business(ctx.db, ctx.business, ctx.membership.role)


@router.post("/current/stores", response_model=StoreResponse, status_code=status.HTTP_201_CREATED)
def add_store(
    payload: StoreCreate,
    ctx: TenantContext = Depends(require_min_role("manager")),
) -> StoreResponse:
    store = Store(
        business_id=ctx.business.id,
        name=payload.name.strip(),
        location=payload.location,
        is_primary=False,
    )
    ctx.db.add(store)
    ctx.db.flush()
    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="store.create",
        resource_type="store",
        resource_id=str(store.id),
    )
    return StoreResponse.model_validate(store)


@router.get("/current/members", response_model=list[MemberResponse])
def list_members(ctx: TenantContext = Depends(get_tenant_context)) -> list[MemberResponse]:
    rows = ctx.db.execute(
        select(BusinessMember, User)
        .join(User, BusinessMember.user_id == User.id)
        .where(BusinessMember.business_id == ctx.business.id)
        .order_by(BusinessMember.created_at)
    ).all()
    return [
        MemberResponse(
            id=member.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=member.role,
            created_at=member.created_at,
        )
        for member, user in rows
    ]


@router.post("/current/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED)
def invite_member(
    payload: MemberInvite,
    ctx: TenantContext = Depends(require_min_role("owner")),
) -> MemberResponse:
    target_user = ctx.db.execute(select(User).where(User.email == payload.email.lower())).scalar_one_or_none()
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No registered user found with that email. Ask them to register first.",
        )

    existing = ctx.db.execute(
        select(BusinessMember).where(
            BusinessMember.business_id == ctx.business.id,
            BusinessMember.user_id == target_user.id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.role = payload.role
        member = existing
    else:
        member = BusinessMember(business_id=ctx.business.id, user_id=target_user.id, role=payload.role)
        ctx.db.add(member)
        ctx.db.flush()

    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="member.upsert",
        resource_type="business_member",
        resource_id=str(member.id),
        metadata={"target_email": target_user.email, "role": payload.role},
    )
    return MemberResponse(
        id=member.id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=member.role,
        created_at=member.created_at,
    )


@router.delete("/current/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    member_id: uuid.UUID,
    ctx: TenantContext = Depends(require_min_role("owner")),
) -> None:
    member = ctx.db.execute(
        select(BusinessMember).where(
            BusinessMember.id == member_id,
            BusinessMember.business_id == ctx.business.id,
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if member.user_id == ctx.business.owner_user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot remove the business owner")
    ctx.db.delete(member)

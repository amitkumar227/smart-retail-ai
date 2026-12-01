from dataclasses import dataclass
import uuid

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.session import apply_tenant_rls, get_db
from app.models.entities import AuditLog, Business, BusinessMember, User

bearer_scheme = HTTPBearer(auto_error=False)

ROLE_HIERARCHY = {
    "staff": 1,
    "analyst": 2,
    "manager": 3,
    "owner": 4,
}


@dataclass
class TenantContext:
    user: User
    business: Business
    membership: BusinessMember
    db: Session


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    payload = decode_access_token(credentials.credentials)
    if payload is None or "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token")

    try:
        user_id = uuid.UUID(payload["sub"])
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or missing user")
    return user


def get_tenant_context(
    x_business_id: str | None = Header(default=None, alias="X-Business-Id"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantContext:
    """Resolve and verify tenant membership before applying PostgreSQL RLS."""
    if not x_business_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Business-Id header is required",
        )

    try:
        business_id = uuid.UUID(x_business_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid X-Business-Id UUID") from exc

    stmt = select(BusinessMember).where(
        BusinessMember.business_id == business_id,
        BusinessMember.user_id == current_user.id,
    )
    membership = db.execute(stmt).scalar_one_or_none()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this business",
        )

    business = db.get(Business, business_id)
    if business is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business not found")

    apply_tenant_rls(db, business.id)
    return TenantContext(user=current_user, business=business, membership=membership, db=db)


def require_min_role(min_role: str):
    """Dependency factory enforcing RBAC role level within the verified business."""

    def _checker(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
        actual = ROLE_HIERARCHY.get(ctx.membership.role, 0)
        required = ROLE_HIERARCHY.get(min_role, 99)
        if actual < required:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires {min_role} role or higher",
            )
        return ctx

    return _checker


def record_audit_log(
    db: Session,
    *,
    business_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    metadata: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            business_id=business_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_json=metadata,
        )
    )

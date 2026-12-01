import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select

from app.api.deps import TenantContext, get_tenant_context, record_audit_log, require_min_role
from app.core.config import get_settings
from app.core.storage import get_storage
from app.models.entities import AuditLog, Report
from app.schemas.reports import AuditLogResponse, ReportGenerateRequest, ReportResponse
from app.services.report_service import generate_report_file

router = APIRouter(prefix="/reports", tags=["Reports & Audit Logs"])


@router.get("", response_model=list[ReportResponse])
def list_reports(ctx: TenantContext = Depends(get_tenant_context)) -> list[ReportResponse]:
    rows = ctx.db.execute(
        select(Report).where(Report.business_id == ctx.business.id).order_by(Report.created_at.desc())
    ).scalars().all()
    return [ReportResponse.model_validate(r) for r in rows]


@router.post("/generate", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportGenerateRequest,
    ctx: TenantContext = Depends(require_min_role("analyst")),
) -> ReportResponse:
    report = generate_report_file(
        ctx.db,
        business=ctx.business,
        user_id=ctx.user.id,
        report_type=payload.report_type,
        fmt=payload.format,
        store_id=payload.store_id,
    )
    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="report.generate",
        resource_type="report",
        resource_id=str(report.id),
        metadata={"report_type": payload.report_type, "format": payload.format},
    )
    return ReportResponse.model_validate(report)


@router.get("/{report_id}/download")
def download_report(
    report_id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
) -> Response:
    report = ctx.db.execute(
        select(Report).where(Report.id == report_id, Report.business_id == ctx.business.id)
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    settings = get_settings()
    data = get_storage().get_bytes(settings.S3_UPLOADS_BUCKET, report.s3_key)
    media_types = {
        "csv": "text/csv",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "pdf": "application/pdf",
    }
    filename = f"{report.report_type}.{report.format}"
    return Response(
        content=data,
        media_type=media_types.get(report.format, "application/octet-stream"),
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(ctx: TenantContext = Depends(require_min_role("manager"))) -> list[AuditLogResponse]:
    logs = ctx.db.execute(
        select(AuditLog)
        .where(AuditLog.business_id == ctx.business.id)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
    ).scalars().all()
    return [AuditLogResponse.model_validate(log) for log in logs]

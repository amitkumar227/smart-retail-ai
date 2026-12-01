import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select

from app.api.deps import TenantContext, get_tenant_context, record_audit_log, require_min_role
from app.models.entities import Store, Upload
from app.schemas.upload import (
    UploadCommitRequest,
    UploadPreviewResponse,
    UploadRecordResponse,
    UploadValidationResponse,
)
from app.services.ingestion import (
    commit_upload,
    rollback_upload,
    stage_upload_preview,
    validate_upload_mapping,
)
from app.workers.tasks import process_upload_async_task

router = APIRouter(prefix="/uploads", tags=["Smart Data Upload"])


def _resolve_store_id(ctx: TenantContext, store_id: uuid.UUID | None) -> uuid.UUID:
    if store_id is not None:
        store = ctx.db.execute(
            select(Store).where(Store.id == store_id, Store.business_id == ctx.business.id)
        ).scalar_one_or_none()
        if store is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Store not found in this business")
        return store.id

    primary = ctx.db.execute(
        select(Store).where(Store.business_id == ctx.business.id).order_by(Store.is_primary.desc(), Store.created_at)
    ).scalars().first()
    if primary is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No store configured for this business")
    return primary.id


@router.get("", response_model=list[UploadRecordResponse])
def list_uploads(ctx: TenantContext = Depends(get_tenant_context)) -> list[UploadRecordResponse]:
    rows = ctx.db.execute(
        select(Upload).where(Upload.business_id == ctx.business.id).order_by(Upload.created_at.desc())
    ).scalars().all()
    return [UploadRecordResponse.model_validate(r) for r in rows]


@router.post("/preview", response_model=UploadPreviewResponse, status_code=status.HTTP_201_CREATED)
async def upload_and_preview(
    file: UploadFile = File(...),
    store_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_min_role("analyst")),
) -> UploadPreviewResponse:
    resolved_store_id = _resolve_store_id(ctx, store_id)
    file_bytes = await file.read()
    filename = file.filename or "upload.csv"
    try:
        preview = stage_upload_preview(
            ctx.db,
            business_id=ctx.business.id,
            store_id=resolved_store_id,
            user_id=ctx.user.id,
            filename=filename,
            file_bytes=file_bytes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="upload.staged",
        resource_type="upload",
        resource_id=str(preview["upload_id"]),
        metadata={"filename": filename, "row_count": preview["row_count"]},
    )
    return UploadPreviewResponse(**preview)


@router.post("/{upload_id}/validate", response_model=UploadValidationResponse)
def validate_upload(
    upload_id: uuid.UUID,
    payload: UploadCommitRequest,
    ctx: TenantContext = Depends(require_min_role("analyst")),
) -> UploadValidationResponse:
    upload = ctx.db.execute(
        select(Upload).where(Upload.id == upload_id, Upload.business_id == ctx.business.id)
    ).scalar_one_or_none()
    if upload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload not found")

    res = validate_upload_mapping(
        ctx.db,
        business_id=ctx.business.id,
        upload=upload,
        column_map=payload.column_map,
        granularity=payload.granularity,
        date_format=payload.date_format,
    )
    return UploadValidationResponse(**res)


@router.post("/{upload_id}/commit", response_model=UploadRecordResponse)
def commit_staged_upload(
    upload_id: uuid.UUID,
    payload: UploadCommitRequest,
    ctx: TenantContext = Depends(require_min_role("analyst")),
) -> UploadRecordResponse:
    upload = ctx.db.execute(
        select(Upload).where(Upload.id == upload_id, Upload.business_id == ctx.business.id)
    ).scalar_one_or_none()
    if upload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload not found")

    if payload.run_async:
        upload.status = "processing"
        ctx.db.flush()
        process_upload_async_task.delay(
            str(ctx.business.id),
            str(upload.id),
            payload.column_map,
            payload.granularity,
            payload.date_format,
            payload.replace_overlapping_dates,
            payload.save_template_name,
        )
        return UploadRecordResponse.model_validate(upload)

    updated = commit_upload(
        ctx.db,
        business_id=ctx.business.id,
        upload=upload,
        column_map=payload.column_map,
        granularity=payload.granularity,
        date_format=payload.date_format,
        replace_overlapping_dates=payload.replace_overlapping_dates,
        save_template_name=payload.save_template_name,
    )
    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="upload.commit",
        resource_type="upload",
        resource_id=str(upload.id),
        metadata={"inserted_rows": updated.inserted_rows, "duplicate_rows": updated.duplicate_rows},
    )
    return UploadRecordResponse.model_validate(updated)


@router.post("/{upload_id}/rollback", response_model=UploadRecordResponse)
def rollback_staged_upload(
    upload_id: uuid.UUID,
    ctx: TenantContext = Depends(require_min_role("manager")),
) -> UploadRecordResponse:
    upload = ctx.db.execute(
        select(Upload).where(Upload.id == upload_id, Upload.business_id == ctx.business.id)
    ).scalar_one_or_none()
    if upload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload not found")

    updated = rollback_upload(ctx.db, business_id=ctx.business.id, upload=upload)
    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="upload.rollback",
        resource_type="upload",
        resource_id=str(upload.id),
    )
    return UploadRecordResponse.model_validate(updated)

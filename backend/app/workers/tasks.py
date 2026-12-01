import uuid

from sqlalchemy import select

from app.database.session import SessionLocal, apply_tenant_rls
from app.models.entities import Upload
from app.services.forecast_service import run_forecast_and_inventory_refresh
from app.services.ingestion import commit_upload
from app.workers.celery_app import celery_app


@celery_app.task(name="smartretail.process_upload")
def process_upload_async_task(
    business_id_str: str,
    upload_id_str: str,
    column_map: dict[str, str],
    granularity: str,
    date_format: str,
    replace_overlapping_dates: bool,
    save_template_name: str | None,
) -> dict:
    business_id = uuid.UUID(business_id_str)
    upload_id = uuid.UUID(upload_id_str)
    db = SessionLocal()
    try:
        apply_tenant_rls(db, business_id)
        upload = db.execute(
            select(Upload).where(Upload.id == upload_id, Upload.business_id == business_id)
        ).scalar_one_or_none()
        if upload is None:
            return {"status": "not_found"}

        updated = commit_upload(
            db,
            business_id=business_id,
            upload=upload,
            column_map=column_map,
            granularity=granularity,
            date_format=date_format,
            replace_overlapping_dates=replace_overlapping_dates,
            save_template_name=save_template_name,
        )
        db.commit()
        return {"status": updated.status, "inserted_rows": updated.inserted_rows}
    except Exception as exc:
        db.rollback()
        return {"status": "failed", "error": str(exc)}
    finally:
        db.close()


@celery_app.task(name="smartretail.run_forecast")
def run_forecast_async_task(business_id_str: str, store_id_str: str, horizon_days: int = 7) -> dict:
    business_id = uuid.UUID(business_id_str)
    store_id = uuid.UUID(store_id_str)
    db = SessionLocal()
    try:
        apply_tenant_rls(db, business_id)
        summary = run_forecast_and_inventory_refresh(
            db,
            business_id=business_id,
            store_id=store_id,
            horizon_days=horizon_days,
        )
        db.commit()
        return summary
    except Exception as exc:
        db.rollback()
        return {"status": "failed", "error": str(exc)}
    finally:
        db.close()

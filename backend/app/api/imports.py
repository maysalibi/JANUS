from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.computer_vision.face_engine import face_engine
from app.core.config import settings
from app.core.security import sanitize_filename, utc_now
from app.database.session import get_db
from app.models.auth import User
from app.models.persons import ImportJob, ImportJobRecord
from app.services.audit_service import log_audit_event
from app.services.import_service import (
    cancel_import_job,
    retry_failed_biometrics,
    start_import_job_async,
)
from app.vector_search.index_manager import vector_index

router = APIRouter(tags=["Bulk Imports & Biometric Index"])


class StartDirectoryImportRequest(BaseModel):
    job_type: str = Field(pattern="^(CSV|EXCEL|DIRECTORY)$")
    source_path: str = Field(min_length=1, max_length=512)
    images_dir: Optional[str] = None
    batch_size: int = Field(default=250, ge=10, le=2000)
    skip_duplicate_images: bool = True
    columns: Dict[str, str] = Field(default_factory=dict)


@router.post("/imports/start")
def start_import(
    payload: StartDirectoryImportRequest,
    user: User = Depends(require_permission("bulk_import")),
    db: Session = Depends(get_db),
):
    src = Path(payload.source_path)
    if not src.exists():
        raise HTTPException(status_code=400, detail="Source path does not exist")

    job = ImportJob(
        job_type=payload.job_type,
        source_path=str(src),
        mapping_config_json=json.dumps(
            {
                "images_dir": payload.images_dir,
                "columns": payload.columns,
                "skip_duplicate_images": payload.skip_duplicate_images,
            }
        ),
        status="PENDING",
        batch_size=payload.batch_size,
        created_by=user.id,
    )
    db.add(job)
    db.flush()

    log_audit_event(
        db,
        action="BULK_IMPORT_STARTED",
        user=user,
        target_entity_type="IMPORT_JOB",
        target_entity_id=job.id,
        metadata={"job_type": job.job_type, "batch_size": job.batch_size},
        commit=True,
    )

    start_import_job_async(job.id)
    return {"id": job.id, "status": job.status}


@router.post("/imports/upload-csv")
async def upload_and_start_csv_import(
    file: UploadFile = File(...),
    images_dir: Optional[str] = Form(default=None),
    batch_size: int = Form(default=250),
    user: User = Depends(require_permission("bulk_import")),
    db: Session = Depends(get_db),
):
    safe_name = sanitize_filename(file.filename or "import.csv")
    dest = settings.TEMP_DIR / f"import_{int(utc_now().timestamp())}_{safe_name}"
    dest.write_bytes(await file.read())

    ext = dest.suffix.lower()
    job_type = "EXCEL" if ext in {".xlsx", ".xlsm"} else "CSV"

    job = ImportJob(
        job_type=job_type,
        source_path=str(dest),
        mapping_config_json=json.dumps({"images_dir": images_dir, "skip_duplicate_images": True}),
        status="PENDING",
        batch_size=max(10, min(2000, batch_size)),
        created_by=user.id,
    )
    db.add(job)
    db.flush()

    log_audit_event(
        db,
        action="BULK_IMPORT_STARTED",
        user=user,
        target_entity_type="IMPORT_JOB",
        target_entity_id=job.id,
        metadata={"job_type": job_type, "filename": safe_name},
        commit=True,
    )
    start_import_job_async(job.id)
    return {"id": job.id, "status": job.status}


@router.get("/imports")
def list_import_jobs(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    jobs = db.query(ImportJob).order_by(desc(ImportJob.created_at)).limit(50).all()
    results = []
    for j in jobs:
        elapsed = None
        rate = None
        eta_seconds = None
        if j.started_at:
            end_ref = j.completed_at or utc_now()
            start_ref = j.started_at
            if start_ref.tzinfo is None:
                from datetime import timezone
                start_ref = start_ref.replace(tzinfo=timezone.utc)
            if end_ref.tzinfo is None:
                from datetime import timezone
                end_ref = end_ref.replace(tzinfo=timezone.utc)
            elapsed = max(0.01, (end_ref - start_ref).total_seconds())
            rate = round(j.processed_records / elapsed, 2)
            remaining = max(0, j.total_records - j.processed_records)
            if rate > 0 and j.status == "RUNNING":
                eta_seconds = round(remaining / rate, 1)

        results.append(
            {
                "id": j.id,
                "job_type": j.job_type,
                "status": j.status,
                "total_records": j.total_records,
                "processed_records": j.processed_records,
                "success_count": j.success_count,
                "failed_count": j.failed_count,
                "skipped_count": j.skipped_count,
                "remaining_records": max(0, j.total_records - j.processed_records),
                "rate_per_sec": rate,
                "eta_seconds": eta_seconds,
                "batch_size": j.batch_size,
                "started_at": j.started_at,
                "completed_at": j.completed_at,
                "error_summary": j.error_summary,
                "created_at": j.created_at,
            }
        )
    return results


@router.get("/imports/{job_id}")
def get_import_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    j = db.query(ImportJob).filter(ImportJob.id == job_id).first()
    if not j:
        raise HTTPException(status_code=404, detail="Import job not found")
    errors = (
        db.query(ImportJobRecord)
        .filter(ImportJobRecord.import_job_id == job_id, ImportJobRecord.status != "SUCCESS")
        .order_by(ImportJobRecord.row_index)
        .limit(100)
        .all()
    )
    return {
        "id": j.id,
        "job_type": j.job_type,
        "status": j.status,
        "total_records": j.total_records,
        "processed_records": j.processed_records,
        "success_count": j.success_count,
        "failed_count": j.failed_count,
        "skipped_count": j.skipped_count,
        "error_summary": j.error_summary,
        "sample_issues": [
            {
                "row_index": r.row_index,
                "external_ref": r.external_ref,
                "status": r.status,
                "error_message": r.error_message,
            }
            for r in errors
        ],
    }


@router.post("/imports/{job_id}/cancel")
def cancel_import(
    job_id: str,
    user: User = Depends(require_permission("bulk_import")),
    db: Session = Depends(get_db),
):
    j = db.query(ImportJob).filter(ImportJob.id == job_id).first()
    if not j:
        raise HTTPException(status_code=404, detail="Import job not found")
    cancel_import_job(job_id)
    if j.status == "PENDING":
        j.status = "CANCELLED"
        j.completed_at = utc_now()
    log_audit_event(
        db,
        action="BULK_IMPORT_CANCELLED",
        user=user,
        target_entity_type="IMPORT_JOB",
        target_entity_id=job_id,
        commit=True,
    )
    return {"id": job_id, "status": "CANCELLING"}


@router.get("/imports/{job_id}/errors.csv")
def export_import_errors_csv(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    records = (
        db.query(ImportJobRecord)
        .filter(ImportJobRecord.import_job_id == job_id, ImportJobRecord.status != "SUCCESS")
        .order_by(ImportJobRecord.row_index)
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["row_index", "external_ref", "status", "error_message"])
    for r in records:
        writer.writerow([r.row_index, r.external_ref or "", r.status, r.error_message or ""])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="import_{job_id}_errors.csv"'},
    )


@router.get("/biometric-index/status")
def get_biometric_index_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    st = vector_index.status(db)
    st["model"] = face_engine.get_model_info()
    return st


@router.post("/biometric-index/rebuild")
def rebuild_biometric_index(
    user: User = Depends(require_permission("manage_biometric_index")),
    db: Session = Depends(get_db),
):
    info = face_engine.get_model_info()
    res = vector_index.rebuild_from_db(db, info["model_name"], info["model_version"])
    log_audit_event(
        db,
        action="BIOMETRIC_INDEX_REBUILT",
        user=user,
        target_entity_type="BIOMETRIC_INDEX",
        metadata=res,
        commit=True,
    )
    return res


@router.post("/biometric-index/retry-failed")
def retry_failed_index(
    user: User = Depends(require_permission("manage_biometric_index")),
    db: Session = Depends(get_db),
):
    res = retry_failed_biometrics(db)
    log_audit_event(
        db,
        action="BIOMETRIC_INDEX_RETRY_FAILED",
        user=user,
        target_entity_type="BIOMETRIC_INDEX",
        metadata=res,
        commit=True,
    )
    return res

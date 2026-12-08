from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.cases import _ensure_case_access, record_case_event
from app.api.deps import get_current_user, require_permission
from app.core.config import settings
from app.core.security import compute_sha256_file, safe_resolve_under, sanitize_filename
from app.database.session import get_db
from app.models.auth import User
from app.models.evidence import EvidenceDerivative, EvidenceFile
from app.services.audit_service import log_audit_event

router = APIRouter(prefix="/evidence", tags=["Evidence Vault"])

ALLOWED_VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv"}
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}


def _validate_and_probe_media(file_path: Path, ext: str) -> dict:
    if ext in ALLOWED_IMAGE_EXTS:
        data = np.fromfile(str(file_path), dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None or img.size == 0:
            raise ValueError("File is not a valid, readable image")
        h, w = img.shape[:2]
        return {
            "media_type": "IMAGE",
            "width": int(w),
            "height": int(h),
            "duration_seconds": None,
            "fps": None,
            "codec": ext.lstrip(".").upper(),
        }

    if ext in ALLOWED_VIDEO_EXTS:
        cap = cv2.VideoCapture(str(file_path))
        if not cap.isOpened():
            cap.release()
            raise ValueError("Video file could not be decoded by OpenCV/FFmpeg")
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fourcc_int = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)
        codec = "".join([chr((fourcc_int >> 8 * i) & 0xFF) for i in range(4)]).strip() or "UNKNOWN"
        ok, _ = cap.read()
        cap.release()
        if not ok or w <= 0 or h <= 0:
            raise ValueError("Video stream contains no readable frames")
        duration = (frame_count / fps) if (fps > 0 and frame_count > 0) else None
        return {
            "media_type": "VIDEO",
            "width": w,
            "height": h,
            "duration_seconds": round(duration, 3) if duration is not None else None,
            "fps": round(fps, 3) if fps > 0 else None,
            "codec": codec,
        }

    raise ValueError(f"Unsupported evidence extension: {ext}")


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_evidence(
    case_id: str = Form(...),
    source_description: Optional[str] = Form(default=None),
    camera_identifier: Optional[str] = Form(default=None),
    acquisition_info: Optional[str] = Form(default=None),
    recording_start: Optional[datetime] = Form(default=None),
    recording_end: Optional[datetime] = Form(default=None),
    file: UploadFile = File(...),
    user: User = Depends(require_permission("manage_evidence")),
    db: Session = Depends(get_db),
):
    case = _ensure_case_access(db, user, case_id)
    orig_name = file.filename or "evidence_upload"
    safe_name = sanitize_filename(orig_name)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTS and ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format. Allowed: MP4, AVI, MOV, MKV, JPG, PNG, TIFF, BMP.",
        )

    evidence_id = str(uuid.uuid4())
    case_dir = settings.EVIDENCE_DIR / case.id
    case_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{evidence_id}_{safe_name}"
    dest_path = safe_resolve_under(settings.EVIDENCE_DIR, case_dir / stored_filename)

    max_bytes = (
        settings.MAX_EVIDENCE_UPLOAD_MB * 1024 * 1024
        if ext in ALLOWED_VIDEO_EXTS
        else settings.MAX_IMAGE_UPLOAD_MB * 1024 * 1024
    )
    written = 0
    try:
        with dest_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(status_code=413, detail="Evidence file exceeds size limit")
                out.write(chunk)

        if written == 0:
            raise ValueError("Uploaded file is empty")

        meta = _validate_and_probe_media(dest_path, ext)
        sha256_hash = compute_sha256_file(dest_path)
    except HTTPException:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Evidence validation failed: {exc}")

    ev_ref = f"EV-{case.case_number}-{uuid.uuid4().hex[:6].upper()}"
    ev = EvidenceFile(
        id=evidence_id,
        evidence_ref=ev_ref,
        case_id=case.id,
        original_filename=orig_name[:255],
        stored_filename=stored_filename,
        storage_path=str(dest_path),
        media_type=meta["media_type"],
        mime_type=file.content_type,
        file_size=written,
        sha256_hash=sha256_hash,
        width=meta["width"],
        height=meta["height"],
        duration_seconds=meta["duration_seconds"],
        fps=meta["fps"],
        codec=meta["codec"],
        source_description=source_description,
        camera_identifier=camera_identifier,
        recording_start=recording_start,
        recording_end=recording_end,
        acquisition_info=acquisition_info,
        status="READY",
        processing_status="IDLE",
        uploaded_by=user.id,
    )
    db.add(ev)
    record_case_event(
        db,
        case_id=case.id,
        user=user,
        event_type="EVIDENCE_UPLOADED",
        summary=f"Uploaded {meta['media_type']} evidence {ev_ref} ({orig_name})",
        metadata={"evidence_ref": ev_ref, "sha256": sha256_hash},
    )
    log_audit_event(
        db,
        action="EVIDENCE_UPLOADED",
        user=user,
        target_entity_type="EVIDENCE_FILE",
        target_entity_id=ev.id,
        metadata={"case_id": case.id, "evidence_ref": ev_ref, "sha256": sha256_hash},
        commit=True,
    )
    return {
        "id": ev.id,
        "evidence_ref": ev.evidence_ref,
        "case_id": ev.case_id,
        "media_type": ev.media_type,
        "original_filename": ev.original_filename,
        "file_size": ev.file_size,
        "sha256_hash": ev.sha256_hash,
        "width": ev.width,
        "height": ev.height,
        "duration_seconds": ev.duration_seconds,
        "fps": ev.fps,
        "codec": ev.codec,
        "status": ev.status,
        "uploaded_at": ev.uploaded_at,
    }


@router.get("")
def list_evidence(
    case_id: Optional[str] = Query(default=None),
    media_type: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(EvidenceFile)
    if case_id:
        _ensure_case_access(db, user, case_id)
        query = query.filter(EvidenceFile.case_id == case_id)
    if media_type:
        query = query.filter(EvidenceFile.media_type == media_type)
    if q:
        term = f"%{q.strip()}%"
        query = query.filter(
            (EvidenceFile.evidence_ref.ilike(term)) | (EvidenceFile.original_filename.ilike(term))
        )

    items = query.order_by(desc(EvidenceFile.uploaded_at)).limit(200).all()
    return [
        {
            "id": e.id,
            "evidence_ref": e.evidence_ref,
            "case_id": e.case_id,
            "original_filename": e.original_filename,
            "media_type": e.media_type,
            "file_size": e.file_size,
            "sha256_hash": e.sha256_hash,
            "width": e.width,
            "height": e.height,
            "duration_seconds": e.duration_seconds,
            "fps": e.fps,
            "codec": e.codec,
            "camera_identifier": e.camera_identifier,
            "status": e.status,
            "processing_status": e.processing_status,
            "uploaded_at": e.uploaded_at,
        }
        for e in items
    ]


@router.get("/{evidence_id}")
def get_evidence_detail(
    evidence_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.query(EvidenceFile).filter(EvidenceFile.id == evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence item not found")
    _ensure_case_access(db, user, ev.case_id)
    derivatives = (
        db.query(EvidenceDerivative)
        .filter(EvidenceDerivative.parent_evidence_id == ev.id)
        .order_by(desc(EvidenceDerivative.created_at))
        .limit(100)
        .all()
    )
    return {
        "id": ev.id,
        "evidence_ref": ev.evidence_ref,
        "case_id": ev.case_id,
        "original_filename": ev.original_filename,
        "media_type": ev.media_type,
        "mime_type": ev.mime_type,
        "file_size": ev.file_size,
        "sha256_hash": ev.sha256_hash,
        "width": ev.width,
        "height": ev.height,
        "duration_seconds": ev.duration_seconds,
        "fps": ev.fps,
        "codec": ev.codec,
        "source_description": ev.source_description,
        "camera_identifier": ev.camera_identifier,
        "acquisition_info": ev.acquisition_info,
        "status": ev.status,
        "processing_status": ev.processing_status,
        "uploaded_at": ev.uploaded_at,
        "derivatives_count": len(derivatives),
    }


@router.get("/{evidence_id}/file")
def download_evidence_file(
    evidence_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.query(EvidenceFile).filter(EvidenceFile.id == evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence item not found")
    _ensure_case_access(db, user, ev.case_id)
    path = Path(ev.storage_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Evidence file missing from vault")
    return FileResponse(path=str(path), filename=ev.original_filename, media_type=ev.mime_type or "application/octet-stream")


@router.post("/{evidence_id}/verify-hash")
def verify_evidence_integrity(
    evidence_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.query(EvidenceFile).filter(EvidenceFile.id == evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence item not found")
    _ensure_case_access(db, user, ev.case_id)
    path = Path(ev.storage_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Evidence file missing from vault")
    actual_hash = compute_sha256_file(path)
    verified = actual_hash == ev.sha256_hash
    log_audit_event(
        db,
        action="EVIDENCE_INTEGRITY_VERIFIED",
        user=user,
        target_entity_type="EVIDENCE_FILE",
        target_entity_id=ev.id,
        outcome="SUCCESS" if verified else "FAILURE",
        metadata={"expected": ev.sha256_hash, "actual": actual_hash},
        commit=True,
    )
    return {"evidence_id": ev.id, "verified": verified, "expected_sha256": ev.sha256_hash, "actual_sha256": actual_hash}

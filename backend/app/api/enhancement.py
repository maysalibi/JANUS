from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.cases import _ensure_case_access, record_case_event
from app.api.deps import get_current_user, require_permission
from app.computer_vision.face_engine import assess_image_quality
from app.core.config import settings
from app.core.security import compute_sha256_file
from app.database.session import get_db
from app.models.auth import User
from app.models.evidence import (
    EvidenceDerivative,
    EvidenceFile,
    FacialObservation,
    ImageEnhancementJob,
)
from app.services.audit_service import log_audit_event

router = APIRouter(prefix="/enhancement", tags=["Image Enhancement Lab"])


class EnhanceImageRequest(BaseModel):
    case_id: str
    source_type: str = Field(pattern="^(OBSERVATION|EVIDENCE|DERIVATIVE)$")
    source_id: str
    brightness: float = Field(default=0.0, ge=-60.0, le=60.0)
    contrast: float = Field(default=1.0, ge=0.5, le=2.0)
    clahe_clip: float = Field(default=0.0, ge=0.0, le=4.0)
    denoise_strength: float = Field(default=0.0, ge=0.0, le=15.0)
    sharpen_amount: float = Field(default=0.0, ge=0.0, le=1.5)
    normalize: bool = False


def _apply_conservative_enhancement(bgr_img: np.ndarray, params: EnhanceImageRequest) -> np.ndarray:
    img = bgr_img.copy()

    # 1. Brightness & Contrast
    if params.brightness != 0.0 or params.contrast != 1.0:
        img = cv2.convertScaleAbs(img, alpha=params.contrast, beta=params.brightness)

    # 2. Conservative CLAHE on luminance channel
    if params.clahe_clip > 0.0:
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        l_chan, a_chan, b_chan = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=params.clahe_clip, tileGridSize=(8, 8))
        l_chan = clahe.apply(l_chan)
        img = cv2.cvtColor(cv2.merge((l_chan, a_chan, b_chan)), cv2.COLOR_LAB2BGR)

    # 3. Non-local means denoising
    if params.denoise_strength > 0.0:
        img = cv2.fastNlMeansDenoisingColored(
            img,
            None,
            h=params.denoise_strength,
            hColor=params.denoise_strength,
            templateWindowSize=7,
            searchWindowSize=21,
        )

    # 4. Conservative unsharp masking
    if params.sharpen_amount > 0.0:
        blurred = cv2.GaussianBlur(img, (0, 0), sigmaX=1.2)
        img = cv2.addWeighted(img, 1.0 + params.sharpen_amount, blurred, -params.sharpen_amount, 0)

    # 5. Min-max normalization
    if params.normalize:
        img = cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX)

    return img


@router.post("/apply")
def apply_enhancement(
    payload: EnhanceImageRequest,
    user: User = Depends(require_permission("run_image_enhancement")),
    db: Session = Depends(get_db),
):
    _ensure_case_access(db, user, payload.case_id)

    parent_evidence_id: Optional[str] = None
    parent_derivative_id: Optional[str] = None
    source_obs_id: Optional[str] = None
    src_path: Optional[Path] = None

    if payload.source_type == "OBSERVATION":
        obs = db.query(FacialObservation).filter(FacialObservation.id == payload.source_id).first()
        if not obs or obs.case_id != payload.case_id:
            raise HTTPException(status_code=404, detail="Facial observation not found")
        source_obs_id = obs.id
        parent_evidence_id = obs.evidence_id
        parent_derivative_id = obs.derivative_id
        src_path = Path(obs.crop_path)
    elif payload.source_type == "EVIDENCE":
        ev = db.query(EvidenceFile).filter(EvidenceFile.id == payload.source_id).first()
        if not ev or ev.case_id != payload.case_id or ev.media_type != "IMAGE":
            raise HTTPException(status_code=404, detail="Image evidence not found")
        parent_evidence_id = ev.id
        src_path = Path(ev.storage_path)
    else:
        deriv = db.query(EvidenceDerivative).filter(EvidenceDerivative.id == payload.source_id).first()
        if not deriv or deriv.case_id != payload.case_id:
            raise HTTPException(status_code=404, detail="Derivative image not found")
        parent_evidence_id = deriv.parent_evidence_id
        parent_derivative_id = deriv.id
        src_path = Path(deriv.storage_path)

    if not src_path or not src_path.exists():
        raise HTTPException(status_code=404, detail="Source image file missing")

    raw = np.fromfile(str(src_path), dtype=np.uint8)
    bgr_img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if bgr_img is None:
        raise HTTPException(status_code=400, detail="Unable to decode source image")

    orig_sha256 = compute_sha256_file(src_path)
    quality_before = assess_image_quality(bgr_img)
    enhanced = _apply_conservative_enhancement(bgr_img, payload)
    quality_after = assess_image_quality(enhanced)

    enh_dir = settings.DERIVATIVES_DIR / payload.case_id / "enhanced"
    enh_dir.mkdir(parents=True, exist_ok=True)
    deriv_id = str(uuid.uuid4())
    out_path = enh_dir / f"{deriv_id}.png"
    cv2.imwrite(str(out_path), enhanced)
    out_sha256 = compute_sha256_file(out_path)

    ops_dict = {
        "brightness": payload.brightness,
        "contrast": payload.contrast,
        "clahe_clip": payload.clahe_clip,
        "denoise_strength": payload.denoise_strength,
        "sharpen_amount": payload.sharpen_amount,
        "normalize": payload.normalize,
    }

    out_deriv = EvidenceDerivative(
        id=deriv_id,
        parent_evidence_id=parent_evidence_id,
        parent_derivative_id=parent_derivative_id,
        case_id=payload.case_id,
        derivative_type="ENHANCED",
        storage_path=str(out_path),
        sha256_hash=out_sha256,
        operation_name="CONSERVATIVE_ENHANCEMENT",
        parameters_json=json.dumps(ops_dict),
        software_version=f"JANUS-{settings.APP_VERSION}/OpenCV-{cv2.__version__}",
        created_by=user.id,
    )
    db.add(out_deriv)
    db.flush()

    job = ImageEnhancementJob(
        case_id=payload.case_id,
        source_observation_id=source_obs_id,
        source_derivative_id=parent_derivative_id,
        output_derivative_id=out_deriv.id,
        operations_json=json.dumps(ops_dict),
        quality_before_json=json.dumps(quality_before),
        quality_after_json=json.dumps(quality_after),
        status="COMPLETED",
        created_by=user.id,
    )
    db.add(job)
    record_case_event(
        db,
        case_id=payload.case_id,
        user=user,
        event_type="IMAGE_ENHANCED",
        summary=f"Created conservative enhanced derivative {deriv_id[:8]}",
        metadata={"original_sha256": orig_sha256, "derivative_sha256": out_sha256},
    )
    log_audit_event(
        db,
        action="IMAGE_ENHANCEMENT_APPLIED",
        user=user,
        target_entity_type="EVIDENCE_DERIVATIVE",
        target_entity_id=out_deriv.id,
        metadata={"case_id": payload.case_id, "original_sha256": orig_sha256, "derivative_sha256": out_sha256},
        commit=True,
    )

    return {
        "job_id": job.id,
        "output_derivative_id": out_deriv.id,
        "original_sha256": orig_sha256,
        "derivative_sha256": out_sha256,
        "quality_before": quality_before,
        "quality_after": quality_after,
        "operations": ops_dict,
        "warning": "Conservative enhancement adjusts tonal and noise characteristics only; it does not recover unrecorded detail and may introduce artifacts.",
    }


@router.get("/jobs")
def list_enhancement_jobs(
    case_id: str = Query(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ensure_case_access(db, user, case_id)
    jobs = (
        db.query(ImageEnhancementJob)
        .filter(ImageEnhancementJob.case_id == case_id)
        .order_by(desc(ImageEnhancementJob.created_at))
        .limit(100)
        .all()
    )
    return [
        {
            "id": j.id,
            "source_observation_id": j.source_observation_id,
            "output_derivative_id": j.output_derivative_id,
            "operations": json.loads(j.operations_json),
            "quality_before": json.loads(j.quality_before_json) if j.quality_before_json else None,
            "quality_after": json.loads(j.quality_after_json) if j.quality_after_json else None,
            "created_at": j.created_at,
        }
        for j in jobs
    ]


@router.get("/derivatives/{derivative_id}/image")
def get_derivative_image(
    derivative_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deriv = db.query(EvidenceDerivative).filter(EvidenceDerivative.id == derivative_id).first()
    if not deriv:
        raise HTTPException(status_code=404, detail="Derivative not found")
    _ensure_case_access(db, user, deriv.case_id)
    p = Path(deriv.storage_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Derivative file missing")
    return Response(content=p.read_bytes(), media_type="image/png")

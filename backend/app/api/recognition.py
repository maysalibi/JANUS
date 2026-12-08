from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.cases import _ensure_case_access, record_case_event
from app.api.deps import get_current_user, require_permission
from app.computer_vision.face_engine import assess_image_quality, face_engine
from app.core.config import settings
from app.core.security import compute_sha256_file, utc_now
from app.database.session import get_db
from app.models.auth import User
from app.models.cases import InvestigationCase
from app.models.evidence import EvidenceDerivative, EvidenceFile, FacialObservation
from app.models.persons import PersonImage, RegisteredPerson
from app.models.recognition import ExpertReview, RecognitionCandidate, RecognitionSearch
from app.models.system import ApplicationSetting
from app.services.audit_service import log_audit_event
from app.vector_search.index_manager import vector_index

router = APIRouter(prefix="/recognition", tags=["Facial Recognition & Expert Review"])


class StartRecognitionSearchRequest(BaseModel):
    case_id: str
    source_type: str = Field(pattern="^(OBSERVATION|DERIVATIVE|EVIDENCE)$")
    source_id: str
    threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    top_k: int = Field(default=10, ge=1, le=10)


class SubmitExpertReviewRequest(BaseModel):
    selected_candidate_id: Optional[str] = None
    decision: str = Field(
        pattern="^(RETAINED|EXPERT_CONFIRMED_ASSOCIATION|NO_SUPPORTED_MATCH|INCONCLUSIVE|ADDITIONAL_EVIDENCE_REQUIRED)$"
    )
    observations: str = Field(min_length=3)
    image_quality_limitations: Optional[str] = None
    technical_limitations: Optional[str] = None
    supporting_evidence_refs: list[str] = Field(default_factory=list)


def _get_configured_threshold(db: Session) -> float:
    setting = db.query(ApplicationSetting).filter(ApplicationSetting.key == "similarity_threshold").first()
    if setting:
        try:
            return float(json.loads(setting.value_json))
        except Exception:
            pass
    return settings.DEFAULT_SIMILARITY_THRESHOLD


@router.post("/search", status_code=status.HTTP_201_CREATED)
def run_recognition_search(
    payload: StartRecognitionSearchRequest,
    user: User = Depends(require_permission("run_recognition")),
    db: Session = Depends(get_db),
):
    case = _ensure_case_access(db, user, payload.case_id)

    used_enhanced = False
    src_path: Optional[Path] = None
    if payload.source_type == "OBSERVATION":
        obs = db.query(FacialObservation).filter(FacialObservation.id == payload.source_id).first()
        if not obs or obs.case_id != case.id:
            raise HTTPException(status_code=404, detail="Facial observation not found")
        src_path = Path(obs.crop_path)
    elif payload.source_type == "DERIVATIVE":
        deriv = db.query(EvidenceDerivative).filter(EvidenceDerivative.id == payload.source_id).first()
        if not deriv or deriv.case_id != case.id:
            raise HTTPException(status_code=404, detail="Derivative image not found")
        src_path = Path(deriv.storage_path)
        used_enhanced = deriv.derivative_type == "ENHANCED"
    else:
        ev = db.query(EvidenceFile).filter(EvidenceFile.id == payload.source_id).first()
        if not ev or ev.case_id != case.id or ev.media_type != "IMAGE":
            raise HTTPException(status_code=404, detail="Image evidence not found")
        src_path = Path(ev.storage_path)

    if not src_path or not src_path.exists():
        raise HTTPException(status_code=404, detail="Source image file missing")

    raw = np.fromfile(str(src_path), dtype=np.uint8)
    bgr_img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if bgr_img is None:
        raise HTTPException(status_code=400, detail="Unable to decode source image")

    src_sha256 = compute_sha256_file(src_path)
    quality = assess_image_quality(bgr_img)
    model_info = face_engine.get_model_info()
    threshold = payload.threshold if payload.threshold is not None else _get_configured_threshold(db)

    search_ref = f"REC-{case.case_number}-{uuid.uuid4().hex[:6].upper()}"
    idx_status = vector_index.status(db)

    # Check if image quality is critically insufficient
    quality_warning = None
    if not quality["suitable_for_comparison"]:
        quality_warning = (
            "INSUFFICIENT IMAGE QUALITY — REVIEW REQUIRED: "
            + ", ".join(quality["warnings"])
        )

    # If full evidence image, detect largest face first; if crop/derivative, use directly or detect
    face_crop = bgr_img
    if payload.source_type == "EVIDENCE":
        faces = face_engine.detect_faces(bgr_img)
        if faces:
            best = max(faces, key=lambda f: f.w * f.h)
            face_crop = face_engine.crop_face(bgr_img, (best.x, best.y, best.w, best.h))

    emb = face_engine.extract_embedding(face_crop)

    active_person_ids = {
        p.id
        for p in db.query(RegisteredPerson.id).filter(RegisteredPerson.status == "ACTIVE").all()
    }
    matches = vector_index.search(
        emb.vector,
        top_k=payload.top_k,
        threshold=threshold,
        allowed_person_ids=active_person_ids,
    )

    outcome = "CANDIDATES_FOUND" if matches else "NO_SUPPORTED_MATCH"
    search = RecognitionSearch(
        search_ref=search_ref,
        case_id=case.id,
        source_type=payload.source_type,
        source_id=payload.source_id,
        source_image_path=str(src_path),
        source_sha256=src_sha256,
        used_enhanced_derivative=used_enhanced,
        model_name=emb.model_name,
        model_version=emb.model_version,
        preprocessing_version=emb.preprocessing_version,
        similarity_metric=model_info["similarity_metric"],
        threshold_used=threshold,
        top_k=payload.top_k,
        index_version=str(idx_status.get("version_tag", "v1")),
        outcome=outcome,
        quality_warning=quality_warning,
        initiated_by=user.id,
        completed_at=utc_now(),
    )
    db.add(search)
    db.flush()

    candidate_rows = []
    for rank_idx, (pid, p_img_id, sim_score) in enumerate(matches, start=1):
        person = db.query(RegisteredPerson).filter(RegisteredPerson.id == pid).first()
        if not person:
            continue
        p_img = db.query(PersonImage).filter(PersonImage.id == p_img_id).first()
        cand_warnings = []
        if p_img and p_img.quality_score is not None and p_img.quality_score < 50.0:
            cand_warnings.append("LOW_REFERENCE_PHOTO_QUALITY")
        if emb.is_fallback_descriptor:
            cand_warnings.append("FALLBACK_LOCAL_DESCRIPTOR_USED")

        cand = RecognitionCandidate(
            search_id=search.id,
            person_id=person.id,
            person_image_id=p_img_id,
            rank=rank_idx,
            similarity_score=round(sim_score, 4),
            quality_warnings_json=json.dumps(cand_warnings),
            person_status_snapshot=person.status,
        )
        db.add(cand)
        db.flush()
        candidate_rows.append(
            {
                "id": cand.id,
                "rank": cand.rank,
                "person_id": person.id,
                "person_internal_ref": person.internal_ref,
                "first_name": person.first_name,
                "family_name": person.family_name,
                "national_id_masked": person.national_id_masked,
                "person_image_id": p_img_id,
                "similarity_score": cand.similarity_score,
                "quality_warnings": cand_warnings,
                "person_status": cand.person_status_snapshot,
            }
        )

    # Update case search_outcome_summary (never automatically confirm or close case!)
    if case.search_outcome_summary == "PENDING":
        case.search_outcome_summary = outcome

    record_case_event(
        db,
        case_id=case.id,
        user=user,
        event_type="RECOGNITION_SEARCH_COMPLETED",
        summary=f"Recognition search {search_ref}: {outcome} ({len(candidate_rows)} candidate(s))",
        metadata={"search_ref": search_ref, "outcome": outcome, "threshold": threshold},
    )
    log_audit_event(
        db,
        action="RECOGNITION_SEARCH_EXECUTED",
        user=user,
        target_entity_type="RECOGNITION_SEARCH",
        target_entity_id=search.id,
        metadata={"case_id": case.id, "search_ref": search_ref, "outcome": outcome},
        commit=True,
    )

    return {
        "id": search.id,
        "search_ref": search.search_ref,
        "case_id": search.case_id,
        "outcome": search.outcome,
        "threshold_used": search.threshold_used,
        "model_name": search.model_name,
        "model_version": search.model_version,
        "is_fallback_descriptor": emb.is_fallback_descriptor,
        "used_enhanced_derivative": search.used_enhanced_derivative,
        "quality_warning": search.quality_warning,
        "disclaimer": "Similarity scores reflect vector distance in embedding space and do not represent a probability of identity. Independent expert review is required.",
        "candidates": candidate_rows,
    }


@router.get("/searches")
def list_searches(
    case_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(RecognitionSearch)
    if case_id:
        _ensure_case_access(db, user, case_id)
        q = q.filter(RecognitionSearch.case_id == case_id)
    searches = q.order_by(desc(RecognitionSearch.created_at)).limit(100).all()
    return [
        {
            "id": s.id,
            "search_ref": s.search_ref,
            "case_id": s.case_id,
            "source_type": s.source_type,
            "source_id": s.source_id,
            "used_enhanced_derivative": s.used_enhanced_derivative,
            "model_name": s.model_name,
            "model_version": s.model_version,
            "threshold_used": s.threshold_used,
            "outcome": s.outcome,
            "quality_warning": s.quality_warning,
            "created_at": s.created_at,
        }
        for s in searches
    ]


@router.get("/searches/{search_id}")
def get_search_detail(
    search_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.query(RecognitionSearch).filter(RecognitionSearch.id == search_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Recognition search not found")
    _ensure_case_access(db, user, s.case_id)

    candidates = (
        db.query(RecognitionCandidate, RegisteredPerson)
        .join(RegisteredPerson, RecognitionCandidate.person_id == RegisteredPerson.id)
        .filter(RecognitionCandidate.search_id == s.id)
        .order_by(RecognitionCandidate.rank)
        .all()
    )
    reviews = (
        db.query(ExpertReview)
        .filter(ExpertReview.search_id == s.id)
        .order_by(desc(ExpertReview.created_at))
        .all()
    )
    return {
        "id": s.id,
        "search_ref": s.search_ref,
        "case_id": s.case_id,
        "source_type": s.source_type,
        "source_id": s.source_id,
        "source_sha256": s.source_sha256,
        "used_enhanced_derivative": s.used_enhanced_derivative,
        "model_name": s.model_name,
        "model_version": s.model_version,
        "preprocessing_version": s.preprocessing_version,
        "similarity_metric": s.similarity_metric,
        "threshold_used": s.threshold_used,
        "index_version": s.index_version,
        "outcome": s.outcome,
        "quality_warning": s.quality_warning,
        "created_at": s.created_at,
        "candidates": [
            {
                "id": c.id,
                "rank": c.rank,
                "person_id": p.id,
                "person_internal_ref": p.internal_ref,
                "first_name": p.first_name,
                "family_name": p.family_name,
                "national_id_masked": p.national_id_masked,
                "person_image_id": c.person_image_id,
                "similarity_score": c.similarity_score,
                "quality_warnings": json.loads(c.quality_warnings_json or "[]"),
                "person_status": c.person_status_snapshot,
            }
            for c, p in candidates
        ],
        "reviews": [
            {
                "id": r.id,
                "selected_candidate_id": r.selected_candidate_id,
                "decision": r.decision,
                "observations": r.observations,
                "image_quality_limitations": r.image_quality_limitations,
                "technical_limitations": r.technical_limitations,
                "expert_name": r.expert_name_snapshot,
                "created_at": r.created_at,
            }
            for r in reviews
        ],
    }


@router.post("/searches/{search_id}/review", status_code=status.HTTP_201_CREATED)
def submit_expert_review(
    search_id: str,
    payload: SubmitExpertReviewRequest,
    user: User = Depends(require_permission("record_expert_review")),
    db: Session = Depends(get_db),
):
    s = db.query(RecognitionSearch).filter(RecognitionSearch.id == search_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Recognition search not found")
    case = _ensure_case_access(db, user, s.case_id)

    review = ExpertReview(
        search_id=s.id,
        case_id=case.id,
        selected_candidate_id=payload.selected_candidate_id,
        decision=payload.decision,
        observations=payload.observations.strip(),
        image_quality_limitations=payload.image_quality_limitations,
        technical_limitations=payload.technical_limitations,
        supporting_evidence_refs_json=json.dumps(payload.supporting_evidence_refs),
        reviewed_by=user.id,
        expert_name_snapshot=user.full_name,
    )
    db.add(review)

    if payload.decision == "EXPERT_CONFIRMED_ASSOCIATION":
        s.outcome = "EXPERT_CONFIRMED_ASSOCIATION"
        case.search_outcome_summary = "EXPERT_CONFIRMED_ASSOCIATION"
    elif payload.decision == "NO_SUPPORTED_MATCH":
        s.outcome = "NO_SUPPORTED_MATCH"
        case.search_outcome_summary = "NO_SUPPORTED_MATCH"
    elif payload.decision == "INCONCLUSIVE":
        s.outcome = "INCONCLUSIVE"
        case.search_outcome_summary = "INCONCLUSIVE"

    record_case_event(
        db,
        case_id=case.id,
        user=user,
        event_type="EXPERT_REVIEW_RECORDED",
        summary=f"Expert review on {s.search_ref}: {payload.decision}",
    )
    log_audit_event(
        db,
        action="EXPERT_REVIEW_RECORDED",
        user=user,
        target_entity_type="RECOGNITION_SEARCH",
        target_entity_id=s.id,
        metadata={"decision": payload.decision, "case_id": case.id},
        commit=True,
    )
    return {"id": review.id, "decision": review.decision, "created_at": review.created_at}

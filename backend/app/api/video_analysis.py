from __future__ import annotations

import json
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
from app.database.session import get_db
from app.models.auth import User
from app.models.evidence import (
    EvidenceFile,
    ExtractedFrame,
    FaceDetection,
    FaceTrack,
    FacialObservation,
    VideoProcessingJob,
)
from app.services.audit_service import log_audit_event
from app.video_processing.pipeline import (
    cancel_video_job,
    process_frame_and_detect_faces,
    start_video_job_async,
)

router = APIRouter(prefix="/video-analysis", tags=["Video Analysis & Face Observations"])


class StartVideoJobRequest(BaseModel):
    evidence_id: str
    mode: str = Field(default="INTERVAL", pattern="^(INTERVAL|RANGE|SCENE)$")
    interval_seconds: float = Field(default=1.0, ge=0.2, le=60.0)
    start_ms: int = Field(default=0, ge=0)
    end_ms: Optional[int] = Field(default=None, ge=0)
    max_frames: int = Field(default=60, ge=1, le=600)
    scene_threshold: float = Field(default=28.0, ge=5.0, le=100.0)


class ManualSnapshotRequest(BaseModel):
    evidence_id: str
    timestamp_ms: int = Field(ge=0)


class UpdateObservationStatusRequest(BaseModel):
    review_status: str = Field(pattern="^(UNREVIEWED|SELECTED|REJECTED|NEEDS_REVIEW)$")


class MergeTracksRequest(BaseModel):
    source_track_id: str
    target_track_id: str


@router.post("/jobs")
def start_video_analysis(
    payload: StartVideoJobRequest,
    user: User = Depends(require_permission("run_video_analysis")),
    db: Session = Depends(get_db),
):
    ev = db.query(EvidenceFile).filter(EvidenceFile.id == payload.evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence file not found")
    _ensure_case_access(db, user, ev.case_id)

    if ev.media_type == "IMAGE":
        # Direct image face detection
        data = np.fromfile(ev.storage_path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None:
            raise HTTPException(status_code=400, detail="Unable to decode image evidence")
        frame, det_cnt = process_frame_and_detect_faces(
            db,
            ev=ev,
            frame_bgr=img,
            frame_number=0,
            timestamp_ms=0,
            extraction_method="IMAGE_DETECTION",
            video_job_id=None,
            user_id=user.id,
        )
        record_case_event(
            db,
            case_id=ev.case_id,
            user=user,
            event_type="IMAGE_FACES_DETECTED",
            summary=f"Detected {det_cnt} face(s) in image {ev.evidence_ref}",
        )
        db.commit()
        return {"status": "COMPLETED", "frame_id": frame.id, "faces_detected": det_cnt}

    job = VideoProcessingJob(
        evidence_id=ev.id,
        case_id=ev.case_id,
        mode=payload.mode,
        config_json=json.dumps(
            {
                "interval_seconds": payload.interval_seconds,
                "start_ms": payload.start_ms,
                "end_ms": payload.end_ms,
                "max_frames": payload.max_frames,
                "scene_threshold": payload.scene_threshold,
            }
        ),
        status="PENDING",
        created_by=user.id,
    )
    db.add(job)
    db.flush()
    record_case_event(
        db,
        case_id=ev.case_id,
        user=user,
        event_type="VIDEO_ANALYSIS_STARTED",
        summary=f"Started {payload.mode} video analysis on {ev.evidence_ref}",
    )
    log_audit_event(
        db,
        action="VIDEO_ANALYSIS_STARTED",
        user=user,
        target_entity_type="VIDEO_JOB",
        target_entity_id=job.id,
        commit=True,
    )
    start_video_job_async(job.id)
    return {"id": job.id, "status": job.status}


@router.post("/manual-snapshot")
def capture_manual_snapshot(
    payload: ManualSnapshotRequest,
    user: User = Depends(require_permission("run_video_analysis")),
    db: Session = Depends(get_db),
):
    ev = db.query(EvidenceFile).filter(EvidenceFile.id == payload.evidence_id).first()
    if not ev or ev.media_type != "VIDEO":
        raise HTTPException(status_code=404, detail="Video evidence not found")
    _ensure_case_access(db, user, ev.case_id)

    cap = cv2.VideoCapture(ev.storage_path)
    if not cap.isOpened():
        raise HTTPException(status_code=400, detail="Unable to open video file")
    cap.set(cv2.CAP_PROP_POS_MSEC, payload.timestamp_ms)
    ok, frame = cap.read()
    frame_num = int(cap.get(cv2.CAP_PROP_POS_FRAMES) or 0)
    cap.release()
    if not ok or frame is None:
        raise HTTPException(status_code=400, detail="Could not read frame at requested timestamp")

    ext_frame, det_cnt = process_frame_and_detect_faces(
        db,
        ev=ev,
        frame_bgr=frame,
        frame_number=frame_num,
        timestamp_ms=payload.timestamp_ms,
        extraction_method="MANUAL",
        video_job_id=None,
        user_id=user.id,
    )
    record_case_event(
        db,
        case_id=ev.case_id,
        user=user,
        event_type="MANUAL_FRAME_CAPTURED",
        summary=f"Captured frame at {payload.timestamp_ms}ms from {ev.evidence_ref} ({det_cnt} face(s))",
    )
    db.commit()
    return {"frame_id": ext_frame.id, "faces_detected": det_cnt}


@router.get("/jobs")
def list_video_jobs(
    case_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(VideoProcessingJob)
    if case_id:
        _ensure_case_access(db, user, case_id)
        q = q.filter(VideoProcessingJob.case_id == case_id)
    jobs = q.order_by(desc(VideoProcessingJob.created_at)).limit(50).all()
    return [
        {
            "id": j.id,
            "evidence_id": j.evidence_id,
            "case_id": j.case_id,
            "mode": j.mode,
            "status": j.status,
            "progress_percent": j.progress_percent,
            "frames_extracted": j.frames_extracted,
            "faces_detected": j.faces_detected,
            "error_message": j.error_message,
            "created_at": j.created_at,
            "completed_at": j.completed_at,
        }
        for j in jobs
    ]


@router.post("/jobs/{job_id}/cancel")
def cancel_job(
    job_id: str,
    user: User = Depends(require_permission("run_video_analysis")),
    db: Session = Depends(get_db),
):
    job = db.query(VideoProcessingJob).filter(VideoProcessingJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Video job not found")
    _ensure_case_access(db, user, job.case_id)
    cancel_video_job(job_id)
    return {"id": job_id, "status": "CANCELLING"}


@router.get("/frames")
def list_extracted_frames(
    case_id: str = Query(...),
    evidence_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ensure_case_access(db, user, case_id)
    q = db.query(ExtractedFrame).filter(ExtractedFrame.case_id == case_id)
    if evidence_id:
        q = q.filter(ExtractedFrame.evidence_id == evidence_id)
    frames = q.order_by(ExtractedFrame.timestamp_ms).limit(300).all()
    return [
        {
            "id": f.id,
            "evidence_id": f.evidence_id,
            "frame_number": f.frame_number,
            "timestamp_ms": f.timestamp_ms,
            "extraction_method": f.extraction_method,
            "sha256_hash": f.sha256_hash,
            "created_at": f.created_at,
        }
        for f in frames
    ]


@router.get("/frames/{frame_id}/image")
def get_frame_image(
    frame_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    frame = db.query(ExtractedFrame).filter(ExtractedFrame.id == frame_id).first()
    if not frame:
        raise HTTPException(status_code=404, detail="Frame not found")
    _ensure_case_access(db, user, frame.case_id)
    p = Path(frame.storage_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Frame image missing")
    return Response(content=p.read_bytes(), media_type="image/png")


@router.get("/observations")
def list_facial_observations(
    case_id: str = Query(...),
    evidence_id: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ensure_case_access(db, user, case_id)
    q = db.query(FacialObservation).filter(FacialObservation.case_id == case_id)
    if evidence_id:
        q = q.filter(FacialObservation.evidence_id == evidence_id)
    if review_status:
        q = q.filter(FacialObservation.review_status == review_status)
    obs_list = q.order_by(desc(FacialObservation.created_at)).limit(400).all()

    results = []
    for o in obs_list:
        det = db.query(FaceDetection).filter(FaceDetection.id == o.detection_id).first() if o.detection_id else None
        frame = db.query(ExtractedFrame).filter(ExtractedFrame.id == o.frame_id).first() if o.frame_id else None
        trk = db.query(FaceTrack).filter(FaceTrack.id == o.track_id).first() if o.track_id else None
        results.append(
            {
                "id": o.id,
                "case_id": o.case_id,
                "evidence_id": o.evidence_id,
                "frame_id": o.frame_id,
                "derivative_id": o.derivative_id,
                "timestamp_ms": frame.timestamp_ms if frame else 0,
                "detection_confidence": det.confidence if det else None,
                "track_id": o.track_id,
                "track_label": trk.track_label if trk else None,
                "quality_score": o.quality_score,
                "quality_metrics": json.loads(o.quality_metrics_json) if o.quality_metrics_json else None,
                "review_status": o.review_status,
                "sha256_hash": o.sha256_hash,
                "created_at": o.created_at,
            }
        )
    return results


@router.get("/observations/{observation_id}/image")
def get_observation_crop_image(
    observation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    obs = db.query(FacialObservation).filter(FacialObservation.id == observation_id).first()
    if not obs:
        raise HTTPException(status_code=404, detail="Observation not found")
    _ensure_case_access(db, user, obs.case_id)
    p = Path(obs.crop_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Crop image missing")
    return Response(content=p.read_bytes(), media_type="image/png")


@router.patch("/observations/{observation_id}/status")
def update_observation_status(
    observation_id: str,
    payload: UpdateObservationStatusRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    obs = db.query(FacialObservation).filter(FacialObservation.id == observation_id).first()
    if not obs:
        raise HTTPException(status_code=404, detail="Observation not found")
    _ensure_case_access(db, user, obs.case_id)
    obs.review_status = payload.review_status
    obs.reviewed_by = user.id
    db.commit()
    return {"id": obs.id, "review_status": obs.review_status}


@router.post("/tracks/merge")
def merge_face_tracks(
    payload: MergeTracksRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    src = db.query(FaceTrack).filter(FaceTrack.id == payload.source_track_id).first()
    tgt = db.query(FaceTrack).filter(FaceTrack.id == payload.target_track_id).first()
    if not src or not tgt or src.case_id != tgt.case_id:
        raise HTTPException(status_code=404, detail="Tracks not found in same case")
    _ensure_case_access(db, user, src.case_id)
    db.query(FacialObservation).filter(FacialObservation.track_id == src.id).update({"track_id": tgt.id})
    tgt.observation_count += src.observation_count
    tgt.first_timestamp_ms = min(tgt.first_timestamp_ms, src.first_timestamp_ms)
    tgt.last_timestamp_ms = max(tgt.last_timestamp_ms, src.last_timestamp_ms)
    db.delete(src)
    db.commit()
    return {"merged_into": tgt.id, "observation_count": tgt.observation_count}

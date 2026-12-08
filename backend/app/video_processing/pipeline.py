from __future__ import annotations

import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.computer_vision.face_engine import assess_image_quality, face_engine
from app.core.config import settings
from app.core.security import compute_sha256_file, utc_now
from app.database.session import SessionLocal
from app.models.evidence import (
    EvidenceDerivative,
    EvidenceFile,
    ExtractedFrame,
    FaceDetection,
    FaceTrack,
    FacialObservation,
    VideoProcessingJob,
)

_video_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="janus-video")
_video_cancel_events: Dict[str, threading.Event] = {}
_lock = threading.Lock()


def start_video_job_async(job_id: str) -> None:
    with _lock:
        _video_cancel_events[job_id] = threading.Event()
    _video_executor.submit(_run_video_job, job_id)


def cancel_video_job(job_id: str) -> None:
    with _lock:
        ev = _video_cancel_events.get(job_id)
        if ev:
            ev.set()


def _iou(box_a: Tuple[int, int, int, int], box_b: Tuple[int, int, int, int]) -> float:
    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b
    x0 = max(ax, bx)
    y0 = max(ay, by)
    x1 = min(ax + aw, bx + bw)
    y1 = min(ay + ah, by + bh)
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    if inter == 0:
        return 0.0
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def process_frame_and_detect_faces(
    db: Session,
    *,
    ev: EvidenceFile,
    frame_bgr: np.ndarray,
    frame_number: int,
    timestamp_ms: int,
    extraction_method: str,
    video_job_id: Optional[str],
    user_id: Optional[str],
    active_tracks: Optional[List[Tuple[FaceTrack, Tuple[int, int, int, int], int]]] = None,
) -> Tuple[ExtractedFrame, int]:
    frames_dir = settings.DERIVATIVES_DIR / ev.case_id / "frames"
    crops_dir = settings.DERIVATIVES_DIR / ev.case_id / "crops"
    frames_dir.mkdir(parents=True, exist_ok=True)
    crops_dir.mkdir(parents=True, exist_ok=True)

    frame_id = str(uuid.uuid4())
    frame_path = frames_dir / f"{frame_id}.png"
    cv2.imwrite(str(frame_path), frame_bgr)
    frame_hash = compute_sha256_file(frame_path)

    frame_deriv = EvidenceDerivative(
        parent_evidence_id=ev.id,
        case_id=ev.case_id,
        derivative_type="FRAME",
        storage_path=str(frame_path),
        sha256_hash=frame_hash,
        operation_name=extraction_method,
        parameters_json=json.dumps({"frame_number": frame_number, "timestamp_ms": timestamp_ms}),
        software_version=settings.APP_VERSION,
        created_by=user_id,
    )
    db.add(frame_deriv)
    db.flush()

    ext_frame = ExtractedFrame(
        id=frame_id,
        evidence_id=ev.id,
        video_job_id=video_job_id,
        case_id=ev.case_id,
        derivative_id=frame_deriv.id,
        frame_number=frame_number,
        timestamp_ms=timestamp_ms,
        extraction_method=extraction_method,
        storage_path=str(frame_path),
        sha256_hash=frame_hash,
    )
    db.add(ext_frame)
    db.flush()

    faces = face_engine.detect_faces(frame_bgr)
    detected_count = 0
    for f in faces:
        bbox = (f.x, f.y, f.w, f.h)
        quality = assess_image_quality(frame_bgr, bbox)
        det = FaceDetection(
            frame_id=ext_frame.id,
            evidence_id=ev.id,
            bbox_x=f.x,
            bbox_y=f.y,
            bbox_w=f.w,
            bbox_h=f.h,
            confidence=f.confidence,
            landmarks_json=json.dumps(f.landmarks) if f.landmarks else None,
            quality_metrics_json=json.dumps(quality),
        )
        db.add(det)
        db.flush()

        crop = face_engine.crop_face(frame_bgr, bbox)
        obs_id = str(uuid.uuid4())
        crop_path = crops_dir / f"{obs_id}.png"
        cv2.imwrite(str(crop_path), crop)
        crop_hash = compute_sha256_file(crop_path)

        crop_deriv = EvidenceDerivative(
            parent_evidence_id=ev.id,
            parent_derivative_id=frame_deriv.id,
            case_id=ev.case_id,
            derivative_type="FACE_CROP",
            storage_path=str(crop_path),
            sha256_hash=crop_hash,
            operation_name="FACE_CROP",
            parameters_json=json.dumps({"bbox": bbox, "confidence": f.confidence}),
            software_version=settings.APP_VERSION,
            created_by=user_id,
        )
        db.add(crop_deriv)
        db.flush()

        # Simple spatial IoU tracking across consecutive sampled frames
        assigned_track: Optional[FaceTrack] = None
        if active_tracks is not None:
            best_iou = 0.0
            best_idx = -1
            for idx, (trk, last_box, last_ts) in enumerate(active_tracks):
                if abs(timestamp_ms - last_ts) > 5000:
                    continue
                iou_val = _iou(bbox, last_box)
                if iou_val > 0.25 and iou_val > best_iou:
                    best_iou = iou_val
                    best_idx = idx
            if best_idx >= 0:
                assigned_track = active_tracks[best_idx][0]
                assigned_track.last_timestamp_ms = timestamp_ms
                assigned_track.observation_count += 1
                active_tracks[best_idx] = (assigned_track, bbox, timestamp_ms)
            else:
                trk_num = len(active_tracks) + 1
                assigned_track = FaceTrack(
                    evidence_id=ev.id,
                    case_id=ev.case_id,
                    track_label=f"TRK-{trk_num:03d}",
                    first_timestamp_ms=timestamp_ms,
                    last_timestamp_ms=timestamp_ms,
                    observation_count=1,
                )
                db.add(assigned_track)
                db.flush()
                active_tracks.append((assigned_track, bbox, timestamp_ms))

        obs = FacialObservation(
            id=obs_id,
            case_id=ev.case_id,
            evidence_id=ev.id,
            frame_id=ext_frame.id,
            detection_id=det.id,
            track_id=assigned_track.id if assigned_track else None,
            derivative_id=crop_deriv.id,
            crop_path=str(crop_path),
            sha256_hash=crop_hash,
            quality_score=float(quality["suitability_score"]),
            quality_metrics_json=json.dumps(quality),
            review_status="UNREVIEWED",
        )
        db.add(obs)
        detected_count += 1

    return ext_frame, detected_count


def _run_video_job(job_id: str) -> None:
    db: Session = SessionLocal()
    cancel_ev = _video_cancel_events.get(job_id) or threading.Event()
    try:
        job = db.query(VideoProcessingJob).filter(VideoProcessingJob.id == job_id).first()
        if not job:
            return
        ev = db.query(EvidenceFile).filter(EvidenceFile.id == job.evidence_id).first()
        if not ev:
            job.status = "FAILED"
            job.error_message = "Evidence file not found"
            db.commit()
            return

        job.status = "RUNNING"
        job.started_at = utc_now()
        ev.processing_status = "PROCESSING"
        db.commit()

        cfg = json.loads(job.config_json or "{}")
        interval_sec = float(cfg.get("interval_seconds", 1.0))
        start_ms = int(cfg.get("start_ms", 0))
        end_ms = cfg.get("end_ms")
        max_frames = min(int(cfg.get("max_frames", 120)), settings.VIDEO_MAX_EXTRACTED_FRAMES)
        scene_threshold = float(cfg.get("scene_threshold", 28.0))

        cap = cv2.VideoCapture(ev.storage_path)
        if not cap.isOpened():
            job.status = "FAILED"
            job.error_message = "Unable to open video stream"
            ev.processing_status = "FAILED"
            job.completed_at = utc_now()
            db.commit()
            return

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        if fps <= 0:
            fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        step_frames = max(1, int(round(fps * interval_sec)))

        if start_ms > 0:
            cap.set(cv2.CAP_PROP_POS_MSEC, start_ms)

        active_tracks: List[Tuple[FaceTrack, Tuple[int, int, int, int], int]] = []
        prev_gray = None
        frame_idx = int(cap.get(cv2.CAP_PROP_POS_FRAMES) or 0)

        while job.frames_extracted < max_frames:
            if cancel_ev.is_set():
                job.status = "CANCELLED"
                ev.processing_status = "IDLE"
                job.completed_at = utc_now()
                db.commit()
                cap.release()
                return

            ok, frame = cap.read()
            if not ok:
                break

            ts_ms = int(cap.get(cv2.CAP_PROP_POS_MSEC) or (frame_idx / fps * 1000))
            if end_ms is not None and ts_ms > int(end_ms):
                break

            should_extract = False
            if job.mode == "SCENE":
                gray = cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY)
                if prev_gray is None or float(np.mean(cv2.absdiff(gray, prev_gray))) >= scene_threshold:
                    should_extract = True
                    prev_gray = gray
            else:
                if frame_idx % step_frames == 0:
                    should_extract = True

            if should_extract:
                _, det_cnt = process_frame_and_detect_faces(
                    db,
                    ev=ev,
                    frame_bgr=frame,
                    frame_number=frame_idx,
                    timestamp_ms=ts_ms,
                    extraction_method=job.mode,
                    video_job_id=job.id,
                    user_id=job.created_by,
                    active_tracks=active_tracks,
                )
                job.frames_extracted += 1
                job.faces_detected += det_cnt
                if total_frames > 0:
                    job.progress_percent = round(min(99.0, (frame_idx / total_frames) * 100.0), 1)
                db.commit()

            frame_idx += 1

        cap.release()
        job.progress_percent = 100.0
        job.status = "COMPLETED"
        job.completed_at = utc_now()
        ev.processing_status = "COMPLETED"
        db.commit()
    except Exception as exc:
        db.rollback()
        job = db.query(VideoProcessingJob).filter(VideoProcessingJob.id == job_id).first()
        if job:
            job.status = "FAILED"
            job.error_message = str(exc)
            job.completed_at = utc_now()
            db.commit()
    finally:
        db.close()

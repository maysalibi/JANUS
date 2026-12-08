from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EvidenceFile(Base):
    __tablename__ = "evidence_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evidence_ref: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(
        ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    media_type: Mapped[str] = mapped_column(String(16), nullable=False)  # VIDEO, IMAGE
    mime_type: Mapped[Optional[str]] = mapped_column(String(128))
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    width: Mapped[Optional[int]] = mapped_column(Integer)
    height: Mapped[Optional[int]] = mapped_column(Integer)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float)
    fps: Mapped[Optional[float]] = mapped_column(Float)
    codec: Mapped[Optional[str]] = mapped_column(String(64))
    source_description: Mapped[Optional[str]] = mapped_column(Text)
    camera_identifier: Mapped[Optional[str]] = mapped_column(String(128))
    recording_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    recording_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    acquisition_info: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="READY", nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), default="IDLE", nullable=False)
    uploaded_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class EvidenceDerivative(Base):
    __tablename__ = "evidence_derivatives"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    parent_evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_derivative_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("evidence_derivatives.id")
    )
    case_id: Mapped[str] = mapped_column(
        ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    derivative_type: Mapped[str] = mapped_column(String(32), nullable=False)  # FRAME, FACE_CROP, ENHANCED
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    operation_name: Mapped[Optional[str]] = mapped_column(String(128))
    parameters_json: Mapped[Optional[str]] = mapped_column(Text)
    software_version: Mapped[Optional[str]] = mapped_column(String(64))
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class VideoProcessingJob(Base):
    __tablename__ = "video_processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(
        ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode: Mapped[str] = mapped_column(String(32), nullable=False)  # INTERVAL, RANGE, SCENE, MANUAL
    config_json: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    progress_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    frames_extracted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    faces_detected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class ExtractedFrame(Base):
    __tablename__ = "extracted_frames"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    video_job_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("video_processing_jobs.id", ondelete="SET NULL")
    )
    case_id: Mapped[str] = mapped_column(
        ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    derivative_id: Mapped[Optional[str]] = mapped_column(ForeignKey("evidence_derivatives.id"))
    frame_number: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class FaceTrack(Base):
    __tablename__ = "face_tracks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(
        ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    track_label: Mapped[str] = mapped_column(String(64), nullable=False)
    first_timestamp_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_timestamp_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    observation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class FaceDetection(Base):
    __tablename__ = "face_detections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    frame_id: Mapped[str] = mapped_column(
        ForeignKey("extracted_frames.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bbox_x: Mapped[int] = mapped_column(Integer, nullable=False)
    bbox_y: Mapped[int] = mapped_column(Integer, nullable=False)
    bbox_w: Mapped[int] = mapped_column(Integer, nullable=False)
    bbox_h: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    landmarks_json: Mapped[Optional[str]] = mapped_column(Text)
    quality_metrics_json: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class FacialObservation(Base):
    __tablename__ = "facial_observations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(
        ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    frame_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("extracted_frames.id", ondelete="SET NULL")
    )
    detection_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("face_detections.id", ondelete="SET NULL")
    )
    track_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("face_tracks.id", ondelete="SET NULL"), index=True
    )
    derivative_id: Mapped[Optional[str]] = mapped_column(ForeignKey("evidence_derivatives.id"))
    crop_path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    quality_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    quality_metrics_json: Mapped[Optional[str]] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(
        String(32), default="UNREVIEWED", nullable=False, index=True
    )
    reviewed_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class ImageEnhancementJob(Base):
    __tablename__ = "image_enhancement_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(
        ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_observation_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("facial_observations.id", ondelete="SET NULL")
    )
    source_derivative_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("evidence_derivatives.id", ondelete="SET NULL")
    )
    output_derivative_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("evidence_derivatives.id", ondelete="SET NULL")
    )
    operations_json: Mapped[str] = mapped_column(Text, nullable=False)
    quality_before_json: Mapped[Optional[str]] = mapped_column(Text)
    quality_after_json: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="COMPLETED", nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

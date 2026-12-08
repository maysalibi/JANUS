from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RecognitionSearch(Base):
    __tablename__ = "recognition_searches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    search_ref: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(
        ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # OBSERVATION, DERIVATIVE, EVIDENCE
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_image_path: Mapped[str] = mapped_column(String(512), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    used_enhanced_derivative: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    preprocessing_version: Mapped[str] = mapped_column(String(64), nullable=False)
    similarity_metric: Mapped[str] = mapped_column(String(32), default="COSINE", nullable=False)
    threshold_used: Mapped[float] = mapped_column(Float, nullable=False)
    top_k: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    index_version: Mapped[Optional[str]] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(64), default="PENDING", nullable=False, index=True)
    quality_warning: Mapped[Optional[str]] = mapped_column(Text)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    initiated_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    candidates: Mapped[List["RecognitionCandidate"]] = relationship(
        back_populates="search", cascade="all, delete-orphan"
    )
    reviews: Mapped[List["ExpertReview"]] = relationship(
        back_populates="search", cascade="all, delete-orphan"
    )


class RecognitionCandidate(Base):
    __tablename__ = "recognition_candidates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    search_id: Mapped[str] = mapped_column(
        ForeignKey("recognition_searches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    person_id: Mapped[str] = mapped_column(
        ForeignKey("registered_persons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    person_image_id: Mapped[Optional[str]] = mapped_column(ForeignKey("person_images.id"))
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    quality_warnings_json: Mapped[Optional[str]] = mapped_column(Text)
    person_status_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

    search: Mapped["RecognitionSearch"] = relationship(back_populates="candidates")


class ExpertReview(Base):
    __tablename__ = "expert_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    search_id: Mapped[str] = mapped_column(
        ForeignKey("recognition_searches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(
        ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    selected_candidate_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("recognition_candidates.id", ondelete="SET NULL")
    )
    decision: Mapped[str] = mapped_column(String(64), nullable=False)
    observations: Mapped[str] = mapped_column(Text, nullable=False)
    image_quality_limitations: Mapped[Optional[str]] = mapped_column(Text)
    technical_limitations: Mapped[Optional[str]] = mapped_column(Text)
    supporting_evidence_refs_json: Mapped[Optional[str]] = mapped_column(Text)
    reviewed_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    expert_name_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

    search: Mapped["RecognitionSearch"] = relationship(back_populates="reviews")

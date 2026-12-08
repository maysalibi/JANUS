from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import List, Optional

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RegisteredPerson(Base):
    __tablename__ = "registered_persons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    internal_ref: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    national_id_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    national_id_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    national_id_masked: Mapped[str] = mapped_column(String(64), nullable=False)
    first_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    family_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    father_name_encrypted: Mapped[Optional[str]] = mapped_column(Text)
    mother_name_encrypted: Mapped[Optional[str]] = mapped_column(Text)
    address_encrypted: Mapped[Optional[str]] = mapped_column(Text)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True)
    biometric_status: Mapped[str] = mapped_column(
        String(32), default="PENDING", nullable=False, index=True
    )
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now
    )

    images: Mapped[List["PersonImage"]] = relationship(
        back_populates="person", cascade="all, delete-orphan"
    )
    embeddings: Mapped[List["BiometricEmbeddingMetadata"]] = relationship(
        back_populates="person", cascade="all, delete-orphan"
    )


class PersonImage(Base):
    __tablename__ = "person_images"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    person_id: Mapped[str] = mapped_column(
        ForeignKey("registered_persons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_encrypted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    width: Mapped[Optional[int]] = mapped_column(Integer)
    height: Mapped[Optional[int]] = mapped_column(Integer)
    quality_score: Mapped[Optional[float]] = mapped_column(Float)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))

    person: Mapped["RegisteredPerson"] = relationship(back_populates="images")


class BiometricEmbeddingMetadata(Base):
    __tablename__ = "biometric_embeddings_metadata"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    person_id: Mapped[str] = mapped_column(
        ForeignKey("registered_persons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    person_image_id: Mapped[str] = mapped_column(
        ForeignKey("person_images.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_dim: Mapped[int] = mapped_column(Integer, nullable=False)
    vector_index_id: Mapped[Optional[int]] = mapped_column(Integer, index=True)
    embedding_path: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="INDEXED", nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

    person: Mapped["RegisteredPerson"] = relationship(back_populates="embeddings")


class BiometricIndexVersion(Base):
    __tablename__ = "biometric_index_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    version_tag: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    index_type: Mapped[str] = mapped_column(String(64), nullable=False)
    total_vectors: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    index_file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mapping_file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class ImportJob(Base):
    __tablename__ = "import_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)  # CSV, EXCEL, DIRECTORY
    source_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mapping_config_json: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    total_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    batch_size: Mapped[int] = mapped_column(Integer, default=250, nullable=False)
    checkpoint_offset: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    error_summary: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class ImportJobRecord(Base):
    __tablename__ = "import_job_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    import_job_id: Mapped[str] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    external_ref: Mapped[Optional[str]] = mapped_column(String(128))
    person_id: Mapped[Optional[str]] = mapped_column(ForeignKey("registered_persons.id"))
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # SUCCESS, FAILED, SKIPPED
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

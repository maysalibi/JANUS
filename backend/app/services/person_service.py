from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.computer_vision.face_engine import assess_image_quality, face_engine
from app.core.config import settings
from app.core.security import (
    compute_sha256_bytes,
    decrypt_bytes,
    encrypt_bytes,
    encrypt_text,
    hmac_lookup_hash,
    mask_national_id,
)
from app.models.persons import BiometricEmbeddingMetadata, PersonImage, RegisteredPerson
from app.vector_search.index_manager import vector_index


def generate_internal_ref() -> str:
    return f"PER-{uuid.uuid4().hex[:10].upper()}"


def decode_image_bytes(raw_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None or img.size == 0:
        raise ValueError("Invalid or corrupted image file")
    return img


def store_person_image_and_embed(
    db: Session,
    *,
    person: RegisteredPerson,
    raw_bytes: bytes,
    created_by: Optional[str],
    encrypt_at_rest: bool = True,
    add_to_index: bool = True,
) -> Tuple[PersonImage, str]:
    """Validate, encrypt/store photograph, detect face, extract embedding, and index."""
    bgr_img = decode_image_bytes(raw_bytes)
    h, w = bgr_img.shape[:2]
    sha256_hash = compute_sha256_bytes(raw_bytes)

    image_id = str(uuid.uuid4())
    person_dir = settings.PERSON_IMAGES_DIR / person.id
    person_dir.mkdir(parents=True, exist_ok=True)
    ext = ".enc" if encrypt_at_rest else ".png"
    target_path = person_dir / f"{image_id}{ext}"

    if encrypt_at_rest:
        target_path.write_bytes(encrypt_bytes(raw_bytes))
    else:
        target_path.write_bytes(raw_bytes)

    # Mark previous primary images non-primary
    db.query(PersonImage).filter(
        PersonImage.person_id == person.id, PersonImage.is_primary.is_(True)
    ).update({"is_primary": False})

    faces = face_engine.detect_faces(bgr_img)
    if faces:
        best_face = max(faces, key=lambda f: f.w * f.h)
        bbox = (best_face.x, best_face.y, best_face.w, best_face.h)
        face_crop = face_engine.crop_face(bgr_img, bbox)
        quality = assess_image_quality(bgr_img, bbox)
    else:
        face_crop = bgr_img
        quality = assess_image_quality(bgr_img)

    p_img = PersonImage(
        id=image_id,
        person_id=person.id,
        file_path=str(target_path),
        sha256_hash=sha256_hash,
        is_primary=True,
        is_encrypted=encrypt_at_rest,
        width=int(w),
        height=int(h),
        quality_score=float(quality["suitability_score"]),
        created_by=created_by,
    )
    db.add(p_img)
    db.flush()

    try:
        emb = face_engine.extract_embedding(face_crop)
        emb_dir = settings.INDEXES_DIR / "embeddings"
        emb_dir.mkdir(parents=True, exist_ok=True)
        emb_path = emb_dir / f"{person.id}_{image_id}.npy"
        np.save(str(emb_path), emb.vector)

        idx_id = None
        if add_to_index and person.status == "ACTIVE":
            idx_id = vector_index.add_vector(person.id, image_id, emb.vector)

        biometric_status = "INDEXED" if faces else "REQUIRES_REVIEW"
        db.add(
            BiometricEmbeddingMetadata(
                person_id=person.id,
                person_image_id=image_id,
                model_name=emb.model_name,
                model_version=emb.model_version,
                embedding_dim=emb.embedding_dim,
                vector_index_id=idx_id,
                embedding_path=str(emb_path),
                status=biometric_status,
                error_message=None if faces else "No frontal face detected; full image descriptor used",
            )
        )
        person.biometric_status = biometric_status
    except Exception as exc:
        person.biometric_status = "FAILED"
        db.add(
            BiometricEmbeddingMetadata(
                person_id=person.id,
                person_image_id=image_id,
                model_name="unknown",
                model_version="0",
                embedding_dim=512,
                embedding_path="",
                status="FAILED",
                error_message=str(exc),
            )
        )

    db.flush()
    return p_img, person.biometric_status


def load_person_image_bytes(p_img: PersonImage) -> bytes:
    path = Path(p_img.file_path)
    if not path.exists():
        raise FileNotFoundError("Stored person image not found")
    data = path.read_bytes()
    return decrypt_bytes(data) if p_img.is_encrypted else data


def create_registered_person_record(
    db: Session,
    *,
    national_id: str,
    first_name: str,
    family_name: str,
    father_name: Optional[str],
    mother_name: Optional[str],
    address: Optional[str],
    date_of_birth,
    raw_image_bytes: Optional[bytes],
    created_by: Optional[str],
    add_to_index: bool = True,
) -> RegisteredPerson:
    nid_hash = hmac_lookup_hash(national_id)
    existing = db.query(RegisteredPerson).filter(RegisteredPerson.national_id_hash == nid_hash).first()
    if existing:
        raise ValueError(f"Duplicate national identity number (ref {existing.internal_ref})")

    person = RegisteredPerson(
        internal_ref=generate_internal_ref(),
        national_id_encrypted=encrypt_text(national_id.strip()) or "",
        national_id_hash=nid_hash,
        national_id_masked=mask_national_id(national_id),
        first_name=first_name.strip(),
        family_name=family_name.strip(),
        father_name_encrypted=encrypt_text(father_name.strip() if father_name else None),
        mother_name_encrypted=encrypt_text(mother_name.strip() if mother_name else None),
        address_encrypted=encrypt_text(address.strip() if address else None),
        date_of_birth=date_of_birth,
        status="ACTIVE",
        biometric_status="PENDING",
        created_by=created_by,
        updated_by=created_by,
    )
    db.add(person)
    db.flush()

    if raw_image_bytes is not None:
        store_person_image_and_embed(
            db,
            person=person,
            raw_bytes=raw_image_bytes,
            created_by=created_by,
            add_to_index=add_to_index,
        )

    return person

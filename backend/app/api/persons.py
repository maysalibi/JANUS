from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_effective_permissions, require_permission
from app.core.security import (
    decrypt_text,
    encrypt_text,
    hmac_lookup_hash,
    mask_national_id,
    utc_now,
    verify_password,
)
from app.database.session import get_db
from app.models.auth import User
from app.models.persons import PersonImage, RegisteredPerson
from app.schemas.persons import (
    PersonDetail,
    PersonImageInfo,
    PersonListResponse,
    PersonSummary,
    PersonUpdateRequest,
    RevealedIdentityResponse,
    RevealIdentityRequest,
)
from app.services.audit_service import log_audit_event
from app.services.person_service import (
    create_registered_person_record,
    load_person_image_bytes,
    store_person_image_and_embed,
)

router = APIRouter(prefix="/persons", tags=["Registered Persons"])


def _to_summary(person: RegisteredPerson) -> PersonSummary:
    primary_img = next((img for img in person.images if img.is_primary), None)
    return PersonSummary(
        id=person.id,
        internal_ref=person.internal_ref,
        first_name=person.first_name,
        family_name=person.family_name,
        national_id_masked=person.national_id_masked,
        date_of_birth=person.date_of_birth,
        status=person.status,
        biometric_status=person.biometric_status,
        primary_image_id=primary_img.id if primary_img else None,
        created_at=person.created_at,
    )


@router.get("", response_model=PersonListResponse)
def list_persons(
    q: Optional[str] = Query(default=None, max_length=128),
    national_id: Optional[str] = Query(default=None, max_length=64),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    biometric_status: Optional[str] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PersonListResponse:
    query = db.query(RegisteredPerson).options(joinedload(RegisteredPerson.images))

    if status_filter:
        query = query.filter(RegisteredPerson.status == status_filter)
    else:
        query = query.filter(RegisteredPerson.status != "DELETED")

    if biometric_status:
        query = query.filter(RegisteredPerson.biometric_status == biometric_status)

    if q:
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                RegisteredPerson.first_name.ilike(term),
                RegisteredPerson.family_name.ilike(term),
                RegisteredPerson.internal_ref.ilike(term),
            )
        )

    if national_id:
        perms = get_effective_permissions(db, user)
        if "search_by_national_id" not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing permission to search by national ID",
            )
        nid_hash = hmac_lookup_hash(national_id)
        query = query.filter(RegisteredPerson.national_id_hash == nid_hash)

    total = query.count()
    sort_col = {
        "created_at": RegisteredPerson.created_at,
        "first_name": RegisteredPerson.first_name,
        "family_name": RegisteredPerson.family_name,
        "internal_ref": RegisteredPerson.internal_ref,
    }.get(sort_by, RegisteredPerson.created_at)

    order_fn = asc if sort_dir.lower() == "asc" else desc
    items = (
        query.order_by(order_fn(sort_col))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return PersonListResponse(
        items=[_to_summary(p) for p in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=PersonDetail, status_code=status.HTTP_201_CREATED)
async def create_person(
    national_id: str = Form(..., min_length=3, max_length=64),
    first_name: str = Form(..., min_length=1, max_length=128),
    family_name: str = Form(..., min_length=1, max_length=128),
    father_name: Optional[str] = Form(default=None),
    mother_name: Optional[str] = Form(default=None),
    address: Optional[str] = Form(default=None),
    date_of_birth: Optional[date] = Form(default=None),
    photo: UploadFile = File(...),
    user: User = Depends(require_permission("manage_persons")),
    db: Session = Depends(get_db),
) -> PersonDetail:
    raw_bytes = await photo.read()
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded photograph is empty")

    try:
        person = create_registered_person_record(
            db,
            national_id=national_id,
            first_name=first_name,
            family_name=family_name,
            father_name=father_name,
            mother_name=mother_name,
            address=address,
            date_of_birth=date_of_birth,
            raw_image_bytes=raw_bytes,
            created_by=user.id,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))

    log_audit_event(
        db,
        action="REGISTERED_PERSON_CREATED",
        user=user,
        target_entity_type="REGISTERED_PERSON",
        target_entity_id=person.id,
        metadata={"internal_ref": person.internal_ref},
        commit=True,
    )
    db.refresh(person)
    return get_person_detail(person.id, user=user, db=db)


@router.get("/{person_id}", response_model=PersonDetail)
def get_person_detail(
    person_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PersonDetail:
    person = (
        db.query(RegisteredPerson)
        .options(joinedload(RegisteredPerson.images))
        .filter(RegisteredPerson.id == person_id)
        .first()
    )
    if not person:
        raise HTTPException(status_code=404, detail="Registered person not found")

    primary_img = next((img for img in person.images if img.is_primary), None)
    return PersonDetail(
        id=person.id,
        internal_ref=person.internal_ref,
        first_name=person.first_name,
        family_name=person.family_name,
        national_id_masked=person.national_id_masked,
        date_of_birth=person.date_of_birth,
        status=person.status,
        biometric_status=person.biometric_status,
        primary_image_id=primary_img.id if primary_img else None,
        created_at=person.created_at,
        updated_at=person.updated_at,
        images=[
            PersonImageInfo(
                id=img.id,
                sha256_hash=img.sha256_hash,
                is_primary=img.is_primary,
                width=img.width,
                height=img.height,
                quality_score=img.quality_score,
                imported_at=img.imported_at,
            )
            for img in sorted(person.images, key=lambda x: x.imported_at, reverse=True)
        ],
    )


@router.post("/{person_id}/reveal", response_model=RevealedIdentityResponse)
def reveal_protected_identity(
    person_id: str,
    payload: RevealIdentityRequest,
    user: User = Depends(require_permission("reveal_sensitive_identity")),
    db: Session = Depends(get_db),
) -> RevealedIdentityResponse:
    if not verify_password(payload.password, user.password_hash):
        log_audit_event(
            db,
            action="PROTECTED_IDENTITY_REVEAL_FAILED",
            user=user,
            target_entity_type="REGISTERED_PERSON",
            target_entity_id=person_id,
            outcome="DENIED",
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password re-verification failed.",
        )

    person = db.query(RegisteredPerson).filter(RegisteredPerson.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Registered person not found")

    log_audit_event(
        db,
        action="PROTECTED_IDENTITY_REVEALED",
        user=user,
        target_entity_type="REGISTERED_PERSON",
        target_entity_id=person.id,
        metadata={"internal_ref": person.internal_ref, "reason": payload.reason},
        commit=True,
    )

    return RevealedIdentityResponse(
        person_id=person.id,
        internal_ref=person.internal_ref,
        national_id=decrypt_text(person.national_id_encrypted),
        father_name=decrypt_text(person.father_name_encrypted),
        mother_name=decrypt_text(person.mother_name_encrypted),
        address=decrypt_text(person.address_encrypted),
        revealed_at=utc_now(),
    )


@router.put("/{person_id}", response_model=PersonDetail)
def update_person(
    person_id: str,
    payload: PersonUpdateRequest,
    user: User = Depends(require_permission("manage_persons")),
    db: Session = Depends(get_db),
) -> PersonDetail:
    person = db.query(RegisteredPerson).filter(RegisteredPerson.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Registered person not found")

    if payload.first_name is not None:
        person.first_name = payload.first_name.strip()
    if payload.family_name is not None:
        person.family_name = payload.family_name.strip()
    if payload.date_of_birth is not None:
        person.date_of_birth = payload.date_of_birth
    if payload.father_name is not None:
        person.father_name_encrypted = encrypt_text(payload.father_name.strip())
    if payload.mother_name is not None:
        person.mother_name_encrypted = encrypt_text(payload.mother_name.strip())
    if payload.address is not None:
        person.address_encrypted = encrypt_text(payload.address.strip())
    if payload.national_id is not None:
        new_hash = hmac_lookup_hash(payload.national_id)
        clash = (
            db.query(RegisteredPerson)
            .filter(RegisteredPerson.national_id_hash == new_hash, RegisteredPerson.id != person.id)
            .first()
        )
        if clash:
            raise HTTPException(status_code=400, detail="National ID already assigned to another record")
        person.national_id_encrypted = encrypt_text(payload.national_id.strip()) or ""
        person.national_id_hash = new_hash
        person.national_id_masked = mask_national_id(payload.national_id)

    person.updated_by = user.id
    log_audit_event(
        db,
        action="REGISTERED_PERSON_UPDATED",
        user=user,
        target_entity_type="REGISTERED_PERSON",
        target_entity_id=person.id,
        commit=True,
    )
    return get_person_detail(person.id, user=user, db=db)


@router.post("/{person_id}/image", response_model=PersonDetail)
async def replace_person_image(
    person_id: str,
    photo: UploadFile = File(...),
    user: User = Depends(require_permission("manage_persons")),
    db: Session = Depends(get_db),
) -> PersonDetail:
    person = db.query(RegisteredPerson).filter(RegisteredPerson.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Registered person not found")
    raw_bytes = await photo.read()
    try:
        store_person_image_and_embed(
            db, person=person, raw_bytes=raw_bytes, created_by=user.id
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))

    log_audit_event(
        db,
        action="REGISTERED_PERSON_IMAGE_REPLACED",
        user=user,
        target_entity_type="REGISTERED_PERSON",
        target_entity_id=person.id,
        commit=True,
    )
    return get_person_detail(person.id, user=user, db=db)


@router.post("/{person_id}/deactivate", response_model=PersonDetail)
def deactivate_person(
    person_id: str,
    user: User = Depends(require_permission("manage_persons")),
    db: Session = Depends(get_db),
) -> PersonDetail:
    person = db.query(RegisteredPerson).filter(RegisteredPerson.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Registered person not found")
    person.status = "INACTIVE"
    person.updated_by = user.id
    log_audit_event(
        db,
        action="REGISTERED_PERSON_DEACTIVATED",
        user=user,
        target_entity_type="REGISTERED_PERSON",
        target_entity_id=person.id,
        commit=True,
    )
    return get_person_detail(person.id, user=user, db=db)


@router.get("/{person_id}/photo")
def get_person_photo(
    person_id: str,
    image_id: Optional[str] = None,
    token: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(PersonImage).filter(PersonImage.person_id == person_id)
    if image_id:
        p_img = q.filter(PersonImage.id == image_id).first()
    else:
        p_img = q.order_by(desc(PersonImage.is_primary), desc(PersonImage.imported_at)).first()
    if not p_img:
        raise HTTPException(status_code=404, detail="Photograph not found")
    try:
        data = load_person_image_bytes(p_img)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Stored photograph file missing")
    return Response(content=data, media_type="image/jpeg")

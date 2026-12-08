from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class PersonSummary(BaseModel):
    id: str
    internal_ref: str
    first_name: str
    family_name: str
    national_id_masked: str
    date_of_birth: Optional[date] = None
    status: str
    biometric_status: str
    primary_image_id: Optional[str] = None
    created_at: datetime


class PersonListResponse(BaseModel):
    items: List[PersonSummary]
    total: int
    page: int
    page_size: int


class PersonImageInfo(BaseModel):
    id: str
    sha256_hash: str
    is_primary: bool
    width: Optional[int] = None
    height: Optional[int] = None
    quality_score: Optional[float] = None
    imported_at: datetime


class PersonDetail(PersonSummary):
    updated_at: datetime
    images: List[PersonImageInfo] = []


class PersonUpdateRequest(BaseModel):
    first_name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    family_name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    national_id: Optional[str] = Field(default=None, min_length=3, max_length=64)
    father_name: Optional[str] = Field(default=None, max_length=128)
    mother_name: Optional[str] = Field(default=None, max_length=128)
    address: Optional[str] = Field(default=None, max_length=512)
    date_of_birth: Optional[date] = None


class RevealIdentityRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    reason: Optional[str] = Field(default="investigation_verification", max_length=255)


class RevealedIdentityResponse(BaseModel):
    person_id: str
    internal_ref: str
    national_id: Optional[str] = None
    father_name: Optional[str] = None
    mother_name: Optional[str] = None
    address: Optional[str] = None
    revealed_at: datetime

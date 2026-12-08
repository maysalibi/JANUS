from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class BootstrapStatusResponse(BaseModel):
    needs_bootstrap: bool


class BootstrapRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    email: str = Field(min_length=5, max_length=128, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field(min_length=2, max_length=128)
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=2, max_length=128)
    password: str = Field(min_length=1, max_length=128)


class UserProfile(BaseModel):
    id: str
    username: str
    email: str
    full_name: str
    badge_number: Optional[str] = None
    department: Optional[str] = None
    role: str
    is_active: bool
    must_change_password: bool
    preferred_locale: str
    permissions: List[str]
    last_login_at: Optional[datetime] = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserProfile


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class ReverifyPasswordRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    reason: Optional[str] = Field(default="protected_identity_reveal", max_length=128)


class ReverifyPasswordResponse(BaseModel):
    verified: bool
    verified_at: datetime

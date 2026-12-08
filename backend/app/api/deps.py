from __future__ import annotations

from datetime import timezone
from typing import Set

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from app.core.security import decode_access_token, utc_now
from app.database.session import get_db
from app.models.auth import Role, RolePermission, User, UserPermission, UserSession
from app.services.audit_service import log_audit_event

bearer_scheme = HTTPBearer(auto_error=False)


def get_effective_permissions(db: Session, user: User) -> Set[str]:
    role_perms = (
        db.query(RolePermission)
        .options(joinedload(RolePermission.permission))
        .filter(RolePermission.role_id == user.role_id)
        .all()
    )
    perms: Set[str] = {rp.permission.code for rp in role_perms if rp.permission}

    user_overrides = (
        db.query(UserPermission)
        .options(joinedload(UserPermission.permission))
        .filter(UserPermission.user_id == user.id)
        .all()
    )
    for uo in user_overrides:
        if not uo.permission:
            continue
        if uo.granted:
            perms.add(uo.permission.code)
        else:
            perms.discard(uo.permission.code)
    return perms


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required",
        )

    token = credentials.credentials
    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    jti = payload.get("jti")
    user_id = payload.get("sub")

    session = (
        db.query(UserSession)
        .filter(UserSession.token_jti == jti, UserSession.user_id == user_id)
        .first()
    )
    if not session or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked or does not exist.",
        )

    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= utc_now():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired.",
        )

    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == user_id)
        .first()
    )
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or unavailable.",
        )

    request.state.session_jti = jti
    return user


def require_permission(permission_code: str):
    def _dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        perms = get_effective_permissions(db, user)
        if permission_code not in perms:
            log_audit_event(
                db,
                action="PERMISSION_DENIED",
                user=user,
                target_entity_type="PERMISSION",
                target_entity_id=permission_code,
                outcome="DENIED",
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission_code}",
            )
        return user

    return _dependency


def require_role(role_name: str):
    def _dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if not user.role or user.role.name != role_name:
            log_audit_event(
                db,
                action="ROLE_DENIED",
                user=user,
                target_entity_type="ROLE",
                target_entity_id=role_name,
                outcome="DENIED",
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires {role_name} role",
            )
        return user

    return _dependency

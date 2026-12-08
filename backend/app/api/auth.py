from __future__ import annotations

from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_effective_permissions
from app.core.config import settings
from app.core.security import (
    create_access_token,
    hash_password,
    needs_rehash,
    utc_now,
    verify_password,
)
from app.database.session import get_db
from app.models.auth import Role, User, UserSession
from app.schemas.auth import (
    BootstrapRequest,
    BootstrapStatusResponse,
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    ReverifyPasswordRequest,
    ReverifyPasswordResponse,
    UserProfile,
)
from app.services.audit_service import log_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _build_user_profile(db: Session, user: User) -> UserProfile:
    perms = sorted(get_effective_permissions(db, user))
    return UserProfile(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        badge_number=user.badge_number,
        department=user.department,
        role=user.role.name if user.role else "EXPERT",
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        preferred_locale=user.preferred_locale,
        permissions=perms,
        last_login_at=user.last_login_at,
    )


@router.get("/bootstrap-status", response_model=BootstrapStatusResponse)
def get_bootstrap_status(db: Session = Depends(get_db)) -> BootstrapStatusResponse:
    user_count = db.query(User).count()
    return BootstrapStatusResponse(needs_bootstrap=user_count == 0)


@router.post("/bootstrap", response_model=UserProfile, status_code=status.HTTP_201_CREATED)
def bootstrap_initial_admin(
    payload: BootstrapRequest,
    db: Session = Depends(get_db),
) -> UserProfile:
    if db.query(User).count() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="System is already initialized.",
        )

    admin_role = db.query(Role).filter(Role.name == "ADMIN").first()
    if not admin_role:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="System roles are not initialized.",
        )

    admin = User(
        username=payload.username.strip(),
        email=payload.email.lower().strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=admin_role.id,
        is_active=True,
        must_change_password=False,
    )
    db.add(admin)
    db.flush()

    log_audit_event(
        db,
        action="SYSTEM_BOOTSTRAP_ADMIN",
        user=admin,
        user_name_snapshot=admin.full_name,
        role_snapshot="ADMIN",
        target_entity_type="USER",
        target_entity_id=admin.id,
        outcome="SUCCESS",
        commit=True,
    )
    db.refresh(admin)
    return _build_user_profile(db, admin)


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> LoginResponse:
    identifier = payload.identifier.strip()
    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(or_(User.username == identifier, User.email == identifier.lower()))
        .first()
    )

    if not user:
        log_audit_event(
            db,
            action="LOGIN_FAILED",
            user_name_snapshot=identifier,
            role_snapshot="UNKNOWN",
            target_entity_type="AUTH",
            outcome="FAILURE",
            metadata={"reason": "user_not_found"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    now = utc_now()
    if user.locked_until:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            log_audit_event(
                db,
                action="LOGIN_BLOCKED_LOCKED",
                user=user,
                target_entity_type="USER",
                target_entity_id=user.id,
                outcome="DENIED",
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="Account temporarily locked due to repeated failed login attempts.",
            )

    if not user.is_active:
        log_audit_event(
            db,
            action="LOGIN_BLOCKED_INACTIVE",
            user=user,
            target_entity_type="USER",
            target_entity_id=user.id,
            outcome="DENIED",
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=settings.LOCKOUT_MINUTES)
        log_audit_event(
            db,
            action="LOGIN_FAILED",
            user=user,
            target_entity_type="USER",
            target_entity_id=user.id,
            outcome="FAILURE",
            metadata={"failed_attempts": user.failed_login_attempts},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    # Successful login
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now

    role_name = user.role.name if user.role else "EXPERT"
    token, jti, expires_at = create_access_token(subject=user.id, role=role_name)

    session = UserSession(
        user_id=user.id,
        token_jti=jti,
        expires_at=expires_at,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent", "")[:255],
    )
    db.add(session)

    log_audit_event(
        db,
        action="LOGIN_SUCCESS",
        user=user,
        target_entity_type="USER_SESSION",
        target_entity_id=jti,
        outcome="SUCCESS",
        commit=True,
    )

    return LoginResponse(
        access_token=token,
        expires_at=expires_at,
        user=_build_user_profile(db, user),
    )


@router.post("/logout")
def logout(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    jti = getattr(request.state, "session_jti", None)
    if jti:
        session = db.query(UserSession).filter(UserSession.token_jti == jti).first()
        if session and session.revoked_at is None:
            session.revoked_at = utc_now()

    log_audit_event(
        db,
        action="LOGOUT",
        user=user,
        target_entity_type="USER_SESSION",
        target_entity_id=jti,
        outcome="SUCCESS",
        commit=True,
    )
    return {"status": "logged_out"}


@router.get("/me", response_model=UserProfile)
def get_me(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfile:
    return _build_user_profile(db, user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        log_audit_event(
            db,
            action="PASSWORD_CHANGE_FAILED",
            user=user,
            target_entity_type="USER",
            target_entity_id=user.id,
            outcome="FAILURE",
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False

    log_audit_event(
        db,
        action="PASSWORD_CHANGED",
        user=user,
        target_entity_type="USER",
        target_entity_id=user.id,
        outcome="SUCCESS",
        commit=True,
    )
    return {"status": "password_updated"}


@router.post("/reverify", response_model=ReverifyPasswordResponse)
def reverify_password(
    payload: ReverifyPasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReverifyPasswordResponse:
    if not verify_password(payload.password, user.password_hash):
        log_audit_event(
            db,
            action="PASSWORD_REVERIFY_FAILED",
            user=user,
            target_entity_type="AUTH",
            outcome="FAILURE",
            metadata={"reason": payload.reason},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password verification failed.",
        )

    now = utc_now()
    log_audit_event(
        db,
        action="PASSWORD_REVERIFY_SUCCESS",
        user=user,
        target_entity_type="AUTH",
        outcome="SUCCESS",
        metadata={"reason": payload.reason},
        commit=True,
    )
    return ReverifyPasswordResponse(verified=True, verified_at=now)

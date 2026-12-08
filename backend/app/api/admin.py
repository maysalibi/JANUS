from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_permission
from app.core.config import settings
from app.core.security import compute_sha256_file, hash_password, utc_now
from app.database.session import get_db
from app.models.auth import Permission, Role, User, UserPermission
from app.models.cases import CaseAssignment, CaseWorkSession, InvestigationCase
from app.models.recognition import RecognitionSearch
from app.models.system import ApplicationSetting, AuditLog
from app.services.audit_service import log_audit_event

router = APIRouter(prefix="/admin", tags=["Administration, Experts & Audit"])


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    email: str = Field(min_length=5, max_length=128, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field(min_length=2, max_length=128)
    badge_number: Optional[str] = None
    department: Optional[str] = None
    role: str = Field(default="EXPERT", pattern="^(ADMIN|EXPERT)$")
    password: str = Field(min_length=10, max_length=128)
    grant_reveal_identity: Optional[bool] = None


class UpdateUserRequest(BaseModel):
    full_name: Optional[str] = None
    badge_number: Optional[str] = None
    department: Optional[str] = None
    is_active: Optional[bool] = None
    role: Optional[str] = Field(default=None, pattern="^(ADMIN|EXPERT)$")
    new_password: Optional[str] = Field(default=None, min_length=10, max_length=128)
    grant_reveal_identity: Optional[bool] = None


class UpdateSettingsRequest(BaseModel):
    settings: Dict[str, Any]


@router.get("/users")
def list_users(
    user: User = Depends(require_permission("manage_experts")),
    db: Session = Depends(get_db),
):
    users = db.query(User).options(joinedload(User.role)).order_by(User.full_name).all()
    out = []
    for u in users:
        assigned_cases = (
            db.query(CaseAssignment)
            .filter(CaseAssignment.user_id == u.id, CaseAssignment.is_active.is_(True))
            .count()
        )
        searches_count = (
            db.query(RecognitionSearch).filter(RecognitionSearch.initiated_by == u.id).count()
        )
        session_sec = (
            db.query(func.coalesce(func.sum(CaseWorkSession.duration_seconds), 0))
            .filter(CaseWorkSession.user_id == u.id)
            .scalar()
        )
        out.append(
            {
                "id": u.id,
                "username": u.username,
                "email": u.email,
                "full_name": u.full_name,
                "badge_number": u.badge_number,
                "department": u.department,
                "role": u.role.name if u.role else "EXPERT",
                "is_active": u.is_active,
                "last_login_at": u.last_login_at,
                "assigned_cases": assigned_cases,
                "searches_count": searches_count,
                "recorded_session_seconds": int(session_sec or 0),
                "created_at": u.created_at,
            }
        )
    return out


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    admin: User = Depends(require_permission("manage_experts")),
    db: Session = Depends(get_db),
):
    if db.query(User).filter((User.username == payload.username) | (User.email == payload.email.lower())).first():
        raise HTTPException(status_code=400, detail="Username or email already exists")

    role = db.query(Role).filter(Role.name == payload.role).first()
    if not role:
        raise HTTPException(status_code=500, detail="Role not configured")

    new_user = User(
        username=payload.username.strip(),
        email=payload.email.lower().strip(),
        full_name=payload.full_name.strip(),
        badge_number=payload.badge_number,
        department=payload.department,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
        must_change_password=False,
    )
    db.add(new_user)
    db.flush()

    if payload.grant_reveal_identity is not None:
        perm = db.query(Permission).filter(Permission.code == "reveal_sensitive_identity").first()
        if perm:
            db.add(
                UserPermission(
                    user_id=new_user.id,
                    permission_id=perm.id,
                    granted=payload.grant_reveal_identity,
                )
            )

    log_audit_event(
        db,
        action="EXPERT_ACCOUNT_CREATED",
        user=admin,
        target_entity_type="USER",
        target_entity_id=new_user.id,
        metadata={"username": new_user.username, "role": payload.role},
        commit=True,
    )
    return {"id": new_user.id, "username": new_user.username, "role": payload.role}


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    admin: User = Depends(require_permission("manage_experts")),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if payload.full_name is not None:
        target.full_name = payload.full_name.strip()
    if payload.badge_number is not None:
        target.badge_number = payload.badge_number
    if payload.department is not None:
        target.department = payload.department
    if payload.is_active is not None:
        target.is_active = payload.is_active
    if payload.role is not None:
        role = db.query(Role).filter(Role.name == payload.role).first()
        if role:
            target.role_id = role.id
    if payload.new_password is not None:
        target.password_hash = hash_password(payload.new_password)
        target.must_change_password = True
    if payload.grant_reveal_identity is not None:
        perm = db.query(Permission).filter(Permission.code == "reveal_sensitive_identity").first()
        if perm:
            ov = (
                db.query(UserPermission)
                .filter(UserPermission.user_id == target.id, UserPermission.permission_id == perm.id)
                .first()
            )
            if ov:
                ov.granted = payload.grant_reveal_identity
            else:
                db.add(
                    UserPermission(
                        user_id=target.id,
                        permission_id=perm.id,
                        granted=payload.grant_reveal_identity,
                    )
                )

    log_audit_event(
        db,
        action="EXPERT_ACCOUNT_UPDATED",
        user=admin,
        target_entity_type="USER",
        target_entity_id=target.id,
        metadata={"is_active": target.is_active, "password_reset": bool(payload.new_password)},
        commit=True,
    )
    return {"id": target.id, "is_active": target.is_active}


@router.get("/audit-logs")
def list_audit_logs(
    action: Optional[str] = Query(default=None),
    outcome: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: User = Depends(require_permission("view_audit_logs")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    if outcome:
        q = q.filter(AuditLog.outcome == outcome)
    total = q.count()
    items = (
        q.order_by(desc(AuditLog.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": a.id,
                "user_id": a.user_id,
                "user_name": a.user_name_snapshot,
                "role": a.role_snapshot,
                "action": a.action,
                "target_entity_type": a.target_entity_type,
                "target_entity_id": a.target_entity_id,
                "outcome": a.outcome,
                "metadata": json.loads(a.metadata_json) if a.metadata_json else None,
                "created_at": a.created_at,
            }
            for a in items
        ],
    }


@router.get("/my-activity")
def get_my_activity(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == user.id)
        .order_by(desc(AuditLog.created_at))
        .limit(100)
        .all()
    )
    return [
        {
            "id": a.id,
            "action": a.action,
            "target_entity_type": a.target_entity_type,
            "target_entity_id": a.target_entity_id,
            "outcome": a.outcome,
            "created_at": a.created_at,
        }
        for a in logs
    ]


@router.get("/settings")
def get_settings(
    user: User = Depends(require_permission("manage_config")),
    db: Session = Depends(get_db),
):
    rows = db.query(ApplicationSetting).all()
    return [
        {
            "key": r.key,
            "value": json.loads(r.value_json),
            "description": r.description,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]


@router.put("/settings")
def update_settings(
    payload: UpdateSettingsRequest,
    user: User = Depends(require_permission("manage_config")),
    db: Session = Depends(get_db),
):
    for key, val in payload.settings.items():
        row = db.query(ApplicationSetting).filter(ApplicationSetting.key == key).first()
        if row:
            row.value_json = json.dumps(val)
            row.updated_by = user.id
        else:
            db.add(
                ApplicationSetting(
                    key=key,
                    value_json=json.dumps(val),
                    updated_by=user.id,
                )
            )
    log_audit_event(
        db,
        action="CONFIGURATION_UPDATED",
        user=user,
        target_entity_type="APPLICATION_SETTING",
        metadata={"keys": list(payload.settings.keys())},
        commit=True,
    )
    return {"status": "updated"}


@router.post("/backup")
def create_database_backup(
    user: User = Depends(require_permission("manage_config")),
    db: Session = Depends(get_db),
):
    if not settings.DATABASE_URL.startswith("sqlite:///"):
        raise HTTPException(status_code=400, detail="Automated file backup supports local SQLite deployments; use pg_dump for PostgreSQL.")
    db_path = Path(settings.DATABASE_URL.replace("sqlite:///", ""))
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Database file not found")
    settings.BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    ts = utc_now().strftime("%Y%m%d_%H%M%S")
    backup_path = settings.BACKUPS_DIR / f"janus_backup_{ts}.db"
    shutil.copy2(db_path, backup_path)
    sha = compute_sha256_file(backup_path)
    log_audit_event(
        db,
        action="DATABASE_BACKUP_CREATED",
        user=user,
        target_entity_type="BACKUP",
        target_entity_id=backup_path.name,
        metadata={"sha256": sha, "size": backup_path.stat().st_size},
        commit=True,
    )
    return {"backup_file": backup_path.name, "sha256": sha}

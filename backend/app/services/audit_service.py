from __future__ import annotations

import json
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.auth import User
from app.models.system import AuditLog


def log_audit_event(
    db: Session,
    *,
    action: str,
    user: Optional[User] = None,
    user_name_snapshot: Optional[str] = None,
    role_snapshot: Optional[str] = None,
    target_entity_type: Optional[str] = None,
    target_entity_id: Optional[str] = None,
    outcome: str = "SUCCESS",
    metadata: Optional[Dict[str, Any]] = None,
    commit: bool = False,
) -> AuditLog:
    """Append an immutable audit log entry. Never logs passwords or secrets."""
    safe_meta = None
    if metadata:
        filtered = {
            k: v
            for k, v in metadata.items()
            if k.lower() not in {"password", "password_hash", "token", "secret", "national_id"}
        }
        safe_meta = json.dumps(filtered, default=str)

    entry = AuditLog(
        user_id=user.id if user else None,
        user_name_snapshot=user_name_snapshot or (user.full_name if user else "SYSTEM"),
        role_snapshot=role_snapshot or (user.role.name if user and user.role else "SYSTEM"),
        action=action,
        target_entity_type=target_entity_type,
        target_entity_id=target_entity_id,
        outcome=outcome,
        metadata_json=safe_meta,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    else:
        db.flush()
    return entry

from __future__ import annotations

import json
from typing import Dict, List

from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import Base, engine
from app.models.auth import Permission, Role, RolePermission
from app.models.system import ApplicationSetting

PERMISSIONS: List[tuple[str, str]] = [
    ("reveal_sensitive_identity", "Reveal masked national ID and protected identity fields"),
    ("manage_experts", "Create, edit, activate/deactivate expert accounts"),
    ("manage_persons", "Create, edit, and deactivate registered-person records"),
    ("search_by_national_id", "Search registered persons by exact national ID"),
    ("bulk_import", "Run and manage large-scale dataset imports"),
    ("manage_biometric_index", "Monitor and rebuild biometric vector indexes"),
    ("manage_cases", "Create and manage investigation cases"),
    ("view_all_cases", "View global investigation cases across experts"),
    ("manage_evidence", "Upload and manage digital evidence"),
    ("run_video_analysis", "Run video frame extraction and face detection"),
    ("run_image_enhancement", "Perform conservative image enhancement"),
    ("run_recognition", "Initiate facial recognition searches"),
    ("record_expert_review", "Record expert candidate reviews and decisions"),
    ("export_reports", "Generate and export PDF investigation and admin reports"),
    ("view_audit_logs", "View system audit logs"),
    ("manage_config", "Manage application configuration and backups"),
]

ROLE_PERMISSION_MAP: Dict[str, List[str]] = {
    "ADMIN": [
        # Note: ADMIN does NOT automatically get reveal_sensitive_identity unless explicitly granted
        "manage_experts",
        "manage_persons",
        "search_by_national_id",
        "bulk_import",
        "manage_biometric_index",
        "manage_cases",
        "view_all_cases",
        "manage_evidence",
        "export_reports",
        "view_audit_logs",
        "manage_config",
    ],
    "EXPERT": [
        "reveal_sensitive_identity",
        "manage_persons",
        "search_by_national_id",
        "manage_cases",
        "manage_evidence",
        "run_video_analysis",
        "run_image_enhancement",
        "run_recognition",
        "record_expert_review",
        "export_reports",
    ],
}

DEFAULT_SETTINGS: List[tuple[str, object, str]] = [
    ("similarity_threshold", settings.DEFAULT_SIMILARITY_THRESHOLD, "Minimum cosine similarity threshold for candidate retrieval"),
    ("top_k_candidates", settings.TOP_K_CANDIDATES, "Maximum number of candidates returned per search"),
    ("session_timeout_minutes", settings.ACCESS_TOKEN_EXPIRE_MINUTES, "Authenticated session expiration in minutes"),
    ("default_locale", "en", "Default interface language (en, fr, ar)"),
    ("timezone", "UTC", "Display timezone for timestamps"),
    ("encrypt_person_images", True, "Encrypt registered-person photographs at rest"),
    ("retention_days_temp", 7, "Retention period in days for temporary processing files"),
]


def init_database(db: Session) -> None:
    """Create tables if needed and seed baseline roles, permissions, and settings."""
    Base.metadata.create_all(bind=engine)

    perm_by_code: Dict[str, Permission] = {}
    for code, desc in PERMISSIONS:
        perm = db.query(Permission).filter(Permission.code == code).first()
        if not perm:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
        perm_by_code[code] = perm

    for role_name, perm_codes in ROLE_PERMISSION_MAP.items():
        role = db.query(Role).filter(Role.name == role_name).first()
        if not role:
            role = Role(
                name=role_name,
                description="System Administrator" if role_name == "ADMIN" else "Authorized Investigator / Expert",
            )
            db.add(role)
            db.flush()

        existing = {
            rp.permission_id
            for rp in db.query(RolePermission).filter(RolePermission.role_id == role.id).all()
        }
        for code in perm_codes:
            perm = perm_by_code[code]
            if perm.id not in existing:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    for key, value, desc in DEFAULT_SETTINGS:
        setting = db.query(ApplicationSetting).filter(ApplicationSetting.key == key).first()
        if not setting:
            db.add(
                ApplicationSetting(
                    key=key,
                    value_json=json.dumps(value),
                    description=desc,
                )
            )

    db.commit()

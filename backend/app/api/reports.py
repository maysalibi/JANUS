from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.cases import _ensure_case_access, record_case_event
from app.api.deps import get_current_user, require_permission
from app.database.session import get_db
from app.models.auth import User
from app.models.system import GeneratedReport
from app.reporting.pdf_generator import generate_pdf_report
from app.services.audit_service import log_audit_event

router = APIRouter(prefix="/reports", tags=["PDF Reporting"])


class GenerateReportRequest(BaseModel):
    report_type: str = Field(
        pattern="^(COMPLETE_INVESTIGATION|EVIDENCE_INVENTORY|TECHNICAL_BIOMETRIC|CASE_ACTIVITY|EXPERT_WORK_SESSION|ADMIN_ACTIVITY|IMPORT_DATABASE)$"
    )
    case_id: Optional[str] = None


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: GenerateReportRequest,
    user: User = Depends(require_permission("export_reports")),
    db: Session = Depends(get_db),
):
    case = None
    if payload.case_id:
        case = _ensure_case_access(db, user, payload.case_id)
    elif payload.report_type in {
        "COMPLETE_INVESTIGATION",
        "EVIDENCE_INVENTORY",
        "TECHNICAL_BIOMETRIC",
        "CASE_ACTIVITY",
    }:
        raise HTTPException(status_code=400, detail="case_id is required for case-level reports")

    report_ref, out_path, sha256_hash = generate_pdf_report(
        db, report_type=payload.report_type, user=user, case=case
    )

    rec = GeneratedReport(
        report_ref=report_ref,
        report_type=payload.report_type,
        case_id=case.id if case else None,
        file_path=str(out_path),
        sha256_hash=sha256_hash,
        generated_by=user.id,
    )
    db.add(rec)
    if case:
        record_case_event(
            db,
            case_id=case.id,
            user=user,
            event_type="REPORT_GENERATED",
            summary=f"Generated {payload.report_type} PDF report ({report_ref})",
        )
    log_audit_event(
        db,
        action="REPORT_GENERATED",
        user=user,
        target_entity_type="GENERATED_REPORT",
        target_entity_id=rec.id,
        metadata={"report_ref": report_ref, "report_type": payload.report_type, "sha256": sha256_hash},
        commit=True,
    )
    return {
        "id": rec.id,
        "report_ref": rec.report_ref,
        "report_type": rec.report_type,
        "case_id": rec.case_id,
        "sha256_hash": rec.sha256_hash,
        "generated_at": rec.generated_at,
    }


@router.get("")
def list_reports(
    case_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(GeneratedReport)
    if case_id:
        _ensure_case_access(db, user, case_id)
        q = q.filter(GeneratedReport.case_id == case_id)
    elif user.role and user.role.name != "ADMIN":
        q = q.filter(GeneratedReport.generated_by == user.id)
    rows = q.order_by(desc(GeneratedReport.generated_at)).limit(100).all()
    return [
        {
            "id": r.id,
            "report_ref": r.report_ref,
            "report_type": r.report_type,
            "case_id": r.case_id,
            "sha256_hash": r.sha256_hash,
            "generated_at": r.generated_at,
        }
        for r in rows
    ]


@router.get("/{report_id}/download")
def download_report(
    report_id: str,
    user: User = Depends(require_permission("export_reports")),
    db: Session = Depends(get_db),
):
    rec = db.query(GeneratedReport).filter(GeneratedReport.id == report_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Report not found")
    if rec.case_id:
        _ensure_case_access(db, user, rec.case_id)
    p = Path(rec.file_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Report PDF file missing")
    log_audit_event(
        db,
        action="REPORT_EXPORTED",
        user=user,
        target_entity_type="GENERATED_REPORT",
        target_entity_id=rec.id,
        commit=True,
    )
    return FileResponse(path=str(p), filename=f"{rec.report_ref}.pdf", media_type="application/pdf")

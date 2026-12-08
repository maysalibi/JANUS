from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from typing import Dict, List

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_permission
from app.core.security import utc_now
from app.database.session import get_db
from app.models.auth import User
from app.models.cases import CaseAssignment, CaseWorkSession, InvestigationCase
from app.models.evidence import EvidenceFile
from app.models.persons import PersonImage, RegisteredPerson
from app.models.recognition import RecognitionSearch

router = APIRouter(prefix="/dashboards", tags=["Dashboards"])


def _weekly_buckets(timestamps: List) -> List[Dict[str, object]]:
    counts: Dict[str, int] = defaultdict(int)
    for ts in timestamps:
        if ts is None:
            continue
        iso = ts.isocalendar()
        key = f"{iso.year}-W{iso.week:02d}"
        counts[key] += 1
    return [{"week": k, "count": counts[k]} for k in sorted(counts.keys())]


@router.get("/expert")
def get_expert_dashboard(
    days: int = Query(default=30, ge=1, le=3650),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    since = utc_now() - timedelta(days=days)
    assigned_ids = [
        a.case_id
        for a in db.query(CaseAssignment)
        .filter(CaseAssignment.user_id == user.id, CaseAssignment.is_active.is_(True))
        .all()
    ]
    cases = (
        db.query(InvestigationCase)
        .filter(
            or_(
                InvestigationCase.created_by == user.id,
                InvestigationCase.id.in_(assigned_ids),
            )
        )
        .order_by(desc(InvestigationCase.updated_at))
        .all()
    )
    case_ids = [c.id for c in cases]

    open_cnt = sum(1 for c in cases if c.status == "OPEN")
    in_prog_cnt = sum(1 for c in cases if c.status == "IN_PROGRESS")
    closed_cnt = sum(1 for c in cases if c.status == "CLOSED")
    assoc_cnt = sum(
        1
        for c in cases
        if c.search_outcome_summary in {"CANDIDATES_FOUND", "EXPERT_CONFIRMED_ASSOCIATION"}
    )
    no_match_cnt = sum(1 for c in cases if c.search_outcome_summary == "NO_SUPPORTED_MATCH")
    review_cnt = sum(
        1
        for c in cases
        if c.search_outcome_summary in {"CANDIDATES_FOUND", "INCONCLUSIVE"}
    )

    searches = (
        db.query(RecognitionSearch)
        .filter(RecognitionSearch.case_id.in_(case_ids) if case_ids else False)
        .all()
    )
    total_session_sec = (
        db.query(func.coalesce(func.sum(CaseWorkSession.duration_seconds), 0))
        .filter(CaseWorkSession.user_id == user.id)
        .scalar()
    )

    outcome_counts: Dict[str, int] = defaultdict(int)
    for s in searches:
        outcome_counts[s.outcome] += 1

    return {
        "kpis": {
            "total_assigned_cases": len(cases),
            "open_cases": open_cnt,
            "in_progress_cases": in_prog_cnt,
            "closed_cases": closed_cnt,
            "cases_with_associations": assoc_cnt,
            "cases_no_supported_match": no_match_cnt,
            "total_recognition_searches": len(searches),
            "cases_requiring_review": review_cnt,
            "total_recorded_session_seconds": int(total_session_sec or 0),
        },
        "charts": {
            "case_status_distribution": [
                {"name": "OPEN", "value": open_cnt},
                {"name": "IN_PROGRESS", "value": in_prog_cnt},
                {"name": "CLOSED", "value": closed_cnt},
            ],
            "recognition_outcome_distribution": [
                {"name": k, "value": v} for k, v in outcome_counts.items()
            ],
            "weekly_cases_created": _weekly_buckets(
                [c.created_at for c in cases if c.created_at and c.created_at.replace(tzinfo=since.tzinfo) >= since]
            ),
            "weekly_searches_completed": _weekly_buckets(
                [s.created_at for s in searches if s.created_at and s.created_at.replace(tzinfo=since.tzinfo) >= since]
            ),
        },
        "recent_cases": [
            {
                "id": c.id,
                "case_number": c.case_number,
                "title": c.title,
                "incident_date": c.incident_date,
                "status": c.status,
                "search_outcome_summary": c.search_outcome_summary,
                "updated_at": c.updated_at,
            }
            for c in cases[:15]
        ],
    }


@router.get("/admin")
def get_admin_dashboard(
    days: int = Query(default=30, ge=1, le=3650),
    user: User = Depends(require_permission("view_all_cases")),
    db: Session = Depends(get_db),
):
    since = utc_now() - timedelta(days=days)
    total_persons = db.query(RegisteredPerson).filter(RegisteredPerson.status != "DELETED").count()
    total_images = db.query(PersonImage).count()
    pending_bio = (
        db.query(RegisteredPerson)
        .filter(RegisteredPerson.biometric_status.in_(["PENDING", "PROCESSING"]))
        .count()
    )
    failed_bio = (
        db.query(RegisteredPerson).filter(RegisteredPerson.biometric_status == "FAILED").count()
    )

    cases = db.query(InvestigationCase).order_by(desc(InvestigationCase.updated_at)).all()
    open_cnt = sum(1 for c in cases if c.status == "OPEN")
    in_prog_cnt = sum(1 for c in cases if c.status == "IN_PROGRESS")
    closed_cnt = sum(1 for c in cases if c.status == "CLOSED")
    confirmed_cnt = sum(1 for c in cases if c.search_outcome_summary == "EXPERT_CONFIRMED_ASSOCIATION")
    no_match_cnt = sum(1 for c in cases if c.search_outcome_summary == "NO_SUPPORTED_MATCH")

    searches = db.query(RecognitionSearch).all()
    outcome_counts: Dict[str, int] = defaultdict(int)
    for s in searches:
        outcome_counts[s.outcome] += 1

    experts = db.query(User).options(joinedload(User.role)).all()
    active_experts = sum(1 for e in experts if e.is_active)
    inactive_experts = len(experts) - active_experts
    total_evidence = db.query(EvidenceFile).count()

    expert_activity = []
    for e in experts:
        e_assigned = (
            db.query(CaseAssignment)
            .filter(CaseAssignment.user_id == e.id, CaseAssignment.is_active.is_(True))
            .count()
        )
        e_searches = db.query(RecognitionSearch).filter(RecognitionSearch.initiated_by == e.id).count()
        e_sec = (
            db.query(func.coalesce(func.sum(CaseWorkSession.duration_seconds), 0))
            .filter(CaseWorkSession.user_id == e.id)
            .scalar()
        )
        expert_activity.append(
            {
                "id": e.id,
                "full_name": e.full_name,
                "role": e.role.name if e.role else "EXPERT",
                "is_active": e.is_active,
                "assigned_cases": e_assigned,
                "total_searches": e_searches,
                "last_login_at": e.last_login_at,
                "recorded_session_seconds": int(e_sec or 0),
            }
        )

    persons_ts = [
        p.created_at
        for p in db.query(RegisteredPerson).all()
        if p.created_at and p.created_at.replace(tzinfo=since.tzinfo) >= since
    ]

    return {
        "kpis": {
            "total_registered_persons": total_persons,
            "total_investigation_cases": len(cases),
            "open_cases": open_cnt,
            "in_progress_cases": in_prog_cnt,
            "closed_cases": closed_cnt,
            "confirmed_associations": confirmed_cnt,
            "no_supported_match": no_match_cnt,
            "total_biometric_searches": len(searches),
            "total_experts": len(experts),
            "active_experts": active_experts,
            "inactive_experts": inactive_experts,
            "total_evidence_files": total_evidence,
            "total_imported_images": total_images,
            "pending_biometric_jobs": pending_bio,
            "failed_processing_jobs": failed_bio,
        },
        "charts": {
            "case_status_distribution": [
                {"name": "OPEN", "value": open_cnt},
                {"name": "IN_PROGRESS", "value": in_prog_cnt},
                {"name": "CLOSED", "value": closed_cnt},
            ],
            "recognition_outcome_distribution": [
                {"name": k, "value": v} for k, v in outcome_counts.items()
            ],
            "weekly_cases_created": _weekly_buckets(
                [c.created_at for c in cases if c.created_at and c.created_at.replace(tzinfo=since.tzinfo) >= since]
            ),
            "weekly_searches_completed": _weekly_buckets(
                [s.created_at for s in searches if s.created_at and s.created_at.replace(tzinfo=since.tzinfo) >= since]
            ),
            "weekly_persons_imported": _weekly_buckets(persons_ts),
        },
        "expert_activity": expert_activity,
        "recent_cases": [
            {
                "id": c.id,
                "case_number": c.case_number,
                "title": c.title,
                "status": c.status,
                "search_outcome_summary": c.search_outcome_summary,
                "updated_at": c.updated_at,
            }
            for c in cases[:20]
        ],
    }

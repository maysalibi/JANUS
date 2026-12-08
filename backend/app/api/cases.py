from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_effective_permissions, require_permission
from app.core.security import utc_now
from app.database.session import get_db
from app.models.auth import User
from app.models.cases import (
    CaseActivityEvent,
    CaseAssignment,
    CaseSequence,
    CaseWorkSession,
    ExpertObservation,
    InvestigationCase,
)
from app.models.evidence import EvidenceFile, FacialObservation, VideoProcessingJob
from app.models.recognition import RecognitionSearch
from app.services.audit_service import log_audit_event

router = APIRouter(tags=["Investigation Cases & Work Sessions"])


def generate_next_case_number(db: Session, year: Optional[int] = None) -> str:
    target_year = year or utc_now().year
    seq = (
        db.query(CaseSequence)
        .filter(CaseSequence.year == target_year)
        .with_for_update()
        .first()
    )
    if not seq:
        seq = CaseSequence(year=target_year, last_number=1)
        db.add(seq)
        db.flush()
    else:
        seq.last_number += 1
        db.flush()
    return f"{target_year}-{seq.last_number:03d}"


def record_case_event(
    db: Session,
    *,
    case_id: str,
    user: Optional[User],
    event_type: str,
    summary: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    db.add(
        CaseActivityEvent(
            case_id=case_id,
            user_id=user.id if user else None,
            user_name_snapshot=user.full_name if user else "SYSTEM",
            event_type=event_type,
            summary=summary,
            metadata_json=json.dumps(metadata, default=str) if metadata else None,
        )
    )


class CreateCaseRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: Optional[str] = None
    category: Optional[str] = Field(default="General Investigation", max_length=128)
    incident_date: Optional[date] = None
    incident_location: Optional[str] = Field(default=None, max_length=255)
    assigned_expert_ids: List[str] = Field(default_factory=list)


class UpdateCaseRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    description: Optional[str] = None
    category: Optional[str] = None
    incident_date: Optional[date] = None
    incident_location: Optional[str] = None
    status: Optional[str] = Field(default=None, pattern="^(OPEN|IN_PROGRESS|CLOSED)$")


class AssignExpertsRequest(BaseModel):
    expert_ids: List[str]


class CreateObservationRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    content: str = Field(min_length=2)


def _ensure_case_access(db: Session, user: User, case_id: str) -> InvestigationCase:
    case = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Investigation case not found")
    perms = get_effective_permissions(db, user)
    if "view_all_cases" in perms or case.created_by == user.id:
        return case
    assigned = (
        db.query(CaseAssignment)
        .filter(
            CaseAssignment.case_id == case_id,
            CaseAssignment.user_id == user.id,
            CaseAssignment.is_active.is_(True),
        )
        .first()
    )
    if not assigned:
        raise HTTPException(status_code=403, detail="Not authorized to access this case")
    return case


@router.get("/cases")
def list_cases(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    outcome_filter: Optional[str] = Query(default=None, alias="outcome"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    perms = get_effective_permissions(db, user)
    query = db.query(InvestigationCase)

    if "view_all_cases" not in perms:
        assigned_ids = [
            a.case_id
            for a in db.query(CaseAssignment)
            .filter(CaseAssignment.user_id == user.id, CaseAssignment.is_active.is_(True))
            .all()
        ]
        query = query.filter(
            or_(
                InvestigationCase.created_by == user.id,
                InvestigationCase.id.in_(assigned_ids),
            )
        )

    if status_filter:
        query = query.filter(InvestigationCase.status == status_filter)
    if outcome_filter:
        query = query.filter(InvestigationCase.search_outcome_summary == outcome_filter)
    if q:
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                InvestigationCase.case_number.ilike(term),
                InvestigationCase.title.ilike(term),
                InvestigationCase.incident_location.ilike(term),
            )
        )

    cases = query.order_by(desc(InvestigationCase.updated_at)).all()
    return [
        {
            "id": c.id,
            "case_number": c.case_number,
            "title": c.title,
            "category": c.category,
            "incident_date": c.incident_date,
            "incident_location": c.incident_location,
            "status": c.status,
            "search_outcome_summary": c.search_outcome_summary,
            "opened_at": c.opened_at,
            "closed_at": c.closed_at,
            "updated_at": c.updated_at,
        }
        for c in cases
    ]


@router.post("/cases", status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CreateCaseRequest,
    user: User = Depends(require_permission("manage_cases")),
    db: Session = Depends(get_db),
):
    case_num = generate_next_case_number(db)
    case = InvestigationCase(
        case_number=case_num,
        title=payload.title.strip(),
        description=payload.description,
        category=payload.category,
        incident_date=payload.incident_date,
        incident_location=payload.incident_location,
        status="OPEN",
        search_outcome_summary="PENDING",
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(case)
    db.flush()

    expert_ids = set(payload.assigned_expert_ids)
    if user.role and user.role.name == "EXPERT":
        expert_ids.add(user.id)

    for eid in expert_ids:
        db.add(CaseAssignment(case_id=case.id, user_id=eid, assigned_by=user.id, is_active=True))

    record_case_event(
        db,
        case_id=case.id,
        user=user,
        event_type="CASE_CREATED",
        summary=f"Investigation case {case_num} created",
    )
    log_audit_event(
        db,
        action="CASE_CREATED",
        user=user,
        target_entity_type="INVESTIGATION_CASE",
        target_entity_id=case.id,
        metadata={"case_number": case_num},
        commit=True,
    )
    return {
        "id": case.id,
        "case_number": case.case_number,
        "title": case.title,
        "status": case.status,
        "search_outcome_summary": case.search_outcome_summary,
        "opened_at": case.opened_at,
    }


@router.get("/cases/{case_id}")
def get_case_detail(
    case_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = _ensure_case_access(db, user, case_id)

    assignments = (
        db.query(CaseAssignment, User)
        .join(User, CaseAssignment.user_id == User.id)
        .filter(CaseAssignment.case_id == case_id, CaseAssignment.is_active.is_(True))
        .all()
    )
    evidence_count = db.query(EvidenceFile).filter(EvidenceFile.case_id == case_id).count()
    video_jobs_count = (
        db.query(VideoProcessingJob)
        .filter(VideoProcessingJob.case_id == case_id, VideoProcessingJob.status == "COMPLETED")
        .count()
    )
    observations_count = db.query(FacialObservation).filter(FacialObservation.case_id == case_id).count()
    searches_count = db.query(RecognitionSearch).filter(RecognitionSearch.case_id == case_id).count()

    events = (
        db.query(CaseActivityEvent)
        .filter(CaseActivityEvent.case_id == case_id)
        .order_by(desc(CaseActivityEvent.created_at))
        .limit(100)
        .all()
    )
    notes = (
        db.query(ExpertObservation)
        .filter(ExpertObservation.case_id == case_id)
        .order_by(desc(ExpertObservation.created_at))
        .all()
    )
    sessions = (
        db.query(CaseWorkSession)
        .filter(CaseWorkSession.case_id == case_id)
        .order_by(desc(CaseWorkSession.started_at))
        .limit(50)
        .all()
    )

    return {
        "id": case.id,
        "case_number": case.case_number,
        "title": case.title,
        "description": case.description,
        "category": case.category,
        "incident_date": case.incident_date,
        "incident_location": case.incident_location,
        "status": case.status,
        "search_outcome_summary": case.search_outcome_summary,
        "opened_at": case.opened_at,
        "closed_at": case.closed_at,
        "updated_at": case.updated_at,
        "assigned_experts": [
            {"id": u.id, "full_name": u.full_name, "username": u.username}
            for _, u in assignments
        ],
        "counts": {
            "evidence": evidence_count,
            "analyzed_videos": video_jobs_count,
            "facial_observations": observations_count,
            "recognition_searches": searches_count,
        },
        "timeline": [
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "summary": ev.summary,
                "user_name": ev.user_name_snapshot,
                "created_at": ev.created_at,
            }
            for ev in events
        ],
        "observations": [
            {
                "id": n.id,
                "title": n.title,
                "content": n.content,
                "author_name": n.author_name_snapshot,
                "created_at": n.created_at,
            }
            for n in notes
        ],
        "work_sessions": [
            {
                "id": s.id,
                "expert_name": s.expert_name_snapshot,
                "started_at": s.started_at,
                "ended_at": s.ended_at,
                "duration_seconds": s.duration_seconds,
                "status": s.status,
            }
            for s in sessions
        ],
    }


@router.patch("/cases/{case_id}")
def update_case(
    case_id: str,
    payload: UpdateCaseRequest,
    user: User = Depends(require_permission("manage_cases")),
    db: Session = Depends(get_db),
):
    case = _ensure_case_access(db, user, case_id)
    prev_status = case.status

    if payload.title is not None:
        case.title = payload.title.strip()
    if payload.description is not None:
        case.description = payload.description
    if payload.category is not None:
        case.category = payload.category
    if payload.incident_date is not None:
        case.incident_date = payload.incident_date
    if payload.incident_location is not None:
        case.incident_location = payload.incident_location
    if payload.status is not None and payload.status != prev_status:
        case.status = payload.status
        if payload.status == "CLOSED":
            case.closed_at = utc_now()
        else:
            case.closed_at = None
        record_case_event(
            db,
            case_id=case.id,
            user=user,
            event_type="CASE_STATUS_CHANGED",
            summary=f"Case status changed from {prev_status} to {payload.status}",
        )
        log_audit_event(
            db,
            action="CASE_STATUS_CHANGED",
            user=user,
            target_entity_type="INVESTIGATION_CASE",
            target_entity_id=case.id,
            metadata={"from": prev_status, "to": payload.status},
        )

    case.updated_by = user.id
    db.commit()
    return {"id": case.id, "status": case.status, "closed_at": case.closed_at}


@router.post("/cases/{case_id}/assign")
def assign_experts(
    case_id: str,
    payload: AssignExpertsRequest,
    user: User = Depends(require_permission("manage_cases")),
    db: Session = Depends(get_db),
):
    case = _ensure_case_access(db, user, case_id)
    db.query(CaseAssignment).filter(CaseAssignment.case_id == case_id).update({"is_active": False})
    for eid in set(payload.expert_ids):
        existing = (
            db.query(CaseAssignment)
            .filter(CaseAssignment.case_id == case_id, CaseAssignment.user_id == eid)
            .first()
        )
        if existing:
            existing.is_active = True
        else:
            db.add(CaseAssignment(case_id=case_id, user_id=eid, assigned_by=user.id, is_active=True))

    record_case_event(
        db,
        case_id=case.id,
        user=user,
        event_type="CASE_ASSIGNMENT_UPDATED",
        summary=f"Updated assigned experts ({len(set(payload.expert_ids))} active)",
    )
    log_audit_event(
        db,
        action="CASE_ASSIGNED",
        user=user,
        target_entity_type="INVESTIGATION_CASE",
        target_entity_id=case.id,
        metadata={"expert_ids": list(set(payload.expert_ids))},
        commit=True,
    )
    return {"status": "updated"}


@router.post("/cases/{case_id}/observations", status_code=status.HTTP_201_CREATED)
def add_case_observation(
    case_id: str,
    payload: CreateObservationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = _ensure_case_access(db, user, case_id)
    obs = ExpertObservation(
        case_id=case.id,
        author_id=user.id,
        author_name_snapshot=user.full_name,
        title=payload.title.strip(),
        content=payload.content.strip(),
    )
    db.add(obs)
    record_case_event(
        db,
        case_id=case.id,
        user=user,
        event_type="EXPERT_OBSERVATION_ADDED",
        summary=f"Observation recorded: {obs.title}",
    )
    db.commit()
    db.refresh(obs)
    return {
        "id": obs.id,
        "title": obs.title,
        "content": obs.content,
        "author_name": obs.author_name_snapshot,
        "created_at": obs.created_at,
    }


@router.post("/cases/{case_id}/sessions/start")
def start_work_session(
    case_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = _ensure_case_access(db, user, case_id)
    now = utc_now()

    # Recover/close any existing active sessions for this user+case to prevent duplicates
    active_sessions = (
        db.query(CaseWorkSession)
        .filter(
            CaseWorkSession.case_id == case_id,
            CaseWorkSession.user_id == user.id,
            CaseWorkSession.status == "ACTIVE",
        )
        .all()
    )
    for old in active_sessions:
        ref_end = old.last_heartbeat_at or old.started_at
        if ref_end.tzinfo is None:
            ref_end = ref_end.replace(tzinfo=timezone.utc)
        start_t = old.started_at
        if start_t.tzinfo is None:
            start_t = start_t.replace(tzinfo=timezone.utc)
        old.ended_at = ref_end
        old.duration_seconds = max(0, int((ref_end - start_t).total_seconds()))
        old.status = "RECOVERED"

    session = CaseWorkSession(
        case_id=case.id,
        user_id=user.id,
        expert_name_snapshot=user.full_name,
        official_case_number=case.case_number,
        started_at=now,
        last_heartbeat_at=now,
        duration_seconds=0,
        status="ACTIVE",
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return {"session_id": session.id, "started_at": session.started_at}


@router.post("/cases/{case_id}/sessions/{session_id}/heartbeat")
def heartbeat_work_session(
    case_id: str,
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = (
        db.query(CaseWorkSession)
        .filter(
            CaseWorkSession.id == session_id,
            CaseWorkSession.case_id == case_id,
            CaseWorkSession.user_id == user.id,
        )
        .first()
    )
    if not session or session.status != "ACTIVE":
        raise HTTPException(status_code=404, detail="Active work session not found")
    now = utc_now()
    start_t = session.started_at
    if start_t.tzinfo is None:
        start_t = start_t.replace(tzinfo=timezone.utc)
    session.last_heartbeat_at = now
    session.duration_seconds = max(0, int((now - start_t).total_seconds()))
    db.commit()
    return {"duration_seconds": session.duration_seconds}


@router.post("/cases/{case_id}/sessions/{session_id}/end")
def end_work_session(
    case_id: str,
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = (
        db.query(CaseWorkSession)
        .filter(
            CaseWorkSession.id == session_id,
            CaseWorkSession.case_id == case_id,
            CaseWorkSession.user_id == user.id,
        )
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Work session not found")
    if session.status == "ACTIVE":
        now = utc_now()
        start_t = session.started_at
        if start_t.tzinfo is None:
            start_t = start_t.replace(tzinfo=timezone.utc)
        session.ended_at = now
        session.last_heartbeat_at = now
        session.duration_seconds = max(0, int((now - start_t).total_seconds()))
        session.status = "CLOSED"
        db.commit()
    return {
        "session_id": session.id,
        "duration_seconds": session.duration_seconds,
        "status": session.status,
    }


@router.get("/work-sessions/my")
def get_my_work_sessions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(CaseWorkSession)
        .filter(CaseWorkSession.user_id == user.id)
        .order_by(desc(CaseWorkSession.started_at))
        .limit(100)
        .all()
    )
    return [
        {
            "id": r.id,
            "case_id": r.case_id,
            "official_case_number": r.official_case_number,
            "started_at": r.started_at,
            "ended_at": r.ended_at,
            "duration_seconds": r.duration_seconds,
            "status": r.status,
        }
        for r in rows
    ]

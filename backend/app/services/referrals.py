"""Referral application service: persistence around the pure workflow rules."""

import uuid
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import ColumnElement, Select, and_, case, exists, false, func, not_, or_, select
from sqlalchemy.orm import Session, object_session

from app.domain.referral_workflow import (
    AT_RISK_FRACTION,
    REASON_REQUIRED,
    TERMINAL,
    USER_ACTIONS,
    Action,
    ReferralStatus,
    SlaState,
    available_actions,
    evaluate_sla,
    next_status,
    sla_due_at,
)
from app.errors import ConflictError, NotFoundError, PermissionDeniedError, ValidationFailedError
from app.models.appointment import Appointment, AppointmentStatus
from app.models.base import utcnow
from app.models.patient import Patient
from app.models.referral import Referral, ReferralEvent, list_load_options
from app.models.user import Role, User
from app.permissions import has_permission
from app.schemas.referral import (
    ReferralCreate,
    ReferralDetail,
    ReferralFilters,
    ReferralOut,
    SlaOut,
    TransitionRequest,
)
from app.schemas.task import TaskCreate
from app.services import audit, notifications, tasks
from app.services.pagination import escape_like

MAX_BACKDATE = timedelta(days=30)
SortKey = Literal["sla", "received_desc", "priority"]


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------


def sla_for(referral: Referral, now: datetime | None = None) -> SlaOut:
    result = evaluate_sla(
        priority=referral.priority,
        status=referral.status,
        received_at=referral.received_at,
        first_scheduled_at=referral.first_scheduled_at,
        now=now or utcnow(),
    )
    return SlaOut(
        state=result.state, due_at=result.due_at, remaining_seconds=result.remaining_seconds
    )


def to_out(referral: Referral, viewer: User, now: datetime | None = None) -> ReferralOut:
    data = ReferralOut.model_validate(
        {
            **_base_fields(referral),
            "sla": sla_for(referral, now),
            "available_actions": available_actions(referral.status, viewer.role),
        }
    )
    return data


def to_detail(referral: Referral, viewer: User) -> ReferralDetail:
    # appointments/tasks are view-only collections written through their own
    # services; reload them so the response reflects this request's changes.
    session = object_session(referral)
    if session is not None:
        session.expire(referral, ["appointments", "tasks"])
    return ReferralDetail.model_validate(
        {
            **_base_fields(referral),
            "sla": sla_for(referral),
            "available_actions": available_actions(referral.status, viewer.role),
            "events": referral.events,
            "appointments": referral.appointments,
            "tasks": [tasks.to_out(t) for t in referral.tasks],
        }
    )


def _base_fields(r: Referral) -> dict:
    return {
        name: getattr(r, name)
        for name in ReferralOut.model_fields
        if name not in {"sla", "available_actions"}
    }


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------


def get_referral(db: Session, referral_id: uuid.UUID, *, for_update: bool = False) -> Referral:
    stmt = select(Referral).where(Referral.id == referral_id)
    if for_update:
        stmt = stmt.with_for_update(of=Referral)
    referral = db.scalar(stmt)
    if referral is None:
        raise NotFoundError("Referral not found")
    return referral


def sla_condition(state: SlaState, now: datetime) -> ColumnElement[bool]:
    """SQL equivalent of ``evaluate_sla`` for filtering and metrics."""
    open_unscheduled = and_(
        Referral.first_scheduled_at.is_(None),
        Referral.status.not_in([s.value for s in TERMINAL]),
    )
    # at risk once the remaining time is within the final quarter of the SLA window
    remaining = func.extract("epoch", Referral.sla_due_at - now)
    window = func.extract("epoch", Referral.sla_due_at - Referral.received_at)
    in_final_quarter = remaining <= window * AT_RISK_FRACTION
    if state == SlaState.BREACHED:
        return or_(
            Referral.first_scheduled_at > Referral.sla_due_at,
            and_(open_unscheduled, Referral.sla_due_at < now),
        )
    if state == SlaState.MET:
        return Referral.first_scheduled_at <= Referral.sla_due_at
    if state == SlaState.AT_RISK:
        return and_(open_unscheduled, Referral.sla_due_at >= now, in_final_quarter)
    if state == SlaState.ON_TRACK:
        return and_(open_unscheduled, not_(in_final_quarter))
    if state == SlaState.NOT_APPLICABLE:
        return and_(
            Referral.first_scheduled_at.is_(None),
            Referral.status.in_([s.value for s in TERMINAL]),
        )
    return false()


_PRIORITY_RANK = case({"emergent": 0, "urgent": 1, "routine": 2}, value=Referral.priority, else_=3)


def list_stmt(
    filters: ReferralFilters, viewer: User, sort: SortKey = "sla", now: datetime | None = None
) -> Select[tuple[Referral]]:
    now = now or utcnow()
    stmt = select(Referral).options(*list_load_options())
    if filters.status:
        stmt = stmt.where(Referral.status.in_(filters.status))
    if filters.priority:
        stmt = stmt.where(Referral.priority.in_(filters.priority))
    if filters.specialty:
        stmt = stmt.where(Referral.specialty == filters.specialty)
    if filters.assigned_clinician_id:
        stmt = stmt.where(Referral.assigned_clinician_id == filters.assigned_clinician_id)
    if filters.mine:
        stmt = stmt.where(Referral.assigned_clinician_id == viewer.id)
    if filters.patient_id:
        stmt = stmt.where(Referral.patient_id == filters.patient_id)
    if filters.sla:
        stmt = stmt.where(sla_condition(filters.sla, now))
    if filters.q:
        term = f"%{escape_like(filters.q.strip().lower())}%"
        stmt = stmt.join(Patient, Patient.id == Referral.patient_id).where(
            or_(
                Referral.reference.ilike(term, escape="\\"),
                (Patient.last_name + " " + Patient.first_name).ilike(term, escape="\\"),
                (Patient.first_name + " " + Patient.last_name).ilike(term, escape="\\"),
                Patient.mrn.ilike(term, escape="\\"),
            )
        )
    if sort == "received_desc":
        stmt = stmt.order_by(Referral.received_at.desc(), Referral.id)
    elif sort == "priority":
        stmt = stmt.order_by(_PRIORITY_RANK, Referral.sla_due_at, Referral.id)
    else:
        # Worklist order: open items closest to (or past) their SLA first.
        closed_last = case((Referral.status.in_([s.value for s in TERMINAL]), 1), else_=0)
        stmt = stmt.order_by(closed_last, Referral.sla_due_at, Referral.id)
    return stmt


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def add_event(
    db: Session,
    referral: Referral,
    kind: str,
    actor: User | None,
    *,
    from_status: ReferralStatus | None = None,
    to_status: ReferralStatus | None = None,
    note: str | None = None,
) -> ReferralEvent:
    event = ReferralEvent(
        referral_id=referral.id,
        kind=kind,
        from_status=from_status.value if from_status else None,
        to_status=to_status.value if to_status else None,
        actor_id=actor.id if actor else None,
        note=note,
    )
    db.add(event)
    referral.events.append(event)
    return event


def _validate_clinician(db: Session, clinician_id: uuid.UUID, specialty: str) -> User:
    clinician = db.get(User, clinician_id)
    if clinician is None or not clinician.is_active or clinician.role != Role.CLINICIAN:
        raise ValidationFailedError("assigned_clinician_id must be an active clinician")
    if clinician.specialty != specialty:
        raise ValidationFailedError(
            f"Clinician specialty '{clinician.specialty}' does not match referral "
            f"specialty '{specialty}'"
        )
    return clinician


def check_version(referral: Referral, expected: int | None) -> None:
    if expected is not None and expected != referral.version:
        raise ConflictError(
            "Referral was modified by someone else; reload and try again",
            details={"expected_version": expected, "current_version": referral.version},
        )


def create_referral(db: Session, data: ReferralCreate, actor: User) -> Referral:
    if db.get(Patient, data.patient_id) is None:
        raise ValidationFailedError("patient_id does not reference an existing patient")
    now = utcnow()
    received_at = data.received_at or now
    if received_at > now + timedelta(minutes=5):
        raise ValidationFailedError("received_at cannot be in the future")
    if received_at < now - MAX_BACKDATE:
        raise ValidationFailedError("received_at cannot be more than 30 days in the past")

    referral = Referral(
        patient_id=data.patient_id,
        specialty=data.specialty,
        priority=data.priority,
        status=ReferralStatus.RECEIVED,
        reason=data.reason.strip(),
        referring_provider_name=data.referring_provider_name,
        referring_provider_email=data.referring_provider_email,
        referring_organization=data.referring_organization,
        created_by_id=actor.id,
        received_at=received_at,
        sla_due_at=sla_due_at(received_at, data.priority),
    )
    db.add(referral)
    db.flush()
    add_event(db, referral, "created", actor, to_status=ReferralStatus.RECEIVED)
    audit.record(
        db,
        actor_id=actor.id,
        action="referral.create",
        entity_type="referral",
        entity_id=referral.id,
        details={"priority": data.priority.value, "specialty": data.specialty},
    )
    db.flush()
    db.refresh(referral)
    notifications.on_referral_received(db, referral)
    return referral


def apply_status_change(
    db: Session,
    referral: Referral,
    action: Action,
    actor: User | None,
    *,
    note: str | None = None,
) -> ReferralStatus:
    """Move ``referral`` along ``action`` and record the timeline event.

    Used both for user-triggered transitions and for side effects of
    appointment booking/outcomes (SCHEDULE / UNSCHEDULE).
    """
    previous = referral.status
    target = next_status(previous, action)
    now = utcnow()
    referral.status = target
    if action == Action.TRIAGE:
        referral.triaged_at = now
    elif action == Action.SCHEDULE and referral.first_scheduled_at is None:
        referral.first_scheduled_at = now
    elif action == Action.COMPLETE:
        referral.completed_at = now
    if target in {ReferralStatus.DECLINED, ReferralStatus.CANCELLED}:
        referral.closed_at = now
    add_event(db, referral, action.value, actor, from_status=previous, to_status=target, note=note)
    return target


def transition(db: Session, referral: Referral, req: TransitionRequest, actor: User) -> Referral:
    permission = USER_ACTIONS.get(req.action)
    if permission is None:
        raise ValidationFailedError(
            f"'{req.action.value}' happens automatically via appointments and cannot be "
            "requested directly"
        )
    if not has_permission(actor.role, permission):
        raise PermissionDeniedError(f"Role '{actor.role.value}' cannot {req.action.value}")
    check_version(referral, req.expected_version)
    # Validate the transition before touching any fields.
    next_status(referral.status, req.action)

    if req.action in REASON_REQUIRED:
        if not req.reason or not req.reason.strip():
            raise ValidationFailedError(f"A reason is required to {req.action.value}")
        referral.closed_reason = req.reason.strip()

    if req.action != Action.TRIAGE and (req.priority or req.assigned_clinician_id):
        raise ValidationFailedError("priority and assigned_clinician_id are only valid for triage")

    if req.action == Action.TRIAGE:
        if req.priority and req.priority != referral.priority:
            add_event(
                db,
                referral,
                "priority_changed",
                actor,
                note=f"{referral.priority.value} → {req.priority.value}",
            )
            referral.priority = req.priority
            referral.sla_due_at = sla_due_at(referral.received_at, req.priority)
        if req.assigned_clinician_id:
            referral.assigned_clinician = _validate_clinician(
                db, req.assigned_clinician_id, referral.specialty
            )
        if req.note:
            referral.triage_notes = req.note

    if req.action == Action.COMPLETE:
        _ensure_completable(db, referral, actor)

    previous = referral.status
    apply_status_change(db, referral, req.action, actor, note=req.note or req.reason)
    on_transition(db, referral, req.action, actor)
    audit.record(
        db,
        actor_id=actor.id,
        action=f"referral.{req.action.value}",
        entity_type="referral",
        entity_id=referral.id,
        details={"from": previous.value, "to": referral.status.value},
    )
    db.flush()
    return referral


def assign(
    db: Session,
    referral: Referral,
    clinician_id: uuid.UUID | None,
    actor: User,
    expected_version: int | None = None,
) -> Referral:
    check_version(referral, expected_version)
    if referral.status in TERMINAL:
        raise ConflictError("Closed referrals cannot be reassigned")
    clinician = None
    note = "Unassigned"
    if clinician_id is not None:
        clinician = _validate_clinician(db, clinician_id, referral.specialty)
        note = f"Assigned to {clinician.full_name}"
    referral.assigned_clinician = clinician
    add_event(db, referral, "assigned", actor, note=note)
    audit.record(
        db,
        actor_id=actor.id,
        action="referral.assign",
        entity_type="referral",
        entity_id=referral.id,
        details={"clinician_id": str(clinician_id) if clinician_id else None},
    )
    db.flush()
    return referral


def add_note(db: Session, referral: Referral, note: str, actor: User) -> ReferralEvent:
    event = add_event(db, referral, "note", actor, note=note.strip())
    audit.record(
        db, actor_id=actor.id, action="referral.note", entity_type="referral", entity_id=referral.id
    )
    db.flush()
    return event


# ---------------------------------------------------------------------------
# Workflow side effects
# ---------------------------------------------------------------------------

SCHEDULE_TASK_PREFIX = "Schedule appointment"


def _ensure_completable(db: Session, referral: Referral, actor: User) -> None:
    if actor.role == Role.CLINICIAN and referral.assigned_clinician_id not in (None, actor.id):
        raise PermissionDeniedError("Only the assigned clinician can complete this referral")
    attended = db.scalar(
        select(
            exists().where(
                Appointment.referral_id == referral.id,
                Appointment.status == AppointmentStatus.ATTENDED,
            )
        )
    )
    if not attended:
        raise ConflictError("A referral can only be completed after an attended appointment")


def on_transition(db: Session, referral: Referral, action: Action, actor: User) -> None:
    """Side effects after a user-triggered transition."""
    if action == Action.TRIAGE:
        tasks.create_task(
            db,
            referral,
            TaskCreate(
                title=f"{SCHEDULE_TASK_PREFIX} for {referral.reference}",
                description="Contact the patient and book a slot before the SLA due time.",
                assignee_id=actor.id,
                due_at=referral.sla_due_at,
            ),
            actor,
            automatic=True,
        )
    if action == Action.CANCEL:
        booked = db.scalars(
            select(Appointment).where(
                Appointment.referral_id == referral.id,
                Appointment.status == AppointmentStatus.BOOKED,
            )
        ).all()
        for appt in booked:
            appt.status = AppointmentStatus.CANCELLED
            appt.outcome_note = f"Referral cancelled: {referral.closed_reason}"
            notifications.on_appointment_cancelled(db, referral, appt)
    if referral.status in TERMINAL:
        tasks.cancel_open_tasks(db, referral.id)
    if action == Action.COMPLETE:
        notifications.on_referral_completed(db, referral)
    if action == Action.DECLINE:
        notifications.on_referral_declined(db, referral)


def on_scheduled(db: Session, referral: Referral, appt: Appointment, actor: User) -> None:
    tasks.close_open_tasks(db, referral.id, title_prefix=SCHEDULE_TASK_PREFIX)
    notifications.on_referral_scheduled(db, referral, appt)


def on_no_show(db: Session, referral: Referral, appt: Appointment, actor: User) -> None:
    tasks.create_task(
        db,
        referral,
        TaskCreate(
            title=f"{SCHEDULE_TASK_PREFIX} for {referral.reference} (missed visit)",
            description="Patient did not attend. Contact them to rebook.",
            assignee_id=appt.created_by_id,
            due_at=utcnow() + timedelta(days=2),
        ),
        actor,
        automatic=True,
    )


def not_terminal() -> ColumnElement[bool]:
    return not_(Referral.status.in_([s.value for s in TERMINAL]))

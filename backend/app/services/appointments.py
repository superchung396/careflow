"""Appointment booking and outcomes, driving the referral state machine."""

import uuid
from datetime import datetime, timedelta

from psycopg.errors import ExclusionViolation, UniqueViolation
from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.referral_workflow import Action, ReferralStatus
from app.errors import ConflictError, NotFoundError, PermissionDeniedError, ValidationFailedError
from app.models.appointment import Appointment, AppointmentStatus
from app.models.base import utcnow
from app.models.referral import Referral
from app.models.user import Role, User
from app.schemas.appointment import AppointmentCreate
from app.services import audit
from app.services import referrals as referral_svc

# Same-day walk-ins may be documented shortly after they started.
MAX_RETROSPECTIVE = timedelta(hours=12)
MAX_LOOKAHEAD = timedelta(days=180)


def get_appointment(db: Session, appointment_id: uuid.UUID) -> Appointment:
    appt = db.get(Appointment, appointment_id)
    if appt is None:
        raise NotFoundError("Appointment not found")
    return appt


def find_overlap(
    db: Session, clinician_id: uuid.UUID, starts_at: datetime, ends_at: datetime
) -> Appointment | None:
    return db.scalar(
        select(Appointment)
        .where(
            Appointment.clinician_id == clinician_id,
            Appointment.status == AppointmentStatus.BOOKED,
            Appointment.starts_at < ends_at,
            Appointment.ends_at > starts_at,
        )
        .limit(1)
    )


def book(db: Session, referral: Referral, data: AppointmentCreate, actor: User) -> Appointment:
    referral_svc.check_version(referral, data.expected_version)
    if referral.status != ReferralStatus.TRIAGED:
        raise ConflictError(
            f"Only triaged referrals can be scheduled (referral is {referral.status.value})"
        )
    clinician = db.get(User, data.clinician_id)
    if clinician is None or clinician.role != Role.CLINICIAN or not clinician.is_active:
        raise ValidationFailedError("clinician_id must be an active clinician")
    if clinician.specialty != referral.specialty:
        raise ValidationFailedError("Clinician specialty does not match the referral")

    now = utcnow()
    starts_at = data.starts_at
    if starts_at < now - MAX_RETROSPECTIVE:
        raise ValidationFailedError("starts_at is too far in the past")
    if starts_at > now + MAX_LOOKAHEAD:
        raise ValidationFailedError("starts_at is more than 180 days ahead")
    ends_at = starts_at + timedelta(minutes=data.duration_minutes)

    clash = find_overlap(db, clinician.id, starts_at, ends_at)
    if clash is not None:
        raise _slot_conflict(clash)

    appt = Appointment(
        referral_id=referral.id,
        clinician_id=clinician.id,
        starts_at=starts_at,
        ends_at=ends_at,
        location=data.location,
        status=AppointmentStatus.BOOKED,
        created_by_id=actor.id,
    )
    db.add(appt)
    try:
        # The exclusion constraint is the real guard; the query above only gives a
        # friendlier message in the common, non-racy case.
        with db.begin_nested():
            db.flush()
    except IntegrityError as exc:
        if isinstance(exc.orig, ExclusionViolation):
            raise ConflictError("The clinician already has an appointment in that slot") from exc
        if isinstance(exc.orig, UniqueViolation):
            raise ConflictError("This referral already has a booked appointment") from exc
        raise

    referral.assigned_clinician = clinician
    referral_svc.apply_status_change(
        db,
        referral,
        Action.SCHEDULE,
        actor,
        note=f"{starts_at.isoformat()} with {clinician.full_name} at {data.location}",
    )
    referral_svc.on_scheduled(db, referral, appt, actor)
    audit.record(
        db,
        actor_id=actor.id,
        action="appointment.book",
        entity_type="appointment",
        entity_id=appt.id,
        details={"referral_id": str(referral.id), "clinician_id": str(clinician.id)},
    )
    db.flush()
    return appt


def _slot_conflict(clash: Appointment) -> ConflictError:
    return ConflictError(
        "The clinician already has an appointment in that slot",
        details={
            "conflicting_appointment_id": str(clash.id),
            "starts_at": clash.starts_at.isoformat(),
            "ends_at": clash.ends_at.isoformat(),
        },
    )


def _lock_referral(db: Session, appt: Appointment) -> Referral:
    return referral_svc.get_referral(db, appt.referral_id, for_update=True)


def record_outcome(
    db: Session, appt: Appointment, outcome: str, note: str | None, actor: User
) -> Appointment:
    if appt.status != AppointmentStatus.BOOKED:
        raise ConflictError(f"Appointment is already {appt.status.value}")
    if actor.role == Role.CLINICIAN and appt.clinician_id != actor.id:
        raise PermissionDeniedError("Only the booked clinician can record the outcome")
    if appt.starts_at > utcnow():
        raise ValidationFailedError("Outcome cannot be recorded before the appointment starts")

    referral = _lock_referral(db, appt)
    appt.status = AppointmentStatus(outcome)
    appt.outcome_note = note
    if appt.status == AppointmentStatus.NO_SHOW:
        referral_svc.apply_status_change(
            db, referral, Action.UNSCHEDULE, actor, note="Patient did not attend"
        )
        referral_svc.on_no_show(db, referral, appt, actor)
    else:
        referral_svc.add_event(db, referral, "attended", actor, note=note)
    audit.record(
        db,
        actor_id=actor.id,
        action=f"appointment.{outcome}",
        entity_type="appointment",
        entity_id=appt.id,
    )
    db.flush()
    return appt


def cancel(db: Session, appt: Appointment, reason: str, actor: User) -> Appointment:
    if appt.status != AppointmentStatus.BOOKED:
        raise ConflictError(f"Appointment is already {appt.status.value}")
    referral = _lock_referral(db, appt)
    appt.status = AppointmentStatus.CANCELLED
    appt.outcome_note = reason
    referral_svc.apply_status_change(
        db, referral, Action.UNSCHEDULE, actor, note=f"Appointment cancelled: {reason}"
    )
    audit.record(
        db,
        actor_id=actor.id,
        action="appointment.cancel",
        entity_type="appointment",
        entity_id=appt.id,
    )
    db.flush()
    return appt


def cancel_booked_for_referral(db: Session, referral: Referral, reason: str) -> int:
    booked = db.scalars(
        select(Appointment).where(
            Appointment.referral_id == referral.id, Appointment.status == AppointmentStatus.BOOKED
        )
    ).all()
    for appt in booked:
        appt.status = AppointmentStatus.CANCELLED
        appt.outcome_note = reason
    return len(booked)


def has_attended(db: Session, referral_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(
                    Appointment.referral_id == referral_id,
                    Appointment.status == AppointmentStatus.ATTENDED,
                )
            )
        )
    )


def calendar_stmt(
    clinician_id: uuid.UUID | None, start: datetime, end: datetime, include_cancelled: bool
):
    stmt = (
        select(Appointment, Referral)
        .join(Referral, Referral.id == Appointment.referral_id)
        .where(Appointment.starts_at < end, Appointment.ends_at > start)
        .order_by(Appointment.starts_at)
    )
    if clinician_id:
        stmt = stmt.where(Appointment.clinician_id == clinician_id)
    if not include_cancelled:
        stmt = stmt.where(Appointment.status != AppointmentStatus.CANCELLED)
    return stmt

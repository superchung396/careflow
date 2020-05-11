"""Outbox writers and delivery bookkeeping."""

import random
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import messages
from app.errors import ConflictError, NotFoundError
from app.models.appointment import Appointment
from app.models.base import utcnow
from app.models.notification import Channel, Notification, NotificationStatus
from app.models.referral import Referral

BACKOFF_BASE_SECONDS = 30
BACKOFF_CAP_SECONDS = 3600


def enqueue(
    db: Session,
    *,
    event: str,
    channel: Channel,
    recipient: str | None,
    message: messages.Message,
    referral_id: uuid.UUID | None = None,
) -> Notification | None:
    if not recipient:
        return None
    note = Notification(
        referral_id=referral_id,
        event=event,
        channel=channel,
        recipient=recipient,
        subject=message.subject,
        body=message.body,
        status=NotificationStatus.PENDING,
        attempts=0,
        next_attempt_at=utcnow(),
    )
    db.add(note)
    return note


def _initials(referral: Referral) -> str:
    return messages.initials(referral.patient.first_name, referral.patient.last_name)


def on_referral_received(db: Session, referral: Referral) -> None:
    enqueue(
        db,
        event="referral.received",
        channel=Channel.EMAIL,
        recipient=referral.referring_provider_email,
        referral_id=referral.id,
        message=messages.referral_received(
            referral.reference, _initials(referral), referral.patient.mrn, referral.specialty
        ),
    )


def on_referral_scheduled(db: Session, referral: Referral, appt: Appointment) -> None:
    enqueue(
        db,
        event="appointment.booked",
        channel=Channel.SMS,
        recipient=referral.patient.phone,
        referral_id=referral.id,
        message=messages.appointment_booked_patient(appt.starts_at, appt.location),
    )
    enqueue(
        db,
        event="referral.scheduled",
        channel=Channel.EMAIL,
        recipient=referral.referring_provider_email,
        referral_id=referral.id,
        message=messages.referral_scheduled_provider(
            referral.reference, _initials(referral), appt.starts_at, appt.clinician.full_name
        ),
    )


def on_appointment_cancelled(db: Session, referral: Referral, appt: Appointment) -> None:
    enqueue(
        db,
        event="appointment.cancelled",
        channel=Channel.SMS,
        recipient=referral.patient.phone,
        referral_id=referral.id,
        message=messages.appointment_cancelled_patient(appt.starts_at),
    )


def on_referral_completed(db: Session, referral: Referral) -> None:
    enqueue(
        db,
        event="referral.completed",
        channel=Channel.EMAIL,
        recipient=referral.referring_provider_email,
        referral_id=referral.id,
        message=messages.referral_completed(referral.reference, _initials(referral)),
    )


def on_referral_declined(db: Session, referral: Referral) -> None:
    enqueue(
        db,
        event="referral.declined",
        channel=Channel.EMAIL,
        recipient=referral.referring_provider_email,
        referral_id=referral.id,
        message=messages.referral_declined(
            referral.reference, _initials(referral), referral.closed_reason or "not specified"
        ),
    )


# ---------------------------------------------------------------------------
# Delivery bookkeeping (used by the worker)
# ---------------------------------------------------------------------------


def backoff(attempts: int, *, jitter: float | None = None) -> timedelta:
    """Exponential backoff: 30s, 60s, 120s ... capped at 1h, with ±10% jitter."""
    seconds = min(BACKOFF_BASE_SECONDS * (2 ** max(attempts - 1, 0)), BACKOFF_CAP_SECONDS)
    j = jitter if jitter is not None else random.uniform(-0.1, 0.1)  # noqa: S311 - not crypto
    return timedelta(seconds=seconds * (1 + j))


def mark_sent(note: Notification, provider_message_id: str, now: datetime) -> None:
    note.attempts += 1
    note.status = NotificationStatus.SENT
    note.sent_at = now
    note.provider_message_id = provider_message_id
    note.last_error = None


def mark_failed(note: Notification, error: str, now: datetime, max_attempts: int) -> None:
    note.attempts += 1
    note.last_error = error[:2000]
    if note.attempts >= max_attempts:
        note.status = NotificationStatus.DEAD
    else:
        note.next_attempt_at = now + backoff(note.attempts)


def claim_next(db: Session, now: datetime) -> Notification | None:
    """Lock one due notification, skipping rows another worker holds."""
    return db.scalar(
        select(Notification)
        .where(
            Notification.status == NotificationStatus.PENDING,
            Notification.next_attempt_at <= now,
        )
        .order_by(Notification.next_attempt_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )


def retry(db: Session, notification_id: uuid.UUID) -> Notification:
    note = db.get(Notification, notification_id)
    if note is None:
        raise NotFoundError("Notification not found")
    if note.status != NotificationStatus.DEAD:
        raise ConflictError("Only dead-lettered notifications can be retried")
    note.status = NotificationStatus.PENDING
    note.attempts = 0
    note.next_attempt_at = utcnow()
    return note

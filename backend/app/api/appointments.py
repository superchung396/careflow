import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require
from app.db import get_db
from app.domain.catalog import APPOINTMENT_LOCATIONS
from app.errors import ValidationFailedError
from app.models.user import User
from app.permissions import Permission
from app.schemas.appointment import (
    AppointmentCancel,
    AppointmentCreate,
    AppointmentOut,
    AppointmentOutcome,
    CalendarEntry,
)
from app.schemas.referral import ReferralDetail
from app.services import appointments as svc
from app.services import referrals as referral_svc

router = APIRouter(prefix="/api/v1", tags=["appointments"])


@router.get("/appointments/locations", response_model=list[str], summary="Bookable locations")
def locations(_: User = Depends(require(Permission.REFERRAL_READ))) -> list[str]:
    return list(APPOINTMENT_LOCATIONS)


@router.post(
    "/referrals/{referral_id}/appointments",
    response_model=ReferralDetail,
    status_code=201,
    summary="Book an appointment (moves referral to scheduled)",
)
def book_appointment(
    referral_id: uuid.UUID,
    body: AppointmentCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.APPOINTMENT_BOOK)),
) -> ReferralDetail:
    referral = referral_svc.get_referral(db, referral_id, for_update=True)
    svc.book(db, referral, body, actor)
    db.commit()
    return referral_svc.to_detail(referral, actor)


@router.post(
    "/appointments/{appointment_id}/outcome",
    response_model=AppointmentOut,
    summary="Record attended / no-show",
)
def record_outcome(
    appointment_id: uuid.UUID,
    body: AppointmentOutcome,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.APPOINTMENT_OUTCOME)),
) -> AppointmentOut:
    appt = svc.get_appointment(db, appointment_id)
    svc.record_outcome(db, appt, body.outcome, body.note, actor)
    db.commit()
    return AppointmentOut.model_validate(appt)


@router.post(
    "/appointments/{appointment_id}/cancel",
    response_model=AppointmentOut,
    summary="Cancel a booked appointment (referral returns to triaged)",
)
def cancel_appointment(
    appointment_id: uuid.UUID,
    body: AppointmentCancel,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.APPOINTMENT_CANCEL)),
) -> AppointmentOut:
    appt = svc.get_appointment(db, appointment_id)
    svc.cancel(db, appt, body.reason, actor)
    db.commit()
    return AppointmentOut.model_validate(appt)


@router.get("/appointments", response_model=list[CalendarEntry], summary="Calendar view")
def calendar(
    start: datetime,
    end: datetime,
    clinician_id: uuid.UUID | None = None,
    include_cancelled: bool = False,
    mine: bool = Query(default=False, description="Only the caller's appointments"),
    db: Session = Depends(get_db),
    viewer: User = Depends(require(Permission.REFERRAL_READ)),
) -> list[CalendarEntry]:
    if start.tzinfo is None or end.tzinfo is None:
        raise ValidationFailedError("start and end must include a timezone offset")
    if end <= start or end - start > timedelta(days=62):
        raise ValidationFailedError("end must be after start and within 62 days")
    if mine:
        clinician_id = viewer.id
    rows = db.execute(svc.calendar_stmt(clinician_id, start, end, include_cancelled)).all()
    return [
        CalendarEntry.model_validate(
            {
                **AppointmentOut.model_validate(appt).model_dump(),
                "referral_reference": referral.reference,
                "patient_name": referral.patient.display_name,
            }
        )
        for appt, referral in rows
    ]

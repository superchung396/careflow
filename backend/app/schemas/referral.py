import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.domain.catalog import SPECIALTIES
from app.domain.referral_workflow import Action, Priority, ReferralStatus, SlaState
from app.schemas.appointment import AppointmentOut
from app.schemas.common import ORMModel
from app.schemas.patient import PatientSummary
from app.schemas.task import TaskOut
from app.schemas.user import UserSummary


def _check_specialty(v: str) -> str:
    if v not in SPECIALTIES:
        raise ValueError(f"specialty must be one of: {', '.join(SPECIALTIES)}")
    return v


class ReferralCreate(BaseModel):
    patient_id: uuid.UUID
    specialty: str
    priority: Priority
    reason: str = Field(min_length=5, max_length=4000)
    referring_provider_name: str = Field(min_length=2, max_length=120)
    referring_provider_email: EmailStr | None = None
    referring_organization: str | None = Field(default=None, max_length=160)
    received_at: datetime | None = Field(
        default=None,
        description="When the referral was received (defaults to now; may be backdated "
        "up to 30 days for referrals that arrived on paper/fax).",
    )

    _specialty = field_validator("specialty")(_check_specialty)

    @field_validator("received_at")
    @classmethod
    def _tz_aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("received_at must include a timezone offset")
        return v


class TransitionRequest(BaseModel):
    action: Action
    note: str | None = Field(default=None, max_length=4000)
    reason: str | None = Field(default=None, max_length=1000)
    # Triage-only fields
    priority: Priority | None = None
    assigned_clinician_id: uuid.UUID | None = None
    # Optimistic concurrency: reject if the referral changed since it was read.
    expected_version: int | None = Field(default=None, ge=1)


class AssignRequest(BaseModel):
    assigned_clinician_id: uuid.UUID | None
    expected_version: int | None = Field(default=None, ge=1)


class NoteRequest(BaseModel):
    note: str = Field(min_length=1, max_length=4000)


class SlaOut(BaseModel):
    state: SlaState
    due_at: datetime
    remaining_seconds: int | None


class ReferralEventOut(ORMModel):
    id: int
    kind: str
    from_status: str | None
    to_status: str | None
    note: str | None
    created_at: datetime
    actor: UserSummary | None


class ReferralOut(ORMModel):
    id: uuid.UUID
    reference: str
    status: ReferralStatus
    priority: Priority
    specialty: str
    reason: str
    triage_notes: str | None
    referring_provider_name: str
    referring_provider_email: str | None
    referring_organization: str | None
    patient: PatientSummary
    assigned_clinician: UserSummary | None
    received_at: datetime
    triaged_at: datetime | None
    first_scheduled_at: datetime | None
    completed_at: datetime | None
    closed_at: datetime | None
    closed_reason: str | None
    created_at: datetime
    updated_at: datetime
    version: int
    sla: SlaOut
    available_actions: list[Action]


class ReferralDetail(ReferralOut):
    events: list[ReferralEventOut]
    appointments: list[AppointmentOut]
    tasks: list[TaskOut]


class ReferralFilters(BaseModel):
    status: list[ReferralStatus] | None = None
    priority: list[Priority] | None = None
    specialty: str | None = None
    assigned_clinician_id: uuid.UUID | None = None
    patient_id: uuid.UUID | None = None
    sla: SlaState | None = None
    q: str | None = Field(default=None, max_length=100)
    mine: bool = False

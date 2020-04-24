import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domain.catalog import APPOINTMENT_LOCATIONS
from app.models.appointment import AppointmentStatus
from app.schemas.common import ORMModel
from app.schemas.user import UserSummary


class AppointmentCreate(BaseModel):
    clinician_id: uuid.UUID
    starts_at: datetime
    duration_minutes: int = Field(default=30, ge=10, le=240)
    location: str = Field(default=APPOINTMENT_LOCATIONS[0], max_length=120)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("starts_at")
    @classmethod
    def _tz(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("starts_at must include a timezone offset")
        return v

    @field_validator("location")
    @classmethod
    def _location(cls, v: str) -> str:
        if v not in APPOINTMENT_LOCATIONS:
            raise ValueError(f"location must be one of: {', '.join(APPOINTMENT_LOCATIONS)}")
        return v


class AppointmentOutcome(BaseModel):
    outcome: Literal["attended", "no_show"]
    note: str | None = Field(default=None, max_length=2000)


class AppointmentCancel(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)

    @model_validator(mode="after")
    def _strip(self) -> "AppointmentCancel":
        self.reason = self.reason.strip()
        return self


class AppointmentOut(ORMModel):
    id: uuid.UUID
    referral_id: uuid.UUID
    clinician: UserSummary
    starts_at: datetime
    ends_at: datetime
    location: str
    status: AppointmentStatus
    outcome_note: str | None
    created_at: datetime


class CalendarEntry(AppointmentOut):
    referral_reference: str
    patient_name: str

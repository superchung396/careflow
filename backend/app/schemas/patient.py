import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.base import utcnow
from app.schemas.common import ORMModel

Sex = Literal["male", "female", "other", "unknown"]
_PHONE = re.compile(r"^\+?[0-9][0-9 ()\-]{6,20}$")


def _validate_dob(v: date | None) -> date | None:
    if v is None:
        return v
    today = utcnow().date()
    if v > today:
        raise ValueError("date_of_birth cannot be in the future")
    if today.year - v.year > 130:
        raise ValueError("date_of_birth is implausibly old")
    return v


def _validate_phone(v: str | None) -> str | None:
    if v is None or v == "":
        return None
    if not _PHONE.match(v):
        raise ValueError("phone must contain 7-20 digits, optionally with + ( ) - and spaces")
    return v


class PatientBase(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    date_of_birth: date
    sex: Sex
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    preferred_language: str = Field(default="en", min_length=2, max_length=35)

    _dob = field_validator("date_of_birth")(_validate_dob)
    _phone = field_validator("phone")(_validate_phone)

    @field_validator("first_name", "last_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class PatientCreate(PatientBase):
    pass


class PatientUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    date_of_birth: date | None = None
    sex: Sex | None = None
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    preferred_language: str | None = Field(default=None, min_length=2, max_length=35)

    _dob = field_validator("date_of_birth")(_validate_dob)
    _phone = field_validator("phone")(_validate_phone)


class PatientOut(ORMModel):
    id: uuid.UUID
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: date
    sex: Sex
    phone: str | None
    email: str | None
    preferred_language: str
    created_at: datetime
    updated_at: datetime


class PatientSummary(ORMModel):
    id: uuid.UUID
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: date

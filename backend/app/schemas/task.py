import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.task import TaskStatus
from app.schemas.common import ORMModel
from app.schemas.user import UserSummary


def _title(v: str | None) -> str | None:
    if v is None:
        return v
    v = v.strip()
    if len(v) < 3:
        raise ValueError("title must be at least 3 non-blank characters")
    return v


def _tz(v: datetime | None) -> datetime | None:
    if v is not None and v.tzinfo is None:
        raise ValueError("due_at must include a timezone offset")
    return v


class TaskCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    assignee_id: uuid.UUID | None = None
    due_at: datetime | None = None

    _due = field_validator("due_at")(_tz)
    _title = field_validator("title")(_title)


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    assignee_id: uuid.UUID | None = None
    due_at: datetime | None = None
    status: TaskStatus | None = None

    _due = field_validator("due_at")(_tz)
    _title = field_validator("title")(_title)


class TaskOut(ORMModel):
    id: uuid.UUID
    referral_id: uuid.UUID
    title: str
    description: str | None
    assignee: UserSummary | None
    due_at: datetime | None
    status: TaskStatus
    completed_at: datetime | None
    created_at: datetime
    overdue: bool = False


class TaskWithReferral(TaskOut):
    referral_reference: str
    patient_name: str

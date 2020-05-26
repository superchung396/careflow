import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class AuditEntryOut(ORMModel):
    id: int
    actor_id: uuid.UUID | None
    actor_name: str | None = None
    action: str
    entity_type: str
    entity_id: str | None
    details: dict
    ip_address: str | None
    request_id: str | None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditEntryOut]
    next_before_id: int | None

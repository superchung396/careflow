import uuid
from datetime import datetime

from app.models.notification import Channel, NotificationStatus
from app.schemas.common import ORMModel


class NotificationOut(ORMModel):
    id: uuid.UUID
    referral_id: uuid.UUID | None
    event: str
    channel: Channel
    recipient: str
    subject: str | None
    body: str
    status: NotificationStatus
    attempts: int
    next_attempt_at: datetime
    last_error: str | None
    sent_at: datetime | None
    provider_message_id: str | None
    created_at: datetime

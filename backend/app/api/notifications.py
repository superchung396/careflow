import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.db import get_db
from app.models.notification import Notification, NotificationStatus
from app.models.user import User
from app.permissions import Permission
from app.schemas.common import Page
from app.schemas.notification import NotificationOut
from app.services import audit
from app.services import notifications as svc
from app.services.pagination import paginate

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.get("", response_model=Page[NotificationOut], summary="Outbox (delivery status)")
def list_notifications(
    status: NotificationStatus | None = None,
    referral_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require(Permission.NOTIFICATION_READ)),
) -> Page[NotificationOut]:
    stmt = select(Notification).order_by(Notification.created_at.desc(), Notification.id)
    if status:
        stmt = stmt.where(Notification.status == status)
    if referral_id:
        stmt = stmt.where(Notification.referral_id == referral_id)
    rows, total = paginate(db, stmt, page, page_size)
    return Page[NotificationOut](
        items=[NotificationOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/{notification_id}/retry", response_model=NotificationOut)
def retry_notification(
    notification_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.NOTIFICATION_MANAGE)),
) -> NotificationOut:
    note = svc.retry(db, notification_id)
    audit.record(
        db,
        actor_id=actor.id,
        action="notification.retry",
        entity_type="notification",
        entity_id=note.id,
    )
    db.commit()
    return NotificationOut.model_validate(note)

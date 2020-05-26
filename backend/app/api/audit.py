import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.db import get_db
from app.models.audit import AuditLog
from app.models.user import User
from app.permissions import Permission
from app.schemas.audit import AuditEntryOut, AuditPage

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


@router.get("", response_model=AuditPage, summary="Audit trail (keyset paginated, newest first)")
def list_audit(
    entity_type: str | None = Query(default=None, max_length=40),
    entity_id: str | None = Query(default=None, max_length=64),
    actor_id: uuid.UUID | None = None,
    action: str | None = Query(default=None, max_length=64, description="Exact or prefix*"),
    since: datetime | None = None,
    until: datetime | None = None,
    before_id: int | None = Query(default=None, ge=1, description="Cursor from previous page"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require(Permission.AUDIT_READ)),
) -> AuditPage:
    # Keyset pagination on the primary key stays fast however large the
    # append-only table grows, unlike OFFSET which scans skipped rows.
    stmt = (
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_id)
        .order_by(AuditLog.id.desc())
        .limit(limit + 1)
    )
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if action:
        if action.endswith("*"):
            prefix = action[:-1].replace("%", r"\%").replace("_", r"\_")
            stmt = stmt.where(AuditLog.action.like(f"{prefix}%", escape="\\"))
        else:
            stmt = stmt.where(AuditLog.action == action)
    if since:
        stmt = stmt.where(AuditLog.created_at >= since)
    if until:
        stmt = stmt.where(AuditLog.created_at < until)
    if before_id:
        stmt = stmt.where(AuditLog.id < before_id)

    rows = db.execute(stmt).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = [
        AuditEntryOut.model_validate(entry).model_copy(update={"actor_name": name})
        for entry, name in rows
    ]
    return AuditPage(items=items, next_before_id=items[-1].id if has_more and items else None)

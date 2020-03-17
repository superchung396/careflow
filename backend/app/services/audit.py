"""Audit trail recording.

Audit rows are added to the caller's session so they commit atomically with
the change they describe: either both persist or neither does.
"""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.logging_config import client_ip_var, request_id_var
from app.models.audit import AuditLog


def record(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: Any = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=details or {},
        ip_address=client_ip_var.get(),
        request_id=request_id_var.get(),
    )
    db.add(entry)
    return entry

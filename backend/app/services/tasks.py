"""Care tasks: follow-up work items attached to referrals."""

import uuid
from datetime import datetime

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.errors import NotFoundError, PermissionDeniedError, ValidationFailedError
from app.models.base import utcnow
from app.models.referral import Referral, list_load_options
from app.models.task import CareTask, TaskStatus
from app.models.user import Role, User
from app.schemas.task import TaskCreate, TaskOut, TaskUpdate
from app.services import audit


def is_overdue(task: CareTask, now: datetime | None = None) -> bool:
    return (
        task.status == TaskStatus.OPEN
        and task.due_at is not None
        and task.due_at < (now or utcnow())
    )


def to_out(task: CareTask) -> TaskOut:
    out = TaskOut.model_validate(task)
    out.overdue = is_overdue(task)
    return out


def get_task(db: Session, task_id: uuid.UUID) -> CareTask:
    task = db.get(CareTask, task_id)
    if task is None:
        raise NotFoundError("Task not found")
    return task


def _validate_assignee(db: Session, assignee_id: uuid.UUID | None) -> None:
    if assignee_id is None:
        return
    user = db.get(User, assignee_id)
    if user is None or not user.is_active:
        raise ValidationFailedError("assignee_id must reference an active user")


def create_task(
    db: Session,
    referral: Referral,
    data: TaskCreate,
    actor: User | None,
    *,
    automatic: bool = False,
) -> CareTask:
    _validate_assignee(db, data.assignee_id)
    task = CareTask(
        referral_id=referral.id,
        title=data.title.strip(),
        description=data.description,
        assignee_id=data.assignee_id,
        due_at=data.due_at,
        status=TaskStatus.OPEN,
        created_by_id=actor.id if actor else None,
    )
    db.add(task)
    db.flush()
    audit.record(
        db,
        actor_id=actor.id if actor else None,
        action="task.create",
        entity_type="task",
        entity_id=task.id,
        details={"referral_id": str(referral.id), "automatic": automatic},
    )
    return task


def update_task(db: Session, task: CareTask, data: TaskUpdate, actor: User) -> CareTask:
    if actor.role == Role.CLINICIAN and task.assignee_id not in (None, actor.id):
        raise PermissionDeniedError("Clinicians can only update tasks assigned to them")
    changes = data.model_dump(exclude_unset=True)
    if "title" in changes and changes["title"] is None:
        raise ValidationFailedError("title cannot be cleared")
    if "assignee_id" in changes:
        _validate_assignee(db, changes["assignee_id"])
    if "status" in changes:
        if changes["status"] is None:
            raise ValidationFailedError("status cannot be cleared")
        new_status = changes.pop("status")
        if new_status != task.status:
            task.status = new_status
            task.completed_at = utcnow() if new_status == TaskStatus.DONE else None
    for field, value in changes.items():
        setattr(task, field, value)
    audit.record(
        db,
        actor_id=actor.id,
        action="task.update",
        entity_type="task",
        entity_id=task.id,
        details={"fields": sorted(data.model_dump(exclude_unset=True))},
    )
    db.flush()
    db.refresh(task)
    return task


def close_open_tasks(
    db: Session, referral_id: uuid.UUID, *, title_prefix: str | None = None
) -> int:
    """Mark matching open tasks done (e.g. "Schedule appointment" once booked)."""
    stmt = select(CareTask).where(
        CareTask.referral_id == referral_id, CareTask.status == TaskStatus.OPEN
    )
    if title_prefix:
        stmt = stmt.where(CareTask.title.startswith(title_prefix))
    now = utcnow()
    tasks = db.scalars(stmt).all()
    for task in tasks:
        task.status = TaskStatus.DONE
        task.completed_at = now
    return len(tasks)


def cancel_open_tasks(db: Session, referral_id: uuid.UUID) -> int:
    tasks = db.scalars(
        select(CareTask).where(
            CareTask.referral_id == referral_id, CareTask.status == TaskStatus.OPEN
        )
    ).all()
    for task in tasks:
        task.status = TaskStatus.CANCELLED
    return len(tasks)


def list_for_referral(db: Session, referral_id: uuid.UUID) -> list[CareTask]:
    return list(
        db.scalars(
            select(CareTask)
            .where(CareTask.referral_id == referral_id)
            .order_by(CareTask.status, CareTask.due_at.nulls_last(), CareTask.created_at)
        )
    )


def worklist_stmt(
    *,
    assignee_id: uuid.UUID | None,
    status: TaskStatus | None,
    overdue_only: bool,
    now: datetime | None = None,
) -> Select[tuple[CareTask, Referral]]:
    now = now or utcnow()
    stmt = (
        select(CareTask, Referral)
        .join(Referral, Referral.id == CareTask.referral_id)
        .options(*list_load_options())
    )
    if assignee_id:
        stmt = stmt.where(CareTask.assignee_id == assignee_id)
    if status:
        stmt = stmt.where(CareTask.status == status)
    if overdue_only:
        stmt = stmt.where(CareTask.status == TaskStatus.OPEN, CareTask.due_at < now)
    return stmt.order_by(CareTask.due_at.nulls_last(), CareTask.created_at)

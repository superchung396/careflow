import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require
from app.db import get_db
from app.models.task import CareTask, TaskStatus
from app.models.user import User
from app.permissions import Permission
from app.schemas.common import Page
from app.schemas.task import TaskCreate, TaskOut, TaskUpdate, TaskWithReferral
from app.services import referrals as referral_svc
from app.services import tasks as svc
from app.services.pagination import count

router = APIRouter(prefix="/api/v1", tags=["tasks"])


@router.get("/referrals/{referral_id}/tasks", response_model=list[TaskOut])
def referral_tasks(
    referral_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require(Permission.REFERRAL_READ)),
) -> list[TaskOut]:
    referral_svc.get_referral(db, referral_id)
    return [svc.to_out(t) for t in svc.list_for_referral(db, referral_id)]


@router.post("/referrals/{referral_id}/tasks", response_model=TaskOut, status_code=201)
def create_task(
    referral_id: uuid.UUID,
    body: TaskCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.TASK_WRITE)),
) -> TaskOut:
    referral = referral_svc.get_referral(db, referral_id)
    task = svc.create_task(db, referral, body, actor)
    db.commit()
    db.refresh(task)
    return svc.to_out(task)


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: uuid.UUID,
    body: TaskUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.TASK_WRITE)),
) -> TaskOut:
    task = svc.get_task(db, task_id)
    svc.update_task(db, task, body, actor)
    db.commit()
    return svc.to_out(task)


@router.get("/tasks", response_model=Page[TaskWithReferral], summary="Task worklist")
def worklist(
    mine: bool = True,
    status: TaskStatus | None = TaskStatus.OPEN,
    overdue: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    viewer: User = Depends(require(Permission.REFERRAL_READ)),
) -> Page[TaskWithReferral]:
    stmt = svc.worklist_stmt(
        assignee_id=viewer.id if mine else None, status=status, overdue_only=overdue
    )
    total = count(db, stmt.with_only_columns(CareTask.id))
    rows = db.execute(stmt.limit(page_size).offset((page - 1) * page_size)).all()
    items = [
        TaskWithReferral.model_validate(
            {
                **svc.to_out(task).model_dump(),
                "referral_reference": referral.reference,
                "patient_name": referral.patient.display_name,
            }
        )
        for task, referral in rows
    ]
    return Page[TaskWithReferral](items=items, total=total, page=page, page_size=page_size)

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require
from app.db import get_db
from app.errors import ConflictError, NotFoundError, ValidationFailedError
from app.models.user import Role, User
from app.permissions import Permission
from app.schemas.user import UserCreate, UserOut, UserSummary, UserUpdate
from app.security import hash_password
from app.services import audit

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("/directory", response_model=list[UserSummary], summary="Active staff directory")
def directory(
    role: Role | None = None,
    specialty: str | None = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
    _: User = Depends(require(Permission.USER_DIRECTORY)),
) -> list[User]:
    stmt = select(User).where(User.is_active.is_(True)).order_by(User.full_name)
    if role:
        stmt = stmt.where(User.role == role)
    if specialty:
        stmt = stmt.where(User.specialty == specialty)
    return list(db.scalars(stmt))


@router.get("", response_model=list[UserOut], summary="List all users (admin)")
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require(Permission.USER_MANAGE)),
) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at)))


@router.post("", response_model=UserOut, status_code=201, summary="Create a user (admin)")
def create_user(
    body: UserCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.USER_MANAGE)),
) -> User:
    if body.role == Role.CLINICIAN and not body.specialty:
        raise ValidationFailedError("Clinicians must have a specialty")
    user = User(
        email=body.email,
        full_name=body.full_name,
        role=body.role,
        specialty=body.specialty,
        hashed_password=hash_password(body.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A user with that email already exists") from exc
    audit.record(
        db,
        actor_id=actor.id,
        action="user.create",
        entity_type="user",
        entity_id=user.id,
        details={"role": user.role.value},
    )
    db.commit()
    return user


@router.patch("/{user_id}", response_model=UserOut, summary="Update a user (admin)")
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.USER_MANAGE)),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    changes = body.model_dump(exclude_unset=True)
    if user.id == actor.id and (changes.get("is_active") is False or "role" in changes):
        raise ValidationFailedError("Administrators cannot deactivate or re-role themselves")
    for field, value in changes.items():
        setattr(user, field, value)
    audit.record(
        db,
        actor_id=actor.id,
        action="user.update",
        entity_type="user",
        entity_id=user.id,
        details={"fields": sorted(changes)},
    )
    db.commit()
    return user

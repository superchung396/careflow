import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require
from app.db import get_db
from app.domain.catalog import SPECIALTIES
from app.domain.referral_workflow import Priority, ReferralStatus, SlaState
from app.models.user import User
from app.permissions import Permission
from app.schemas.common import Page
from app.schemas.referral import (
    AssignRequest,
    NoteRequest,
    ReferralCreate,
    ReferralDetail,
    ReferralEventOut,
    ReferralFilters,
    ReferralOut,
    TransitionRequest,
)
from app.services import audit
from app.services import referrals as svc
from app.services.pagination import paginate

router = APIRouter(prefix="/api/v1/referrals", tags=["referrals"])


@router.get("/specialties", response_model=list[str], summary="Supported specialties")
def specialties(_: User = Depends(require(Permission.REFERRAL_READ))) -> list[str]:
    return list(SPECIALTIES)


@router.get("", response_model=Page[ReferralOut], summary="Referral worklist")
def list_referrals(
    status: Annotated[list[ReferralStatus] | None, Query()] = None,
    priority: Annotated[list[Priority] | None, Query()] = None,
    specialty: str | None = Query(default=None, max_length=80),
    assigned_clinician_id: uuid.UUID | None = None,
    patient_id: uuid.UUID | None = None,
    sla: SlaState | None = None,
    q: str | None = Query(default=None, max_length=100),
    mine: bool = False,
    sort: svc.SortKey = "sla",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    viewer: User = Depends(require(Permission.REFERRAL_READ)),
) -> Page[ReferralOut]:
    filters = ReferralFilters(
        status=status,
        priority=priority,
        specialty=specialty,
        assigned_clinician_id=assigned_clinician_id,
        patient_id=patient_id,
        sla=sla,
        q=q,
        mine=mine,
    )
    rows, total = paginate(db, svc.list_stmt(filters, viewer, sort), page, page_size)
    return Page[ReferralOut](
        items=[svc.to_out(r, viewer) for r in rows], total=total, page=page, page_size=page_size
    )


@router.post("", response_model=ReferralDetail, status_code=201, summary="Create a referral")
def create_referral(
    body: ReferralCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.REFERRAL_CREATE)),
) -> ReferralDetail:
    referral = svc.create_referral(db, body, actor)
    db.commit()
    return svc.to_detail(referral, actor)


@router.get("/{referral_id}", response_model=ReferralDetail, summary="Referral with timeline")
def get_referral(
    referral_id: uuid.UUID,
    db: Session = Depends(get_db),
    viewer: User = Depends(require(Permission.REFERRAL_READ)),
) -> ReferralDetail:
    referral = svc.get_referral(db, referral_id)
    audit.record(
        db,
        actor_id=viewer.id,
        action="referral.view",
        entity_type="referral",
        entity_id=referral.id,
    )
    db.commit()
    return svc.to_detail(referral, viewer)


@router.post(
    "/{referral_id}/transitions",
    response_model=ReferralDetail,
    summary="Apply a workflow action (triage, decline, cancel, complete)",
)
def transition_referral(
    referral_id: uuid.UUID,
    body: TransitionRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.REFERRAL_READ)),
) -> ReferralDetail:
    referral = svc.get_referral(db, referral_id, for_update=True)
    svc.transition(db, referral, body, actor)
    db.commit()
    return svc.to_detail(referral, actor)


@router.post("/{referral_id}/assign", response_model=ReferralDetail, summary="(Re)assign clinician")
def assign_referral(
    referral_id: uuid.UUID,
    body: AssignRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.REFERRAL_TRIAGE)),
) -> ReferralDetail:
    referral = svc.get_referral(db, referral_id, for_update=True)
    svc.assign(db, referral, body.assigned_clinician_id, actor, body.expected_version)
    db.commit()
    return svc.to_detail(referral, actor)


@router.post(
    "/{referral_id}/notes",
    response_model=ReferralEventOut,
    status_code=201,
    summary="Add a timeline note",
)
def add_note(
    referral_id: uuid.UUID,
    body: NoteRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.REFERRAL_READ)),
) -> ReferralEventOut:
    referral = svc.get_referral(db, referral_id)
    event = svc.add_note(db, referral, body.note, actor)
    db.commit()
    return ReferralEventOut.model_validate(event)

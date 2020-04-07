import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require
from app.db import get_db
from app.models.user import User
from app.permissions import Permission
from app.schemas.common import Page
from app.schemas.patient import PatientCreate, PatientOut, PatientUpdate
from app.services import audit
from app.services import patients as svc
from app.services.pagination import paginate

router = APIRouter(prefix="/api/v1/patients", tags=["patients"])


@router.get("", response_model=Page[PatientOut], summary="Search patients")
def list_patients(
    q: str | None = Query(default=None, max_length=100, description="Name or MRN fragment"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.PATIENT_READ)),
) -> Page[PatientOut]:
    rows, total = paginate(db, svc.search_stmt(q), page, page_size)
    if q:
        audit.record(
            db,
            actor_id=actor.id,
            action="patient.search",
            entity_type="patient",
            details={"results": total},
        )
        db.commit()
    return Page[PatientOut](
        items=[PatientOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=PatientOut, status_code=201, summary="Register a patient")
def create_patient(
    body: PatientCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.PATIENT_WRITE)),
) -> PatientOut:
    patient = svc.create_patient(db, body, actor)
    db.commit()
    return PatientOut.model_validate(patient)


@router.get("/{patient_id}", response_model=PatientOut, summary="Get a patient record")
def get_patient(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.PATIENT_READ)),
) -> PatientOut:
    patient = svc.get_patient(db, patient_id)
    audit.record(
        db, actor_id=actor.id, action="patient.view", entity_type="patient", entity_id=patient.id
    )
    db.commit()
    return PatientOut.model_validate(patient)


@router.patch("/{patient_id}", response_model=PatientOut, summary="Update demographics")
def update_patient(
    patient_id: uuid.UUID,
    body: PatientUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.PATIENT_WRITE)),
) -> PatientOut:
    patient = svc.get_patient(db, patient_id)
    svc.update_patient(db, patient, body, actor)
    db.commit()
    return PatientOut.model_validate(patient)

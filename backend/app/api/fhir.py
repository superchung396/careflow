import json
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require
from app.db import get_db
from app.models.user import User
from app.permissions import Permission
from app.services import audit, fhir
from app.services import patients as patient_svc
from app.services import referrals as referral_svc

router = APIRouter(prefix="/api/v1/fhir", tags=["fhir"])

FHIR_JSON = "application/fhir+json"


def _fhir(resource: dict) -> Response:
    return Response(content=json.dumps(resource), media_type=FHIR_JSON)


@router.get("/Patient/{patient_id}", summary="Patient as a FHIR R4 resource")
def patient(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.PATIENT_READ)),
) -> Response:
    p = patient_svc.get_patient(db, patient_id)
    audit.record(
        db, actor_id=actor.id, action="patient.export_fhir", entity_type="patient", entity_id=p.id
    )
    db.commit()
    return _fhir(fhir.patient_resource(p))


@router.get("/ServiceRequest/{referral_id}", summary="Referral as a FHIR R4 ServiceRequest")
def service_request(
    referral_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require(Permission.REFERRAL_READ)),
) -> Response:
    r = referral_svc.get_referral(db, referral_id)
    audit.record(
        db, actor_id=actor.id, action="referral.export_fhir", entity_type="referral", entity_id=r.id
    )
    db.commit()
    return _fhir(fhir.service_request_resource(r))

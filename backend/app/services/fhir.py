"""Mapping of CareFlow entities to HL7 FHIR R4 resources.

Only the subset of elements CareFlow actually holds is emitted. References:
https://hl7.org/fhir/R4/patient.html and https://hl7.org/fhir/R4/servicerequest.html
"""

from typing import Any

from app.domain.referral_workflow import Priority, ReferralStatus
from app.models.patient import Patient
from app.models.referral import Referral

MRN_SYSTEM = "urn:careflow:mrn"
REFERRAL_SYSTEM = "urn:careflow:referral"

_STATUS = {
    ReferralStatus.RECEIVED: "active",
    ReferralStatus.TRIAGED: "active",
    ReferralStatus.SCHEDULED: "active",
    ReferralStatus.COMPLETED: "completed",
    ReferralStatus.DECLINED: "revoked",
    ReferralStatus.CANCELLED: "revoked",
}
_PRIORITY = {Priority.ROUTINE: "routine", Priority.URGENT: "urgent", Priority.EMERGENT: "stat"}


def patient_resource(p: Patient) -> dict[str, Any]:
    telecom = []
    if p.phone:
        telecom.append({"system": "phone", "value": p.phone, "use": "mobile"})
    if p.email:
        telecom.append({"system": "email", "value": p.email})
    resource: dict[str, Any] = {
        "resourceType": "Patient",
        "id": str(p.id),
        "meta": {"lastUpdated": p.updated_at.isoformat()},
        "identifier": [
            {
                "use": "usual",
                "type": {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/v2-0203",
                            "code": "MR",
                        }
                    ]
                },
                "system": MRN_SYSTEM,
                "value": p.mrn,
            }
        ],
        "name": [{"use": "official", "family": p.last_name, "given": [p.first_name]}],
        "gender": p.sex,
        "birthDate": p.date_of_birth.isoformat(),
        "communication": [
            {
                "language": {
                    "coding": [{"system": "urn:ietf:bcp:47", "code": p.preferred_language}]
                },
                "preferred": True,
            }
        ],
    }
    if telecom:
        resource["telecom"] = telecom
    return resource


def service_request_resource(r: Referral) -> dict[str, Any]:
    resource: dict[str, Any] = {
        "resourceType": "ServiceRequest",
        "id": str(r.id),
        "meta": {"lastUpdated": r.updated_at.isoformat(), "versionId": str(r.version)},
        "identifier": [{"system": REFERRAL_SYSTEM, "value": r.reference}],
        "status": _STATUS[r.status],
        "intent": "order",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://snomed.info/sct",
                        "code": "3457005",
                        "display": "Patient referral",
                    }
                ]
            }
        ],
        "priority": _PRIORITY[r.priority],
        "code": {"text": f"{r.specialty} consultation"},
        "subject": {
            "reference": f"Patient/{r.patient_id}",
            "display": f"{r.patient.first_name} {r.patient.last_name}",
        },
        "authoredOn": r.received_at.isoformat(),
        "requester": {"display": r.referring_provider_name},
        "reasonCode": [{"text": r.reason}],
    }
    if r.assigned_clinician is not None:
        resource["performer"] = [
            {
                "reference": f"Practitioner/{r.assigned_clinician.id}",
                "display": r.assigned_clinician.full_name,
            }
        ]
    if r.triage_notes:
        resource["note"] = [{"text": r.triage_notes}]
    return resource

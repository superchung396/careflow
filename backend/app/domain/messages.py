"""Outbound message templates.

Messages follow a "minimum necessary" principle: SMS to patients never name the
specialty or the reason for referral, and emails to referring providers
identify the patient by initials and MRN only.
"""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

DISPLAY_TZ = ZoneInfo("America/New_York")


@dataclass(frozen=True)
class Message:
    subject: str | None
    body: str


def _when(dt: datetime) -> str:
    local = dt.astimezone(DISPLAY_TZ)
    return local.strftime("%a %d %b %Y at %I:%M %p %Z").replace(" 0", " ")


def initials(first: str, last: str) -> str:
    return f"{first[:1].upper()}.{last[:1].upper()}."


def referral_received(reference: str, patient_initials: str, mrn: str, specialty: str) -> Message:
    return Message(
        subject=f"Referral {reference} received",
        body=(
            f"Your {specialty} referral for patient {patient_initials} (MRN {mrn}) has been "
            f"received as {reference}. We will notify you once it is scheduled."
        ),
    )


def referral_scheduled_provider(
    reference: str, patient_initials: str, starts_at: datetime, clinician: str
) -> Message:
    return Message(
        subject=f"Referral {reference} scheduled",
        body=(
            f"Patient {patient_initials} has been booked with {clinician} on "
            f"{_when(starts_at)} (referral {reference})."
        ),
    )


def appointment_booked_patient(starts_at: datetime, location: str) -> Message:
    return Message(
        subject=None,
        body=(
            f"CareFlow Clinic: your appointment is booked for {_when(starts_at)} at "
            f"{location}. Reply STOP to opt out."
        ),
    )


def appointment_cancelled_patient(starts_at: datetime) -> Message:
    return Message(
        subject=None,
        body=(
            f"CareFlow Clinic: your appointment on {_when(starts_at)} has been cancelled. "
            "We will contact you to rebook."
        ),
    )


def referral_completed(reference: str, patient_initials: str) -> Message:
    return Message(
        subject=f"Referral {reference} completed",
        body=(
            f"The specialist consultation for patient {patient_initials} (referral "
            f"{reference}) is complete. The consult note is available via your usual channel."
        ),
    )


def referral_declined(reference: str, patient_initials: str, reason: str) -> Message:
    return Message(
        subject=f"Referral {reference} declined",
        body=(
            f"Referral {reference} for patient {patient_initials} was declined. Reason: {reason}"
        ),
    )

"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.notification import Channel, Notification, NotificationStatus
from app.models.patient import Patient
from app.models.referral import Referral, ReferralEvent
from app.models.task import CareTask, TaskStatus
from app.models.user import Role, User

__all__ = [
    "Appointment",
    "AppointmentStatus",
    "AuditLog",
    "CareTask",
    "Channel",
    "Notification",
    "NotificationStatus",
    "Patient",
    "Referral",
    "ReferralEvent",
    "Role",
    "TaskStatus",
    "User",
]

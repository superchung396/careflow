"""Role-based access control.

Permissions are declared once here and enforced through the ``require``
dependency in ``app.api.deps``. Keeping the matrix in one table makes it easy
to review and to test exhaustively.
"""

import enum

from app.domain.roles import Role


class Permission(enum.StrEnum):
    PATIENT_READ = "patient:read"
    PATIENT_WRITE = "patient:write"
    REFERRAL_READ = "referral:read"
    REFERRAL_CREATE = "referral:create"
    REFERRAL_TRIAGE = "referral:triage"
    REFERRAL_DECLINE = "referral:decline"
    REFERRAL_CANCEL = "referral:cancel"
    REFERRAL_COMPLETE = "referral:complete"
    APPOINTMENT_BOOK = "appointment:book"
    APPOINTMENT_CANCEL = "appointment:cancel"
    APPOINTMENT_OUTCOME = "appointment:outcome"
    TASK_WRITE = "task:write"
    DASHBOARD_READ = "dashboard:read"
    AUDIT_READ = "audit:read"
    USER_MANAGE = "user:manage"
    USER_DIRECTORY = "user:directory"
    NOTIFICATION_READ = "notification:read"
    NOTIFICATION_MANAGE = "notification:manage"


_ALL = set(Role)

ROLE_PERMISSIONS: dict[Permission, set[Role]] = {
    Permission.PATIENT_READ: _ALL,
    Permission.PATIENT_WRITE: {Role.ADMIN, Role.COORDINATOR},
    Permission.REFERRAL_READ: _ALL,
    Permission.REFERRAL_CREATE: {Role.ADMIN, Role.COORDINATOR},
    Permission.REFERRAL_TRIAGE: {Role.ADMIN, Role.COORDINATOR},
    Permission.REFERRAL_DECLINE: {Role.ADMIN, Role.COORDINATOR, Role.CLINICIAN},
    Permission.REFERRAL_CANCEL: {Role.ADMIN, Role.COORDINATOR},
    Permission.REFERRAL_COMPLETE: {Role.ADMIN, Role.CLINICIAN},
    Permission.APPOINTMENT_BOOK: {Role.ADMIN, Role.COORDINATOR},
    Permission.APPOINTMENT_CANCEL: {Role.ADMIN, Role.COORDINATOR},
    Permission.APPOINTMENT_OUTCOME: {Role.ADMIN, Role.CLINICIAN},
    Permission.TASK_WRITE: _ALL,
    Permission.DASHBOARD_READ: _ALL,
    Permission.AUDIT_READ: {Role.ADMIN},
    Permission.USER_MANAGE: {Role.ADMIN},
    Permission.USER_DIRECTORY: _ALL,
    Permission.NOTIFICATION_READ: {Role.ADMIN, Role.COORDINATOR},
    Permission.NOTIFICATION_MANAGE: {Role.ADMIN},
}


def has_permission(role: Role, permission: Permission) -> bool:
    return role in ROLE_PERMISSIONS.get(permission, set())


def permissions_for(role: Role) -> list[str]:
    return sorted(p.value for p, roles in ROLE_PERMISSIONS.items() if role in roles)

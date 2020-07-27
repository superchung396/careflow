"""Failed-login throttling backed by the audit log.

Using the (already written) ``auth.login_failed`` audit rows instead of an
in-process counter means the limit holds across every API worker and replica
without adding Redis. Two limits apply within the sliding window:

* per (client IP, email) pair — stops password guessing against one account
  without letting an attacker lock a victim out from everywhere;
* per client IP — slows password spraying across many accounts.
"""

import hashlib
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import RateLimitedError
from app.logging_config import client_ip_var
from app.models.audit import AuditLog
from app.models.base import utcnow

PER_IP_MULTIPLIER = 6


def email_fingerprint(email: str) -> str:
    """Stable, non-reversible key so raw emails are not copied into audit details."""
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()[:24]


def check(db: Session, email: str, settings: Settings) -> None:
    ip = client_ip_var.get()
    since = utcnow() - timedelta(seconds=settings.login_window_seconds)
    base = select(func.count()).where(
        AuditLog.action == "auth.login_failed",
        AuditLog.created_at >= since,
        AuditLog.ip_address == ip if ip else AuditLog.ip_address.is_(None),
    )
    pair = db.scalar(base.where(AuditLog.details["email_fp"].astext == email_fingerprint(email)))
    if (pair or 0) >= settings.login_max_attempts:
        raise _limited(settings)
    per_ip = db.scalar(base)
    if (per_ip or 0) >= settings.login_max_attempts * PER_IP_MULTIPLIER:
        raise _limited(settings)


def _limited(settings: Settings) -> RateLimitedError:
    err = RateLimitedError("Too many failed sign-in attempts. Try again later.")
    err.headers = {"Retry-After": str(settings.login_window_seconds)}
    return err

"""Outbox delivery worker.

Run with ``python -m app.worker``. Several instances can run concurrently:
each notification is claimed with ``FOR UPDATE SKIP LOCKED`` inside its own
short transaction, so no two workers deliver the same row.

Delivery is at-least-once: if the process dies after the provider accepted a
message but before COMMIT, the row is retried. The webhook adapter sends an
``Idempotency-Key`` header so receivers can de-duplicate.
"""

import logging
import signal
import time
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.db import session_factory
from app.logging_config import configure_logging
from app.models.base import utcnow
from app.notifications.adapters import Adapter, DeliveryError, build_adapter
from app.services import notifications as svc

log = logging.getLogger("careflow.worker")


@dataclass
class BatchResult:
    sent: int = 0
    failed: int = 0
    dead: int = 0

    @property
    def processed(self) -> int:
        return self.sent + self.failed + self.dead


def process_one(db: Session, adapter: Adapter, settings: Settings) -> str | None:
    """Claim and deliver a single notification. Caller owns the transaction."""
    now = utcnow()
    note = svc.claim_next(db, now)
    if note is None:
        return None
    try:
        message_id = adapter.send(note)
    except DeliveryError as exc:
        svc.mark_failed(note, str(exc), now, settings.notification_max_attempts)
        outcome = note.status.value if note.status.value == "dead" else "failed"
        log.warning(
            "delivery failed",
            extra={"fields": {"notification_id": str(note.id), "attempts": note.attempts}},
        )
        return outcome
    svc.mark_sent(note, message_id, now)
    return "sent"


def run_batch(factory: sessionmaker[Session], adapter: Adapter, settings: Settings) -> BatchResult:
    result = BatchResult()
    for _ in range(settings.worker_batch_size):
        with factory() as db, db.begin():
            outcome = process_one(db, adapter, settings)
        if outcome is None:
            break
        setattr(result, outcome, getattr(result, outcome) + 1)
    return result


def main() -> None:  # pragma: no cover - exercised via docker compose
    settings = get_settings()
    configure_logging(settings.log_level)
    adapter = build_adapter(settings)
    factory = session_factory()
    stopping = False

    def _stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    log.info("worker started", extra={"fields": {"adapter": adapter.name}})
    while not stopping:
        try:
            result = run_batch(factory, adapter, settings)
        except Exception:
            log.exception("worker batch crashed; backing off")
            time.sleep(settings.worker_poll_seconds * 5)
            continue
        if result.processed:
            log.info("batch", extra={"fields": result.__dict__})
        else:
            time.sleep(settings.worker_poll_seconds)
    log.info("worker stopped")


if __name__ == "__main__":  # pragma: no cover
    main()

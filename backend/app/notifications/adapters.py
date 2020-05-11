"""Delivery adapters for outbound notifications.

Real SMS/email providers are out of scope for a portfolio deployment, so two
adapters are provided:

* ``SimulatedAdapter`` (default) — records deliveries in memory and in the
  structured log with the recipient masked. Recipients containing the token
  ``fail`` are rejected, which makes the retry/dead-letter path demonstrable.
* ``WebhookAdapter`` — POSTs a JSON payload, signed with HMAC-SHA256, to a
  configured URL (e.g. a provider bridge or a request bin).
"""

import hashlib
import hmac
import json
import logging
import threading
import uuid
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from app.config import Settings
from app.models.notification import Notification

log = logging.getLogger("careflow.notifications")


class DeliveryError(Exception):
    pass


class Adapter(Protocol):
    name: str

    def send(self, note: Notification) -> str:
        """Deliver ``note``; return a provider message id or raise DeliveryError."""
        ...


def mask(recipient: str) -> str:
    if "@" in recipient:
        local, _, domain = recipient.partition("@")
        return f"{local[:1]}***@{domain}"
    digits = [c for c in recipient if c.isdigit()]
    return "***" + "".join(digits[-2:])


@dataclass
class SimulatedAdapter:
    name: str = "simulated"
    sent: list[dict] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def send(self, note: Notification) -> str:
        if "fail" in note.recipient.lower():
            raise DeliveryError("simulated provider rejected recipient")
        message_id = f"sim-{uuid.uuid4().hex[:16]}"
        record = {
            "id": message_id,
            "notification_id": str(note.id),
            "channel": note.channel.value,
            "recipient": mask(note.recipient),
            "event": note.event,
        }
        with self._lock:
            self.sent.append(record)
        log.info("simulated delivery", extra={"fields": record})
        return message_id


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@dataclass
class WebhookAdapter:
    url: str
    secret: str
    timeout: float = 5.0
    client: httpx.Client | None = None
    name: str = "webhook"

    def send(self, note: Notification) -> str:
        payload = {
            "id": str(note.id),
            "event": note.event,
            "channel": note.channel.value,
            "recipient": note.recipient,
            "subject": note.subject,
            "body": note.body,
        }
        body = json.dumps(payload, separators=(",", ":")).encode()
        headers = {
            "Content-Type": "application/json",
            "X-CareFlow-Signature": sign(self.secret, body),
            "Idempotency-Key": str(note.id),
        }
        client = self.client or httpx.Client(timeout=self.timeout)
        try:
            resp = client.post(self.url, content=body, headers=headers)
        except httpx.HTTPError as exc:
            raise DeliveryError(f"webhook transport error: {exc.__class__.__name__}") from exc
        finally:
            if self.client is None:
                client.close()
        if resp.status_code >= 300:
            raise DeliveryError(f"webhook returned HTTP {resp.status_code}")
        try:
            return str(resp.json().get("message_id") or note.id)
        except ValueError:
            return str(note.id)


def build_adapter(settings: Settings) -> Adapter:
    if settings.notification_adapter == "webhook":
        return WebhookAdapter(
            url=settings.notification_webhook_url or "",
            secret=settings.notification_webhook_secret,
        )
    return SimulatedAdapter()

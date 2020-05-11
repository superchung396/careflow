import json
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.domain import messages
from app.models.notification import Channel, Notification, NotificationStatus
from app.notifications.adapters import (
    DeliveryError,
    SimulatedAdapter,
    WebhookAdapter,
    mask,
    sign,
)
from app.services.notifications import backoff, mark_failed, mark_sent

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)


def _note(recipient="+1 555 010 4477", channel=Channel.SMS) -> Notification:
    return Notification(
        id=uuid.uuid4(),
        event="appointment.booked",
        channel=channel,
        recipient=recipient,
        subject=None,
        body="hello",
        status=NotificationStatus.PENDING,
        attempts=0,
        next_attempt_at=NOW,
    )


def test_patient_sms_contains_no_clinical_details():
    msg = messages.appointment_booked_patient(NOW, "Telehealth")
    assert "Telehealth" in msg.body
    for word in ("Cardiology", "referral", "diagnosis"):
        assert word.lower() not in msg.body.lower()
    # 15:00 UTC is 10:00 in New York (EST)
    assert "10:00 AM" in msg.body


def test_provider_email_uses_initials_only():
    msg = messages.referral_received(
        "REF-1001", messages.initials("avery", "synthetic"), "CF100001", "Cardiology"
    )
    assert "A.S." in msg.body
    assert "avery" not in msg.body.lower()
    assert msg.subject == "Referral REF-1001 received"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("avery@example.org", "a***@example.org"), ("+1 555 010 4477", "***77")],
)
def test_mask(value, expected):
    assert mask(value) == expected


def test_backoff_grows_and_caps():
    assert backoff(1, jitter=0) == timedelta(seconds=30)
    assert backoff(2, jitter=0) == timedelta(seconds=60)
    assert backoff(4, jitter=0) == timedelta(seconds=240)
    assert backoff(20, jitter=0) == timedelta(hours=1)
    assert timedelta(seconds=27) <= backoff(1) <= timedelta(seconds=33)


def test_mark_failed_schedules_retry_then_dead_letters():
    note = _note()
    mark_failed(note, "boom", NOW, max_attempts=3)
    assert note.status == NotificationStatus.PENDING
    assert note.attempts == 1
    assert note.next_attempt_at > NOW
    mark_failed(note, "boom", NOW, max_attempts=3)
    mark_failed(note, "boom", NOW, max_attempts=3)
    assert note.status == NotificationStatus.DEAD
    assert note.last_error == "boom"


def test_mark_sent():
    note = _note()
    mark_sent(note, "sim-1", NOW)
    assert note.status == NotificationStatus.SENT
    assert note.sent_at == NOW
    assert note.attempts == 1


def test_simulated_adapter_records_masked_and_fails_on_token():
    adapter = SimulatedAdapter()
    mid = adapter.send(_note())
    assert mid.startswith("sim-")
    assert adapter.sent[0]["recipient"] == "***77"
    with pytest.raises(DeliveryError):
        adapter.send(_note(recipient="fail@example.org", channel=Channel.EMAIL))


def test_webhook_adapter_signs_payload():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["sig"] = request.headers["X-CareFlow-Signature"]
        captured["key"] = request.headers["Idempotency-Key"]
        captured["body"] = request.content
        return httpx.Response(202, json={"message_id": "prov-42"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = WebhookAdapter(url="https://hooks.example.org/x", secret="s3cret", client=client)
    note = _note()
    assert adapter.send(note) == "prov-42"
    assert captured["sig"] == sign("s3cret", captured["body"])
    assert captured["key"] == str(note.id)
    assert json.loads(captured["body"])["event"] == "appointment.booked"


def test_webhook_adapter_raises_on_http_error():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    adapter = WebhookAdapter(url="https://hooks.example.org/x", secret="s", client=client)
    with pytest.raises(DeliveryError, match="503"):
        adapter.send(_note())


def test_webhook_adapter_wraps_transport_errors():
    def boom(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client = httpx.Client(transport=httpx.MockTransport(boom))
    adapter = WebhookAdapter(url="https://hooks.example.org/x", secret="s", client=client)
    with pytest.raises(DeliveryError, match="ConnectError"):
        adapter.send(_note())

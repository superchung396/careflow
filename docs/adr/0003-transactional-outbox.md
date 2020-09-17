# ADR-0003: Transactional outbox for notifications, with a simulated provider

- **Status:** Accepted
- **Date:** 2020-05-11

## Context

Workflow milestones trigger outbound messages. A referral that is received,
scheduled, completed or declined notifies the referring provider. A booking or
cancellation sends the patient an SMS. Calling a provider inside the request
causes two problems:

1. A slow or failing provider slows down or fails the clinical workflow.
2. The message can be sent and then the transaction rolls back, or the reverse.

No real SMS or email provider is available to a public portfolio deployment,
and none should be.

## Decision

- Write a `notifications` row **in the same transaction** as the state change
  (the outbox pattern).
- A separate worker process claims due rows with
  `SELECT … FOR UPDATE SKIP LOCKED LIMIT 1`, one short transaction per message.
  Any number of workers can run, and none of them delivers a row another
  worker holds.
- Failed deliveries are retried with exponential backoff: 30 s doubling up to
  1 h, with ±10 % jitter. After `CAREFLOW_NOTIFICATION_MAX_ATTEMPTS` failures
  the row becomes `dead`. An admin can retry it from the UI or the API.
- Delivery goes through an `Adapter` protocol:
  - `simulated` (the default) logs the delivery with the recipient masked.
    Recipients that contain `fail` are rejected on purpose, so the retry and
    dead-letter path can be demonstrated.
  - `webhook` POSTs JSON signed with HMAC-SHA256 in `X-CareFlow-Signature`,
    with an `Idempotency-Key` header.
- Message templates follow a minimum-necessary rule. A patient SMS never names
  the specialty or the reason for referral. A provider email identifies the
  patient by initials and MRN only.

## Consequences

- Delivery is **at least once**. If the worker crashes after the provider
  accepts a message but before it commits, the message is sent again. Receivers
  should de-duplicate on `Idempotency-Key`.
- Latency from the action to delivery is bounded by `CAREFLOW_WORKER_POLL_SECONDS`
  (2 s by default). That is acceptable for these messages.
- Polling was chosen over `LISTEN/NOTIFY`. It is simpler and holds up through
  restarts, and the partial index on pending rows keeps the poll cheap.
- **Limitation:** connecting a real provider such as Twilio or SES needs a new
  adapter or a webhook bridge. Neither is included.

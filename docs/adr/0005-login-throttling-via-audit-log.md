# ADR-0005: Throttle failed logins using the audit log

- **Status:** Accepted
- **Date:** 2020-07-27

## Context

Password guessing has to be rate limited. The API runs several Uvicorn workers,
and in the cloud it may run several replicas, so an in-memory counter would let
every process keep its own budget. Adding Redis only for this adds another
service to operate.

## Decision

Every failed login already writes an `auth.login_failed` audit row, which holds
the client IP and a SHA-256 fingerprint of the email (never the raw address).
Before checking a password, the API counts these rows inside a sliding window
(`CAREFLOW_LOGIN_WINDOW_SECONDS`, 300 s by default):

- **Per (IP, email) pair:** at most `CAREFLOW_LOGIN_MAX_ATTEMPTS` (5). This
  stops guessing against one account without letting an attacker lock a
  victim out from every location.
- **Per IP:** at most 6 × that limit. This slows password spraying across many
  accounts.

When either limit is exceeded, the API returns `429` with `Retry-After`. A
partial index on `(ip_address, created_at) WHERE action = 'auth.login_failed'`
keeps the check cheap.

## Consequences

- The limit holds across all workers and replicas without new infrastructure.
- The client IP comes from `X-Forwarded-For` through Uvicorn
  `--proxy-headers`. `FORWARDED_ALLOW_IPS` must be limited to the real reverse
  proxy in production. Otherwise clients can spoof their IP. In Compose the API
  port is published on `127.0.0.1` only.
- Each login attempt costs one extra indexed query.

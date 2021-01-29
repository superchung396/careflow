# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- axe-core WCAG 2.1 A/AA scans in the Playwright suite.

### Fixed

- Content links are underlined so they are not distinguished by colour alone.
- Fresh Linux checkouts: the migrate entrypoint is installed as executable, and
  every backend service builds its image instead of trying to pull it.

## [0.1.0] - 2021-01-29

First complete release.

### Added

- **Referral workflow.** A state machine covering received → triaged →
  scheduled → completed, plus declined and cancelled. SLA targets depend on
  priority (24 h / 72 h / 14 d) and track on-track, at-risk, breached and met.
- **Worklist.** Filters for status, priority, specialty, SLA and assignee,
  search by patient, MRN or reference, and SLA-ordered sorting.
- **Patient registry.** MRNs allocated from a database sequence, trigram
  search, duplicate detection, contact-detail editing and audited record
  access.
- **Appointments.** A PostgreSQL exclusion constraint prevents double booking.
  Outcomes are attended or no-show; a no-show returns the referral to triage
  and creates a follow-up task. There is also a weekly schedule view.
- **Care tasks.** Created automatically on triage and on a no-show, with an
  overdue-aware task worklist.
- **Notifications.** A transactional outbox delivered by a background worker
  using `SKIP LOCKED`, exponential backoff and dead-lettering. Adapters:
  `simulated` (default) and an HMAC-signed `webhook`. Messages follow a
  minimum-necessary rule.
- **FHIR R4 export** of `Patient` and `ServiceRequest` resources.
- **Dashboard.** SLA breaches and at-risk counts, 30-day met rate, median and
  p90 time to schedule, 14-day intake and backlog.
- **Append-only audit log.** Enforced by database triggers, browsable by admins
  with keyset pagination, and carrying a request id on every entry.
- **Accounts.** Authentication with bcrypt and JWT, an RBAC permission matrix,
  admin user management and failed-login throttling backed by the audit log.
- **Frontend.** React and TypeScript screens for the dashboard, referrals,
  referral detail, new referral, patients, tasks, schedule, notifications,
  audit and users.
- **Running locally.** Docker Compose runs `db`, `migrate` (with a
  deterministic synthetic seed), `api`, `worker` and `web` (nginx with CSP and
  an `/api` reverse proxy).
- **Tests and CI.**
  - pytest: unit tests plus integration tests against real PostgreSQL, with
    migration drift and query-budget tests.
  - Vitest, and a Playwright E2E suite.
  - k6 read-mix and booking-contention scripts.
  - GitHub Actions runs lint, tests, a migration round-trip, E2E and a k6
    concurrency gate.
- **Documentation.**
  - Architecture (Mermaid), ADRs 0001–0006, API reference with an OpenAPI
    document, security, testing, performance, demo and deployment guides.
  - An optional Render blueprint.
  - `scripts/demo-api.sh` and a Makefile.

### Fixed

- 409 instead of 500 when an optimistic-lock conflict occurs.
- nginx re-resolves the API hostname, so the proxy keeps working after the API
  container restarts.
- An explicit sign-out no longer sends the next user to the previous user's
  page.
- Seed data never books an appointment before triage.

### Performance

- List endpoints raiseload detail-only collections, cutting each request from
  6 SQL statements to 3.

[Unreleased]: ../../compare/v0.1.0...HEAD
[0.1.0]: ../../releases/tag/v0.1.0

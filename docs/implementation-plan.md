# CareFlow — Implementation Plan

## Product summary

CareFlow manages outpatient **specialist referrals**. A referral arrives from an
external (referring) provider, a care coordinator triages it, books an appointment
with a specialist clinician, and the clinician completes it. Each referral carries
a priority-driven SLA (time from receipt to a booked appointment). Every write and
every patient-record read is recorded in an append-only audit log. Outbound
notifications (to patients and referring providers) are delivered asynchronously
through a transactional outbox.

### Roles

| Role        | Capabilities                                                              |
|-------------|---------------------------------------------------------------------------|
| admin       | Everything, plus user management and audit-log access                     |
| coordinator | Register patients, create/triage/decline/cancel referrals, book appointments, manage tasks |
| clinician   | View referrals, complete/no-show appointments, complete referrals, manage own tasks |

### Primary end-to-end workflow

1. Coordinator signs in.
2. Registers (or finds) a patient.
3. Creates a referral (specialty, priority, reason, referring provider).
4. Triages it (optionally adjusting priority, assigning a clinician).
5. Books an appointment — the database rejects overlapping bookings for a clinician.
6. Clinician marks the appointment attended and completes the referral.
7. Notifications are queued at each milestone and delivered by the worker.
8. Dashboard reflects status counts, SLA breaches, and time-to-schedule.

## Technical stack (see ADR-0001)

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17, psycopg 3
- **Worker:** Python process sharing the backend codebase (outbox polling, `SKIP LOCKED`)
- **Frontend:** React + TypeScript + Vite, React Router, TanStack Query
- **Tests:** pytest (unit + integration against real Postgres), Vitest + Testing Library, Playwright (E2E)
- **Perf:** k6 scripts (run through the official Docker image)
- **Ops:** Docker Compose, GitHub Actions, optional Render blueprint

## Milestones

### M0 — Foundations
- Repository scaffolding, plan, status, ADR for stack.
- FastAPI skeleton, settings, health endpoints, structured logging.
- SQLAlchemy + Alembic wiring.

### M1 — Identity & patients (MVP core)
- Users, bcrypt hashing, JWT login, role-based access dependencies.
- Patients CRUD with search + pagination.
- Append-only audit log (DB trigger blocks UPDATE/DELETE).
- Integration test harness against Postgres.

### M2 — Referral workflow (MVP core)
- Referral model, state machine (pure domain module), timeline events.
- SLA computation (due date, at-risk, breached).
- Referral API: create, list/filter/paginate, detail, transitions.

### M3 — Scheduling & tasks
- Appointments with Postgres exclusion constraint (no overlapping bookings per clinician).
- Appointment outcomes (attended / no-show / cancelled) drive referral state.
- Care tasks attached to referrals.

### M4 — Notifications & integrations
- Transactional outbox table written in the same transaction as the state change.
- Worker with `FOR UPDATE SKIP LOCKED`, exponential backoff retries, dead-lettering.
- Adapters: `simulated` (local, default) and `webhook` (HTTP POST).
- FHIR R4 export of Patient and ServiceRequest resources.

### M5 — Dashboard & seed data
- Metrics endpoint (status counts, SLA breaches, median time-to-schedule, overdue tasks).
- Deterministic synthetic seed data.

### M6 — Frontend
- Login, dashboard, referral worklist, referral detail (timeline, transitions,
  scheduling, tasks), patients, new referral, audit log (admin).

### M7 — Packaging & quality
- Dockerfiles, Compose (db, migrate, api, worker, web), `.env.example`.
- Vitest unit tests, Playwright E2E, GitHub Actions CI.
- k6 performance scripts.

### M8 — Hardening & docs
- Optimistic concurrency on referrals, login rate limiting, security headers.
- Architecture diagrams (Mermaid), ADRs, API docs, security docs, demo guide,
  deployment guide, CHANGELOG.

## Out of scope (documented limitations)

- Real EHR integration, real SMS/fax/email delivery (simulated adapter is provided).
- Multi-tenant organizations, SSO/OIDC, refresh tokens.
- HIPAA compliance certification — security controls are illustrative.

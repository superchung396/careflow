# Implementation Status

_Last updated: 2020-06-12_

| Milestone | Status |
|-----------|--------|
| M0 Foundations | Done |
| M1 Identity & patients | Done |
| M2 Referral workflow | Done |
| M3 Scheduling & tasks | Done |
| M4 Notifications & integrations | Done |
| M5 Dashboard & seed | Done |
| M6 Frontend | Not started |
| M7 Packaging & quality | In progress (backend image + Compose done) |
| M8 Hardening & docs | Not started |

## Completed

- FastAPI app with JSON logging, request ids, security headers, health probes.
- Alembic migrations 0001–0004 (users/patients/audit, referrals, appointments/tasks, outbox).
- JWT auth, RBAC permission matrix, admin user management.
- Patients registry with trigram search, duplicate detection, PHI access auditing.
- Referral state machine + SLA evaluation (pure domain module), worklist filters.
- Appointment booking guarded by a Postgres exclusion constraint; outcomes drive state.
- Care tasks (auto-created on triage / no-show).
- Transactional outbox + worker (`SKIP LOCKED`, backoff, dead-letter), simulated + webhook adapters.
- FHIR R4 Patient / ServiceRequest export; dashboard metrics; audit trail API.
- Deterministic synthetic seed; `docker compose up` brings up db, migrate+seed, api, worker.

## Tests executed

- `pytest` (backend): 122 passed against PostgreSQL 17 (unit + integration).
- Manual: `docker compose up -d --build`, login as coordinator, `GET /api/v1/dashboard`.

## Next step

M6: scaffold the React + TypeScript frontend in `frontend/` (Vite), then add the
`web` service (nginx) to Compose.

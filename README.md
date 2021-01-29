# CareFlow

[![CI](https://github.com/superchung396/careflow/actions/workflows/ci.yml/badge.svg)](https://github.com/superchung396/careflow/actions/workflows/ci.yml)

**CareFlow is a specialist-referral and care-coordination platform for outpatient clinics.**
It follows each referral from intake through triage, scheduling and completion,
and enforces turnaround SLAs by priority. It stops double booking at the
database level, notifies patients and referring providers through a
transactional outbox, and keeps an append-only audit trail of every change and
every patient-record read.

> Portfolio project built to demonstrate full-stack engineering practice. **All
> data is synthetic.** It is not a medical device, has not been assessed for
> HIPAA or any other compliance regime, and must not be used with real patient
> information. It is not affiliated with any employer or health system.

![CareFlow dashboard: SLA breaches, at-risk referrals, SLA met rate, time to schedule, pipeline, backlog by priority and specialty, 14-day intake](docs/images/dashboard.png)

| Worklist, sorted by SLA due time | Referral detail: appointments, tasks, timeline |
|---|---|
| ![Referral worklist](docs/images/worklist.png) | ![Referral detail](docs/images/referral-detail.png) |

<sub>Screenshots of the seeded synthetic demo data. Regenerate them with `node e2e/screenshots.mjs` while the stack is running.</sub>

## Contents

- [Features](#features)
- [How a referral flows](#how-a-referral-flows)
- [Engineering highlights](#engineering-highlights)
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [Using the app](#using-the-app)
- [API](#api)
- [Configuration](#configuration)
- [Local development](#local-development)
- [Testing](#testing)
- [Performance](#performance)
- [Deployment](#deployment)
- [Troubleshooting](#troubleshooting)
- [Repository layout](#repository-layout)
- [Documentation](#documentation)
- [Limitations and roadmap](#limitations-and-roadmap)
- [Contributing, security and license](#contributing-security-and-license)

## Features

| Area | What you can do |
|------|-----------------|
| **Dashboard** | Open SLA breaches and at-risk referrals (each links to the filtered worklist), the 30-day SLA met rate, median and p90 hours to schedule, pipeline by status, open backlog by priority and specialty, 14-day intake trend, overdue tasks, and notification backlog |
| **Referral worklist** | Filter by status, priority, specialty, SLA state or "assigned to me"; search by patient name, MRN or `REF-` reference; sort by SLA due time, priority or newest. Filters live in the URL, so views can be bookmarked and shared |
| **Intake** | Register a patient (MRN allocated automatically, with duplicate detection on name and date of birth) or pick an existing one, then record the referral. Paper or fax referrals can be backdated up to 30 days |
| **Triage** | Confirm or change the priority (the SLA due time is recalculated) and assign a clinician of the matching specialty. A "Schedule appointment" task is created automatically |
| **Scheduling** | Book a slot with a clinician; overlapping bookings are rejected. Cancel an appointment (the referral returns to triage), or record attended or no-show (a no-show creates a follow-up task). There is also a weekly schedule view per clinician |
| **Completion** | The assigned clinician completes the referral after an attended visit, and the referring provider is notified |
| **Tasks** | Per-referral checklist plus a personal task worklist that highlights overdue tasks |
| **Timeline** | Every status change, booking, outcome, reassignment and note, with the actor and time |
| **Patients** | Search, view the patient's referral history, edit contact details |
| **Notifications** | Outbox view of every email and SMS the workflow queued, with delivery state, attempts and errors. Admins can retry dead-lettered messages |
| **Interoperability** | Download any referral as an HL7 FHIR R4 `ServiceRequest`; patients are available as FHIR `Patient` |
| **Administration** | Create users, assign roles and deactivate accounts. The audit log can be filtered by action or entity |

### Roles

| Role | Can |
|------|-----|
| **Coordinator** | Register patients, create, triage, decline and cancel referrals, book and cancel appointments, manage tasks, view the outbox |
| **Clinician** | View referrals, record outcomes for their own appointments, complete their own referrals, decline, manage their own tasks |
| **Admin** | Everything above, plus users, the audit log and notification retries |

The complete permission matrix is in [docs/security.md](docs/security.md#authorization).
The server enforces every permission, and the UI only hides actions the user
cannot take.

## How a referral flows

```mermaid
stateDiagram-v2
    [*] --> received: coordinator records referral
    received --> triaged: triage (priority, clinician)
    received --> declined: decline (reason)
    received --> cancelled: cancel (reason)
    triaged --> scheduled: appointment booked
    triaged --> declined
    triaged --> cancelled
    scheduled --> triaged: appointment cancelled / no-show
    scheduled --> completed: clinician completes after attended visit
    scheduled --> cancelled: cancel (booking cancelled too)
```

The **SLA** is the time from receipt to the *first* booking:

| Priority | Target | Shown as "at risk" when |
|----------|--------|-------------------------|
| Emergent | 24 hours | under 6 hours remain |
| Urgent | 72 hours | under 18 hours remain |
| Routine | 14 days | under 3.5 days remain |

Notifications are queued at each milestone:

| Milestone | Message |
|-----------|---------|
| Received | Acknowledgement email to the referring provider |
| Booked | Confirmation SMS to the patient, plus an email to the provider |
| Appointment cancelled | SMS to the patient |
| Completed or declined | Email to the referring provider |

Patient SMS messages never mention the specialty or the reason for referral, and
provider emails identify the patient by initials and MRN only.

## Engineering highlights

- **Workflow rules as a pure domain module.**
  - `app/domain/referral_workflow.py` has no I/O, and its unit test covers the
    whole transition table.
  - The SLA rule is implemented twice: in Python for API responses, and in SQL
    for worklist filters and dashboard counts. A test checks that the two agree.
- **Integrity enforced by PostgreSQL, not only by the application.**
  - A `btree_gist` **exclusion constraint** makes overlapping bookings
    impossible, even under concurrent requests. A k6 test sent 20 concurrent
    clients at each of 10 slots: exactly 10 bookings succeeded, and the
    other 190 attempts received `409`.
  - **Triggers** make the audit log append-only: `UPDATE`, `DELETE` and
    `TRUNCATE` are rejected.
  - `CHECK` constraints keep states consistent. For example, a closed
    referral must have a reason, and a sent notification must have `sent_at`.
  - `version_id_col` provides optimistic locking: a stale write returns
    `409`.
- **Transactional outbox.** Notifications are written in the same transaction
  as the change that triggered them. A worker delivers them:
  - Messages are claimed with `FOR UPDATE SKIP LOCKED`, so several workers
    can run safely.
  - Failed deliveries are retried with exponential backoff and jitter, then
    dead-lettered.
  - Adapters: a local simulator (the default) or an HMAC-signed webhook.
- **Security in depth.**
  - bcrypt password hashing, with an equalised response time for unknown
    accounts.
  - JWT tokens with algorithm and claim checks.
  - Login throttling backed by the audit log, so it holds across all API
    workers.
  - Read-access auditing, strict CSP, no patient data in logs, and non-root
    containers.
  - The app refuses to start with a weak secret in production.
- **Performance driven by measurement.**
  - Per-request SQL statement counts are guarded by tests; list endpoints went
    from 6 to 3 statements.
  - Trigram search index, partial indexes for the worker and the login
    throttle, and keyset pagination for the audit log.
- **Tests at every layer.**
  - 134 backend tests against real PostgreSQL, with 94 % line coverage.
  - 22 frontend tests.
  - 12 Playwright browser tests, including axe-core WCAG 2.1 A/AA scans.
  - k6 load and concurrency tests.
  - All of these run in GitHub Actions.

## Architecture

```mermaid
flowchart LR
    B([Browser]) --> W["web · nginx<br/>SPA + /api proxy"]
    W --> A["api · FastAPI<br/>(Uvicorn ×2)"]
    A --> D[("PostgreSQL 17<br/>EXCLUDE · triggers · CHECK")]
    K["worker<br/>outbox delivery"] -->|SKIP LOCKED| D
    K --> N[["simulated / webhook<br/>SMS · email"]]
    M["migrate<br/>alembic + seed"] --> D
```

- **Layers.** The backend has three: `app/api` handles HTTP, validation and
  permissions, `app/services` holds the application logic and writes the audit
  and outbox rows, and `app/domain` holds the pure rules.
- **API and worker.** They share one codebase and one database, but run as
  separate processes.
- **One browser origin.** The browser talks only to nginx, which serves the
  SPA and proxies `/api`, so the default setup needs no CORS.

For context, container, sequence and entity-relationship diagrams, see
[docs/architecture.md](docs/architecture.md). The reasons behind the main
choices are recorded in [docs/adr](docs/adr).

| Layer | Stack |
|-------|-------|
| API / worker | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, Pydantic 2 |
| Database | PostgreSQL 17 (`pg_trgm`, `btree_gist`) |
| Web | React 19, TypeScript, Vite, React Router, TanStack Query, plain CSS |
| Tests | pytest, Vitest + Testing Library, Playwright + axe-core, k6 |
| Ops | Docker Compose, nginx-unprivileged, GitHub Actions, Dependabot, Render blueprint (optional) |

## Quick start

**Prerequisites:** Docker with Compose v2 (`docker compose version`), and
ports 8080 and 8000 free on localhost. Nothing else is needed to run the app.

```bash
git clone <this-repository-url> careflow && cd careflow
cp .env.example .env                  # optional; every value has a local default
docker compose up -d --build --wait   # first build takes a few minutes
```

Compose starts five services:

| Service | Role |
|---------|------|
| `db` | PostgreSQL 17 |
| `migrate` | One-shot job: runs the migrations, then loads the synthetic demo data if the database is empty |
| `api` | The FastAPI backend |
| `worker` | Delivers queued notifications |
| `web` | nginx serving the SPA and proxying `/api` |

`--wait` returns once everything is healthy.

| URL | What |
|-----|------|
| <http://localhost:8080> | Web app |
| <http://localhost:8000/docs> | Interactive API docs (Swagger UI); ReDoc at `/redoc` |
| <http://localhost:8000/health/ready> | Readiness probe (checks the database) |

Every demo account uses the password `CareFlow-Demo-2020!`:

| Email | Role | Name |
|-------|------|------|
| `coordinator@careflow.example` | Care coordinator | Casey Coordinator |
| `clinician@careflow.example` | Clinician (Cardiology) | Dr. Quinn Hart |
| `admin@careflow.example` | Administrator | Alex Admin |

The seed also creates a second coordinator, nine more clinicians (one or two per
specialty), 70 fictional patients and about 140 referrals spread over the past
four weeks.

Everyday commands:

```bash
docker compose logs -f api worker   # follow logs (structured JSON)
docker compose down                 # stop, keep data
docker compose down -v              # stop and delete all data (re-seeds on next up)
```

A `Makefile` wraps these and the test commands. Run `make help` for the list.

## Using the app

For the guided 10-minute walk-through, see [docs/demo.md](docs/demo.md). In short:

1. **Coordinator:** choose *Referrals → New referral*, register a patient and
   record an urgent Cardiology referral.
2. **Triage** it and assign *Dr. Quinn Hart*.
3. **Book appointment.** Choose a time a few minutes in the past (same-day
   walk-ins can be documented afterwards), so the clinician can record the
   outcome straight away.
4. **Sign out.** Sign in as the clinician, choose *Mark attended*, then
   *Complete*.
5. **Coordinator:** open *Notifications*. All four messages show as `sent`
   after a few seconds.
6. **Admin:** open *Audit log* to see who viewed and changed the record.

To run the same workflow without a browser (needs `curl` and `jq`):

```bash
scripts/demo-api.sh            # defaults to http://localhost:8080
```

## API

Every endpoint is under `/api/v1` and uses JSON with bearer-token
authentication. The OpenAPI document is committed as
[docs/openapi.json](docs/openapi.json); regenerate it with `make openapi`.
Conventions, the error format, the endpoint table and a curl walk-through are
in [docs/api.md](docs/api.md).

```bash
API=http://localhost:8080/api/v1
TOKEN=$(curl -s -X POST $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"coordinator@careflow.example","password":"CareFlow-Demo-2020!"}' \
  | python -c "import sys, json; print(json.load(sys.stdin)['access_token'])")

curl -s "$API/referrals?sla=breached&page_size=5" -H "Authorization: Bearer $TOKEN"
curl -s "$API/dashboard" -H "Authorization: Bearer $TOKEN"
```

Every error uses the same shape:
`{"error": {"code", "message", "details"}}`. The codes mean:

| Status | Meaning |
|--------|---------|
| 401 | Not signed in, or the token is invalid or expired |
| 403 | Not permitted |
| 404 | Not found |
| 409 | Conflict: invalid transition, stale version or double booking |
| 422 | Validation failed |
| 429 | Too many failed sign-ins |

## Configuration

All backend settings are environment variables with the `CAREFLOW_` prefix.
Copy `.env.example` to `.env` to override them; Compose reads it automatically.
The most important ones:

| Variable | Default | Purpose |
|----------|---------|---------|
| `CAREFLOW_ENV` | `development` | `demo` and `production` require a strong JWT secret; `production` also refuses to load demo data |
| `CAREFLOW_JWT_SECRET` | development placeholder | Token signing key. Must be 32 or more random characters outside development |
| `CAREFLOW_SEED_DEMO` | `true` | Load the synthetic demo data on first start |
| `CAREFLOW_NOTIFICATION_ADAPTER` | `simulated` | `webhook` POSTs HMAC-signed JSON to `CAREFLOW_NOTIFICATION_WEBHOOK_URL` |
| `CAREFLOW_LOGIN_MAX_ATTEMPTS` / `CAREFLOW_LOGIN_WINDOW_SECONDS` | `5` / `300` | Failed sign-in throttle |
| `CAREFLOW_WEB_PORT` / `CAREFLOW_API_PORT` | `8080` / `8000` | Host ports (bound to 127.0.0.1) |
| `VITE_SHOW_DEMO_ACCOUNTS` | `true` | Show or hide the demo credentials on the login page (applied when the web image is built) |

The full reference is in [docs/deployment.md](docs/deployment.md#configuration-reference).

## Local development

Run the backend and frontend outside Docker for fast reload. You need
Python 3.12, Node 22 and Docker (for PostgreSQL).

```bash
# Database: a throwaway Postgres on localhost:55432
make test-db

# Backend (http://localhost:8000)
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
export CAREFLOW_DATABASE_URL=postgresql+psycopg://careflow:careflow@localhost:55432/careflow_test
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
python -m app.worker                                  # optional, in a second shell

# Frontend (http://localhost:5173; /api is proxied to :8000)
cd frontend
npm ci
npm run dev
```

Adding a migration: write it by hand in `backend/alembic/versions/` (the
existing ones show the style), update the models in the same change, and run
`pytest tests/integration/test_migrations.py`. That test fails if the models
and the migrations disagree. More conventions are in
[CONTRIBUTING.md](CONTRIBUTING.md).

## Testing

| Suite | Command | What it covers |
|-------|---------|----------------|
| Backend unit + integration | `make backend-test` | Domain rules, every endpoint against real PostgreSQL, constraints and triggers, `SKIP LOCKED`, SQL/Python SLA parity, migration drift, query budgets |
| Backend lint | `make backend-lint` | `ruff check`, `ruff format --check` |
| Frontend | `make frontend-check` | ESLint, TypeScript, Vitest component tests, production build |
| End-to-end | `make e2e` (stack running) | Playwright in Chromium: full lifecycle, double booking, no-show, access control, onboarding, accessibility |
| Load | `make perf-read`, `make perf-booking` | k6 with pass/fail thresholds |

Integration tests need `TEST_DATABASE_URL`. `make backend-test` points it at the
`make test-db` container; without it the integration tests are skipped. Each
test runs in a transaction that is rolled back, so the full suite takes about
10 seconds. See [docs/testing.md](docs/testing.md) for the strategy and the
recorded results.

**CI:** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every
push and pull request:

- backend lint, a migration upgrade → downgrade → upgrade round-trip, and the
  tests with coverage;
- frontend lint, type checks, tests and build;
- the Compose stack with Playwright, plus the k6 double-booking test as a
  concurrency gate.

## Performance

These numbers were measured on a single development workstation, with every
container on one host. They show how the system behaves at this scale, not
production capacity.

| Scenario | Result |
|----------|--------|
| Read mix, 50 virtual users, 60 s | 13,352 requests, 0 % errors. p95: worklist 81 ms, referral detail 136 ms, dashboard 129 ms |
| Booking contention, 20 users × 10 identical slots | 10 succeeded, 190 × `409`, 0 unexpected responses |

The method, the environment and the optimisations that came out of these runs
are in [docs/performance.md](docs/performance.md).

## Deployment

- **Local:** Docker Compose, the reference environment.
- **Render (optional):** [`render.yaml`](render.yaml) is a blueprint with
  managed Postgres, API, worker and web services. It has not been deployed
  from this repository, so review it before you apply it.
- **Other platforms:** the images do not depend on any platform. Point the API
  at a database URL, run `careflow-migrate` once per release, and tell the web
  image where the API lives (`CAREFLOW_API_HOSTPORT`).

See [docs/deployment.md](docs/deployment.md), including its production checklist.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `port is already allocated` on startup | Set `CAREFLOW_WEB_PORT` / `CAREFLOW_API_PORT` in `.env` to free ports, then run `docker compose up -d --wait` again |
| Sign-in returns *Too many failed sign-in attempts* | The throttle allows 5 failures per account and IP within 5 minutes. Wait for `Retry-After`, or run `docker compose down -v` to reset the demo |
| Demo accounts don't work after changing branches | The database keeps its old seed. Run `docker compose down -v && docker compose up -d --wait` |
| Web app shows *Cannot reach the CareFlow API* | Run `docker compose ps`; `api` must be healthy. Then check `docker compose logs api migrate` |
| `migrate` exits with an error | Usually the database isn't ready or a migration failed. Run `docker compose logs migrate`, fix the cause, then `docker compose up -d --wait` |
| Booking fails with *already has an appointment in that slot* | Working as intended: the clinician is booked at that time. Pick another slot |
| k6 or `docker run -v` paths break in Git Bash on Windows | Prefix the command with `MSYS_NO_PATHCONV=1`; the Makefile targets already do |
| Playwright says the browser is missing | Run `cd e2e && npx playwright install chromium` |

## Repository layout

```
backend/
  app/api/          HTTP routers and auth dependencies
  app/services/     application logic (referrals, appointments, tasks, notifications, audit, ...)
  app/domain/       pure rules: state machine + SLA, message templates, reference data
  app/models/       SQLAlchemy models
  app/worker.py     outbox delivery worker
  app/seed.py       deterministic synthetic demo data
  alembic/          migrations 0001–0005
  tests/            unit/ and integration/
frontend/
  src/              React app (pages, components, typed API client, tests)
  templates/        nginx config template (CSP, /api proxy)
e2e/                Playwright tests, screenshot script
perf/k6/            load and concurrency tests
scripts/            demo-api.sh (scripted end-to-end workflow)
docs/               architecture, ADRs, API, security, testing, performance, demo, deployment, status
.github/            CI workflow and Dependabot
docker-compose.yml  local stack
render.yaml         optional Render blueprint
Makefile            common tasks (make help)
```

## Documentation

| Document | Contents |
|----------|----------|
| [architecture.md](docs/architecture.md) | System context, containers, backend layering, referral lifecycle, booking sequence, data model, database features |
| [adr/](docs/adr) | Architecture Decision Records: stack, database-enforced rules, outbox, tokens, login throttling, frontend state |
| [api.md](docs/api.md) · [openapi.json](docs/openapi.json) | Conventions, error model, endpoints, transition rules, curl walk-through |
| [security.md](docs/security.md) | Threat model, authentication, permission matrix, auditing, data protection, limitations |
| [testing.md](docs/testing.md) | Test layers, isolation technique, recorded results, bugs the tests found |
| [performance.md](docs/performance.md) | k6 scenarios, measured results, optimisations |
| [deployment.md](docs/deployment.md) | Configuration reference, Render blueprint, production checklist |
| [demo.md](docs/demo.md) | Reproducible demo walk-through |
| [implementation-plan.md](docs/implementation-plan.md) · [implementation-status.md](docs/implementation-status.md) | Milestones, current state, next steps |
| [CHANGELOG.md](CHANGELOG.md) | Release notes |

## Limitations and roadmap

These are known limitations, chosen deliberately for a demo:

- **Notifications:** SMS and email are simulated. A real provider needs a new
  adapter or a webhook bridge.
- **Accounts:** there are no refresh tokens, MFA or single sign-on. A
  deactivated account is the way to revoke access.
- **Data access:** data is not partitioned by clinic. Every staff member can
  read every patient, and every read is audited.
- **Deployment:** the Render blueprint is untested. Only the Compose stack is
  verified end to end.

Next steps are listed in
[docs/implementation-status.md](docs/implementation-status.md#next-implementation-step):

- broader accessibility checks (dialogs and a screen-reader pass);
- refresh tokens or cookie sessions;
- separating data by clinic.

## Contributing, security and license

- **Contributing:** see [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow,
  Conventional Commits and project conventions.
- **Security:** report vulnerabilities privately, as described in
  [SECURITY.md](SECURITY.md). The design is documented in
  [docs/security.md](docs/security.md).
- **License:** [MIT](LICENSE).

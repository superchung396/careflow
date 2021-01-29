# CareFlow

**CareFlow is a specialist-referral and care-coordination platform for outpatient clinics.**
It follows each referral from intake through triage, scheduling and completion.
It enforces turnaround SLAs by priority and stops double booking at the
database level. Patients and referring providers are notified through a
transactional outbox, and every change and every patient-record read is kept
in an append-only audit trail.

> Portfolio project built to demonstrate full-stack engineering practice. **All
> data is synthetic.** It is not a medical device, has not been assessed for
> HIPAA or any other compliance regime, and must not be used with real patient
> information. It is not affiliated with any employer or health system.

| Dashboard | Worklist → detail → booking | Audit |
|-----------|-----------------------------|-------|
| SLA breaches, at-risk, met rate, median / p90 time-to-schedule, intake trend | Filterable worklist (URL state), triage dialog, booking with conflict detection, timeline | Append-only, keyset-paginated, per-request trace id |

## Highlights

- **A real workflow engine.** The referral state machine is a pure module with
  an exhaustive transition-table test. The same SLA rule exists in Python, for
  responses, and in SQL, for worklist filters and metrics, and a test checks
  that the two agree.
- **Integrity enforced by PostgreSQL.**
  - A `btree_gist` **exclusion constraint** prevents overlapping bookings.
    k6 sent 20 concurrent clients at each of 10 slots: exactly 10 succeeded
    and 190 received 409.
  - **Triggers** make the audit log append-only.
  - `CHECK` constraints enforce state consistency, and `version_id_col`
    provides optimistic locking.
- **Transactional outbox.** The worker claims messages with
  `FOR UPDATE SKIP LOCKED`, retries with exponential backoff and moves failures
  to a dead-letter state. A simulated provider is the default, and a webhook
  adapter (HMAC-signed) is available. Messages follow a minimum-necessary rule.
- **Security in depth.** bcrypt, JWT with claim and algorithm checks, an RBAC
  permission matrix, login throttling backed by the audit log, strict CSP, no
  patient data in logs, and non-root containers. See
  [docs/security.md](docs/security.md).
- **Interoperability.** Patients and referrals export as HL7 **FHIR R4**
  `Patient` and `ServiceRequest` resources.
- **Testing.**
  - Backend: 134 tests (59 unit, 75 integration against real Postgres),
    94 % line coverage.
  - Frontend: 22 Vitest tests.
  - E2E: 12 Playwright tests against the Compose stack, including axe-core WCAG 2.1 A/AA scans.
  - k6 load tests with thresholds.
  - All of it runs in GitHub Actions.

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

Details, sequence diagrams and the data model are in
[docs/architecture.md](docs/architecture.md). Decisions are recorded in
[docs/adr](docs/adr).

| Layer | Stack |
|-------|-------|
| API / worker | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, Pydantic 2 |
| Database | PostgreSQL 17 (`pg_trgm`, `btree_gist`) |
| Web | React 19, TypeScript, Vite, React Router, TanStack Query, plain CSS |
| Tests | pytest, Vitest + Testing Library, Playwright, k6 |
| Ops | Docker Compose, nginx-unprivileged, GitHub Actions, Render blueprint (optional) |

## Quick start

Prerequisites: Docker with Compose v2.

```bash
git clone <this repo> careflow && cd careflow
cp .env.example .env          # optional; every value has a local default
docker compose up -d --build --wait
```

| URL | What |
|-----|------|
| <http://localhost:8080> | Web app |
| <http://localhost:8000/docs> | Interactive API docs (Swagger UI) |
| <http://localhost:8000/health/ready> | Readiness probe |

Demo accounts (password `CareFlow-Demo-2020!`):

| Email | Role |
|-------|------|
| `coordinator@careflow.example` | Care coordinator |
| `clinician@careflow.example` | Cardiologist (Dr. Quinn Hart) |
| `admin@careflow.example` | Administrator |

Follow [docs/demo.md](docs/demo.md) for a 10-minute guided walk-through. To run
the same workflow headless, use `scripts/demo-api.sh` (needs curl and jq).

Stop with `docker compose down`. Reset all data with `docker compose down -v`.

## Development

```bash
# Backend
make test-db                                  # throwaway Postgres on :55432
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export CAREFLOW_DATABASE_URL=postgresql+psycopg://careflow:careflow@localhost:55432/careflow_test
alembic upgrade head && python -m app.seed
uvicorn app.main:app --reload                 # http://localhost:8000
python -m app.worker                          # in another shell

# Frontend (proxies /api to :8000)
cd frontend && npm ci && npm run dev          # http://localhost:5173
```

### Tests

```bash
make backend-test      # pytest unit + integration (TEST_DATABASE_URL → :55432)
make frontend-check    # eslint, tsc, vitest, build
make e2e               # Playwright against the running Compose stack
make perf-read         # k6 read mix (50 VUs)
make perf-booking      # k6 double-booking contention
```

See [docs/testing.md](docs/testing.md) for the strategy and the latest recorded
results, and [docs/performance.md](docs/performance.md) for the load-test
numbers and the environment they came from.

## Repository layout

```
backend/         FastAPI app (app/api, app/services, app/domain, app/models), Alembic migrations, tests
frontend/        React SPA, nginx template, Vitest tests
e2e/             Playwright tests
perf/k6/         k6 load-test scripts
scripts/         demo-api.sh (scripted end-to-end workflow)
docs/            architecture, ADRs, API, security, testing, performance, demo, deployment, status
.github/         CI workflow
render.yaml      optional Render blueprint
```

## Documentation

| Doc | Contents |
|-----|----------|
| [architecture.md](docs/architecture.md) | Context, containers, layering, lifecycle, booking sequence, ER diagram |
| [adr/](docs/adr) | Architecture Decision Records 0001–0006 |
| [api.md](docs/api.md) · [openapi.json](docs/openapi.json) | Conventions, error model, endpoint table, curl walk-through |
| [security.md](docs/security.md) | Threat model, controls, RBAC matrix, limitations |
| [testing.md](docs/testing.md) | Test pyramid, isolation technique, results |
| [performance.md](docs/performance.md) | k6 scenarios, measured results, optimisations |
| [deployment.md](docs/deployment.md) | Configuration reference, Render blueprint, production checklist |
| [demo.md](docs/demo.md) | Reproducible demo script |
| [implementation-plan.md](docs/implementation-plan.md) · [implementation-status.md](docs/implementation-status.md) | Milestones and current state |

## Limitations

- **Notifications:** SMS and email are simulated. Real providers need an
  adapter or a webhook bridge.
- **Accounts:** no SSO, MFA or refresh tokens, and no multi-tenant or
  per-facility data partitioning.
- **Deployment:** the Render blueprint has not been deployed from this
  repository's CI. Only the Compose stack is verified end to end.

## License

[MIT](LICENSE)

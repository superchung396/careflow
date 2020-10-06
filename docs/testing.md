# Testing strategy

| Layer | Tool | Location | What it proves |
|-------|------|----------|----------------|
| Domain unit | pytest | `backend/tests/unit` | State machine (exhaustive over the transition table), SLA maths, RBAC matrix, JWT/bcrypt edge cases, message minimum-necessary rules, adapters (incl. HMAC signing via `httpx.MockTransport`), backoff |
| API integration | pytest + real PostgreSQL | `backend/tests/integration` | Every endpoint through FastAPI's TestClient against a migrated database: workflows, validation, permissions, exclusion constraint, audit immutability trigger, `SKIP LOCKED` claim semantics, SQL/Python SLA parity, seed invariants, ORM ↔ migration drift, query budgets (N+1 guard) |
| Frontend unit/component | Vitest + Testing Library + jsdom | `frontend/src/**/*.test.ts(x)` | API client error mapping, formatting helpers, login/redirect flow, permission-aware navigation, decline dialog sending `expected_version`, sign-out not leaking the previous route |
| End-to-end | Playwright (Chromium) | `e2e/tests` | The real Compose stack in a browser: coordinator → triage → booking → clinician attended → completed → worker-delivered notifications; DB-enforced double-booking rejection surfaced in the UI; access control; admin onboarding |
| Load / concurrency | k6 | `perf/k6` | Latency under a read-heavy mix; exactly-one-winner booking under contention ([performance.md](performance.md)) |

## Running

```bash
# Backend: start a disposable Postgres, then run everything
make test-db                                   # postgres:17-alpine on :55432
cd backend
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql+psycopg://careflow:careflow@localhost:55432/careflow_test \
  pytest -q --cov=app
# Without TEST_DATABASE_URL the integration tests are skipped (unit tests still run).

# Frontend
cd frontend && npm ci && npm run lint && npm run typecheck && npm test

# E2E (stack must be running: docker compose up -d --build --wait)
cd e2e && npm ci && npx playwright install chromium && npx playwright test
```

### Isolation technique

The session fixture drops and recreates the `public` schema and runs
`alembic upgrade head`, so tests always exercise the real migrations. Each test
then runs inside an outer transaction with the session in
`join_transaction_mode="create_savepoint"`; endpoint `commit()`s release
savepoints and everything is rolled back at teardown. This keeps tests fast
(~8 s for the full suite) and works with the append-only audit trigger, which
forbids `TRUNCATE`. The one test that needs cross-connection visibility
(`SKIP LOCKED`) commits its own rows and deletes them afterwards.

E2E tests create their own patients/referrals with random suffixes and pick
free appointment slots by querying the calendar API, so they can be re-run
against the same database without resetting it.

## Results (latest local run, 2020-10-06)

These are the results of actually running the suites on the development
machine (Windows 11, Docker Desktop, PostgreSQL 17 container):

| Suite | Result |
|-------|--------|
| Backend unit | 55 passed |
| Backend integration | 75 passed |
| Backend total | 130 passed, **94 % line coverage** of `app/` (`pytest --cov=app`) |
| Frontend (Vitest) | 21 passed in 3 files |
| E2E (Playwright, Chromium) | 8 passed |
| Lint | `ruff check`, `ruff format --check`, `eslint`, `tsc --noEmit` clean |

CI (`.github/workflows/ci.yml`) runs the same suites on every push and pull
request, plus a migration upgrade → downgrade → upgrade round-trip.

## Bugs found by the tests

- E2E: after an admin signed out on `/users`, the next user was redirected back
  to `/users` and saw a permission error (fixed in `fix(web): start fresh after
  explicit sign-out…`).
- E2E: nginx cached the API container's IP and returned 502 after the API was
  recreated (fixed by resolving through Docker DNS at request time).
- Integration: the `at_risk` SQL filter initially used interval arithmetic that
  SQLAlchemy deprecated; rewritten with `extract(epoch …)` and covered by a
  parity test against the Python rule.

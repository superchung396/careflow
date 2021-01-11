# Implementation Status

_Last updated: 2021-01-11_

All milestones in [implementation-plan.md](implementation-plan.md) are done.
The application starts with `docker compose up -d --build --wait` and runs its
primary workflow end to end. Three paths exercise that workflow: the browser,
the Playwright suite and `scripts/demo-api.sh`.

| Milestone | Status |
|-----------|--------|
| M0 Foundations | Done |
| M1 Identity & patients | Done |
| M2 Referral workflow | Done |
| M3 Scheduling & tasks | Done |
| M4 Notifications & integrations | Done (simulated + webhook adapters; no real SMS/email provider) |
| M5 Dashboard & seed | Done |
| M6 Frontend | Done |
| M7 Packaging & quality | Done |
| M8 Hardening & docs | Done |

## Completed functionality

- **Backend** (`backend/app`):
  - auth (JWT, bcrypt, login throttle), RBAC, users;
  - patients, referrals (state machine + SLA), appointments (exclusion
    constraint), tasks;
  - outbox and worker, FHIR export, dashboard, audit API.
- **Migrations** `0001`–`0005` in `backend/alembic/versions`. Seed:
  `python -m app.seed`, which runs automatically in the Compose `migrate` job.
- **Frontend** (`frontend/src`):
  - pages for every role, including admin users;
  - reassignment, contact-detail editing, FHIR download.
- **Ops:**
  - Docker Compose (db, migrate, api, worker, web);
  - GitHub Actions (`.github/workflows/ci.yml`) and Dependabot;
  - Render blueprint (`render.yaml`, not deployed or verified).
- **Docs:** README, architecture, ADRs 0001–0006, API with `openapi.json`,
  security, testing, performance, demo, deployment, CONTRIBUTING, CHANGELOG.

## Tests executed (2020-12-28 and 2021-01-11, local)

| Suite | Command | Result |
|-------|---------|--------|
| Backend unit + integration | `TEST_DATABASE_URL=… pytest -q --cov=app` | 134 passed, 94 % coverage |
| Backend lint | `ruff check . && ruff format --check .` | clean |
| Frontend | `npm run lint && npm run typecheck && npm test && npm run build` | 22 passed, build OK |
| E2E | `cd e2e && npx playwright test` (fresh `docker compose down -v && up`) | 10 passed |
| Scripted workflow | `scripts/demo-api.sh` against the fresh stack | completed, 4 notifications sent |
| Load | `make perf-read` (50 VUs) / `make perf-booking` | thresholds passed (numbers in docs/performance.md) |

CI has not been observed running on GitHub from this environment, because the
repository has not been pushed. The workflow runs the same commands.

## Known limitations / remaining work

- No real SMS or email provider (by design). See ADR-0003.
- No refresh tokens, MFA or SSO. No multi-tenant data partitioning.
- The Render blueprint has not been deployed.
- There is no automated accessibility audit. The UI uses semantic landmarks,
  labels and native `<dialog>`, but has not been checked with axe or a screen
  reader.
- The dashboard is computed on every request. Cache it or use a materialised
  view at larger scale.

## Next implementation step

If work continues, the suggested order is:

1. Push to GitHub and confirm the CI run, then add the CI badge to the README.
2. Add `@axe-core/playwright` checks to the E2E suite.
3. Add refresh tokens with rotation, or move to httpOnly cookie sessions with
   CSRF protection (supersede ADR-0004).
4. Add per-facility tenancy (a `facility_id` on patients and referrals, plus
   row-level security).

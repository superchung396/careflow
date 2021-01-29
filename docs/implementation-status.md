# Implementation Status

_Last updated: 2021-01-29_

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
| E2E | `cd e2e && npx playwright test` (fresh `docker compose down -v && up`) | 10 passed; 12 after adding axe-core scans on 2021-01-29 |
| Scripted workflow | `scripts/demo-api.sh` against the fresh stack | completed, 4 notifications sent |
| Load | `make perf-read` (50 VUs) / `make perf-booking` | thresholds passed (numbers in docs/performance.md) |

**GitHub Actions** (<https://github.com/superchung396/careflow/actions>): the
first run on `main` failed in the E2E job, because the migrate entrypoint lost
its executable bit on a Linux checkout and Compose tried to pull an image it
should have built. After the `fix(docker)` commit, all three jobs pass: backend,
frontend, and E2E including the k6 concurrency gate. The fix was also checked
locally from a fresh clone with no cached images (12/12 E2E passed).

## Known limitations / remaining work

- No real SMS or email provider (by design). See ADR-0003.
- No refresh tokens, MFA or SSO. No multi-tenant data partitioning.
- The Render blueprint has not been deployed.
- Accessibility is checked automatically with axe-core (WCAG 2.1 A/AA) on
  the login page and six main screens, but not with a screen reader or manual
  audit.
- The dashboard is computed on every request. Cache it or use a materialised
  view at larger scale.

## Next implementation step

If work continues, the suggested order is:

1. Review the open Dependabot PRs one by one. Several are major upgrades
   (TypeScript 7, Node 26 base image, GitHub Actions v7).
2. Extend the axe scans to dialogs and the detail pages; do a manual
   screen-reader pass.
3. Add refresh tokens with rotation, or move to httpOnly cookie sessions with
   CSRF protection (supersede ADR-0004).
4. Add per-facility tenancy (a `facility_id` on patients and referrals, plus
   row-level security).

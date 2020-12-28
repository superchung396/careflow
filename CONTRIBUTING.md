# Contributing

Thanks for taking a look. This is a portfolio project, but it is set up the
way a team project would be.

## Workflow

1. Create a branch from `main`.
2. Make focused changes with tests. Every behaviour change needs at least one
   unit or integration test, and user-visible flows should be covered in `e2e/`.
3. Run the checks locally:
   ```bash
   make backend-lint backend-test     # needs `make test-db`
   make frontend-check
   make up e2e                         # optional locally; CI always runs it
   ```
4. Use [Conventional Commits](https://www.conventionalcommits.org/):
   `feat:`, `fix:`, `test:`, `refactor:`, `perf:`, `docs:`, `ci:`, `chore:`.
   Optionally add a scope, e.g. `feat(referrals): …`.
5. Open a pull request. CI must pass before you merge.

## Conventions

- **Domain rules** go in `backend/app/domain` and must stay free of I/O.
  **Persistence and side effects** go in `backend/app/services`.
- **Schema changes:** add a hand-written Alembic migration in
  `backend/alembic/versions`, and update the models in the same commit.
  `tests/integration/test_migrations.py` fails if the two drift.
- **Permissions:** add the permission to `app/permissions.py`, add it to the
  matrix in `docs/security.md`, and enforce it with `require(...)`.
- **Audit:** every new write, and every read of patient-identifiable data,
  calls `services.audit.record` in the same transaction.
- **No real data:** use the reserved fictional ranges only (`example.org`,
  `careflow.example`, 555-01xx phone numbers).
- **Docs:** update `docs/api.md`, regenerate `docs/openapi.json` with
  `make openapi`, and add an entry to `CHANGELOG.md` under *Unreleased*.

## Architecture decisions

Record significant decisions as a new ADR in `docs/adr/` with the next number.
Use the format of the existing records: Status, Date, Context, Decision and
Consequences.

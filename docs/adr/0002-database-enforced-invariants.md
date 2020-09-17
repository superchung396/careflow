# ADR-0002: Enforce critical invariants in PostgreSQL, not only in application code

- **Status:** Accepted
- **Date:** 2020-04-24

## Context

Some rules in a care-coordination system cause real harm when they break:

- A clinician who is double-booked means a patient turned away.
- An audit trail that can be edited is useless as evidence.
- A referral closed without a reason cannot be explained to the referring provider.

The API could check each rule before it writes. But concurrent requests can pass
the same check at the same moment. A future script, a migration or a new
endpoint could also skip the check entirely.

## Decision

Declare these rules in the schema and treat the service-layer checks as a nicer
user experience on top of them:

- **No overlapping bookings:** an `EXCLUDE USING gist` constraint on
  `(clinician_id, tstzrange(starts_at, ends_at, '[)'))` for `status='booked'`
  rows (needs `btree_gist`). The booking service runs a pre-check so it can
  return a friendly 409 that names the conflicting appointment. It also inserts
  inside a SAVEPOINT and maps `ExclusionViolation` to 409 for the race case.
- **One live booking per referral:** a partial unique index.
- **Append-only audit log:** `BEFORE UPDATE OR DELETE` and `BEFORE TRUNCATE`
  triggers raise an exception.
- **State consistency:** `CHECK` constraints. Completed referrals must have
  `completed_at`. Declined or cancelled referrals must have `closed_at` and
  `closed_reason`. Tasks have `completed_at` if and only if their status is
  `done`.

## Consequences

- Correctness holds under concurrency. A k6 contention test (20 clients per
  slot) produced exactly one winner per slot and no 5xx errors.
- PostgreSQL-specific features rule out SQLite for tests. Integration tests run
  against real Postgres, locally and in CI.
- Test isolation cannot rely on `TRUNCATE`, because the audit trigger forbids
  it. Each test runs inside a transaction that is rolled back, and the session
  creates its schema with `DROP SCHEMA … CASCADE` followed by Alembic.
- A test compares the ORM models with the migrated schema. Migration-only
  objects (expression and partial indexes) are listed explicitly in that test.

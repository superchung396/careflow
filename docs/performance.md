# Performance

The load tests live in [`perf/k6`](../perf/k6) and run through the official
`grafana/k6` Docker image on the Compose network, so k6 does not need to be
installed locally:

```bash
make perf-read       # read-heavy mix, 50 virtual users
make perf-booking    # double-booking contention
# or directly:
docker run --rm -i --network careflow_default -v "$PWD/perf:/perf" grafana/k6:2.4.0 \
  run -e BASE_URL=http://web:8080 -e VUS=50 -e HOLD=60s /perf/k6/read-mix.js
```

Both scripts define **thresholds**, and k6 exits non-zero when a threshold
fails. That makes them usable as a regression gate.

## Scenarios

| Script | Models | Thresholds |
|--------|--------|-----------|
| `read-mix.js` | Coordinators working the worklist. Each iteration requests a filtered worklist page (7 filter variants, including trigram search), opens one referral detail, and loads the dashboard 20 % of the time. Think time is 0.25–0.75 s. Ramp 15 s → hold → ramp down 10 s. | error rate < 1 %; p95 worklist < 500 ms, detail < 500 ms, dashboard < 800 ms |
| `booking-contention.js` | 20 VUs each try to book the **same** 10 clinician slots at the same moment. Every request is otherwise valid (a separate triaged referral per attempt). | exactly 10 successful bookings; 0 responses other than 201 or 409 |

## Recorded results

**Environment.** All measurements come from a single development workstation,
not production hardware:

- Windows 11, Docker Desktop with 12 CPUs and 11.5 GiB RAM allotted.
- Every container runs on the same host: nginx, API (2 Uvicorn workers),
  worker, PostgreSQL 17 (default settings) and k6.
- The database held the seeded demo data plus several hundred rows created by
  earlier E2E and k6 runs: about 70–300 patients and 140–350 referrals.

The numbers show how the system behaves at this scale on this machine. They are
not a capacity claim.

### Read mix, 50 VUs, 60 s hold (2020-08-18)

| Metric | Value |
|--------|-------|
| Requests | 13,352 (152 req/s) |
| Failed requests | 0.00 % |
| Worklist p50 / p95 / p99 | 24.3 ms / 80.9 ms / 120.3 ms |
| Detail p50 / p95 / p99 | 41.2 ms / 136.0 ms / 195.4 ms |
| Dashboard p50 / p95 / p99 | 37.5 ms / 129.0 ms / 184.9 ms |
| All thresholds | passed |

The detail endpoint is the slowest of the three. Every view **writes** an
audit row (`referral.view`) and loads three collections. Each dashboard request
runs nine aggregate queries, including two `percentile_cont` calls and a
`generate_series` join.

An earlier 20-VU run, made before the list-query optimisation below, passed
with a 39 ms p95 over all requests.

### Booking contention, 20 VUs × 10 slots (2020-08-18)

| Metric | Value |
|--------|-------|
| Booking attempts | 200 |
| Succeeded (201) | **10**, exactly one per slot |
| Rejected (409 conflict) | 190 |
| Unexpected status | 0 |
| p95 request latency | 117.9 ms |

Some conflicts are caught by the service-layer overlap check. The rest race
past it and are rejected by the `ex_appointments_no_overlap` exclusion
constraint (`ExclusionViolation` → 409). Either way no double booking was
persisted and no 5xx was returned.

## Optimisations made from measurements

| Change | Evidence | Effect |
|--------|----------|--------|
| Use `raiseload` for detail-only collections (`events`, `appointments`, `tasks`) on worklist, task and calendar queries | Counting statements with a SQLAlchemy `before_cursor_execute` listener showed 6 SQL statements per worklist request. Three were `SELECT … IN` loads whose results were never serialised. | 3 statements per request (current user, `COUNT`, page `SELECT` with joined patient and clinician), independent of page size. `tests/integration/test_query_budget.py` guards this. |
| Partial index on `notifications(next_attempt_at) WHERE status='pending'` | The worker polls every 2 s. | The poll cost tracks the pending backlog, not the total history. |
| Trigram GIN index for patient search | `LIKE '%term%'` cannot use a B-tree index. | `contains` search can use an index; the query uses the same expression as the index. |
| Keyset pagination for the audit log | The table only grows. | `WHERE id < :cursor ORDER BY id DESC LIMIT n` stays constant-time per page. |

## Known limits and next steps

- `sync` SQLAlchemy runs on Uvicorn's threadpool, and the pool is 10 + 10
  overflow connections per worker. Scale out by adding Uvicorn workers or
  replicas, and put PgBouncer in front of Postgres when the connection count
  grows.
- The dashboard is computed on each request. At much larger volumes, cache it
  for about 30 s or keep a materialised view.
- Audit writes on reads add one insert per detail view. That is intentional
  for access accountability, but it caps read throughput at the database's
  insert rate.

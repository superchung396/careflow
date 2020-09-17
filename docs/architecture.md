# Architecture

CareFlow is a small service-oriented monolith. It has one API process (scaled by
Uvicorn workers), one background worker, one PostgreSQL database and a static
single-page app served by nginx. The API and the worker share one Python codebase
and one database. Each one is a separate process, so they can be scaled or
restarted on their own.

## System context

```mermaid
flowchart LR
    subgraph Users
        C[Care coordinator]
        D[Specialist clinician]
        A[Administrator]
    end
    R[Referring provider<br/>external]
    P[Patient]

    C & D & A -->|HTTPS, browser| CF[CareFlow]
    CF -->|email: received / scheduled /<br/>completed / declined| R
    CF -->|SMS: appointment booked /<br/>cancelled| P
    CF -.->|FHIR R4 Patient /<br/>ServiceRequest export| EHR[(Downstream EHR /<br/>integration engine)]
```

Email and SMS delivery go through a pluggable adapter. The default `simulated`
adapter records deliveries locally. The `webhook` adapter POSTs signed JSON to a
bridge you configure. No real messaging provider is called. See
[ADR-0003](adr/0003-transactional-outbox.md).

## Containers (Docker Compose)

```mermaid
flowchart TB
    browser([Browser])
    subgraph compose[docker compose]
        web["web<br/>nginx (unprivileged)<br/>SPA + reverse proxy :8080"]
        api["api<br/>FastAPI / Uvicorn ×2<br/>:8000"]
        worker["worker<br/>python -m app.worker"]
        migrate["migrate (one-shot)<br/>alembic upgrade head<br/>+ synthetic seed"]
        db[("db<br/>PostgreSQL 17")]
    end
    sink[["Notification adapter<br/>simulated | webhook"]]

    browser -->|"/ (static), /api/*"| web
    web -->|"/api/* (Docker DNS)"| api
    api -->|SQL, one txn per request| db
    worker -->|"SELECT … FOR UPDATE SKIP LOCKED"| db
    worker --> sink
    migrate --> db
    api -. "waits for migrate<br/>(service_completed_successfully)" .-> migrate
```

The browser only talks to one origin (`web`). The default deployment therefore
needs no CORS. nginx sets the SPA's Content-Security-Policy and proxies `/api/*`.
It re-resolves the `api` hostname through Docker's DNS, so restarting the API
container does not break the proxy.

## Backend layering

```mermaid
flowchart TB
    subgraph api_layer[app/api — HTTP]
        routers[Routers: auth, users, patients, referrals,<br/>appointments, tasks, notifications, dashboard, fhir, audit]
        deps["deps.py: get_current_user, require(Permission)"]
    end
    subgraph services[app/services — application logic, owns transactions' content]
        rs[referrals] --- as[appointments]
        rs --- ts[tasks]
        rs --- ns[notifications]
        ps[patients]
        aud[audit]
        dash[dashboard]
        thr[login_throttle]
        fh[fhir]
    end
    subgraph domain[app/domain — pure rules, no I/O]
        wf[referral_workflow:<br/>state machine + SLA]
        msg[messages: minimum-necessary templates]
        cat[catalog, roles]
    end
    models[app/models — SQLAlchemy ORM]
    pg[(PostgreSQL:<br/>CHECK, EXCLUDE, triggers,<br/>partial & trigram indexes)]

    routers --> deps
    routers --> services
    services --> domain
    services --> models --> pg
    worker2[app/worker] --> ns
```

- **Domain** (`app/domain`) holds the referral state machine, SLA evaluation
  and message templates. It has no database or HTTP imports, and its unit
  tests cover it exhaustively.
- **Services** (`app/services`) apply domain rules to persisted entities. They
  add audit rows and outbox rows to the same session, so these commit
  atomically with the change they describe.
- **API** (`app/api`) parses requests, enforces permissions through
  `require(Permission.X)` and commits once per request.
- **Database constraints** back up the rules that matter most. If a code path
  skips the service layer, the database still rejects double bookings, rewrites
  of the audit log, and referrals that have been closed without a reason.

## Referral lifecycle

```mermaid
stateDiagram-v2
    [*] --> received: create (coordinator)
    received --> triaged: triage (coordinator)
    received --> declined: decline (reason required)
    received --> cancelled: cancel (reason required)
    triaged --> scheduled: book appointment
    triaged --> declined: decline
    triaged --> cancelled: cancel
    scheduled --> triaged: appointment cancelled / no-show
    scheduled --> completed: complete (clinician, needs attended visit)
    scheduled --> cancelled: cancel (also cancels booking)
    completed --> [*]
    declined --> [*]
    cancelled --> [*]
```

**SLA clock.** The SLA runs from `received_at` to the **first** booking:

| Priority | Target | At risk once |
|----------|--------|--------------|
| emergent | 24 h | < 6 h remain |
| urgent | 72 h | < 18 h remain |
| routine | 14 d | < 3.5 d remain |

The rule exists twice. `evaluate_sla()` evaluates it in Python for API
responses. `sla_condition()` builds the same rule as a SQL expression, which
the worklist filters and dashboard counts use. Integration tests check that
the two agree.

## Booking sequence (and why double booking is impossible)

```mermaid
sequenceDiagram
    autonumber
    participant UI as Coordinator UI
    participant API as API (booking service)
    participant DB as PostgreSQL
    participant W as Worker

    UI->>API: POST /referrals/{id}/appointments {clinician, start, expected_version}
    API->>DB: SELECT referral … FOR UPDATE
    API->>API: version check, status must be triaged,<br/>clinician specialty must match
    API->>DB: overlap pre-check (friendly 409 with conflicting id)
    API->>DB: SAVEPOINT; INSERT appointment
    alt overlapping booked slot (race)
        DB-->>API: 23P01 exclusion_violation (ex_appointments_no_overlap)
        API-->>UI: 409 conflict
    else ok
        API->>DB: UPDATE referral → scheduled (version+1), close "Schedule" task,<br/>INSERT referral_event, audit_log, notifications ×2
        API->>DB: COMMIT
        API-->>UI: 201 referral detail
        W->>DB: claim pending notification (SKIP LOCKED)
        W->>W: adapter.send()
        W->>DB: mark sent / schedule retry / dead-letter
    end
```

Under k6 load, 20 concurrent clients raced for each of 10 slots. Exactly 10
bookings succeeded and the other 190 received 409. See
[performance.md](performance.md).

## Data model

```mermaid
erDiagram
    users ||--o{ referrals : "assigned clinician"
    users ||--o{ appointments : "clinician"
    users ||--o{ care_tasks : "assignee"
    users ||--o{ audit_log : "actor"
    patients ||--o{ referrals : has
    referrals ||--o{ referral_events : timeline
    referrals ||--o{ appointments : books
    referrals ||--o{ care_tasks : tracks
    referrals ||--o{ notifications : triggers

    users { uuid id PK; text email UK; enum role; text specialty; bool is_active }
    patients { uuid id PK; text mrn UK "CF + sequence"; text last_name; text first_name; date date_of_birth }
    referrals { uuid id PK; text reference UK "REF- + sequence"; enum status; enum priority; timestamptz received_at; timestamptz sla_due_at; timestamptz first_scheduled_at; int version }
    referral_events { bigint id PK; text kind; text from_status; text to_status; text note }
    appointments { uuid id PK; timestamptz starts_at; timestamptz ends_at; enum status }
    care_tasks { uuid id PK; text title; timestamptz due_at; enum status }
    notifications { uuid id PK; enum channel; enum status; int attempts; timestamptz next_attempt_at }
    audit_log { bigint id PK; text action; text entity_type; text entity_id; jsonb details; text ip_address; text request_id }
```

### Notable database features

| Feature | Where | Purpose |
|---------|-------|---------|
| `EXCLUDE USING gist (clinician_id WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE status='booked'` | `appointments` (0003) | No overlapping bookings, even under concurrent requests |
| Partial unique index `(referral_id) WHERE status='booked'` | `appointments` | At most one live booking per referral |
| `BEFORE UPDATE OR DELETE` / `BEFORE TRUNCATE` triggers | `audit_log` (0001) | Audit trail is append-only |
| `CHECK` constraints | `referrals`, `care_tasks`, `notifications` | e.g. closed referrals have a reason; `sent_at` set iff status is `sent` |
| pg_trgm GIN index on `lower(last_name ‖ first_name ‖ mrn)` | `patients` | Fast "contains" search |
| Partial index `(next_attempt_at) WHERE status='pending'` | `notifications` | Worker polling stays cheap as history grows |
| Partial index on failed logins | `audit_log` (0005) | Login throttle query |
| Sequences for MRN / referral reference | 0001 / 0002 | Human-friendly, collision-free identifiers |
| `version_id_col` | `referrals` | Optimistic concurrency (409 on stale writes) |

## Cross-cutting concerns

- **Request context.** Middleware assigns or propagates `X-Request-ID` and
  records the client IP. Both are copied into every audit row and every JSON
  log line.
- **Logging.** Logs are structured JSON lines. Request bodies are never
  logged, so patient data does not reach the logs.
- **Errors.** Every failure uses one error envelope:
  `{"error": {"code", "message", "details"}}`. Domain exceptions map to HTTP
  codes: 404 not found, 409 conflict or invalid transition, 422 validation,
  403, 401 and 429.
- **Pagination.** Offset pagination is used for worklists, where the user
  needs page numbers. Keyset pagination (`before_id`) is used for the
  append-only audit log.

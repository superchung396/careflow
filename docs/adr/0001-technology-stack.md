# ADR-0001: Technology stack

- **Status:** Accepted
- **Date:** 2020-03-02

## Context

CareFlow needs a relational data model with strong integrity guarantees
(state transitions, non-overlapping appointments, append-only audit), a typed
HTTP API with generated documentation, a single-page UI, and a background worker.
It must run locally with one `docker compose up` and be easy for reviewers to read.

## Decision

- **PostgreSQL 17** — exclusion constraints (`btree_gist`) for scheduling,
  triggers for audit immutability, `FOR UPDATE SKIP LOCKED` for the outbox worker.
- **Python 3.12 + FastAPI + SQLAlchemy 2 (sync) + Alembic** — Pydantic schemas
  generate OpenAPI for free; synchronous SQLAlchemy keeps transaction handling
  explicit and simple. FastAPI runs sync endpoints on a threadpool, which is
  adequate for this workload.
- **psycopg 3** driver.
- **React + TypeScript + Vite** with **TanStack Query** for server state and
  **React Router** for navigation. Plain CSS with design tokens (no UI kit) to
  keep the bundle and dependency surface small.
- **pytest**, **Vitest**, **Playwright**, **k6** for the test pyramid and load tests.

## Consequences

- One language on the server side; the worker reuses domain and model code.
- Integration tests require a real Postgres (no SQLite fallback), because
  correctness depends on Postgres-specific features. CI uses a service container.
- Sync SQLAlchemy limits extreme concurrency per process; scale horizontally
  with more Uvicorn workers if required.

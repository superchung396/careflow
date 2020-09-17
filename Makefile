# Convenience targets. Everything also works with the raw commands in README.md.
SHELL := /bin/bash
PY ?= python
TEST_DB_URL ?= postgresql+psycopg://careflow:careflow@localhost:55432/careflow_test

.PHONY: help up down reset logs test-db backend-install backend-lint backend-test \
        frontend-install frontend-check e2e perf-read perf-booking openapi

help: ## List targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

up: ## Build and start the full stack (http://localhost:8080)
	docker compose up -d --build --wait

down: ## Stop the stack (keeps data)
	docker compose down

reset: ## Stop the stack and delete the database volume (re-seeds on next `up`)
	docker compose down -v

logs: ## Follow API and worker logs
	docker compose logs -f api worker

test-db: ## Start a throwaway Postgres for backend tests on port 55432
	docker run -d --rm --name careflow-testdb -e POSTGRES_USER=careflow -e POSTGRES_PASSWORD=careflow \
	  -e POSTGRES_DB=careflow_test -p 55432:5432 postgres:17-alpine

backend-install: ## Install backend dev dependencies
	cd backend && $(PY) -m pip install -r requirements-dev.txt

backend-lint: ## Ruff lint + format check
	cd backend && ruff check . && ruff format --check .

backend-test: ## Unit + integration tests (needs `make test-db`)
	cd backend && TEST_DATABASE_URL=$(TEST_DB_URL) $(PY) -m pytest -q --cov=app

frontend-install: ## Install frontend dependencies
	cd frontend && npm ci

frontend-check: ## Lint, typecheck, unit tests and build
	cd frontend && npm run lint && npm run typecheck && npm test && npm run build

e2e: ## Playwright tests against the running stack
	cd e2e && npm ci && npx playwright install chromium && npx playwright test

perf-read: ## k6 read-heavy load test (50 VUs)
	MSYS_NO_PATHCONV=1 docker run --rm -i --network careflow_default -v "$(CURDIR)/perf:/perf" grafana/k6:2.4.0 \
	  run -e BASE_URL=http://web:8080 -e VUS=50 -e HOLD=60s /perf/k6/read-mix.js

perf-booking: ## k6 double-booking contention test
	MSYS_NO_PATHCONV=1 docker run --rm -i --network careflow_default -v "$(CURDIR)/perf:/perf" grafana/k6:2.4.0 \
	  run -e BASE_URL=http://web:8080 /perf/k6/booking-contention.js

openapi: ## Regenerate docs/openapi.json from the FastAPI app
	cd backend && $(PY) -m app.export_openapi ../docs/openapi.json

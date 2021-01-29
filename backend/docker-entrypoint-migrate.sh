#!/bin/sh
# One-shot job: apply migrations, then optionally load synthetic demo data.
set -e
alembic upgrade head
if [ "${CAREFLOW_SEED_DEMO:-false}" = "true" ]; then
  python -m app.seed
fi

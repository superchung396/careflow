# Deployment

## Local (reference environment)

`docker compose up -d --build --wait` runs the full stack. See the
[README](../README.md#quick-start). Compose is the only deployment that this
repository's CI exercises end to end.

| Service | Image | Notes |
|---------|-------|-------|
| `db` | `postgres:17-alpine` | Named volume `pgdata`; not published to the host |
| `migrate` | `careflow-backend:local` | One-shot: `alembic upgrade head`, then seeds if `CAREFLOW_SEED_DEMO=true` and the DB is empty |
| `api` | `careflow-backend:local` | Uvicorn ×2, non-root, health check `/health/ready`, published on `127.0.0.1:8000` |
| `worker` | `careflow-backend:local` | `python -m app.worker` (outbox delivery) |
| `web` | `careflow-web:local` | nginx-unprivileged; SPA + `/api` reverse proxy on `127.0.0.1:8080` |

## Configuration reference

Every backend setting is an environment variable with the `CAREFLOW_` prefix.
See [`backend/app/config.py`](../backend/app/config.py) and
[`.env.example`](../.env.example).

| Variable | Default | Notes |
|----------|---------|-------|
| `CAREFLOW_ENV` | `development` | `demo` / `production` enforce a strong JWT secret; `production` also refuses the demo seed |
| `CAREFLOW_DATABASE_URL` | local Postgres | `postgres://` and `postgresql://` are rewritten to the psycopg 3 driver |
| `CAREFLOW_JWT_SECRET` | dev placeholder | ≥ 32 random characters outside development |
| `CAREFLOW_ACCESS_TOKEN_MINUTES` | `60` | 5–1440 |
| `CAREFLOW_CORS_ORIGINS` | localhost | JSON list; only needed if the SPA is on a different origin |
| `CAREFLOW_LOGIN_MAX_ATTEMPTS` / `CAREFLOW_LOGIN_WINDOW_SECONDS` | `5` / `300` | Failed-login throttle |
| `CAREFLOW_NOTIFICATION_ADAPTER` | `simulated` | or `webhook` (+ `CAREFLOW_NOTIFICATION_WEBHOOK_URL`, `CAREFLOW_NOTIFICATION_WEBHOOK_SECRET`) |
| `CAREFLOW_NOTIFICATION_MAX_ATTEMPTS` | `5` | then dead-lettered |
| `CAREFLOW_WORKER_POLL_SECONDS` / `CAREFLOW_WORKER_BATCH_SIZE` | `2.0` / `20` | Worker tuning |
| `CAREFLOW_SEED_DEMO` | `true` in Compose | Used by the `careflow-migrate` entrypoint |
| `FORWARDED_ALLOW_IPS` | `*` (image) | Uvicorn: restrict to your proxy's address range |
| `CAREFLOW_API_HOSTPORT` (web image) | `api:8000` | Where nginx proxies `/api/` |
| `VITE_SHOW_DEMO_ACCOUNTS` (web build arg) | `true` | Set `false` to hide demo credentials on the login page |

## Optional: Render

[`render.yaml`](../render.yaml) is a Render Blueprint for a **public demo** that
uses synthetic data:

- managed PostgreSQL 17;
- `careflow-api`, a Docker web service that migrates and seeds on boot;
- `careflow-worker`, a background worker;
- `careflow-web`, nginx, which proxies to the API's private `hostport`.

> **Not verified by CI.** The blueprint follows Render's documented spec and
> reuses the same images as Compose, but it has not been deployed from this
> repository. Review the plans and prices before you apply it. Background
> workers are not available on Render's free tier.

Steps:

1. Push the repository to GitHub, then choose **New → Blueprint** in Render and
   select the repository.
2. After the first deploy, copy the generated `CAREFLOW_JWT_SECRET` from
   `careflow-api` into `careflow-worker` (`sync: false`). The worker does not
   check tokens, but the hardened settings validator requires a strong secret.
3. Open the `careflow-web` URL and sign in with the demo accounts.
4. Render terminates TLS. Consider adding `Strict-Transport-Security` to the
   nginx template for a long-lived deployment.

### Other platforms

The images do not depend on any platform:

- The API image needs `CAREFLOW_DATABASE_URL` and `CAREFLOW_JWT_SECRET`.
- Run `careflow-migrate` once per release, as a pre-deploy job or an init
  container.
- The web image needs `CAREFLOW_API_HOSTPORT`. The resolver comes from
  `/etc/resolv.conf` automatically (`NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1`).

## Production checklist

- [ ] `CAREFLOW_ENV=production`, a strong `CAREFLOW_JWT_SECRET` from a secret manager
- [ ] `CAREFLOW_SEED_DEMO=false`, and do not create demo users
- [ ] `FORWARDED_ALLOW_IPS` limited to the load balancer or proxy
- [ ] TLS + HSTS at the edge; API reachable only through the proxy
- [ ] Managed Postgres with encryption at rest, PITR backups, a least-privilege app role (not superuser)
- [ ] Ship JSON logs and audit rows to central, tamper-evident storage
- [ ] A real notification adapter or webhook bridge that de-duplicates on `Idempotency-Key`
- [ ] Load-test against production-like hardware (see [performance.md](performance.md))

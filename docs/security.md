# Security

> CareFlow is a portfolio project that runs on **synthetic data only**. The
> controls below show common practice for systems that handle protected health
> information (PHI). They have not been assessed or certified against HIPAA,
> GDPR or any other regime. Do not load real patient data.

## Threat model (summary)

| Asset | Threats | Primary controls |
|-------|---------|------------------|
| Patient demographics & referral reasons | Unauthorised read, bulk harvesting | Authentication on every route, RBAC, read-access audit (`patient.view`, `patient.search`, `referral.view`, FHIR export), paginated APIs (max 100 rows) |
| Staff accounts | Credential stuffing, guessing, enumeration | bcrypt, login throttling (ADR-0005), uniform error message, dummy-hash timing equaliser, password policy |
| Audit trail | Tampering to hide access | DB triggers block UPDATE/DELETE/TRUNCATE; audit rows commit atomically with the change |
| Schedule integrity | Double booking via races | Exclusion constraint (ADR-0002) |
| Outbound messages | PHI leakage over SMS/email, spoofed webhooks | Minimum-necessary templates, masked recipients in logs, HMAC-signed webhook payloads |
| Browser session | XSS token theft, clickjacking | Strict CSP, `X-Frame-Options: DENY`, token in sessionStorage (ADR-0004), cache cleared on logout |

## Authentication

- **Passwords:** bcrypt with cost 12.
  - Inputs over 72 bytes are rejected, not truncated.
  - When an account does not exist, a dummy hash is still checked, so the
    response time is the same as for a real account.
- **Password policy:** at least 12 characters, using three of the four
  character classes (lowercase, uppercase, digit, symbol). It is enforced when
  an admin creates a user.
- **Tokens:** HS256 JWTs.
  - The algorithm is checked against an allow-list; `alg=none` is rejected.
  - Required claims are `sub`, `exp`, `iat` and `iss=careflow`. The default
    lifetime is 60 minutes.
  - In production the app refuses to start if `CAREFLOW_JWT_SECRET` is the
    development default or shorter than 32 characters.
- **Deactivation:** the user record is loaded on every request, so
  deactivating an account blocks its existing tokens immediately.
- **Throttling:** after 5 failures in 5 minutes per (IP, email) pair, or 30
  per IP, the API returns `429` with `Retry-After`. Raw emails are never stored
  for failed logins, only a SHA-256 fingerprint.

## Authorization

All permissions are defined in one table, `backend/app/permissions.py`, and
endpoints check them with the `require(Permission.X)` dependency. A unit test
verifies that every permission is mapped to at least one role.

| Permission | admin | coordinator | clinician |
|-----------|:-:|:-:|:-:|
| patient:read / referral:read / dashboard:read / task:write | ✓ | ✓ | ✓ |
| patient:write, referral:create / triage / cancel, appointment:book / cancel | ✓ | ✓ | |
| referral:decline | ✓ | ✓ | ✓ |
| referral:complete, appointment:outcome | ✓ | | ✓ |
| notification:read | ✓ | ✓ | |
| audit:read, user:manage, notification:manage | ✓ | | |

Some rules also depend on who the user is, not just their role:

- A clinician can only record outcomes for their own appointments.
- A clinician can only complete referrals assigned to them or unassigned.
- A clinician can only edit tasks assigned to them or unassigned.
- An admin cannot deactivate or change the role of their own account.

The UI hides actions the user is not allowed to take. The server enforces every
rule regardless of what the UI shows.

## Auditing

- **What is recorded:**
  - sign-in success and failure;
  - patient view, search and FHIR export;
  - referral view, every workflow transition, assignment and note;
  - appointment booking, outcomes and cancellations;
  - task changes, user management and notification retries.
- **What each row holds:** the actor, the action, the entity, a JSON `details`
  object, the client IP and the request id.
- **Values are not copied:** demographic updates record *which fields* changed,
  never the values, so the audit log does not become a second copy of PHI.
- **Append-only:** enforced by database triggers. Only admins can read the log,
  through `GET /api/v1/audit`.

## Data protection

- **Logs:** structured JSON with method, path, status, duration and request id.
  Request bodies and query parameters are never logged.
- **API responses:** `Cache-Control: no-store` on every `/api/*` response.
- **Notification logs:** SMS and email recipients are masked
  (`a***@example.org`, `***42`).
- **Seed data:** every person in the seed is fictional. Phone numbers use the
  555-01xx range reserved for fiction, and email addresses use the reserved
  `example.org` and `careflow.example` domains. The seed refuses to run when
  `CAREFLOW_ENV=production`.

## Transport and browser hardening

- **nginx (SPA):**
  - CSP: `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`
  - `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
    `Referrer-Policy: no-referrer`, a restrictive `Permissions-Policy`, and
    `server_tokens off`.
- **API:** sends the same headers itself, plus a `default-src 'none'` CSP on
  every JSON route except the docs. This protects the API when it is exposed
  without nginx.
- **CORS:** an explicit origin allow-list (`CAREFLOW_CORS_ORIGINS`), no
  credentials, and a restricted list of methods and headers. The default
  deployment is same-origin, so CORS is not needed.
- **TLS:** Compose serves plain HTTP on `127.0.0.1`. In the cloud, terminate
  TLS at the platform load balancer (Render does this) and add HSTS there.

## Input handling

- Every request body is validated by Pydantic: types, lengths, enums,
  timezone-aware datetimes, a date of birth that is plausible and not in the
  future, phone format and email format.
- SQL is generated by SQLAlchemy with bound parameters. User search terms are
  escaped before they are used in `LIKE` patterns (`escape_like`), so `%` and
  `_` match literally.
- Request ids from clients are accepted only if they match
  `^[A-Za-z0-9-]{8,64}$`. Anything else is replaced, which prevents log
  injection.

## Containers and supply chain

- **Containers:**
  - The API and worker run as an unprivileged UID (10001).
  - The SPA runs on `nginx-unprivileged`.
  - Postgres is not published to the host, and the API is published on
    `127.0.0.1` only.
- **Dependencies:** every version is pinned exactly (`requirements.txt`,
  `package-lock.json`). The GitHub Actions workflow runs with
  `permissions: contents: read`.
- **Secrets:** none are committed. `.env` is git-ignored, and `.env.example`
  contains only development placeholders.

## Known limitations

- There are no refresh tokens and no token revocation list. The access token
  lifetime is the exposure window.
- There is no MFA and no SSO/OIDC.
- Throttling trusts `X-Forwarded-For` from `FORWARDED_ALLOW_IPS`. Restrict it
  to your proxy.
- The database is not encrypted at rest by default. Use encrypted volumes or
  managed Postgres.
- Data is not partitioned by tenant or facility. Every staff member can read
  every patient, and each read is audited.
- The audit log is append-only inside the database, but a database superuser
  can still drop the triggers. Ship audit rows to external WORM storage for
  stronger guarantees.

## Reporting

Please report vulnerabilities privately through GitHub Security Advisories
("Report a vulnerability") instead of a public issue.

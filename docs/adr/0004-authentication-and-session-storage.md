# ADR-0004: Stateless JWT access tokens held in sessionStorage

- **Status:** Accepted
- **Date:** 2020-04-07

## Context

The single-page app needs to authenticate calls to the API. The options
considered were:

1. Server-side sessions with an httpOnly cookie. This needs CSRF protection
   and session storage.
2. A JWT in an httpOnly cookie. This also needs CSRF protection.
3. A JWT in JavaScript-accessible storage, sent as a bearer token. CSRF does
   not apply, but the token is exposed to XSS.

## Decision

- Use option 3. The token is a short-lived HS256 JWT. The default lifetime is
  60 minutes and the maximum is 24 hours. Its claims are `sub`, `role`, `iat`,
  `exp`, `iss` and `jti`. The token is checked against an algorithm allow-list
  and required claims, and `alg=none` is rejected.
- The SPA keeps the token in **sessionStorage**, not localStorage. It survives
  a reload but not closing the tab, and it is not shared between tabs. Logging
  out also clears the TanStack Query cache, so the next user cannot see the
  previous user's cached patient data.
- Every request loads the user from the database, so deactivating an account
  takes effect immediately even though the token is stateless.
- XSS exposure is reduced by a strict Content-Security-Policy on the SPA
  (`script-src 'self'`, no inline scripts) and by React's output escaping.
- Passwords are hashed with bcrypt (cost 12). Passwords longer than 72 bytes
  are rejected rather than silently truncated. When the email does not exist,
  a dummy hash is still checked so the response time does not reveal whether
  the account exists.

## Consequences

- There are no refresh tokens. Users sign in again after the token expires.
  This is acceptable for a demo and documented as a limitation.
- A stolen token is valid until it expires, because there is no revocation
  list. Deactivating the user is the kill switch.
- Production must set `CAREFLOW_JWT_SECRET` to at least 32 random characters.
  The settings validator refuses to start in `production` mode with the
  development default.

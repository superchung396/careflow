# ADR-0006: Frontend state — TanStack Query for server state, URL for filters

- **Status:** Accepted
- **Date:** 2020-07-01

## Context

Almost all UI state is a copy of server state: worklists, referral details and
the dashboard. Every mutation changes several views at once. For example,
booking an appointment changes the referral detail, the worklist, the
dashboard, the task list and the calendar.

## Decision

- Use **TanStack Query** for all server state. Query keys follow resources
  (`["referral", id]`, `["referrals", filters]`, …).
- After a mutation, write the returned referral detail straight into the cache
  and invalidate the dependent list queries. There are no optimistic updates,
  because a clinical workflow should show what the server accepted.
- **Worklist filters live in the URL.** Filtered views can be bookmarked and
  shared, and the dashboard links to them (e.g. `/referrals?sla=breached`).
- Write actions send `expected_version`. A concurrent edit returns 409 with a
  clear message instead of overwriting another user's change.
- There is no global client-state library and no UI kit. Styling is plain CSS
  with design tokens, to keep the dependency surface small.

## Consequences

- The bundle is about 108 kB gzipped for the whole app. There is no
  per-route code splitting yet.
- The rules for which queries to invalidate after a mutation live in
  `src/api/hooks.ts` and must be kept up to date when new views are added.

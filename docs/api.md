# API reference

The FastAPI app generates the full machine-readable contract:

- **Interactive docs (Swagger UI):** <http://localhost:8000/docs> (also ReDoc at `/redoc`)
- **OpenAPI 3 document:** [`docs/openapi.json`](openapi.json). Regenerate it with `make openapi`
  or `cd backend && python -m app.export_openapi ../docs/openapi.json`.

This page explains the conventions and the main workflow. Every example below is
also scripted in [`scripts/demo-api.sh`](../scripts/demo-api.sh).

## Conventions

| Topic | Convention |
|-------|-----------|
| Base path | `/api/v1`. Through the bundled nginx: `http://localhost:8080/api/v1`; direct: `http://localhost:8000/api/v1` |
| Auth | `Authorization: Bearer <access_token>` from `POST /auth/login` |
| Content type | `application/json`. FHIR endpoints return `application/fhir+json` |
| Timestamps | ISO-8601 **with offset**. Naive datetimes are rejected with 422 |
| Pagination | `?page=&page_size=` (max 100) → `{items, total, page, page_size}`. The audit log uses keyset paging: `?before_id=&limit=` → `{items, next_before_id}` |
| Concurrency | Referral responses include `version`. Send `expected_version` on transitions, assignment and booking; a mismatch returns 409 |
| Tracing | Send `X-Request-ID` (8–64 chars `[A-Za-z0-9-]`) or one is generated. It is echoed in the response and stored on audit rows |

### Errors

Every error uses the same envelope:

```json
{ "error": { "code": "invalid_transition", "message": "Cannot triage a referral that is triaged", "details": { "status": "triaged", "action": "triage" } } }
```

| HTTP | `code` | Typical cause |
|------|--------|---------------|
| 401 | `unauthorized` | Missing, expired or invalid token; bad credentials |
| 403 | `forbidden` | Role lacks the permission, or the resource belongs to another clinician |
| 404 | `not_found` | Unknown id |
| 409 | `conflict` | Stale `expected_version`, overlapping booking, duplicate patient or email |
| 409 | `invalid_transition` | Action not allowed from the current referral status |
| 422 | `validation_failed` | Schema or business validation. `details.errors[]` lists `{loc, msg, type}` |
| 429 | `rate_limited` | Too many failed logins. See the `Retry-After` header |

## Endpoints

| Method | Path | Permission | Purpose |
|--------|------|-----------|---------|
| GET | `/health/live`, `/health/ready` | — | Liveness / readiness (DB ping) |
| POST | `/api/v1/auth/login` | — | Email + password → JWT, user, permissions |
| GET | `/api/v1/auth/me` | any | Current user and permissions |
| GET | `/api/v1/users/directory?role=&specialty=` | any | Active staff (for assignment pickers) |
| GET / POST | `/api/v1/users` | admin | List / create users |
| PATCH | `/api/v1/users/{id}` | admin | Update name, role, specialty or active flag |
| GET | `/api/v1/patients?q=` | any | Trigram-backed search on name/MRN (search is audited) |
| POST | `/api/v1/patients` | admin, coordinator | Register. 409 with `existing_patient_id` on a duplicate name + DOB |
| GET / PATCH | `/api/v1/patients/{id}` | read: any / write: admin, coordinator | Record (view is audited) / update |
| GET | `/api/v1/referrals` | any | Worklist. Filters: `status` (repeatable), `priority` (repeatable), `specialty`, `sla`, `q`, `assigned_clinician_id`, `patient_id`, `mine`; `sort=sla\|priority\|received_desc` |
| POST | `/api/v1/referrals` | admin, coordinator | Create (`received_at` may be backdated up to 30 days) |
| GET | `/api/v1/referrals/{id}` | any | Detail with timeline, appointments and tasks (view is audited) |
| POST | `/api/v1/referrals/{id}/transitions` | depends on action | `triage` / `decline` / `cancel` / `complete` |
| POST | `/api/v1/referrals/{id}/assign` | admin, coordinator | (Re)assign a clinician of the matching specialty |
| POST | `/api/v1/referrals/{id}/notes` | any | Append a timeline note |
| GET | `/api/v1/referrals/specialties`, `/api/v1/appointments/locations` | any | Reference data |
| POST | `/api/v1/referrals/{id}/appointments` | admin, coordinator | Book (referral → `scheduled`) |
| POST | `/api/v1/appointments/{id}/outcome` | admin, booked clinician | `attended` or `no_show` (no-show → referral back to `triaged` + follow-up task) |
| POST | `/api/v1/appointments/{id}/cancel` | admin, coordinator | Cancel (referral back to `triaged`, patient SMS queued) |
| GET | `/api/v1/appointments?start=&end=&clinician_id=&mine=` | any | Calendar (max 62-day window) |
| GET / POST | `/api/v1/referrals/{id}/tasks` | any | List / add tasks |
| PATCH | `/api/v1/tasks/{id}` | any (clinicians: own tasks only) | Edit or complete |
| GET | `/api/v1/tasks?mine=&status=&overdue=` | any | Task worklist |
| GET | `/api/v1/notifications?status=&referral_id=` | admin, coordinator | Outbox and delivery state |
| POST | `/api/v1/notifications/{id}/retry` | admin | Re-queue a dead-lettered message |
| GET | `/api/v1/dashboard` | any | Status counts, SLA metrics, intake series, backlog |
| GET | `/api/v1/fhir/Patient/{id}` | any | HL7 FHIR R4 Patient |
| GET | `/api/v1/fhir/ServiceRequest/{referral_id}` | any | HL7 FHIR R4 ServiceRequest |
| GET | `/api/v1/audit?action=&entity_type=&entity_id=&actor_id=&since=&until=&before_id=&limit=` | admin | Audit trail. `action` accepts a `prefix*` |

### Transition rules

| `action` | Allowed from | Who | Extra fields |
|----------|--------------|-----|--------------|
| `triage` | received | admin, coordinator | optional `priority` (recomputes SLA due), `assigned_clinician_id` (specialty must match), `note` → triage notes |
| `decline` | received, triaged | admin, coordinator, clinician | **`reason` required** |
| `cancel` | received, triaged, scheduled | admin, coordinator | **`reason` required**. Cancels the live booking and open tasks |
| `complete` | scheduled | admin, assigned clinician | needs an `attended` appointment |

`schedule` and `unschedule` are internal. Only booking, cancelling an
appointment and recording a no-show trigger them. Requesting them directly
returns 422.

## Walk-through (curl)

```bash
API=http://localhost:8080/api/v1
TOKEN=$(curl -s -X POST $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"coordinator@careflow.example","password":"CareFlow-Demo-2020!"}' | jq -r .access_token)
H=(-H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json')

# 1. Register a patient (MRN is allocated by the database)
PATIENT=$(curl -s "${H[@]}" -X POST $API/patients -d '{
  "first_name":"Avery","last_name":"Demo","date_of_birth":"1980-04-12","sex":"female",
  "phone":"+1 202-555-0147"}' | jq -r .id)

# 2. Create an urgent cardiology referral (SLA: book within 72h)
REF=$(curl -s "${H[@]}" -X POST $API/referrals -d "{
  \"patient_id\":\"$PATIENT\",\"specialty\":\"Cardiology\",\"priority\":\"urgent\",
  \"reason\":\"Exertional chest pain (synthetic)\",\"referring_provider_name\":\"Dr. Morgan Lee\",
  \"referring_provider_email\":\"referrals@lakeside.example.org\"}")
REF_ID=$(echo "$REF" | jq -r .id); VERSION=$(echo "$REF" | jq .version)

# 3. Triage and assign a cardiologist
DOC=$(curl -s "${H[@]}" "$API/users/directory?role=clinician&specialty=Cardiology" | jq -r '.[0].id')
curl -s "${H[@]}" -X POST $API/referrals/$REF_ID/transitions \
  -d "{\"action\":\"triage\",\"assigned_clinician_id\":\"$DOC\",\"expected_version\":$VERSION}" | jq '{status, sla}'

# 4. Book. A second booking that overlaps this slot for the same clinician returns 409.
curl -s "${H[@]}" -X POST $API/referrals/$REF_ID/appointments \
  -d "{\"clinician_id\":\"$DOC\",\"starts_at\":\"$(date -u -d '+3 days' +%FT14:00:00Z)\",\"duration_minutes\":30}" \
  | jq '{status, first_scheduled_at, sla: .sla.state}'
```

### Example: FHIR export

```bash
curl -s -H "Authorization: Bearer $TOKEN" $API/fhir/ServiceRequest/$REF_ID | jq '{resourceType, status, intent, priority, subject}'
```

```json
{
  "resourceType": "ServiceRequest",
  "status": "active",
  "intent": "order",
  "priority": "urgent",
  "subject": { "reference": "Patient/…", "display": "Avery Demo" }
}
```

The priority mapping is `emergent → stat`, `urgent → urgent`, `routine → routine`.
The status mapping is `received / triaged / scheduled → active`,
`completed → completed` and `declined / cancelled → revoked`.

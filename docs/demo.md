# Demo guide

A walk-through of the primary workflow that you can reproduce. It takes about
10 minutes and uses synthetic data only.

## 0. Start from a clean slate

```bash
docker compose down -v                 # drop any previous database
docker compose up -d --build --wait    # ~1–2 min on first build
```

The one-shot `migrate` container applies the migrations and loads the
deterministic seed:

- 13 staff accounts;
- 70 fictional patients;
- about 140 referrals spread over the last 4 weeks.

The dates are generated relative to the current time, so the dashboard always
shows a realistic mix of on-track, at-risk and breached SLAs.

Open <http://localhost:8080>. Every account uses the password
`CareFlow-Demo-2020!`.

| Account | Role | Use it to… |
|---------|------|-----------|
| `coordinator@careflow.example` (Casey Coordinator) | coordinator | register patients, create / triage / book referrals |
| `clinician@careflow.example` (Dr. Quinn Hart, Cardiology) | clinician | record outcomes, complete referrals |
| `admin@careflow.example` (Alex Admin) | admin | audit log, users, notification retries |

## 1. Operations overview (coordinator)

1. Sign in as the coordinator. The **dashboard** shows:
   - open SLA breaches and at-risk referrals (click either to open the
     filtered worklist);
   - the 30-day SLA met rate and median / p90 hours to schedule;
   - 14-day intake, open referrals by priority and by specialty, overdue
     tasks and notification backlog.
2. Open **Referrals**. The worklist is sorted by SLA due time, so breached
   items come first. Try the filters (status, priority, specialty, SLA), or
   search by patient name, MRN or `REF-` reference. Filters live in the URL,
   so you can share a filtered view.

## 2. Intake → triage → booking (coordinator)

1. Choose **Referrals → New referral → Register a new patient**. Enter any
   fictional name, a date of birth and a mobile number such as
   `+1 202-555-0142`.
   - If you register the same name and date of birth twice, the duplicate is
     rejected and you are offered the existing record.
2. Fill in the referral:
   - **Specialty** Cardiology, **Priority** Urgent, any reason;
   - **Referring provider** `Dr. Morgan Lee`, email
     `referrals@lakeside.example.org`.
   - Choose **Create referral**. The status is *Received* and the SLA badge
     counts down 72 h.
3. Choose **Triage**. Optionally raise the priority (the SLA due time is
   recalculated) and assign **Dr. Quinn Hart**, then confirm.
   - A *Schedule appointment* task is created automatically, assigned to you
     and due at the SLA deadline.
4. Choose **Book appointment**, keep Dr. Quinn Hart and pick a start time.
   - To let the clinician record an outcome straight away, choose a time
     **a few minutes in the past**. Same-day walk-ins can be documented up to
     12 h after they start.
   - The status becomes *Scheduled*, the SLA shows **Met**, and the schedule
     task is ticked off.
   - If the slot overlaps one of the clinician's existing bookings, the
     database rejects it. The dialog shows *"The clinician already has an
     appointment in that slot"*. Pick another time.
5. **Schedule** (sidebar) shows the appointment in the clinician's week view.

## 3. Consultation → completion (clinician)

1. **Sign out**, then sign in as `clinician@careflow.example`.
2. Open the referral:
   - from the dashboard or Referrals;
   - or tick **Assigned to me** on the worklist.
3. In **Appointments**, choose **Mark attended**. *No-show* is the
   alternative: it returns the referral to *Triaged* and creates a
   "missed visit" follow-up task for the coordinator.
4. Choose **Complete**, add a note and confirm. The timeline now reads
   *Referral received → Triaged → Appointment booked → Patient attended →
   Completed*, with the actor and time for each step.
5. **Export FHIR** downloads the referral as an HL7 FHIR R4 `ServiceRequest`.

## 4. Notifications and audit (coordinator / admin)

1. Sign in as the coordinator and open **Notifications**. You will see the
   messages queued by the workflow:
   - *referral received* (email to the referring provider);
   - *appointment booked* (SMS to the patient);
   - *referral scheduled* and *referral completed* (emails to the provider).
   - The background worker marks each one **sent** within a couple of
     seconds, using the simulated provider.
   - The SMS body avoids clinical details, and provider emails use the
     patient's initials.
2. **Dead-letter demo:**
   - Create a referral whose provider email contains `fail`, for example
     `fail.desk@example.org`.
   - The simulated provider rejects it, and the worker retries with backoff.
     After 5 attempts (backoff 30 s, 60 s, 120 s, 240 s — about 8 minutes) the message shows as **dead** with
     the error.
   - Sign in as the admin and choose **Retry**.
3. Sign in as the admin and open **Audit log**. Filter by *Patient access* to
   see each `patient.view` / `patient.search` with actor, IP and request id.
   Paste the new referral's id into *Entity id* to see its full write history.
   The audit table is append-only: the database rejects UPDATE and DELETE.
4. **Users** (admin): create a coordinator, sign in as them, then deactivate
   them. A deactivated user's existing token stops working on the next request.

## 5. Same workflow, headless

```bash
scripts/demo-api.sh            # needs curl + jq; prints each step and the outbox
```

Or run the Playwright suite, which performs the same steps in Chromium:

```bash
cd e2e && npm ci && npx playwright install chromium && npx playwright test
```

## 6. Optional: show the concurrency guarantees

```bash
make perf-booking
```

The script sends 200 simultaneous booking attempts for 10 slots. It passes only
if exactly 10 bookings succeed and every other attempt receives `409`.

## Reset

```bash
docker compose down -v && docker compose up -d --wait
```

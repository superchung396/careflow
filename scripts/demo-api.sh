#!/usr/bin/env bash
# Drive the primary workflow end to end through the public API.
# Requires: a running stack (docker compose up), curl, jq.
# Usage: scripts/demo-api.sh [base_url]   (default http://localhost:8080)
set -euo pipefail

BASE=${1:-http://localhost:8080}
API="$BASE/api/v1"
PW='CareFlow-Demo-2020!'

login() {
  curl -fsS -X POST "$API/auth/login" -H 'Content-Type: application/json' \
    -d "{\"email\":\"$1\",\"password\":\"$PW\"}" | jq -r .access_token
}
call() { # method path [json]
  local token=$1 method=$2 path=$3 body=${4:-}
  curl -sS -X "$method" "$API$path" -H "Authorization: Bearer $token" \
    -H 'Content-Type: application/json' ${body:+-d "$body"}
}
iso() { python3 -c "import datetime as d,sys;print((d.datetime.now(d.timezone.utc)+d.timedelta(minutes=int(sys.argv[1]))).isoformat())" "$1"; }

echo "== coordinator signs in"
COORD=$(login coordinator@careflow.example)

echo "== register patient"
SUFFIX=$RANDOM
PATIENT=$(call "$COORD" POST /patients "{\"first_name\":\"Avery\",\"last_name\":\"Demo$SUFFIX\",\"date_of_birth\":\"1980-04-12\",\"sex\":\"female\",\"phone\":\"+1 202-555-0147\"}")
PATIENT_ID=$(jq -r .id <<<"$PATIENT"); echo "   MRN $(jq -r .mrn <<<"$PATIENT")"

echo "== create urgent Cardiology referral"
REF=$(call "$COORD" POST /referrals "{\"patient_id\":\"$PATIENT_ID\",\"specialty\":\"Cardiology\",\"priority\":\"urgent\",\"reason\":\"Exertional chest pain (synthetic demo)\",\"referring_provider_name\":\"Dr. Morgan Lee\",\"referring_provider_email\":\"referrals@lakeside.example.org\"}")
REF_ID=$(jq -r .id <<<"$REF"); echo "   $(jq -r '.reference + " status=" + .status + " sla_due=" + .sla.due_at' <<<"$REF")"

echo "== triage, assign Dr. Quinn Hart (clinician@careflow.example)"
CLIN=$(login clinician@careflow.example)
DOC_ID=$(call "$CLIN" GET /auth/me | jq -r .user.id)
REF=$(call "$COORD" POST "/referrals/$REF_ID/transitions" "{\"action\":\"triage\",\"assigned_clinician_id\":\"$DOC_ID\",\"expected_version\":$(jq .version <<<"$REF")}")
echo "   status=$(jq -r .status <<<"$REF")"

echo "== book a walk-in slot that started a few minutes ago (retrying around existing bookings)"
for offset in -5 -50 -95 -140 -185 -230 -275 -320; do
  RESP=$(call "$COORD" POST "/referrals/$REF_ID/appointments" "{\"clinician_id\":\"$DOC_ID\",\"starts_at\":\"$(iso $offset)\",\"duration_minutes\":15}")
  if [[ $(jq -r '.status // empty' <<<"$RESP") == "scheduled" ]]; then break; fi
  echo "   slot at ${offset}m busy: $(jq -r .error.message <<<"$RESP")"
done
APPT_ID=$(jq -r '.appointments[0].id' <<<"$RESP")
echo "   status=$(jq -r .status <<<"$RESP") sla=$(jq -r .sla.state <<<"$RESP")"

echo "== clinician records attendance and completes"
call "$CLIN" POST "/appointments/$APPT_ID/outcome" '{"outcome":"attended"}' | jq -r '"   appointment " + .status'
call "$CLIN" POST "/referrals/$REF_ID/transitions" '{"action":"complete","note":"Plan sent to referrer"}' \
  | jq -r '"   referral " + .status + " — timeline: " + ([.events[].kind] | join(" → "))'

echo "== outbox for this referral (worker delivers within a few seconds)"
sleep 4
call "$COORD" GET "/notifications?referral_id=$REF_ID" | jq -r '.items[] | "   " + .status + "  " + .channel + "  " + .event'

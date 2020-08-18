// Write contention: many coordinators try to book the SAME clinician slot at once.
// Exactly one booking per slot must succeed; the rest must get HTTP 409.
//   docker run --rm -i --network careflow_default -v "$PWD/perf:/perf" grafana/k6 \
//     run -e BASE_URL=http://web:8080 /perf/k6/booking-contention.js
import http from "k6/http";
import { check } from "k6";
import { Counter } from "k6/metrics";

import { BASE_URL, authHeaders, login } from "./lib.js";

const booked = new Counter("bookings_succeeded");
const conflicts = new Counter("bookings_conflicted");
const unexpected = new Counter("bookings_unexpected");

const VUS = Number(__ENV.VUS || 20);
const SLOTS = Number(__ENV.SLOTS || 10);

export const options = {
  scenarios: {
    contention: { executor: "per-vu-iterations", vus: VUS, iterations: SLOTS, maxDuration: "2m" },
  },
  thresholds: {
    bookings_unexpected: ["count==0"],
    // One winner per slot.
    bookings_succeeded: [`count==${SLOTS}`],
  },
};

export function setup() {
  const token = login("coordinator@careflow.example");
  const p = authHeaders(token);
  const clinician = http
    .get(`${BASE_URL}/api/v1/users/directory?role=clinician&specialty=Neurology`, p)
    .json()[0];
  // One triaged referral per VU per slot, so every attempt is otherwise valid.
  const referrals = [];
  for (let i = 0; i < VUS * SLOTS; i++) {
    const patient = http
      .post(
        `${BASE_URL}/api/v1/patients`,
        JSON.stringify({
          first_name: "Load",
          last_name: `K6${Date.now().toString(36)}${i}`,
          date_of_birth: "1990-01-01",
          sex: "unknown",
        }),
        p,
      )
      .json();
    const ref = http
      .post(
        `${BASE_URL}/api/v1/referrals`,
        JSON.stringify({
          patient_id: patient.id,
          specialty: "Neurology",
          priority: "routine",
          reason: "k6 contention fixture (synthetic)",
          referring_provider_name: "Dr. Load Test",
        }),
        p,
      )
      .json();
    http.post(`${BASE_URL}/api/v1/referrals/${ref.id}/transitions`, JSON.stringify({ action: "triage" }), p);
    referrals.push(ref.id);
  }
  // Slots far in the future at a random minute so reruns don't collide.
  const base = Date.now() + (90 + Math.floor(Math.random() * 80)) * 86400000;
  const slots = [];
  for (let s = 0; s < SLOTS; s++) slots.push(new Date(base + s * 3600000).toISOString());
  return { token, clinicianId: clinician.id, referrals, slots };
}

export default function (data) {
  const vu = __VU - 1;
  const iter = __ITER;
  const referralId = data.referrals[vu * SLOTS + iter];
  const res = http.post(
    `${BASE_URL}/api/v1/referrals/${referralId}/appointments`,
    JSON.stringify({ clinician_id: data.clinicianId, starts_at: data.slots[iter], duration_minutes: 30, location: "Telehealth" }),
    { ...authHeaders(data.token), tags: { name: "book" }, responseCallback: http.expectedStatuses(201, 409) },
  );
  if (res.status === 201) booked.add(1);
  else if (res.status === 409) conflicts.add(1);
  else unexpected.add(1);
  check(res, { "201 or 409": (r) => r.status === 201 || r.status === 409 });
}

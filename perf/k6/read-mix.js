// Read-heavy mix modelling coordinators working the referral worklist.
//   docker run --rm -i --network careflow_default -v "$PWD/perf:/perf" grafana/k6 \
//     run -e BASE_URL=http://web:8080 /perf/k6/read-mix.js
import http from "k6/http";
import { check, group, sleep } from "k6";

import { BASE_URL, authHeaders, login } from "./lib.js";

export const options = {
  scenarios: {
    worklist: {
      executor: "ramping-vus",
      startVUs: 0,
      stages: [
        { duration: "15s", target: Number(__ENV.VUS || 20) },
        { duration: __ENV.HOLD || "45s", target: Number(__ENV.VUS || 20) },
        { duration: "10s", target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{name:worklist}": ["p(95)<500"],
    "http_req_duration{name:dashboard}": ["p(95)<800"],
    "http_req_duration{name:detail}": ["p(95)<500"],
  },
  summaryTrendStats: ["avg", "med", "p(90)", "p(95)", "p(99)", "max"],
};

const FILTERS = [
  "",
  "&status=triaged",
  "&sla=breached",
  "&priority=urgent&priority=emergent",
  "&specialty=Cardiology",
  "&q=ash",
  "&sort=received_desc",
];

export function setup() {
  return { token: login("coordinator@careflow.example") };
}

export default function (data) {
  const params = authHeaders(data.token);
  let ids = [];
  group("worklist", () => {
    const f = FILTERS[Math.floor(Math.random() * FILTERS.length)];
    const res = http.get(`${BASE_URL}/api/v1/referrals?page_size=25${f}`, { ...params, tags: { name: "worklist" } });
    check(res, { "worklist 200": (r) => r.status === 200 });
    ids = (res.json("items") || []).map((r) => r.id);
  });
  if (ids.length) {
    group("detail", () => {
      const id = ids[Math.floor(Math.random() * ids.length)];
      const res = http.get(`${BASE_URL}/api/v1/referrals/${id}`, { ...params, tags: { name: "detail" } });
      check(res, { "detail 200": (r) => r.status === 200 });
    });
  }
  if (Math.random() < 0.2) {
    const res = http.get(`${BASE_URL}/api/v1/dashboard`, { ...params, tags: { name: "dashboard" } });
    check(res, { "dashboard 200": (r) => r.status === 200 });
  }
  sleep(Math.random() * 0.5 + 0.25);
}

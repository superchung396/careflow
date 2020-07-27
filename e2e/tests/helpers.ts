import { expect, type Page } from "@playwright/test";

export const DEMO_PASSWORD = "CareFlow-Demo-2020!";
export const USERS = {
  coordinator: "coordinator@careflow.example",
  clinician: "clinician@careflow.example", // Dr. Quinn Hart, Cardiology
  admin: "admin@careflow.example",
} as const;

export async function login(page: Page, who: keyof typeof USERS) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(USERS[who]);
  await page.getByLabel("Password").fill(DEMO_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}

export async function logout(page: Page) {
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in to CareFlow" })).toBeVisible();
}

/** Format a Date for <input type="datetime-local"> in the browser's local time. */
export function toLocalInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function uniqueSuffix(): string {
  return Math.random().toString(36).slice(2, 8);
}

interface Slot {
  starts_at: string;
  ends_at: string;
  status: string;
  clinician: { full_name: string };
}

/**
 * Return the first candidate start time at which the named clinician has no
 * booked appointment overlapping [start, start + durationMin). Queries the
 * calendar API with the signed-in user's token.
 */
export async function firstFreeSlot(
  page: Page,
  clinicianName: string,
  candidates: Date[],
  durationMin = 30,
): Promise<Date> {
  const token = await page.evaluate(() => sessionStorage.getItem("careflow.token"));
  const times = candidates.map((c) => c.getTime());
  const from = new Date(Math.min(...times) - 4 * 3600_000).toISOString();
  const to = new Date(Math.max(...times) + 4 * 3600_000).toISOString();
  const resp = await page.request.get(
    `/api/v1/appointments?start=${encodeURIComponent(from)}&end=${encodeURIComponent(to)}`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  expect(resp.ok()).toBeTruthy();
  const busy = ((await resp.json()) as Slot[])
    .filter((a) => a.status === "booked" && a.clinician.full_name === clinicianName)
    .map((a) => [Date.parse(a.starts_at), Date.parse(a.ends_at)] as const);
  for (const start of candidates) {
    const s = start.getTime();
    const e = s + durationMin * 60_000;
    if (busy.every(([bs, be]) => e <= bs || s >= be)) return start;
  }
  throw new Error(`no free slot for ${clinicianName}`);
}

/** Already-started 15-minute walk-in slots within the API's 12h retrospective window. */
export function recentCandidates(): Date[] {
  const now = Date.now();
  return Array.from({ length: 100 }, (_, i) => {
    const d = new Date(now - (5 + i * 5) * 60_000);
    d.setSeconds(0, 0);
    return d;
  });
}

/** Early-morning future slots, 30–60 days out (outside seeded clinic hours). */
export function futureCandidates(): Date[] {
  return Array.from({ length: 30 * 8 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() + 30 + Math.floor(i / 8));
    d.setHours(6, 0, 0, 0);
    d.setMinutes((i % 8) * 30);
    return d;
  });
}

/** Create a patient + triaged Cardiology referral through the API; returns the referral id. */
export async function createTriagedReferral(page: Page): Promise<string> {
  const token = await page.evaluate(() => sessionStorage.getItem("careflow.token"));
  const headers = { Authorization: `Bearer ${token}` };
  const patient = await page.request.post("/api/v1/patients", {
    headers,
    data: { first_name: "Fixture", last_name: `E2e${uniqueSuffix()}`, date_of_birth: "1972-08-09", sex: "unknown" },
  });
  expect(patient.status()).toBe(201);
  const referral = await page.request.post("/api/v1/referrals", {
    headers,
    data: {
      patient_id: (await patient.json()).id,
      specialty: "Cardiology",
      priority: "routine",
      reason: "Palpitations (synthetic E2E fixture).",
      referring_provider_name: "Dr. Sam Ortiz",
    },
  });
  expect(referral.status()).toBe(201);
  const id = (await referral.json()).id as string;
  const triage = await page.request.post(`/api/v1/referrals/${id}/transitions`, { headers, data: { action: "triage" } });
  expect(triage.status()).toBe(200);
  return id;
}

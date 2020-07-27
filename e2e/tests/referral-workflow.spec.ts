import { expect, test } from "@playwright/test";

import {
  createTriagedReferral,
  firstFreeSlot,
  futureCandidates,
  login,
  logout,
  recentCandidates,
  toLocalInput,
  uniqueSuffix,
} from "./helpers";

test("coordinator and clinician take a referral from intake to completion", async ({ page }) => {
  const lastName = `E2e${uniqueSuffix()}`;

  // --- Coordinator: register patient and create referral -------------------
  await login(page, "coordinator");
  await page.getByRole("link", { name: "Referrals" }).click();
  await page.getByRole("link", { name: "New referral" }).click();
  await page.getByRole("button", { name: "Register a new patient" }).click();

  const patientForm = page.getByRole("form", { name: "Register patient" });
  await patientForm.getByLabel("First name").fill("Playwright");
  await patientForm.getByLabel("Last name").fill(lastName);
  await patientForm.getByLabel("Date of birth").fill("1985-03-14");
  await patientForm.getByLabel("Sex").selectOption("female");
  await patientForm.getByLabel("Mobile phone").fill("+1 202-555-0142");
  await patientForm.getByRole("button", { name: "Register patient" }).click();
  await expect(page.getByTestId("selected-patient")).toContainText(lastName);

  await page.getByLabel("Specialty").selectOption("Cardiology");
  await page.getByLabel("Priority").selectOption("urgent");
  await page.getByLabel("Reason for referral").fill("Exertional chest tightness, abnormal ECG (synthetic E2E case).");
  await page.getByLabel("Referring provider").fill("Dr. Morgan Lee");
  await page.getByLabel("Provider email").fill("referrals@lakeside.example.org");
  await page.getByRole("button", { name: "Create referral" }).click();

  await expect(page).toHaveURL(/\/referrals\/[0-9a-f-]{36}$/);
  const referralUrl = page.url();
  await expect(page.getByText("Received", { exact: true }).first()).toBeVisible();
  const reference = (await page.getByRole("heading", { level: 1 }).textContent())?.split(" ")[0] ?? "";
  expect(reference).toMatch(/^REF-\d+$/);

  // --- Triage, assigning the demo cardiologist ------------------------------
  await page.getByRole("button", { name: "Triage" }).click();
  const triage = page.getByRole("dialog");
  await triage.getByLabel(/Clinician/).selectOption({ label: "Dr. Quinn Hart" });
  await triage.getByLabel("Triage notes").fill("Reviewed ECG; book within 72h.");
  await triage.getByRole("button", { name: "Triage" }).click();
  await expect(triage).toBeHidden();
  await expect(page.getByText("Triaged", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(`Schedule appointment for ${reference}`)).toBeVisible();

  // --- Book a same-day slot that has already started (walk-in) --------------
  const start = await firstFreeSlot(page, "Dr. Quinn Hart", recentCandidates(), 15);
  await page.getByRole("button", { name: "Book appointment" }).click();
  const booking = page.getByRole("dialog");
  await booking.getByLabel("Clinician").selectOption({ label: "Dr. Quinn Hart" });
  await booking.getByLabel("Start").fill(toLocalInput(start));
  await booking.getByLabel("Duration").selectOption("15");
  await booking.getByRole("button", { name: "Book" }).click();
  await expect(booking).toBeHidden();
  await expect(page.getByText("Scheduled", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Met", { exact: true })).toBeVisible();

  await logout(page);

  // --- Clinician: record attendance and complete ----------------------------
  await login(page, "clinician");
  await page.goto(referralUrl);
  await page.getByRole("button", { name: "Mark attended" }).click();
  await expect(page.getByText("Attended", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Complete" }).click();
  const complete = page.getByRole("dialog");
  await complete.getByLabel(/Note/).fill("Consult note sent to referrer.");
  await complete.getByRole("button", { name: "Complete" }).click();
  await expect(complete).toBeHidden();
  await expect(page.getByText("Completed", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Complete" })).toHaveCount(0);

  await logout(page);

  // --- Coordinator: outbox shows the notifications, delivered by the worker --
  await login(page, "coordinator");
  await page.getByRole("link", { name: "Notifications" }).click();
  const row = page.getByRole("row").filter({ hasText: `Referral ${reference} completed` });
  await expect(row).toBeVisible();
  await expect(row.getByText("sent", { exact: true })).toBeVisible({ timeout: 20_000 });
});

test("double booking the same clinician slot is rejected", async ({ page }) => {
  await login(page, "coordinator");
  const ids = [await createTriagedReferral(page), await createTriagedReferral(page)];

  const start = await firstFreeSlot(page, "Dr. Robin Patel", futureCandidates(), 30);

  for (const [i, id] of ids.entries()) {
    await page.goto(`/referrals/${id}`);
    await page.getByRole("button", { name: "Book appointment" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Clinician").selectOption({ label: "Dr. Robin Patel" });
    await dialog.getByLabel("Start").fill(toLocalInput(start));
    await dialog.getByRole("button", { name: "Book" }).click();
    if (i === 0) {
      await expect(dialog).toBeHidden();
    } else {
      await expect(dialog.getByRole("alert")).toContainText("already has an appointment");
    }
  }
});

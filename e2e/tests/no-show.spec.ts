import { expect, test } from "@playwright/test";

import { createTriagedReferral, firstFreeSlot, login, logout, recentCandidates, toLocalInput } from "./helpers";

test("a no-show returns the referral to triage with a follow-up task, and it can be rebooked", async ({ page }) => {
  await login(page, "coordinator");
  const id = await createTriagedReferral(page);
  await page.goto(`/referrals/${id}`);

  const start = await firstFreeSlot(page, "Dr. Quinn Hart", recentCandidates(), 15);
  await page.getByRole("button", { name: "Book appointment" }).click();
  const booking = page.getByRole("dialog");
  await booking.getByLabel("Clinician").selectOption({ label: "Dr. Quinn Hart" });
  await booking.getByLabel("Start").fill(toLocalInput(start));
  await booking.getByLabel("Duration").selectOption("15");
  await booking.getByRole("button", { name: "Book" }).click();
  await expect(booking).toBeHidden();
  await logout(page);

  await login(page, "clinician");
  await page.goto(`/referrals/${id}`);
  await page.getByRole("button", { name: "No-show" }).click();
  await expect(page.getByText("No Show", { exact: true })).toBeVisible();
  await expect(page.getByText("Returned to triage")).toBeVisible();
  await logout(page);

  await login(page, "coordinator");
  await page.goto(`/referrals/${id}`);
  await expect(page.getByText("Triaged", { exact: true }).first()).toBeVisible();
  // First booking was on time, so the SLA stays met even though it needs rebooking.
  await expect(page.getByText("Met", { exact: true })).toBeVisible();
  await expect(page.getByText(/\(missed visit\)$/)).toBeVisible();

  // The follow-up task is on the coordinator's worklist.
  await page.getByRole("link", { name: "My tasks" }).click();
  await expect(page.getByRole("row").filter({ hasText: "missed visit" }).first()).toBeVisible();
  await page.goto(`/referrals/${id}`);
  await expect(page.getByRole("button", { name: "Book appointment" })).toBeVisible();
});

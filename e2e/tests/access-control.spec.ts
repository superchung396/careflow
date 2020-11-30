import { expect, test } from "@playwright/test";

import { login } from "./helpers";

test("rejects bad credentials", async ({ page }) => {
  await page.goto("/login");
  // Use a throwaway address so repeated runs never trip the demo accounts' login throttle.
  await page.getByLabel("Email").fill(`nobody-${Date.now()}@careflow.example`);
  await page.getByLabel("Password").fill("wrong-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("Invalid email or password");
});

test("unauthenticated visitors are sent to login", async ({ page }) => {
  await page.goto("/referrals");
  await expect(page).toHaveURL(/\/login$/);
});

test("clinicians cannot create referrals or read the audit log", async ({ page }) => {
  await login(page, "clinician");
  await page.getByRole("link", { name: "Referrals" }).click();
  await expect(page.getByRole("heading", { name: "Referrals" })).toBeVisible();
  await expect(page.getByRole("link", { name: "New referral" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Audit log" })).toHaveCount(0);
  await page.goto("/audit");
  await expect(page.getByRole("alert")).toContainText("do not have permission");
});

test("admins see the audit trail including their own sign-in", async ({ page }) => {
  await login(page, "admin");
  await page.getByRole("link", { name: "Audit log" }).click();
  await page.getByLabel("Action").selectOption("auth.*");
  await expect(page.getByRole("row").filter({ hasText: "auth.login" }).first()).toContainText("Alex Admin");
});

test("dashboard shows live metrics", async ({ page }) => {
  await login(page, "coordinator");
  await expect(page.getByRole("heading", { name: "Welcome, Casey Coordinator" })).toBeVisible();
  await expect(page.getByTestId("kpi-breached")).toHaveText(/^\d+$/);
  await expect(page.getByRole("heading", { name: "Pipeline" })).toBeVisible();
});

test("admins can onboard a new coordinator who can then sign in", async ({ page }) => {
  const email = `new.coordinator.${Date.now()}@careflow.example`;
  const password = "Onboard-Pass-2020!";
  await login(page, "admin");
  await page.getByRole("link", { name: "Users" }).click();
  const form = page.getByRole("form", { name: "Create user" });
  await form.getByLabel("Full name").fill("Robin Newhire");
  await form.getByLabel("Email").fill(email);
  await form.getByLabel("Role").selectOption("coordinator");
  await form.getByLabel("Initial password").fill(password);
  await form.getByRole("button", { name: "Create user" }).click();
  await expect(page.getByRole("cell", { name: email })).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Robin Newhire" })).toBeVisible();
});

test("coordinators can update a patient's contact details", async ({ page }) => {
  await login(page, "coordinator");
  await page.getByRole("link", { name: "Patients" }).click();
  await page.getByRole("table").getByRole("link").first().click();
  await page.getByRole("button", { name: "Edit contact details" }).click();
  const form = page.getByRole("form", { name: "Edit contact details" });
  const phone = `+1 312-555-01${String(Math.floor(Math.random() * 100)).padStart(2, "0")}`;
  await form.getByLabel("Mobile phone").fill(phone);
  await form.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(phone)).toBeVisible();

  // Invalid input is rejected by the API and shown next to the field.
  await page.getByRole("button", { name: "Edit contact details" }).click();
  await form.getByLabel("Mobile phone").fill("call me");
  await form.getByRole("button", { name: "Save" }).click();
  await expect(form.getByText(/phone must contain/)).toBeVisible();
});

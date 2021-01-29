import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { login } from "./helpers";

// WCAG 2.1 A/AA rules from axe-core on the main screens.
const PAGES = ["/", "/referrals", "/patients", "/tasks", "/schedule", "/notifications"];

async function scan(page: import("@playwright/test").Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s) — ${v.help}`);
}

test("login page has no detectable WCAG A/AA violations", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in to CareFlow" })).toBeVisible();
  expect(await scan(page)).toEqual([]);
});

test("main screens have no detectable WCAG A/AA violations", async ({ page }) => {
  await login(page, "coordinator");
  for (const path of PAGES) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    expect(await scan(page), path).toEqual([]);
  }
});

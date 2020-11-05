// Capture README screenshots from the running stack: node screenshots.mjs
import { chromium } from "@playwright/test";

const BASE = process.env.E2E_BASE_URL ?? "http://localhost:8080";
const OUT = "../docs/images";

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1400, height: 880 } });
await page.goto(`${BASE}/login`);
await page.getByLabel("Email").fill("coordinator@careflow.example");
await page.getByLabel("Password").fill("CareFlow-Demo-2020!");
await page.getByRole("button", { name: "Sign in" }).click();
await page.getByTestId("kpi-breached").waitFor();
await page.screenshot({ path: `${OUT}/dashboard.png` });

await page.goto(`${BASE}/referrals`);
await page.getByRole("table").waitFor();
await page.screenshot({ path: `${OUT}/worklist.png` });

await page.goto(`${BASE}/referrals?status=scheduled&specialty=Cardiology`);
await page.getByRole("table").getByRole("link").first().click();
await page.getByRole("heading", { name: "Timeline" }).waitFor();
await page.screenshot({ path: `${OUT}/referral-detail.png`, fullPage: true });
await browser.close();
console.log("screenshots written to", OUT);

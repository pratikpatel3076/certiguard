// The main flow, end to end through the website, API, OCR and blockchain:
// first-run tour → employer logs in → a forged certificate is caught →
// switch to Telugu and the result is shown in Telugu → no sideways scrolling.
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

function demoPassword(): string {
  if (process.env.CERTIGUARD_DEMO_PASSWORD) return process.env.CERTIGUARD_DEMO_PASSWORD;
  const env = readFileSync(new URL("../../.env", import.meta.url), "utf8");
  const m = env.match(/^CERTIGUARD_DEMO_PASSWORD=(.*)$/m);
  if (!m) throw new Error("CERTIGUARD_DEMO_PASSWORD is not set in .env");
  return m[1].trim();
}

test("employer catches a forged certificate, in English and Telugu, on a phone", async ({ page }) => {
  // First visit: the onboarding tour opens; skip it.
  await page.goto("/");
  const tour = page.getByRole("dialog");
  await expect(tour).toContainText("Step 1 of 5");
  await tour.getByRole("button", { name: "Skip" }).click();
  await expect(tour).toBeHidden();

  // Log in as the demo employer.
  await page.goto("/login");
  await page.getByLabel("E-mail").fill("employer@certiguard.demo");
  await page.getByLabel("Password").fill(demoPassword());
  await page.locator("form").getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("button", { name: "Menu" })).toBeVisible();
  await expect(page).not.toHaveURL(/\/login$/);

  // Check the "marks changed" forgery: uploaded, read by OCR, compared with the
  // record anchored on the blockchain, and flagged with the changed field.
  await page.goto("/");
  await page.getByRole("button", { name: "Marks changed", exact: true }).click();
  const result = page.locator("aside");
  await expect(result.getByRole("heading", { level: 2 })).toHaveText(/Tampered/, { timeout: 30_000 });
  await expect(result).toContainText("Marks");

  // Switch to Telugu: the same result now reads in Telugu.
  await page.getByLabel("Language").selectOption("te");
  await expect(page.locator("html")).toHaveAttribute("lang", "te-IN");
  await expect(result.getByRole("heading", { level: 2 })).toHaveText(/మార్చిన/);

  // R5: works at 360 px without horizontal scrolling.
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

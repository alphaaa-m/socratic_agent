import { expect, test } from "@playwright/test";

test("Flow 1: register, log in, see dashboard, and log out", async ({ page }) => {
  const unique = `${Date.now()}-${Math.floor(Math.random() * 10000)}`;
  const email = `e2e-flow1-${unique}@example.com`;
  const password = "SecretPassword1";

  await page.goto("/register", { waitUntil: "networkidle" });
  await page.getByLabel("Name").fill("Flow One Student");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/Password/).fill(password);
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page).toHaveURL(/\/login$/);
  await page.waitForLoadState("networkidle");

  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: "Welcome back, Flow One Student." })).toBeVisible();

  await page.getByLabel("Open account menu").click();
  await page.getByRole("button", { name: "Sign out" }).click();

  await expect(page).toHaveURL(/\/login$/);
});

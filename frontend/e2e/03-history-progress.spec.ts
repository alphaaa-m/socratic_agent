import { expect, test } from "@playwright/test";

import { registerAndLogin } from "./helpers";

test("Flow 3: open session history, revisit session, and view updated progress", async ({ page }) => {
  await registerAndLogin(page, "Flow Three Student");

  await page.goto("/subjects");
  await page.getByRole("button", { name: "Start session" }).first().click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]+$/);
  const sessionUrl = page.url();

  const input = page.getByLabel("Your response");
  const coreQuestion = "Why does 1/2 equal 2/4?";
  await input.fill(coreQuestion);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("What do you already know about this topic?")).toBeVisible();

  await input.fill("Both numerator and denominator are multiplied by 2.");
  await page.getByRole("button", { name: "Send" }).click();
  await page.waitForTimeout(300);

  await page.getByRole("button", { name: "End session" }).first().click();
  const confirmDialog = page.getByRole("alertdialog", { name: "End this session?" });
  if (await confirmDialog.isVisible().catch(() => false)) {
    await confirmDialog.getByRole("button", { name: "End session" }).click();
  }
  await expect(page.getByRole("dialog", { name: "Session summary" })).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();

  await page.goto("/sessions");
  await expect(page.getByRole("heading", { name: "Your sessions" })).toBeVisible();
  const row = page.getByRole("link", { name: /Open/ }).first();
  await expect(row).toBeVisible();
  await row.click();

  await expect(page).toHaveURL(sessionUrl);
  await expect(page.getByRole("heading", { name: coreQuestion })).toBeVisible();
  await expect(page.getByRole("button", { name: "View summary" })).toBeVisible();

  await page.goto("/progress");
  await expect(page.getByRole("heading", { name: "Progress" })).toBeVisible();
  await expect(page.getByText("Sessions started")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Mastery by subject" })).toBeVisible();
  await expect(page.locator(".progress-session-count strong")).not.toHaveText("0");
});

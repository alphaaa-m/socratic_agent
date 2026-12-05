import { expect, test } from "@playwright/test";

import { registerAndLogin } from "./helpers";

test("Flow 2: complete tutoring loop with hint, resolution, and summary", async ({ page }) => {
  await registerAndLogin(page, "Flow Two Student");

  await page.goto("/subjects");
  await expect(page.getByRole("heading", { name: "What would you like to explore?" })).toBeVisible();
  await page.getByRole("button", { name: "Start session" }).first().click();

  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]+$/);

  const input = page.getByLabel("Your response");
  await input.fill("How do I add 1/2 and 1/3?");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(page.getByText("What do you already know about this topic?")).toBeVisible();

  await page.getByRole("button", { name: "💡 Get a hint" }).click();
  await expect(page.getByRole("article", { name: "Hint message" })).toBeVisible();

  for (let attempt = 1; attempt <= 3; attempt += 1) {
    const resolvedBanner = page.getByText("You reached the answer");
    if (await resolvedBanner.isVisible().catch(() => false)) {
      break;
    }
    await input.fill(`Attempt ${attempt}: convert to common denominator 6 to get 5/6.`);
    await page.getByRole("button", { name: "Send" }).click();
    await page.waitForTimeout(300);
  }

  await expect(page.getByText("You reached the answer")).toBeVisible();
  await page.getByRole("button", { name: "End session and view summary" }).click();

  const dialog = page.getByRole("dialog", { name: "Session summary" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Key concepts" })).toBeVisible();
});

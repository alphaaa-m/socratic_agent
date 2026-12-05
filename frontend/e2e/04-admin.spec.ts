import { expect, test } from "@playwright/test";

import { login } from "./helpers";

const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL ?? "e2e-admin@example.com";
const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? "E2eAdminPass123";

test("Flow 4: admin creates a subject, uploads a document, tests retrieval, and deletes it", async ({ page }) => {
  await login(page, ADMIN_EMAIL, ADMIN_PASSWORD);

  const unique = `${Date.now()}-${Math.floor(Math.random() * 10000)}`;
  const subjectName = `E2E Physics ${unique}`;
  const docTitle = `Newton Notes ${unique}`;

  await page.goto("/admin/subjects");
  await expect(page.getByRole("heading", { name: "Subjects" })).toBeVisible();
  await page.getByLabel("Subject name").fill(subjectName);
  await page.getByLabel("Description").fill("Newtonian mechanics notes for E2E.");
  await page.getByRole("button", { name: "Add subject" }).click();

  await expect(page.getByRole("cell", { name: subjectName })).toBeVisible();

  await page.goto("/admin/documents");
  await expect(page.getByRole("heading", { name: "Knowledge Documents" })).toBeVisible();

  await page.getByLabel("Subject").selectOption({ label: subjectName });
  await page.getByLabel("Title").fill(docTitle);
  await page.getByLabel(/File/).setInputFiles({
    name: `newton-${unique}.txt`,
    mimeType: "text/plain",
    buffer: Buffer.from(
      "Newton's second law states that net force equals mass times acceleration, F = ma. " +
        "Greater mass requires greater force for the same acceleration.",
    ),
  });
  await page.getByRole("button", { name: "Upload" }).click();

  await expect(page.getByText("Document uploaded successfully.")).toBeVisible();

  const row = page.locator("tr", { hasText: docTitle });
  await expect(row).toBeVisible();
  await expect(row.getByLabel("Status: indexed")).toBeVisible({ timeout: 30_000 });

  await page.getByRole("button", { name: "Retrieval Tester" }).click();
  const dialog = page.getByRole("dialog", { name: "Retrieval Tester" });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel("Subject").selectOption({ label: subjectName });
  await dialog.getByLabel("Query").fill("Newton second law force mass acceleration");
  await dialog.getByRole("button", { name: "Search" }).click();
  await expect(dialog.getByText(/Newton's second law/)).toBeVisible({ timeout: 20_000 });
  await dialog.getByRole("button", { name: "Close retrieval tester" }).click();

  await row.getByRole("button", { name: "Delete" }).click();
  await row.getByRole("button", { name: "Confirm Delete" }).click();
  await expect(row).toHaveCount(0);
});

import { expect, test } from "@playwright/test";

import { registerAndLogin } from "./helpers";

test("Flow 5: student cannot access /admin/* or another student's session", async ({ browser }) => {
  const contextA = await browser.newContext();
  const pageA = await contextA.newPage();
  await registerAndLogin(pageA, "Student Alpha");

  await pageA.goto("/subjects");
  await pageA.getByRole("button", { name: "Start session" }).first().click();
  await expect(pageA).toHaveURL(/\/sessions\/[0-9a-f-]+$/);
  const sessionUrl = pageA.url();
  const sessionId = sessionUrl.split("/").pop()!;

  for (const adminPath of ["/admin/users", "/admin/subjects", "/admin/documents"]) {
    await pageA.goto(adminPath);
    await expect(pageA.getByRole("heading", { name: "Administrator access required" })).toBeVisible();
  }

  const adminApiResp = await pageA.request.get("/api/proxy/documents");
  expect(adminApiResp.status()).toBe(403);

  const contextB = await browser.newContext();
  const pageB = await contextB.newPage();
  await registerAndLogin(pageB, "Student Beta");

  const otherSessionApiResp = await pageB.request.get(`/api/proxy/sessions/${sessionId}`);
  expect(otherSessionApiResp.status()).toBe(404);

  await pageB.goto(`/sessions/${sessionId}`);
  await expect(pageB.getByRole("heading", { name: "Session unavailable" })).toBeVisible();

  await contextA.close();
  await contextB.close();
});

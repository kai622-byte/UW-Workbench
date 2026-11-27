import { expect, test } from "@playwright/test";

import type { SubmissionPage } from "../src/lib/api/submission";
import { signIn } from "../e2e/helpers";

test("the recorded opening sets the score and the figures apart and leaves the date plain", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const token = await page.evaluate(() => localStorage.getItem("uw.session.token"));
  const response = await page.request.get("/api/submissions?q=SUB-2026-00002&underwriter=anyone", {
    headers: { "X-Workbench-Session": token! },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  const { items } = await response.json() as SubmissionPage;
  expect(items, "Emberton Climate Services in the book seeded as of 2026-11-16").toHaveLength(1);
  const file = items[0]!;
  expect(file.insured.legal_name).toBe("Emberton Climate Services LLC");
  await page.goto(`/submissions/${file.id}`);
  const opening = page.getByRole("region", { name: "Written by AI" }).locator("ul").first();
  await expect(opening).toContainText("effective 1 January 2027");
  await expect(opening.locator(".type-figure")).toHaveText(["50", "2", "$8,400", "2", "$6,300"]);
});

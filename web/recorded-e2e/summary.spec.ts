import { expect, test } from "@playwright/test";

import type { SubmissionPage } from "../src/lib/api/submission";
import { fileStage, openTopic, signIn } from "../e2e/helpers";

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
  await expect(opening.locator(".type-figure")).toHaveText(["50", "2", "2", "$6,300", "$8,400"]);
});

test("a confirmed value the summary cites does not cost the hand-off its first click", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const token = await page.evaluate(() => localStorage.getItem("uw.session.token"));
  const response = await page.request.get("/api/submissions?q=SUB-2026-00002&underwriter=anyone", {
    headers: { "X-Workbench-Session": token! },
  });
  const file = (await response.json() as SubmissionPage).items[0]!;
  await page.goto(`/submissions/${file.id}/review`);
  await page.getByRole("button", { name: /^SIC code .*not yet confirmed/ }).click();
  await page.getByRole("button", { name: "Confirm", exact: true }).click();
  await expect(page.getByRole("button", { name: /^SIC code .*Confirmed by a person/ })).toBeVisible();
  await page.getByRole("link", { name: file.reference }).click();
  await expect(page.getByText(/A value it cites has changed since it was written/)).toBeVisible();
  await openTopic(page, "Endorsements");
  await page.getByRole("button", { name: "Hand off ready for rating" }).click();
  await expect(fileStage(page, "Ready for rating")).toBeVisible();
});

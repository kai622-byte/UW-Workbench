import { expect, test } from "@playwright/test";

import { assignTo, everyonesQueue, fileId, signIn } from "./helpers";

/*
 * Triage on the seeded book (lane m2c-triage): the seed's triage step scored every
 * cleared submission. "To work" is ranked by priority with the score and tier on each
 * row and its reasons on hover; a submission's Triage topic explains the score in two
 * parts; a person declines one whose decline is suggested, with a reason.
 */

test("To work is ranked by score, with the reasons on hover", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=to_work"));
  const table = page.getByRole("table", { name: "Work queue: To work" });
  await expect(table).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Score" })).toHaveAttribute("aria-sort", "descending");

  // Scored rows first, highest first; then "Needs information"; then "Decline suggested".
  // The score itself (its reasons follow it, for screen readers).
  const firstCells = table.locator("tbody tr td:first-child > span:first-child");
  await expect(firstCells.first()).toHaveText(/^\d+$/);
  const texts = await firstCells.allTextContents();
  const numbers = texts.filter((t) => /^\d+$/.test(t)).map(Number);
  expect(numbers).toEqual([...numbers].sort((a, b) => b - a));
  const states = texts.map((t) => (/^\d+$/.test(t) ? 0 : t.includes("Needs information") ? 1 : 2));
  expect(states).toEqual([...states].sort((a, b) => a - b));

  await firstCells.first().hover();
  const tooltip = page.getByRole("tooltip");
  await expect(tooltip).toContainText("Appetite and book fit");
  await expect(tooltip).toContainText("Likelihood to bind");
});

test("a submission's Triage topic explains its score in two parts", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=to_work"));
  const row = page.getByRole("row").nth(1);
  await row.getByRole("link").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("region", { name: "Overview" }).getByText("Appetite and book fit")).toBeVisible();

  await page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: "Triage" }).click();
  const topic = page.getByRole("region", { name: "Triage" });
  await expect(topic.getByText(/scored under appetite guide v\d+ and score settings v\d+/)).toBeVisible();
  await expect(topic.getByRole("heading", { name: "Appetite and book fit" })).toBeVisible();
  await expect(topic.getByRole("heading", { name: "Likelihood to bind" })).toBeVisible();
  await expect(topic.getByText(/Appetite fit/).first()).toBeVisible();
  await topic.getByText(/How the score is worked out/).click();
  await expect(topic.getByText(/weighted average of three factors/)).toBeVisible();
});

test("a person declines a submission whose decline is suggested, with a reason", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=to_work&score_state=decline_suggested"));
  const row = page.getByRole("row").filter({ hasText: "Decline suggested" }).first();
  await expect(row).toBeVisible();
  await row.getByRole("link").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await assignTo(page, fileId(page), "Priya Venkataraman");
  await page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: "Triage" }).click();

  const topic = page.getByRole("region", { name: "Triage" });
  await expect(topic.getByText("Decline suggested").first()).toBeVisible();
  await topic.getByRole("button", { name: "Decline…" }).click();
  const confirm = topic.getByRole("button", { name: "Decline", exact: true });
  await expect(confirm).toBeDisabled();
  await topic.getByPlaceholder("Why, for the log").fill("Every requested line is outside our appetite");
  await confirm.click();
  await expect(page.locator("header").getByText("Declined", { exact: true })).toBeVisible();

  await page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: "Activity" }).click();
  await expect(page.getByText(/Every requested line is outside our appetite/)).toBeVisible();
});

import { expect, test } from "@playwright/test";

import { assignTo, everyonesQueue, fileId, openTopic, signIn } from "./helpers";

/*
 * Triage on the seeded book: the seed's triage step scored every
 * cleared submission. "To work" is ranked by priority (the tier, then the score) with the
 * tier, the score and the likelihood to bind on each row and its reasons on hover; a
 * submission's Triage topic shows the three readings apart; a person declines one whose
 * decline is suggested, with a reason.
 */

const TIER_ORDER = ["Preferred", "Considered", "N/A", "Undesirable", "Unknown"];

test("To work is ranked by tier, then score, with the reasons on hover", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=to_work"));
  const table = page.getByRole("table", { name: "Work queue: To work" });
  await expect(table).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Score" })).toHaveAttribute("aria-sort", "descending");

  // Scored rows first, by tier and, within a tier, highest score first; then "Needs
  // information"; then "Decline suggested". The score itself (its reasons follow it, for
  // screen readers), and the submission's tier in the next column.
  const firstCells = table.locator("tbody tr td:first-child > span:first-child");
  await expect(firstCells.first()).toHaveText(/^\d+$/);
  const texts = await firstCells.allTextContents();
  const tiers = await table.locator("tbody tr td:nth-child(2)").allTextContents();
  const states = texts.map((t) => (/^\d+$/.test(t) ? 0 : t.includes("Needs information") ? 1 : 2));
  expect(states).toEqual([...states].sort((a, b) => a - b));
  const scored = texts
    .map((t, i) => ({ score: Number(t), tier: TIER_ORDER.indexOf(tiers[i] ?? "") }))
    .filter((_, i) => states[i] === 0);
  const ranked = [...scored].sort((a, b) => a.tier - b.tier || b.score - a.score);
  expect(scored).toEqual(ranked);

  await firstCells.first().hover();
  const tooltip = page.getByRole("tooltip");
  await expect(tooltip).toContainText("Likelihood to bind");
});

test("a submission's Triage topic shows the three readings apart", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=to_work"));
  const row = page.getByRole("row").nth(1);
  await row.getByRole("link").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("region", { name: "Overview" }).getByText(/^Likelihood to bind/).first()).toBeVisible();

  await page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: "Triage" }).click();
  const topic = page.getByRole("region", { name: "Triage" });
  await topic.getByText("Versions and assignment").click();
  await expect(topic.getByText(/scored under appetite guide v\d+ and score settings v\d+/)).toBeVisible();
  await topic.getByRole("heading", { name: "How the tier was worked out" }).click();
  await expect(topic.getByRole("table", { name: "Each line's tier" })).toBeVisible();
  await topic.getByRole("heading", { name: "How the score was worked out" }).click();
  await topic.getByRole("heading", { name: "How the likelihood to bind was worked out" }).click();
  await expect(topic.getByRole("table", { name: "The score's components" })).toContainText("Flag score");
  await expect(topic.getByText(/Three readings are worked out apart/)).toBeVisible();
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

  await openTopic(page, "Activity");
  await expect(page.getByRole("region", { name: "Activity" }).getByText(/Every requested line is outside our appetite/)).toBeVisible();
});

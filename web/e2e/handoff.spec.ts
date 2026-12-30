import { expect, test } from "@playwright/test";

import { assignTo, fileInReview, fileStage, signIn, topic } from "./helpers";

/*
 * The hand-off, on a file of the test's own: the seed's hand-off step approved the
 * endorsement rules, and a file moved on to review gets its recommendations. An
 * underwriter removes one and adds another, each with a reason, hands the submission
 * off ready for rating, then records it quoted and bound with the premium as reported.
 */

test("adjust the endorsements, hand off, record quoted then bound", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  // Its own file: handing one off takes it from every test that looks for a file in review.
  // Two lines with different endorsements: what is added to the first is looked up there alone.
  const id = await fileInReview(page, "property");
  await page.goto(`/submissions/${id}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await assignTo(page, id, "Priya Venkataraman");

  await topic(page, "Endorsements, hand-off").click();
  const panel = page.getByRole("region", { name: "Endorsements, hand-off" });
  await expect(panel.getByText(/Recommended under endorsement rules v\d+/)).toBeVisible();
  const line = panel.getByRole("group").first();
  await expect(line.getByText("Recommended").first()).toBeVisible();
  await line.getByText("Why this endorsement?").first().click();
  await expect(line.getByText(/^On .+: recommend Endorsement \d+/).first()).toBeVisible();

  // Remove the first recommendation, with a reason.
  await line.getByRole("button", { name: "Remove…" }).first().click();
  await line.getByPlaceholder("Why, for the log").fill("Covered by the insured's current programme");
  await line.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(line.getByText(/Removed by Priya .*: Covered by the insured's current programme/)).toBeVisible();

  // Add another, with a reason.
  await line.getByRole("button", { name: "Add an endorsement…" }).click();
  const choice = line.getByRole("combobox", { name: "Endorsement" });
  const value = await choice.locator("option").nth(1).getAttribute("value");
  await choice.selectOption(value!);
  await line.getByPlaceholder("Why, for the log").fill("The broker asked for it");
  await line.getByRole("button", { name: "Add", exact: true }).click();
  await expect(line.getByText(/Added by Priya .*: The broker asked for it/)).toBeVisible();

  // Hand off: ready for rating, and the topic says who and when.
  await panel.getByRole("button", { name: "Hand off ready for rating" }).click();
  await expect(fileStage(page, "Ready for rating")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Ready for rating" })).toBeVisible();
  await page.goto(`/submissions/${id}?topic=endorsements`);
  await expect(panel.getByText(/Handed off ready for rating by Priya/)).toBeVisible();

  // Quoted, with the premium as reported; then bound.
  await topic(page, "Outcomes").click();
  const outcomes = page.getByRole("region", { name: "Outcomes" });
  const form = outcomes.getByRole("form", { name: "Record an outcome" });
  await form.getByRole("combobox", { name: "Outcome" }).selectOption("quoted");
  await form.getByRole("textbox", { name: "Premium as reported" }).fill("18450.00");
  await form.getByRole("button", { name: "Record quoted" }).click();
  await expect(outcomes.locator("[data-outcome]").getByText("$18,450.00")).toBeVisible();

  await form.getByRole("combobox", { name: "Outcome" }).selectOption("bound");
  await form.getByRole("textbox", { name: "Premium as reported" }).fill("42375.50");
  await form.getByRole("button", { name: "Record bound" }).click();
  await expect(outcomes.locator("[data-outcome]").getByText("$42,375.50")).toBeVisible();
  await expect(outcomes.getByRole("form", { name: "Record an outcome" })).toHaveCount(0);
  await expect(page.getByText("Bound").first()).toBeVisible();
});

test("the CUO sees the endorsement rules as a grid of industry type by line", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");
  await page.goto("/cuo/endorsements");
  const panel = page.getByRole("region", { name: "Endorsement rules" });
  await expect(panel.getByText("Endorsement rules v1")).toBeVisible();
  const grid = panel.getByRole("table", { name: "Endorsements by industry type and line" });
  await expect(grid.getByRole("row")).toHaveCount(16);
  await expect(grid.getByRole("columnheader", { name: "General liability" })).toBeVisible();
});

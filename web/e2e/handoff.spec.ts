import { expect, test, type Page } from "@playwright/test";

import { assignTo, everyonesQueue, fileId, fileStage, plantedClaimFile, signIn, topic } from "./helpers";

/*
 * The hand-off on the seeded book: the seed's hand-off step approved
 * the endorsement rules and recommended endorsements on every submission in review. An
 * underwriter removes one and adds another, each with a reason, hands the submission
 * off ready for rating, then records it quoted and bound with the premium as reported.
 */

/**
 * A submission in review of this test's own. The clearance test resolves the flag waiting
 * on a person, which blocks the other submission it names, one in review: so skip every
 * submission a waiting flag names. Take the last that is left, as the other tests that
 * open a submission in review take the first.
 */
async function openOwnInReview(page: Page) {
  await page.goto("/clearance");
  const waiting = page.getByRole("button", { name: /^Waiting on a person \d+$/ });
  await expect(waiting).toBeVisible();
  const flags = Number((await waiting.textContent())!.match(/\d+/)![0]);
  const flagged = page.getByRole("table", { name: /^Clearance/ }).locator("tbody a[href^='/submissions/']");
  if (flags > 0) await expect(flagged.first()).toBeVisible();
  const named = new Set(await flagged.evaluateAll((links) => links.map((a) => a.getAttribute("href")?.split("?")[0] ?? null)));
  // A related file may be named in the flag without a link in the visible columns.
  const holds = await page.evaluate(async () => {
    const headers = { "X-Workbench-Session": localStorage.getItem("uw.session.token") ?? "" };
    const response = await fetch("/api/clearance?tab=waiting&page_size=200", { headers });
    if (!response.ok) throw new Error("Cannot check the files on both sides of clearance");
    const queue = await response.json() as {
      items: { submission: { id: string }; item: { other: { id: string } | null } | null }[];
    };
    return queue.items.flatMap(row => [row.submission.id, row.item?.other?.id]);
  });
  for (const id of holds) if (id) named.add(`/submissions/${id}`);
  // A possible sanctions match holds the hand-off: skip those files too.
  await page.goto("/clearance?tab=sanctions");
  const sanctions = page.getByRole("button", { name: /^OFAC \d+$/ });
  await expect(sanctions).toBeVisible();
  if (Number((await sanctions.textContent())!.match(/\d+/)![0]) > 0) {
    const held = page.getByRole("table", { name: /^Clearance/ }).locator("tbody a[href^='/submissions/']");
    await expect(held.first()).toBeVisible();
    for (const href of await held.evaluateAll((links) => links.map((a) => a.getAttribute("href")))) {
      named.add(href ? (href.split("?")[0] ?? null) : null);
    }
  }

  await page.goto(everyonesQueue("tab=in_review"));
  const rows = page.getByRole("table", { name: /Work queue/ }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  // Not the planted claim's file: the playbook test reads it.
  named.add(`/submissions/${(await plantedClaimFile(page)).id}`);
  const hrefs = await rows.evaluateAll((trs) =>
    trs.map((tr) => tr.querySelector("a[href^='/submissions/']")?.getAttribute("href") ?? null),
  );
  const own = hrefs.filter((href) => href && !named.has(href) && !named.has(href.split("?")[0] ?? null)).at(-1);
  expect(own, "a submission in review that no clearance flag names").toBeTruthy();
  await page.goto(own!);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

test("adjust the endorsements, hand off, record quoted then bound", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openOwnInReview(page);
  await assignTo(page, fileId(page), "Priya Venkataraman");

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
  await expect(panel.getByText(/Handed off ready for rating by Priya/)).toBeVisible();
  await expect(fileStage(page, "Ready for rating")).toBeVisible();

  // Quoted, with the premium as reported; then bound.
  await topic(page, "Outcomes").click();
  const outcomes = page.getByRole("region", { name: "Outcomes" });
  const form = outcomes.getByRole("form", { name: "Record an outcome" });
  await form.getByRole("combobox", { name: "Outcome" }).selectOption("quoted");
  await form.getByRole("textbox", { name: "Premium as reported" }).fill("18450.00");
  await form.getByRole("button", { name: "Record quoted" }).click();
  await expect(outcomes.getByText("$18,450.00")).toBeVisible();

  await form.getByRole("combobox", { name: "Outcome" }).selectOption("bound");
  await form.getByRole("textbox", { name: "Premium as reported" }).fill("42375.50");
  await form.getByRole("button", { name: "Record bound" }).click();
  await expect(outcomes.getByText("$42,375.50")).toBeVisible();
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

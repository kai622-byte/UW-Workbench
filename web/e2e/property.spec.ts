import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

import { everyonesQueue, fileId, openPart, partTab, sessionOf, signIn } from "./helpers";

/*
 * Property on the seeded book: the seed's property step fetched the
 * hazard and crime grades for each property submission in review. Such a submission
 * shows its insured values, how its buildings spread, its premises with their buildings,
 * and the grades, labelled synthetic, each a part of Property exposures chosen by its tab.
 * A submission with no property line shows the parts that need one greyed. Runs on the
 * twin with no model key.
 *
 * The depth pass: a premises added by hand, removed with a reason
 * (struck through, out of every count) and restored; and a rule on a premises' grade,
 * written in the configuration owner's view and approved, firing on the premises with
 * that grade after a re-score.
 */

const RULES_FILE = fileURLToPath(new URL("../../synth/uw_synth/inputs/appetite-rules.xlsx", import.meta.url));

/**
 * Open the first submission in review whose lines do (or do not) include property;
 * `filter` narrows the queue first (`&line=general_liability`).
 */
async function openInReview(page: Page, property: boolean, filter = "") {
  await page.goto(everyonesQueue(`tab=in_review${filter}`));
  const rows = page.getByRole("table", { name: /Work queue/ }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  // The Lines cell shows each line's code; its hover text names every line in full.
  const lines = page.locator('[title*="Property"]');
  const wanted = property ? rows.filter({ has: lines }) : rows.filter({ hasNot: lines });
  await expect(wanted.first()).toBeVisible();
  await wanted.first().getByRole("link").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

const topic = (page: Page, name: string) =>
  page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name, exact: true });

test("the four parts of Property exposures on a seeded property submission in review", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, true);

  // The overview carries the total insured value and the grades.
  const overview = page.getByRole("region", { name: "Overview" });
  await expect(overview.getByRole("heading", { name: "Insured values" })).toBeVisible();
  await expect(page.getByText(/premises, \d+ buildings?/).first()).toBeVisible();

  const values = await openPart(page, "Insured values");
  await expect(page).toHaveURL(/topic=insured_values/);
  await expect(values.getByText("Average per building")).toBeVisible();
  await expect(values.getByRole("figure", { name: "Total insured value by premises" })).toBeVisible();
  await values.getByRole("combobox", { name: "Measure" }).selectOption("contents");
  await expect(values.getByRole("figure", { name: "Contents by premises" })).toBeVisible();
  // The property card that was under Exposure: the largest premises and the earlier years.
  const largest = values.locator("section", { has: page.getByRole("heading", { name: "Largest premises and earlier years" }) });
  await expect(largest.getByText("Premises and buildings are added, corrected and removed under Premises.")).toBeVisible();

  await partTab(page, "Construction and protection").click();
  const built = page.getByRole("tabpanel", { name: "Construction and protection" });
  await expect(built.getByRole("figure", { name: "Buildings by construction" })).toBeVisible();
  await expect(built.getByRole("figure", { name: "Buildings by sprinklered" })).toBeVisible();
  await expect(built.getByText("Year built")).toBeVisible();

  await partTab(page, "Premises").click();
  const premises = page.getByRole("tabpanel", { name: "Premises" });
  const rows = premises.getByRole("table", { name: "Premises" }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  await rows.first().getByRole("button").first().click();
  await expect(premises.getByRole("region", { name: "Building 1" })).toBeVisible();
  await expect(premises.getByRole("region", { name: "Building 1" }).getByText("Building value")).toBeVisible();
  // A filter that matches nothing says so.
  await premises.getByRole("combobox", { name: "Sprinklered" }).selectOption("partly");
  await expect(premises.getByText(/No premises match these filters|of \d+ premises/).first()).toBeVisible();
  await premises.getByRole("button", { name: "Clear filters" }).click();

  await partTab(page, "Hazard and crime grades").click();
  const grades = page.getByRole("tabpanel", { name: "Hazard and crime grades" });
  await expect(grades.getByText("Synthetic", { exact: true })).toBeVisible();
  await expect(grades.getByText(/^Fetched /)).toBeVisible();
  await expect(grades.getByRole("region", { name: "Hazards" }).getByText("Storm surge")).toBeVisible();
  await expect(grades.getByRole("region", { name: "Crime" }).getByText("Burglary")).toBeVisible();
  await grades.getByRole("button", { name: "Refresh" }).click();
  await expect(grades.getByText(/fetched \d+ times/)).toBeVisible();
});

test("a premises' link to the review screen opens at its buildings' values", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, true);
  const premises = await openPart(page, "Premises");
  const rows = premises.getByRole("table", { name: "Premises" }).locator("tbody tr");
  await rows.first().getByRole("button").first().click();
  await premises.getByRole("link", { name: "Open the review screen" }).first().click();
  await expect(page).toHaveURL(/\/review\?subjects=/);
  // The premises' groups are marked, and the list has opened at the first of them.
  const marked = page
    .getByRole("region", { name: "Extracted values" })
    .locator('h2[aria-current="true"]');
  await expect(marked.first()).toHaveText(/building 1$/);
  await expect(marked.first()).toBeInViewport();
});

test("general liability without property shows the parts that need property greyed", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  // Premises stays open on general liability, to add the first one (depth contract 4.4).
  await openInReview(page, false, "&line=general_liability");
  await topic(page, "Property exposures").click();
  await expect(partTab(page, "Premises")).toHaveAttribute("aria-selected", "true");
  await expect(partTab(page, "Insured values")).toBeDisabled();
  await expect(partTab(page, "Construction and protection")).toBeDisabled();
  // Hazard and crime grades stay open on a general liability submission with premises: a
  // rule on a premises may be about general liability (depth contract 4.4).
});

test("a file with no part of Property exposures has the name greyed in the list", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const headers = await sessionOf(page, "Priya Venkataraman");
  const list = await page.request.get("/api/submissions?underwriter=anyone&open=true&page_size=200", { headers });
  expect(list.ok(), await list.text()).toBeTruthy();
  const { items } = (await list.json()) as { items: { id: string; lines: string[] }[] };
  // Neither property nor general liability asked for, and no premises held.
  let found: string | null = null;
  for (const item of items.filter((x) => !x.lines.includes("property") && !x.lines.includes("general_liability"))) {
    const file = (await (await page.request.get(`/api/submissions/${item.id}`, { headers })).json()) as { locations: unknown[] };
    if (file.locations.length === 0) {
      found = item.id;
      break;
    }
  }
  expect(found, "a seeded file with no property, no general liability and no premises").toBeTruthy();
  await page.goto(`/submissions/${found}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(topic(page, "Property exposures")).toBeDisabled();
});

test("a premises added by hand, removed with a reason and restored", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, true);
  const premises = await openPart(page, "Premises");
  const table = premises.getByRole("table", { name: "Premises" });
  await expect(table.locator("tbody tr").first()).toBeVisible();
  // A city of its own, so a retry or an earlier run does not find another's row, and the
  // table can be narrowed to it however many premises earlier runs have added.
  const city = `Testville ${Date.now() % 100000}`;

  await premises.getByRole("button", { name: "Add a premises" }).click();
  const form = page.getByRole("form", { name: "Add a premises" });
  await form.getByLabel("Street").fill("9 Test Wharf");
  await form.getByLabel("City").fill(city);
  await form.getByLabel("State").fill("GA");
  await form.getByLabel("ZIP code").fill("31401");
  await form.getByRole("button", { name: "Add premises" }).click();
  await expect(form).toHaveCount(0);
  await premises.getByRole("combobox", { name: "City" }).selectOption(city);
  const row = table.locator("tbody tr").filter({ hasText: city });
  await expect(row).toBeVisible();
  await expect(table.locator("tbody tr")).toHaveCount(1);

  // Removed with a reason: it stays, struck through, and the count says so.
  await row.getByRole("button").first().click();
  await page.getByRole("button", { name: "Remove this premises…" }).click();
  const remove = page.getByRole("form", { name: /^Remove premises/ });
  await expect(remove.getByRole("button", { name: "Remove" })).toBeDisabled();
  await remove.getByLabel("Reason for the removal").fill("Entered twice");
  await remove.getByRole("button", { name: "Remove" }).click();
  await expect(row).toHaveClass(/line-through/);
  await expect(row).toContainText("Entered twice");
  await expect(premises.getByText(/removed, struck through, counted in no total/)).toBeVisible();

  await row.getByRole("button", { name: /^Restore premises/ }).click();
  await expect(row).not.toHaveClass(/line-through/);
});

test("a rule on a premises' grade fires on the premises with that grade", async ({ page }) => {
  // A submission in review with property, and a hazard graded high somewhere on it: the
  // seed fetched its grades.
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, true);
  const id = fileId(page);
  const token = await page.evaluate(() => localStorage.getItem("uw.session.token"));
  const grades = (await (
    await page.request.get(`/api/submissions/${id}/property/grades`, { headers: { "X-Workbench-Session": token ?? "" } })
  ).json()) as {
    cards: { subject: string; highest: string | null }[];
    by_premises: { number: number; grades: Record<string, string> }[];
  };
  const card = grades.cards.find((c) => c.highest === "high" || c.highest === "very_high") ?? grades.cards[0]!;
  const level = card.highest === "very_high" ? "Very high" : card.highest === "high" ? "High" : null;
  const subject = card.subject.replace("_", " ");
  // The premises the rule should fire on: high or very high, or any grade when none is.
  const firing = grades.by_premises
    .filter((p) => (level ? ["high", "very_high"].includes(p.grades[card.subject] ?? "") : card.subject in p.grades))
    .map((p) => p.number)
    .sort((a, b) => a - b);
  expect(firing.length, "the seed graded a premises").toBeGreaterThan(0);
  const name = `Graded ${Date.now() % 100000}`;

  // The configuration owner writes the rule in a draft and submits it.
  await signIn(page, "Margarethe Oyelaran", { signOutFirst: true });
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: / view$/ }).click();
  const loaded = page.waitForResponse((r) => r.url().endsWith("/api/config/versions/load") && r.request().method() === "POST");
  await page.getByLabel("Rules file").setInputFiles(RULES_FILE);
  expect((await loaded).status()).toBe(201);
  // The new draft is shown before its name is read.
  await expect(page.getByText(/^90 rules · undecided 90/)).toBeVisible();
  const version = (await page.getByText(/^Appetite rules v\d+$/).first().textContent()) ?? "";
  await page.getByRole("button", { name: "Add a rule" }).click();
  const form = page.getByRole("form", { name: "Add a rule" });
  await form.getByLabel("Name").fill(name);
  await form.getByLabel("Applies to").selectOption("location");
  await form.getByLabel("Field 1").selectOption(`grade_${card.subject}`);
  await form.getByLabel("Comparison 1").selectOption("is_one_of");
  const values = form.getByRole("group", { name: "Value 1" });
  for (const word of level ? ["high", "very high"] : ["very low", "low", "moderate", "high", "very high"])
    await values.getByLabel(word, { exact: true }).check();
  await form.getByLabel("Then").selectOption("consider");
  await form.getByLabel("Message").fill(`A premises graded for ${subject}, ${name}`);
  await form.getByRole("button", { name: "Add the rule" }).click();
  // Confirm only once the added rule is in the draft, or it stays undecided.
  await expect(page.getByText(/^91 rules · undecided 91/)).toBeVisible();
  await page.getByRole("button", { name: "Confirm all undecided" }).click();
  await expect(page.getByText(/^91 rules · undecided 0/)).toBeVisible();
  await page.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText("Waiting for approval", { exact: true })).toBeVisible();

  // The approver approves it.
  await signIn(page, "Silas Thorvaldsen", { signOutFirst: true });
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Approvals/ }).click();
  const waiting = page.getByRole("listitem").filter({ hasText: version });
  await waiting.getByRole("button", { name: "Approve" }).click();
  await expect(waiting).toHaveCount(0);

  // Re-scored against the approved version, the rule fires on the premises and names it.
  await signIn(page, "Constance Achterberg", { signOutFirst: true });
  await page.goto(`/submissions/${id}?topic=triage`);
  await page.getByRole("button", { name: /^Re-score/ }).first().click();
  // The message is this run's own, so it shows only once the re-score has finished.
  await expect(page.getByText(`A premises graded for ${subject}, ${name}`).first()).toBeVisible();
  // The grades name the premises it fired on, with the grade.
  await page.goto(`/submissions/${id}?topic=grades`);
  await expect(partTab(page, "Hazard and crime grades")).toHaveAttribute("aria-selected", "true");
  const fired = page.getByRole("list", { name: "Rules on these grades" }).getByRole("listitem").filter({ hasText: name });
  await expect(fired).toContainText("Fired");
  await expect(fired).toContainText(`when the ${subject} grade is one of`);
  await expect(fired).toContainText(new RegExp(`On premises ${firing[0]} \\(`));
  if (level) await expect(fired).toContainText(`${subject} ${level.toLowerCase()}`);
});

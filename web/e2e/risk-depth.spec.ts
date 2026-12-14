import { expect, test, type Page } from "@playwright/test";

import { everyonesQueue, partTab, sessionOf, signIn, topic } from "./helpers";

/*
 * The risk stage's depth on the seeded book: the Casualty exposures topic with a row
 * removed and restored, a named insured added (and removed again), the developed and
 * trended view of the loss runs, and a draft for the broker written and copied. Nothing
 * is sent. Runs on the twin with no model key: nothing here asks a model.
 */

/** The seed puts one in-review file on the waiting tab. It stays out of the
 * concurrent hand-off and delivery tests, which change files on the In review tab. */
async function openInReview(page: Page, topicKey: string, fixture: "waiting" | "liability" = "liability") {
  const queue = fixture === "waiting" ? "tab=waiting" : "tab=in_review&line=general_liability";
  await page.goto(everyonesQueue(`${queue}&stage=in_review&sort=reference&order=asc`));
  const rows = page.getByRole("table", { name: /Work queue/ }).locator("tbody tr");
  // Exposure edits use a single-line liability file. The claim test edits a
  // multi-line file, and grade refreshes take place on property files.
  const secondLine = page.getByRole("list", { name: "Lines" }).getByRole("listitem").nth(1);
  const file = (fixture === "waiting" ? rows : rows.filter({ hasNot: secondLine })).first().getByRole("link");
  await expect(file).toBeVisible();
  const href = await file.getAttribute("href");
  // Straight to the topic through the address, as a link to it would.
  await page.goto(`${href?.split("?")[0]}?topic=${topicKey}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

const stamp = () => Date.now().toString(36);

test("the Casualty exposures topic removes a row with a reason and restores it", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  // A property-only file has no exposure rows to remove: take one with general liability.
  await openInReview(page, "liability_classes");
  const region = page.getByRole("region", { name: "Casualty exposures" });
  await expect(region.getByRole("heading", { name: "Exposure summary", exact: true })).toBeVisible();
  await expect(region.getByText(/each measure apart/)).toBeVisible();
  const table = region.getByRole("table", { name: /exposure rows/ }).first();
  // The table's own switch: boxes appear, the ticked rows go with one reason.
  const block = table.locator("xpath=ancestor::div[contains(@class,'space-y-2')][1]");
  await block.getByRole("button", { name: "Remove rows" }).click();
  const row = table.locator("tbody tr").first();
  await row.getByRole("checkbox").check();
  const reason = `Counted twice (browser test ${stamp()})`;
  const form = block.getByRole("form", { name: /Remove or restore/ });
  await form.getByLabel(/Why remove them/).fill(reason);
  await form.getByRole("button", { name: "Remove 1" }).click();
  const removed = table.locator("tbody tr").filter({ hasText: reason });
  await expect(removed.getByText(`Removed: ${reason}`)).toBeVisible();
  // Restore it, so the twin's book is as it was.
  await block.getByRole("button", { name: "Remove rows" }).click();
  await removed.getByRole("checkbox").check();
  await block.getByRole("button", { name: "Restore 1" }).click();
  await expect(table.getByText(`Removed: ${reason}`)).toHaveCount(0);
});

test("Vehicles is a part of Casualty exposures, opened by the old address and by the summary", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const headers = await sessionOf(page, "Priya Venkataraman");
  const list = await page.request.get(
    "/api/submissions?open=true&line=commercial_auto&underwriter=anyone&sort=reference&order=asc&page_size=200",
    { headers },
  );
  expect(list.ok(), await list.text()).toBeTruthy();
  const { items } = (await list.json()) as { items: { id: string }[] };
  let found: string | null = null;
  for (const item of items) {
    const file = (await (await page.request.get(`/api/submissions/${item.id}`, { headers })).json()) as {
      vehicle_groups: unknown[];
    };
    if (file.vehicle_groups.length > 0) {
      found = item.id;
      break;
    }
  }
  expect(found, "an open seeded file asking for commercial auto, with a vehicle group").toBeTruthy();

  // The address that named the old Vehicles topic opens the part.
  await page.goto(`/submissions/${found}?topic=vehicles`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const of = "Casualty exposures";
  await expect(partTab(page, "Vehicles", of)).toHaveAttribute("aria-selected", "true");
  await expect(topic(page, of)).toHaveAttribute("aria-current", "location");
  await expect(topic(page, "Vehicles")).toHaveCount(0);
  const vehicles = page.getByRole("tabpanel", { name: "Vehicles" });
  await expect(vehicles.getByText(/\d+ vehicles? in \d+ groups?/)).toBeVisible();
  await expect(vehicles.getByRole("heading", { name: "Commercial auto · vehicles" })).toBeVisible();

  await partTab(page, "Exposure by line", of).click();
  await expect(page).toHaveURL(/topic=liability_classes/);
  const byLine = page.getByRole("tabpanel", { name: "Exposure by line" });
  await expect(byLine.getByRole("heading", { name: "Exposure summary", exact: true })).toBeVisible();
  await expect(byLine.getByRole("heading", { name: "Commercial auto · vehicles" })).toHaveCount(0);

  // The summary's power units open Vehicles.
  await byLine.getByRole("link", { name: /power units/ }).click();
  await expect(page).toHaveURL(/topic=vehicles/);
  await expect(partTab(page, "Vehicles", of)).toHaveAttribute("aria-selected", "true");
});

test("a named insured is added under the first named insured, then removed", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, "named_insureds", "waiting");
  const region = page.getByRole("region", { name: "Named insureds" });
  // The first named insured has its own card, first; the others are listed under it.
  await expect(region.getByRole("heading").first()).toHaveText("First named insured");
  await expect(region.getByRole("heading", { name: "Other named insureds" })).toBeVisible();
  await expect(region.getByRole("cell", { name: "first named insured", exact: true })).toHaveCount(0);
  await region.getByRole("button", { name: "Add an organisation" }).click();
  const form = region.getByRole("form", { name: "Add an organisation to cover" });
  const name = `Browsertest Holdings ${stamp()} LLC`;
  await form.getByLabel(/Name/).fill(name);
  await form.getByLabel(/Relation/).selectOption("affiliate");
  await form.getByRole("button", { name: "Add" }).click();
  const added = region.getByRole("row").filter({ hasText: name });
  await expect(added).toBeVisible();
  await expect(added.getByText("affiliate")).toBeVisible();
  // Who gave it: in its row where the rows' sources differ, else once above the table.
  const card = region.locator("section", { has: page.getByRole("heading", { name: "Other named insureds" }) });
  const given = "Given by Priya Venkataraman";
  await expect(added.getByText(given, { exact: true }).or(card.getByText(`Source: ${given}`, { exact: true }))).toBeVisible();
  await region.getByRole("button", { name: "Remove rows" }).click();
  await added.getByRole("checkbox").check();
  const why = region.getByRole("form", { name: /Remove or restore/ });
  await why.getByLabel(/Why remove them/).fill("Added by the browser test");
  await why.getByRole("button", { name: "Remove 1" }).click();
  await expect(added.getByText("Removed: Added by the browser test")).toBeVisible();
});

test("an address naming the old Insured topic opens Named insureds", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, "insured");
  await expect(page.getByRole("region", { name: "Named insureds" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: "Named insureds" })).toHaveAttribute(
    "aria-current",
    "location",
  );
});

test("the loss runs open developed and trended, name their factor table, and show the losses as reported", async ({
  page,
}) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, "loss_runs");
  const region = page.getByRole("region", { name: "Loss runs" });
  await expect(region.getByRole("button", { name: "Developed and trended" })).toHaveAttribute("aria-current", "page");
  const first = region.getByRole("table", { name: /losses by policy year$/ }).first();
  await expect(first.getByRole("columnheader", { name: "Developed and trended loss" })).toBeVisible();
  await expect(first.getByRole("columnheader", { name: "Incurred" })).toHaveCount(0);
  await expect(region.getByText(/factor table \d+/)).toBeVisible();
  await expect(region.getByText(/never a premium/)).toBeVisible();
  await region.getByRole("button", { name: "As reported: undeveloped, untrended" }).click();
  await expect(page).toHaveURL(/view=reported/);
  await expect(first.getByRole("columnheader", { name: "Incurred" })).toBeVisible();
  await expect(first.getByRole("columnheader", { name: "Developed and trended loss" })).toHaveCount(0);
});

test("as reported, a line's five-year total gives its years' exposure added up and the newest year's loss evaluation date", async ({
  page,
}) => {
  await signIn(page, "Priya Venkataraman");
  // Which file has a line with every year's exposure depends on the day the book was seeded.
  const headers = await sessionOf(page, "Priya Venkataraman");
  const list = await page.request.get("/api/submissions?underwriter=anyone&open=true&sort=reference&order=asc&page_size=200", {
    headers,
  });
  expect(list.ok(), await list.text()).toBeTruthy();
  const { items } = (await list.json()) as { items: { id: string }[] };
  let found: { id: string; line: string } | null = null;
  for (const item of items) {
    const developed = (await (await page.request.get(`/api/submissions/${item.id}/losses/developed`, { headers })).json()) as {
      lines: { line: string; exposure_years_known: number }[];
    };
    const full = developed.lines.find((l) => l.exposure_years_known === 5);
    if (full) {
      found = { id: item.id, line: full.line };
      break;
    }
  }
  if (!found) throw new Error("no open submission has a line with every year's exposure");
  await page.goto(`/submissions/${found.id}?topic=loss_runs`);
  const region = page.getByRole("region", { name: "Loss runs" });
  const name = found.line.replace("_", " ");
  const lineTable = region.getByRole("table", { name: `${name[0]?.toUpperCase()}${name.slice(1)} losses by policy year` });
  const total = lineTable.getByRole("row").filter({ has: page.getByRole("rowheader", { name: "5 years" }) }).getByRole("cell");
  await expect(total.first()).toHaveText("-");
  await expect(total.last()).toHaveText("-");
  await region.getByRole("button", { name: "As reported: undeveloped, untrended" }).click();
  await expect(total.first()).toHaveText(/^\$?[\d,.]+[MB]?$/);
  const newest = lineTable.getByRole("row").nth(1).getByRole("cell").last();
  await expect(total.last()).toHaveText((await newest.textContent()) ?? "");
  await expect(total.last()).not.toHaveText("-");
});

test("a draft for the broker is written from what is missing and copied; nothing is sent", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, "drafts");
  const region = page.getByRole("region", { name: "Drafts for the broker" });
  await expect(region.getByRole("heading", { name: "What is missing" })).toBeVisible();
  const form = region.getByRole("form", { name: "Write a draft" });
  const before = await region.locator("[data-draft]").count();
  await form.getByLabel("Template").selectOption("missing_information");
  await form.getByRole("button", { name: "Write the draft" }).click();
  // The new draft comes first, above any written before it.
  await expect(region.locator("[data-draft]")).toHaveCount(before + 1);
  const draft = region.locator("[data-draft]").first();
  await expect(draft.getByText("Missing information")).toBeVisible();
  await expect(draft.getByText(/Thank you for the submission/)).toBeVisible();
  await draft.getByRole("button", { name: "Copy" }).click();
  await expect(draft.getByText(/^Copied/)).toBeVisible();
  await expect(draft.getByText("Not available yet")).toBeVisible();
  await expect(region.getByRole("button", { name: /send/i })).toHaveCount(0);
});

import { expect, test, type Page } from "@playwright/test";

import { everyonesQueue, signIn, topic } from "./helpers";

/*
 * The depth hand-off. The seed's hand-off step hands one submission off
 * with no outcome and the note "Ready for its indication": an underwriter drafts the
 * indication around the figure they got from the rating system, copies it, and records
 * it as indicated; nothing is sent and the submission stays open. A manager loads an
 * outcome file whose rows match no submission: one is settled on a closed history
 * submission whose quote it repeats (held, so nothing changes), the other dismissed.
 */

const SEED_NOTE = "Ready for its indication";

async function token(page: Page): Promise<string> {
  return (await page.evaluate(() => localStorage.getItem("uw.session.token"))) ?? "";
}

/** The seeded submission handed off for its indication, found through the API. */
async function openReadyToIndicate(page: Page) {
  await page.goto(everyonesQueue("tab=ready_for_rating"));
  const rows = page.getByRole("table", { name: /Work queue/ }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  const hrefs = await rows.evaluateAll((trs) =>
    trs.map((tr) => tr.querySelector("a[href^='/submissions/']")?.getAttribute("href") ?? null),
  );
  const headers = { "X-Workbench-Session": await token(page) };
  // The seeded one first; on a stack already used (a retry), any with no outcome that no
  // other test hands off itself.
  let fallback: string | null = null;
  for (const href of hrefs) {
    if (!href) continue;
    const id = href.split("/")[2]!;
    const handoff = (await (await page.request.get(`/api/submissions/${id}/handoff`, { headers })).json()) as {
      outcomes: { kind: string }[];
      handed_off: { note: string | null } | null;
    };
    if (handoff.outcomes.length === 0 && handoff.handed_off?.note === SEED_NOTE) {
      fallback = href;
      break;
    }
    if (!fallback && handoff.handed_off?.note === SEED_NOTE) fallback = href;
  }
  expect(fallback, "the seeded submission ready for its indication").toBeTruthy();
  await page.goto(fallback!);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

test("an indication is drafted, copied and recorded; it stays open and nothing is sent", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await signIn(page, "Priya Venkataraman");
  await openReadyToIndicate(page);
  const id = page.url().split("/")[4]!.split("?")[0]!;
  const held = (await (
    await page.request.get(`/api/submissions/${id}/handoff`, { headers: { "X-Workbench-Session": await token(page) } })
  ).json()) as { outcomes: unknown[] };
  test.skip(held.outcomes.length > 0, "already indicated on this stack (a retry): reseed to run it again");

  await topic(page, "Drafts for the broker").click();
  const drafts = page.getByRole("region", { name: "Drafts for the broker" });
  const form = drafts.getByRole("form", { name: "Write a draft" });
  await form.getByLabel("Template").selectOption("indication");
  const write = form.getByRole("button", { name: "Write the draft" });
  await expect(write).toBeDisabled();
  await form.getByRole("textbox", { name: "Indicated figure" }).fill("18,450.00");
  await write.click();
  const draft = drafts.locator("[data-draft]").first();
  await expect(draft.getByText("Indication", { exact: true })).toBeVisible();
  await expect(draft.getByText(/our indication is 18,450\.00/)).toBeVisible();
  await expect(draft.getByText("This is an indication, not a quote.")).toBeVisible();
  await draft.getByRole("button", { name: "Copy" }).click();
  await expect(draft.getByText(/^Copied/)).toBeVisible();
  await expect(drafts.getByRole("button", { name: /send/i })).toHaveCount(0);

  await topic(page, "Outcomes").click();
  const outcomes = page.getByRole("region", { name: "Outcomes" });
  const record = outcomes.getByRole("form", { name: "Record an outcome" });
  await record.getByRole("combobox", { name: "Outcome" }).selectOption("indicated");
  await record.getByRole("textbox", { name: "Indicated figure" }).fill("18450.00");
  await record.getByRole("button", { name: "Record indicated" }).click();
  const shown = outcomes.locator("[data-outcome='indicated']");
  await expect(shown).toContainText("Indicated");
  await expect(shown).toContainText("$18,450.00");
  await expect(shown).toContainText("as typed from the rating system");
  // Still open: an indication is not a quote, and it is offered no more.
  await expect(page.locator("main header").getByText("Ready for rating", { exact: true })).toBeVisible();
  await expect(record.getByRole("combobox", { name: "Outcome" }).locator("option[value='indicated']")).toHaveCount(0);
  await expect(record.getByRole("combobox", { name: "Outcome" }).locator("option[value='quoted']")).toHaveCount(1);
});

/** A closed submission of the synthetic history and its quote, through the API: a row for it is held. */
async function historyQuote(page: Page): Promise<{ reference: string; quotedOn: string }> {
  await page.goto(everyonesQueue("tab=bound"));
  const rows = page.getByRole("table", { name: /Work queue/ }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  const hrefs = await rows.evaluateAll((trs) =>
    trs.map((tr) => tr.querySelector("a[href^='/submissions/']")?.getAttribute("href") ?? null),
  );
  const headers = { "X-Workbench-Session": await token(page) };
  for (const href of hrefs) {
    if (!href) continue;
    const id = href.split("/")[2]!;
    const handoff = (await (await page.request.get(`/api/submissions/${id}/handoff`, { headers })).json()) as {
      outcomes: { kind: string; occurred_on: string; source: string }[];
    };
    const quote = handoff.outcomes.find((o) => o.kind === "quoted" && o.source === "synthetic_history");
    if (!quote) continue;
    const file = (await (await page.request.get(`/api/submissions/${id}`, { headers })).json()) as { reference: string };
    return { reference: file.reference, quotedOn: quote.occurred_on };
  }
  throw new Error("no bound submission of the synthetic history");
}

test("an outcome file's rows wait for a person: one settled, one dismissed with a reason", async ({ page }) => {
  await signIn(page, "Constance Achterberg");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Outcome imports" }).click();
  await expect(page.getByRole("heading", { name: "Outcome imports", level: 1 })).toBeVisible();
  // The seed's synthetic history came in through the import.
  await expect(page.getByText("synthetic-history-outcomes.csv")).toBeVisible();

  // The quote of a closed history submission, under a reference the workbench does not
  // know: settled on the right submission it is held there, and changes nothing.
  const held = await historyQuote(page);
  await page.goto("/outcome-imports");
  // References of their own each run, so the file is new each time.
  const reference = `SUB-E2E-${Date.now()}`;
  const other = `${reference}-B`;
  const csv = `reference,kind,occurred_on,premium\n${reference},quoted,2026-01-15,1000\n${other},quoted,${held.quotedOn},\n`;
  await page.getByLabel("Outcome file").setInputFiles({
    name: `outcomes-${reference}.csv`,
    mimeType: "text/csv",
    buffer: Buffer.from(csv),
  });
  await expect(page.getByRole("status")).toContainText("0 rows imported");
  await expect(page.getByRole("status")).toContainText("2 rows needing attention");
  const row = page.locator("[data-import-row='2']").filter({ hasText: reference });
  await expect(row).toContainText("Matches no submission");
  await row.getByRole("textbox", { name: "Reason" }).fill("Not a submission of ours");
  await row.getByRole("button", { name: "Dismiss" }).click();
  // This file's own card: earlier runs' imports are listed too.
  const card = page.locator("[data-import]").filter({ hasText: `outcomes-${reference}.csv` });
  await expect(card.getByText(/Line 2: dismissed by Constance Achterberg: Not a submission of ours/)).toBeVisible();

  const second = page.locator("[data-import-row='3']").filter({ hasText: other });
  await second.getByRole("textbox", { name: "Reference" }).fill(held.reference);
  await second.getByRole("button", { name: "Land it there" }).click();
  await expect(card.getByText("Resolved rows")).toBeVisible();
  await expect(card.getByText(new RegExp(`Line 3: matched to ${held.reference} by Constance Achterberg`))).toBeVisible();
});

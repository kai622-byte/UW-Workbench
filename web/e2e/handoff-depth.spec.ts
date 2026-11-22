import { expect, test, type Page } from "@playwright/test";

import { everyonesQueue, signIn, topic } from "./helpers";

/*
 * The depth hand-off (lane m5e-handoff). The seed's hand-off step hands one submission off
 * with no outcome and the note "Ready for its indication": an underwriter drafts the
 * indication around the figure they got from the rating system, copies it, and records
 * it as indicated; nothing is sent and the submission stays open. A manager loads an
 * outcome file whose one row matches no submission, and dismisses it with a reason.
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
  for (const href of hrefs) {
    if (!href) continue;
    const id = href.split("/")[2]!;
    const handoff = (await (await page.request.get(`/api/submissions/${id}/handoff`, { headers })).json()) as {
      outcomes: unknown[];
      handed_off: { note: string | null } | null;
    };
    if (handoff.outcomes.length === 0 && handoff.handed_off?.note === SEED_NOTE) {
      await page.goto(href);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      return;
    }
  }
  throw new Error("the seeded submission ready for its indication was not found");
}

test("an indication is drafted, copied and recorded; it stays open and nothing is sent", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await signIn(page, "Priya Venkataraman");
  await openReadyToIndicate(page);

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

test("an outcome file with a row that matches nothing waits, and is dismissed with a reason", async ({ page }) => {
  await signIn(page, "Constance Achterberg");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Outcome imports" }).click();
  await expect(page.getByRole("heading", { name: "Outcome imports", level: 1 })).toBeVisible();
  // The seed's synthetic history came in through the import.
  await expect(page.getByText("synthetic-history-outcomes.csv")).toBeVisible();

  // A reference of its own each run, so the file is new each time.
  const reference = `SUB-E2E-${Date.now()}`;
  const csv = `reference,kind,occurred_on,premium\n${reference},quoted,2026-01-15,1000\n`;
  await page.getByLabel("Outcome file").setInputFiles({
    name: `outcomes-${reference}.csv`,
    mimeType: "text/csv",
    buffer: Buffer.from(csv),
  });
  await expect(page.getByRole("status")).toContainText("0 rows landed");
  await expect(page.getByRole("status")).toContainText("1 row waiting for a person");
  const row = page.locator("[data-import-row='2']").filter({ hasText: reference });
  await expect(row).toContainText("Matches no submission");
  await row.getByRole("textbox", { name: "Reason" }).fill("Not a submission of ours");
  await row.getByRole("button", { name: "Dismiss" }).click();
  await expect(page.getByText(/Line 2: dismissed by Constance Achterberg: Not a submission of ours/)).toBeVisible();
});

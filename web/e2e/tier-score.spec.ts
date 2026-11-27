import { expect, test, type Page } from "@playwright/test";

import { everyonesQueue, sessionOf, signIn, topic } from "./helpers";

/*
 * The three readings (depth contract section 20) on the seeded book, as the owner judges
 * them: the queue shows each file's tier, each line in its tier's colour, the score and
 * the likelihood to bind; a file with two lines shows the tier as an average, the score from 50
 * and the likelihood to bind apart, and takes a line's expiring premium ticked "estimated"; the
 * configuration owner sees how the score is worked out. Files are chosen by what the API
 * answers, never by an insured's name or a row's place in the queue.
 */

interface Row {
  id: string;
  reference: string;
  score_state: string | null;
  tier: string | null;
  structure?: number | null;
  line_tiers?: { line: string; label: string; tier: string }[];
  likelihood_to_bind?: string | null;
  flags_read?: boolean | null;
}

const TIER_WORDS: Record<string, string> = {
  preferred: "Preferred",
  considered: "Considered",
  undesirable: "Undesirable",
  na: "N/A",
  none: "Unknown",
};

/** A scored file in To work, of the three readings, with two lines or more. */
async function twoLineFile(page: Page): Promise<Row> {
  const headers = await sessionOf(page, "Priya Venkataraman");
  const list = await page.request.get(
    "/api/submissions?underwriter=anyone&tab=to_work&score_state=scored&sort=priority&order=desc&page_size=200",
    { headers },
  );
  expect(list.ok(), await list.text()).toBeTruthy();
  const { items } = (await list.json()) as { items: Row[] };
  const found = items.find((r) => r.structure === 2 && (r.line_tiers?.length ?? 0) >= 2);
  if (!found) throw new Error("no scored file of the three readings with two lines in To work");
  return found;
}

test("the queue shows the tier, each line in its tier's colour, the score and the likelihood to bind", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const file = await twoLineFile(page);
  await page.goto(everyonesQueue(`tab=to_work&q=${encodeURIComponent(file.reference)}`));
  const table = page.getByRole("table", { name: "Work queue: To work" });
  for (const name of ["Score", "Tier", "Likelihood to bind"]) {
    await expect(table.getByRole("columnheader", { name })).toBeVisible();
  }
  const row = table.locator("tbody tr").filter({ hasText: file.reference });
  await expect(row).toHaveCount(1);

  // The submission's tier, in its fill with its word.
  const tier = file.tier ?? "none";
  await expect(row.locator(`[data-tier="${tier}"]`).first()).toHaveText(TIER_WORDS[tier] ?? tier);
  // Each line is its code alone on its tier's colour, the tier's word its name and hover text.
  const lines = row.getByRole("list", { name: "Lines" });
  const lineTiers = file.line_tiers ?? [];
  await expect(lines.locator("[data-tier]")).toHaveCount(lineTiers.length);
  for (const line of lineTiers) {
    const said = `${line.label}: ${line.tier === "none" ? "tier unknown" : TIER_WORDS[line.tier]}`;
    const mark = lines.getByRole("img", { name: said, exact: true });
    await expect(mark).toHaveAttribute("data-tier", line.tier);
    await expect(mark).toHaveAttribute("title", said);
    await expect(mark).not.toContainText(TIER_WORDS[line.tier] ?? line.tier);
  }
  // The score, with "not read yet" when no reading stands behind it, and the likelihood to bind.
  await expect(row.locator("td").first()).toContainText(/\d+/);
  if (file.flags_read === false) await expect(row.getByText("not read yet")).toBeVisible();
  await expect(row.getByText(file.likelihood_to_bind ?? "unknown", { exact: true })).toBeVisible();
});

/** As `twoLineFile`, with a requested line whose expiring premium is not given yet. */
async function twoLineFileWithoutAPremium(page: Page): Promise<Row> {
  const headers = await sessionOf(page, "Priya Venkataraman");
  const list = await page.request.get(
    "/api/submissions?underwriter=anyone&tab=to_work&score_state=scored&sort=priority&order=desc&page_size=200",
    { headers },
  );
  expect(list.ok(), await list.text()).toBeTruthy();
  const { items } = (await list.json()) as { items: Row[] };
  for (const row of items.filter((r) => r.structure === 2 && (r.line_tiers?.length ?? 0) >= 2)) {
    const detail = await page.request.get(`/api/submissions/${row.id}`, { headers });
    const { requested_coverage: coverage } = (await detail.json()) as {
      requested_coverage: Record<string, { expiring_premium?: string | null } | undefined>;
    };
    if ((row.line_tiers ?? []).some((l) => coverage[l.line]?.expiring_premium == null)) return row;
  }
  throw new Error("no scored file of the three readings with two lines and a premium to give");
}

// This test writes an expiring premium on a seeded file, which stays: reseed (`make reseed`)
// before the suite is run again, or the next run may find no file with a premium to give.
test("a file with two lines shows the three readings apart, and takes an estimated premium", async ({ page }) => {
  // A person who may assign gives the premium (T10), so no file changes hands here.
  await signIn(page, "Constance Achterberg");
  const file = await twoLineFileWithoutAPremium(page);
  await page.goto(`/submissions/${file.id}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await topic(page, "Triage").click();
  const triage = page.getByRole("region", { name: "Triage" });

  // The tier as an average, each line with its tier.
  const tierCard = triage.locator("#tier");
  await expect(tierCard.getByRole("heading", { name: "Appetite tier" })).toBeVisible();
  await expect(tierCard.getByText(/the average of|the tier of|Unknown:|N\/A:/).first()).toBeVisible();
  for (const line of file.line_tiers ?? []) {
    const row = tierCard.locator(`#line-${line.line}`);
    await expect(row).toContainText(line.label);
    await expect(row.locator(`[data-tier="${line.tier}"]`).first()).toBeVisible();
  }
  // The score from 50: its components and the flag score.
  const score = triage.locator("#score");
  await expect(score.getByRole("table", { name: "The score's components" })).toContainText("Flag score");
  await expect(score.getByRole("heading", { name: /Flag score \d+, from 50/ })).toBeVisible();
  // The likelihood to bind with the broker's record.
  const likelihood = triage.locator("#likelihood_to_bind");
  await expect(likelihood.getByRole("heading", { name: "Likelihood to bind" })).toBeVisible();
  await expect(likelihood.getByText(/Shown beside the score|Part of the score/)).toBeVisible();
  // No profitability tier on a submission.
  await expect(triage.getByText(/Profitability tier|synthetic table/)).toHaveCount(0);

  // One line's expiring premium, ticked "estimated": the API offers the entry to the
  // assigned underwriter or a person who may assign.
  const headers = await sessionOf(page, "Constance Achterberg");
  const answer = await page.request.get(`/api/submissions/${file.id}/triage`, { headers });
  expect(answer.ok(), await answer.text()).toBeTruthy();
  const before = (await answer.json()) as {
    enterable: { path: string; label: string; may_be_estimated?: boolean }[];
    lines: { line: string; premium: unknown }[];
  };
  const entries = before.enterable.filter((e) => e.may_be_estimated && e.path.endsWith(".expiring_premium"));
  const entry =
    entries.find((e) => before.lines.some((l) => l.premium === null && e.path === `coverage.${l.line}.expiring_premium`)) ??
    entries[0];
  if (!entry) throw new Error("the Triage topic offers no expiring premium to give");
  const line = entry.path.split(".")[1]!;
  const form = tierCard.getByRole("form", { name: entry.label });
  await form.getByRole("textbox").fill("15000");
  await form.getByRole("checkbox", { name: "Estimated" }).check();
  const entered = page.waitForResponse((r) => r.url().endsWith(`/submissions/${file.id}/values`) && r.request().method() === "POST");
  await form.getByRole("button", { name: "Enter" }).click();
  expect((await entered).ok()).toBeTruthy();
  const premium = tierCard.locator(`#line-${line}`);
  await expect(premium).toContainText("$15,000");
  await expect(premium.getByText("estimated", { exact: true })).toBeVisible();
});

test("the configuration owner sees how the score is worked out, with its components", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");
  await page.goto("/cuo/score");
  const panels = page.getByRole("navigation", { name: "Panels" });
  await expect(panels.getByRole("link", { name: "How the score is worked out" })).toBeVisible();
  // The profitability table leaves the menu (depth contract T19).
  await expect(panels.getByRole("link", { name: /Profitability/ })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "How the score is worked out" })).toBeVisible();

  const current = page.getByRole("region", { name: "Current score settings" });
  await expect(current).toBeVisible();
  for (const name of ["Flag score", "Hit ratio", "Likelihood to bind", "Profitability"]) {
    await expect(current.getByText(new RegExp(`^${name}`)).first()).toBeVisible();
  }
  await expect(current.getByText("Not available yet").first()).toBeVisible();
  for (const name of ["Preferred", "Considered", "Undesirable"]) {
    await expect(current.getByText(new RegExp(`^${name} \\d`))).toBeVisible();
  }
});

test("a draft of the score settings keeps the flag score ticked and the rest not available yet", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");
  await page.goto("/cuo/score");
  await expect(page.getByRole("heading", { name: "How the score is worked out" })).toBeVisible();
  const start = page.getByRole("button", { name: "Change the settings" });
  const discardAfter = await start.isVisible();
  if (discardAfter) await start.click();
  const form = page.getByRole("form", { name: "Draft score settings" });
  await expect(form).toBeVisible();

  const flags = form.getByRole("listitem", { name: "Flag score" });
  await expect(flags.getByRole("checkbox")).toBeChecked();
  await expect(flags.getByRole("checkbox")).toBeDisabled();
  for (const name of ["Likelihood to bind", "Profitability"]) {
    const item = form.getByRole("listitem", { name });
    await expect(item.getByRole("checkbox")).toBeDisabled();
    await expect(item.getByText("Not available yet")).toBeVisible();
  }
  await expect(form.getByRole("listitem", { name: "Hit ratio" }).getByRole("checkbox")).toBeEnabled();

  // Leave the book as it was: a draft this test started is discarded.
  if (discardAfter) {
    await form.getByRole("button", { name: "Discard the draft" }).click();
    await expect(form).toHaveCount(0);
  }
});

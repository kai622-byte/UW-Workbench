import { expect, test, type Locator, type Page } from "@playwright/test";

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
  score_label?: string | null;
}

const TIER_WORDS: Record<string, string> = {
  preferred: "Preferred",
  considered: "Considered",
  undesirable: "Undesirable",
  na: "N/A",
  none: "Unknown",
};

/** What a line's chip says on hover and to a screen reader. */
const saidOf = (line: { label: string; tier: string }) =>
  `${line.label}: ${line.tier === "none" ? "tier unknown" : TIER_WORDS[line.tier]}`;

/** How a mark is painted: a line's tier is text in the tier's colour, with no fill. */
const paintOf = (mark: Locator) =>
  mark.evaluate((element) => {
    const style = getComputedStyle(element);
    return { colour: style.color, fill: style.backgroundColor };
  });
const NO_FILL = "rgba(0, 0, 0, 0)";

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
  const submissionTier = row.locator(`[data-tier="${tier}"]`).first();
  await expect(submissionTier).toHaveText(TIER_WORDS[tier] ?? tier);
  if (tier !== "none") expect((await paintOf(submissionTier)).fill).not.toBe(NO_FILL);
  // Each line is its code alone in its tier's colour, with no fill, the tier's word its name
  // and hover text.
  const lines = row.getByRole("list", { name: "Lines" });
  const lineTiers = file.line_tiers ?? [];
  await expect(lines.locator("[data-tier]")).toHaveCount(lineTiers.length);
  for (const line of lineTiers) {
    const said = saidOf(line);
    const mark = lines.getByRole("img", { name: said, exact: true });
    await expect(mark).toHaveAttribute("data-tier", line.tier);
    await expect(mark).toHaveAttribute("title", said);
    await expect(mark).not.toContainText(TIER_WORDS[line.tier] ?? line.tier);
    expect((await paintOf(mark)).fill).toBe(NO_FILL);
  }
  // The score, preliminary until the AI check stands behind it, and the likelihood to bind.
  await expect(row.locator("td").first()).toContainText(/\d+/);
  expect(file.score_label).toBe("preliminary");
  await expect(row.getByText("Preliminary", { exact: true })).toBeVisible();
  await expect(row.getByText(file.likelihood_to_bind ?? "unknown", { exact: true })).toBeVisible();
});

const fileHeader = (page: Page) => page.locator("header").filter({ has: page.getByRole("heading", { level: 1 }) });

test("the file's header shows each requested line as the queue does, after the stage", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const file = await twoLineFile(page);
  const headers = await sessionOf(page, "Priya Venkataraman");
  const detail = await page.request.get(`/api/submissions/${file.id}`, { headers });
  expect(detail.ok(), await detail.text()).toBeTruthy();
  const answer = (await detail.json()) as Row & { stage_label: string };
  expect(answer.line_tiers).toEqual(file.line_tiers);

  await page.goto(`/submissions/${file.id}`);
  const header = fileHeader(page);
  const lines = header.getByRole("list", { name: "Lines" });
  const lineTiers = file.line_tiers ?? [];
  await expect(lines.locator("[data-tier]")).toHaveCount(lineTiers.length);
  for (const line of lineTiers) {
    const said = saidOf(line);
    const mark = lines.getByRole("img", { name: said, exact: true });
    await expect(mark).toHaveAttribute("data-tier", line.tier);
    await expect(mark).toHaveAttribute("title", said);
    await expect(mark).not.toContainText(TIER_WORDS[line.tier] ?? line.tier);
  }

  const stage = lines.locator("xpath=preceding-sibling::*[1]");
  await expect(stage).toHaveText(answer.stage_label);
  const [stageBox, linesBox] = [await stage.boundingBox(), await lines.boundingBox()];
  if (!stageBox || !linesBox) throw new Error("the stage or the lines are not drawn");
  expect(linesBox.x).toBeGreaterThan(stageBox.x + stageBox.width);
  expect(Math.abs(linesBox.y + linesBox.height / 2 - (stageBox.y + stageBox.height / 2))).toBeLessThanOrEqual(1);
  await expect(header.getByText(/ · Effective /)).toBeVisible();

  await page.setViewportSize({ width: 480, height: 900 });
  const tops = await lines.locator("li").evaluateAll((items) => items.map((item) => item.getBoundingClientRect().top));
  expect(new Set(tops).size).toBe(1);
  const narrow = await lines.boundingBox();
  expect(narrow!.x + narrow!.width).toBeLessThanOrEqual(480);
});

test("the file's header shows a file triage has not reached with each line a plain tag", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const headers = await sessionOf(page, "Priya Venkataraman");
  const list = await page.request.get("/api/submissions?underwriter=anyone&tab=arriving&page_size=200", { headers });
  expect(list.ok(), await list.text()).toBeTruthy();
  const { items } = (await list.json()) as { items: (Row & { lines: string[] })[] };
  const file = items.find((r) => r.score_state === null);
  if (!file) throw new Error("no file in Arriving that triage has not scored");

  await page.goto(`/submissions/${file.id}`);
  const lines = fileHeader(page).getByRole("list", { name: "Lines" });
  await expect(lines.getByRole("listitem")).toHaveCount(file.lines.length);
  await expect(lines.locator("[data-tier]")).toHaveCount(0);
});

test("the Triage topic's tier table shows each line as its mark, its governing state under it", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const file = await twoLineFile(page);
  await page.goto(`/submissions/${file.id}`);
  const headerLines = fileHeader(page).getByRole("list", { name: "Lines" });
  await expect(headerLines).toBeVisible();
  await topic(page, "Triage").click();
  const tierCard = page.getByRole("region", { name: "Triage" }).locator("#tier");
  await tierCard.getByRole("heading", { name: "How the tier was worked out" }).click();

  for (const line of file.line_tiers ?? []) {
    const row = tierCard.locator(`#line-${line.line}`);
    const [lineCell, tierCell] = [row.locator("td").nth(0), row.locator("td").nth(1)];
    const mark = lineCell.getByRole("img", { name: saidOf(line), exact: true });
    await expect(mark).toHaveText(/^(GL|CA|WC|XS|Prop)$/);
    await expect(mark).toHaveAttribute("data-tier", line.tier);
    await expect(lineCell.getByText(/^Governing state /)).toBeVisible();
    await expect(lineCell).not.toContainText(line.label);
    const word = tierCell.locator(`[data-tier="${line.tier}"]`);
    await expect(word).toHaveText(TIER_WORDS[line.tier] ?? line.tier);
    const inHeader = headerLines.getByRole("img", { name: saidOf(line), exact: true });
    const painted = await paintOf(mark);
    expect(painted.fill).toBe(NO_FILL);
    expect(painted).toEqual(await paintOf(inHeader));
    expect(await paintOf(word)).toEqual(painted);
  }
});

test("the Loss runs topic heads each line's table with its mark, as the header draws it", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const file = await twoLineFile(page);
  await page.goto(`/submissions/${file.id}`);
  const headerLines = fileHeader(page).getByRole("list", { name: "Lines" });
  await expect(headerLines).toBeVisible();
  await topic(page, "Loss runs").click();
  const region = page.getByRole("region", { name: "Loss runs" });

  for (const line of file.line_tiers ?? []) {
    await expect(region.getByRole("table", { name: `${line.label} losses by policy year` })).toBeVisible();
    const mark = region.getByRole("heading", { name: saidOf(line), exact: true }).getByRole("img");
    await expect(mark).toHaveText(/^(GL|CA|WC|XS|Prop)$/);
    await expect(mark).toHaveAttribute("data-tier", line.tier);
    const inHeader = headerLines.getByRole("img", { name: saidOf(line), exact: true });
    expect(await paintOf(mark)).toEqual(await paintOf(inHeader));
  }
});

const LINE_CODES: Record<string, string> = {
  general_liability: "GL",
  commercial_auto: "CA",
  workers_compensation: "WC",
  excess: "XS",
  property: "Prop",
};

interface MarkedReason {
  text: string;
  marks: { start: number; end: number; tier: string; line: string | null }[];
}

test("the overview's Score card draws a line and its tier in a reason as one mark in the tier's colour, where the API placed it", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const headers = await sessionOf(page, "Priya Venkataraman");
  const list = await page.request.get(
    "/api/submissions?underwriter=anyone&tab=to_work&score_state=scored&sort=priority&order=desc&page_size=200",
    { headers },
  );
  expect(list.ok(), await list.text()).toBeTruthy();
  const { items } = (await list.json()) as { items: Row[] };
  let found: { id: string; words: string; tier: string; line: string } | null = null;
  for (const row of items.filter((r) => r.structure === 2)) {
    const answer = await page.request.get(`/api/submissions/${row.id}/triage`, { headers });
    expect(answer.ok(), await answer.text()).toBeTruthy();
    const { score } = (await answer.json()) as { score: { reasons: MarkedReason[] } | null };
    for (const reason of score?.reasons ?? []) {
      const mark = reason.marks.find((m) => m.line !== null);
      if (!mark?.line) continue;
      const words = Array.from(reason.text).slice(mark.start, mark.end).join("");
      found = { id: row.id, words, tier: mark.tier, line: mark.line };
      break;
    }
    if (found) break;
  }
  if (!found) throw new Error("no scored file in To work whose reasons mark a line's tier");

  await page.goto(`/submissions/${found.id}`);
  const card = page
    .getByRole("region", { name: "Overview" })
    .locator("section")
    .filter({ has: page.getByRole("heading", { name: "Score", exact: true, level: 2 }) });
  await card.getByText("Why this tier and score?").click();
  // Inside the reason's link to its evidence: the line's short name and the tier's word in
  // the tier's colour, with no fill, the words it stands for its hover text and its name.
  const mark = card.getByRole("listitem").getByRole("link").getByRole("img", { name: found.words, exact: true }).first();
  await expect(mark).toHaveAttribute("data-tier", found.tier);
  await expect(mark).toHaveAttribute("title", found.words);
  await expect(mark).toHaveText(new RegExp(`^${LINE_CODES[found.line]}\\s*${TIER_WORDS[found.tier]}$`));
  expect((await paintOf(mark)).fill).toBe(NO_FILL);
});

test("the key to a line's colour stands at the foot of the main menu, the same in both themes", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=to_work"));
  const legend = page.getByRole("figure", { name: "Color represents appetite tier" });
  await expect(legend).toBeVisible();
  await expect(legend.getByRole("listitem")).toHaveText(["Preferred", "Considered", "Undesirable", "N/A"]);
  await expect(legend).toBeInViewport({ ratio: 1 });
  const [menu, key] = [await page.getByRole("navigation", { name: "Main" }).boundingBox(), await legend.boundingBox()];
  if (!menu || !key) throw new Error("the menu or its key is not drawn");
  expect(key.y).toBeGreaterThanOrEqual(menu.y + menu.height);
  expect(key.width).toBeLessThanOrEqual(200);

  // Each swatch is its tier's own token, read from the page rather than written here.
  const swatches = () =>
    legend.locator("[data-tier-swatch]").evaluateAll((items) =>
      items.map((item) => {
        const tier = item.getAttribute("data-tier-swatch");
        const probe = document.createElement("span");
        probe.style.backgroundColor = `var(--tier-${tier})`;
        document.body.append(probe);
        const token = getComputedStyle(probe).backgroundColor;
        probe.remove();
        return { tier, fill: getComputedStyle(item).backgroundColor, token };
      }),
    );
  const light = await swatches();
  expect(light.map((swatch) => swatch.tier)).toEqual(["preferred", "considered", "undesirable", "na"]);
  for (const swatch of light) expect(swatch.fill, swatch.tier ?? "").toBe(swatch.token);

  // At the foot of a long file, the key is still in view beside the menu.
  const file = await twoLineFile(page);
  await page.goto(`/submissions/${file.id}`);
  await topic(page, "Triage").click();
  await page.getByRole("heading", { name: "How the tier was worked out" }).click();
  await page.getByRole("heading", { name: "How the score was worked out" }).click();
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
  await expect(legend).toBeInViewport({ ratio: 1 });

  await page.emulateMedia({ colorScheme: "dark" });
  await expect.poll(() => page.evaluate(() => document.documentElement.dataset.theme)).toBe("dark");
  expect(await swatches()).toEqual(light);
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
  // The drop-and-restore test edits the first multi-line row in priority order.
  // Start at the other end so the two people do not change the same file at once.
  for (const row of items.toReversed().filter((r) => r.structure === 2 && (r.line_tiers?.length ?? 0) >= 2)) {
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
  await tierCard.getByRole("heading", { name: "How the tier was worked out" }).click();
  await expect(tierCard.getByText(/the average of|the tier of|Unknown:|N\/A:/).first()).toBeVisible();
  for (const line of file.line_tiers ?? []) {
    const row = tierCard.locator(`#line-${line.line}`);
    await expect(row.getByRole("img", { name: saidOf(line), exact: true })).toBeVisible();
    await expect(row.locator(`[data-tier="${line.tier}"]`).first()).toBeVisible();
  }
  // The score from 50: its components and the flag score.
  const score = triage.locator("#score");
  await score.getByRole("heading", { name: "How the score was worked out" }).click();
  await expect(score.getByRole("table", { name: "The score's components" })).toContainText("Flag score");
  await expect(score.getByRole("heading", { name: /Flag score \d+, from 50/ })).toBeVisible();
  // The likelihood to bind with the broker's record.
  const likelihood = triage.locator("#likelihood_to_bind");
  await likelihood.getByRole("heading", { name: "How the likelihood to bind was worked out" }).click();
  await expect(likelihood.getByText(/The broker’s hit ratio does not affect this score|The score includes a hit ratio component/)).toBeVisible();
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

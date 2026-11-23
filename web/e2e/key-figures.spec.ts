import { expect, test, type Page } from "@playwright/test";

import { fileId, signIn } from "./helpers";

/*
 * A submission's key figures (lane m5m-key-figures, depth contract 19). On a seeded file in
 * review that asks for general liability, excess and property, the overview shows the Key
 * figures card after the Score card and before the Summary: the submission's three
 * figures, then a row for each line. Each figure opens the topic it lives in and equals
 * what that topic shows. The metric row and the Coverages requested card are gone, and the
 * Insured card does not repeat the revenue. In a summary's sentences every number the
 * check matched stands out. Runs on the twin with no model key.
 */

/** The signed-in person's session, for setup reads through the API. */
async function headers(page: Page) {
  const token = await page.evaluate(() => localStorage.getItem("uw.session.token"));
  return { "X-Workbench-Session": token ?? "" };
}

/**
 * Open the first submission in review asking for general liability, excess and property
 * (the owner's example was one such). It may sit under the In review tab or, waiting on
 * the broker, under that tab: found through the queue's own answer, then opened.
 */
async function openTheExample(page: Page) {
  const found = (await (
    await page.request.get("/api/submissions?stage=in_review&line=property&underwriter=anyone&sort=reference&order=asc&page_size=200", {
      headers: await headers(page),
    })
  ).json()) as { items: { id: string; lines: string[] }[] };
  const example = found.items.find((s) => ["general_liability", "excess", "property"].every((l) => s.lines.includes(l)));
  expect(example, "a seeded file in review asking for general liability, excess and property").toBeTruthy();
  await page.goto(`/submissions/${example!.id}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

const figure = (page: Page, key: string) => page.locator(`[data-figure="${key}"]`);

test("the key figures stand after the score, each opening its topic with the same figure", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openTheExample(page);
  const overview = page.getByRole("region", { name: "Overview" });
  const card = overview.locator("section", { has: page.getByRole("heading", { name: "Key figures" }) });
  await expect(card).toBeVisible();
  await expect(card).toContainText("losses as reported: undeveloped, untrended");

  // After the Score card and before the Summary, in reading order.
  const headings = await overview.getByRole("heading", { level: 2 }).allTextContents();
  const at = (name: string) => headings.indexOf(name);
  expect(at("Score")).toBeGreaterThanOrEqual(0);
  expect(at("Key figures")).toBe(at("Score") + 1);
  if (at("Summary") >= 0) expect(at("Summary")).toBeGreaterThan(at("Key figures"));

  // The submission's three, then a row for each line asked for.
  await expect(figure(page, "days_to_effective")).toContainText(/to the effective date|since the effective date passed/);
  await expect(figure(page, "years_in_business")).toContainText("in business");
  await expect(figure(page, "annual_revenue")).toContainText("annual revenue, the insured's own");
  const table = card.getByRole("table", { name: "Key figures by line" });
  for (const line of ["General liability", "Excess", "Property"]) {
    await expect(table.getByRole("rowgroup", { name: line })).toBeVisible();
  }

  // Each figure once on the overview (K8).
  await expect(overview.getByRole("heading", { name: "Coverages requested" })).toHaveCount(0);
  await expect(page.getByRole("group", { name: "At a glance" })).toHaveCount(0);
  await expect(overview.locator("section", { has: page.getByRole("heading", { name: "Insured", exact: true }) })).not.toContainText(
    "Revenue",
  );

  // The asked-for limits equal the Coverages topic's, and the figure opens it.
  // The amount alone: the AI mark's words for a screen reader follow it in the link.
  const amountOf = async (key: string) =>
    (await figure(page, key).getByRole("link").first().innerText()).split("\n")[0]!.trim();
  const asked = await amountOf("general_liability.asked_for");
  const [occurrence] = asked.split(" / ");
  await figure(page, "general_liability.asked_for").getByRole("link").first().click();
  await expect(page).toHaveURL(/topic=coverages/);
  if (occurrence && occurrence !== "unknown") {
    await expect(page.getByRole("region", { name: "Coverages", exact: true })).toContainText(`${occurrence} each occurrence`);
  }

  // The revenue equals the Insured topic's.
  const revenue = await amountOf("annual_revenue");
  await figure(page, "annual_revenue").getByRole("link").first().click();
  await expect(page).toHaveURL(/topic=insured/);
  if (revenue !== "unknown") {
    await expect(page.getByRole("region", { name: "Insured", exact: true })).toContainText(`Annual revenue${revenue}`);
  }

  // The Score card's days say what they count from (K3a).
  await expect(overview.getByText(/days from receipt to the effective date/)).toBeVisible();
  expect(fileId(page)).toBeTruthy();
});

test("in the summary's sentences every number the check matched stands out", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  // A file in review with a summary: the seed writes one only where a recording matches.
  const auth = await headers(page);
  const queue = (await (
    await page.request.get("/api/submissions?stage=in_review&underwriter=anyone&page_size=200", { headers: auth })
  ).json()) as { items: { id: string }[] };
  let found: { id: string; numbers: string[] } | null = null;
  for (const { id } of queue.items ?? []) {
    const view = (await (await page.request.get(`/api/submissions/${id}/summary`, { headers: auth })).json()) as {
      summary: { sections: { opening: { text: string; numbers: { start: number; end: number }[] }[] } } | null;
    };
    const opening = view.summary?.sections.opening ?? [];
    const numbers = opening.flatMap((s) => s.numbers.map((n) => s.text.slice(n.start, n.end)));
    if (numbers.length) {
      found = { id, numbers };
      break;
    }
  }
  test.skip(found === null, "No file in review has a summary with a number on this seed (the recordings match none).");
  await page.goto(`/submissions/${found!.id}`);
  const summary = page.getByRole("region", { name: "Written by AI" });
  await expect(summary).toBeVisible();
  // The screen draws exactly the API's positions, in the figure role, and nothing else.
  const opening = summary.locator("ul").first().locator(".type-figure");
  await expect(opening).toHaveText(found!.numbers);
});

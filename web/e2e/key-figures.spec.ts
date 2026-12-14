import { expect, test, type Page } from "@playwright/test";

import { fileId, signIn, topic } from "./helpers";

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
  await expect(overview.locator("section", { has: page.getByRole("heading", { name: "First named insured", exact: true }) })).not.toContainText(
    "Revenue",
  );

  // The asked-for limits equal the Coverages topic's, and the figure opens it.
  // The amount alone: the AI mark's words for a screen reader follow it in the link.
  const amountOf = async (key: string) =>
    (await figure(page, key).getByRole("link").first().innerText()).split("\n")[0]!.trim();
  const more = card.getByRole("button", { name: "Show limits and exposures" });
  if (await more.isVisible()) await more.click();
  const asked = await amountOf("general_liability.asked_for");
  const [occurrence] = asked.split(" / ");
  await figure(page, "general_liability.asked_for").getByRole("link").first().click();
  await expect(page).toHaveURL(/topic=coverages/);
  if (occurrence && occurrence !== "unknown") {
    await expect(page.getByRole("region", { name: "Coverages", exact: true })).toContainText(`${occurrence} each occurrence`);
  }

  // The revenue equals the first named insured's, under Named insureds.
  await topic(page, "Overview").click();
  const revenue = await amountOf("annual_revenue");
  await figure(page, "annual_revenue").getByRole("link").first().click();
  await expect(page).toHaveURL(/topic=named_insureds/);
  if (revenue !== "unknown") {
    await expect(page.getByRole("region", { name: "Named insureds", exact: true })).toContainText(`Annual revenue${revenue}`);
  }

  // The Score card's days say what they count from (K3a).
  await topic(page, "Overview").click();
  await overview.getByText("Why this tier and score?").click();
  await expect(overview.getByText(/days from receipt to the effective date/)).toBeVisible();
  expect(fileId(page)).toBeTruthy();
});

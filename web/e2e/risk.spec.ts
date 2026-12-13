import { expect, test, type Page } from "@playwright/test";

import { everyonesQueue, signIn } from "./helpers";

/*
 * Risk analysis on the seeded book: the seed's triage step moved part of
 * the book on to review and the risk step looked up workplace safety for it. A
 * submission in review shows its loss runs by line and policy year and its claims; a
 * person excludes a claim with a reason and includes it again; the Findings topic says
 * what the rules found and what is missing. Runs on the twin with no model key.
 */

/** A submission in review with at least one claim, opened at its Loss runs topic. */
async function openLossRuns(page: Page) {
  await page.goto(everyonesQueue("tab=in_review"));
  const links = page.getByRole("table", { name: /Work queue/ }).getByRole("link");
  await expect(links.first()).toBeVisible();
  const count = await links.count();
  for (let index = 0; index < count; index++) {
    await page.goto(everyonesQueue("tab=in_review"));
    await page.getByRole("table", { name: /Work queue/ }).getByRole("link").nth(index).click();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const topic = page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: "Loss runs" });
    await topic.click();
    const region = page.getByRole("region", { name: "Loss runs" });
    await expect(region.getByRole("table", { name: /losses by policy year$/ }).first()).toBeVisible();
    const claims = region.getByRole("table", { name: "Claims" }).locator("tbody tr");
    if ((await claims.count()) > 0) return region;
  }
  throw new Error("No submission in review has a claim");
}

test("the Loss runs topic shows each line's policy years and the claims, and a claim is excluded and included", async ({
  page,
}) => {
  await signIn(page, "Priya Venkataraman");
  const region = await openLossRuns(page);
  await region.getByRole("button", { name: "As reported: undeveloped, untrended" }).click();
  await expect(region.getByText(/5 policy years before .* · as reported: undeveloped, untrended/)).toBeVisible();
  const lines = region.getByRole("table", { name: /losses by policy year$/ });
  const first = lines.first();
  for (const column of ["Open claims", "Reported claims", "Paid", "Reserved", "Incurred", "Loss evaluation date"]) {
    await expect(first.getByRole("columnheader", { name: column, exact: true })).toBeVisible();
  }
  const years = await first.getByRole("rowheader").allTextContents();
  expect(years.at(-1)).toBe("5 years");
  const policyYears = years.slice(0, -1).map(Number);
  expect(policyYears).toHaveLength(5);
  expect(policyYears).toEqual([...policyYears].sort((a, b) => b - a));

  const row = region
    .getByRole("table", { name: "Claims" })
    .locator("tbody tr")
    .filter({ has: page.getByRole("button", { name: "Exclude" }) })
    .first();
  const claim = (await row.locator("td").first().locator("span span").first().textContent())?.trim() ?? "";
  await row.getByRole("button", { name: "Exclude" }).click();
  const form = region.getByRole("form", { name: /Exclude claim/ });
  await form.getByRole("textbox").fill("Duplicate of another claim (browser test)");
  const summaryAfterClaimChange = () => {
    let saved = false;
    return page.waitForResponse((response) => {
      if (response.url().endsWith("/exclude") && response.ok()) saved = true;
      return saved && response.url().endsWith("/summary") && response.ok();
    });
  };
  await Promise.all([summaryAfterClaimChange(), form.getByRole("button", { name: "Exclude" }).click()]);
  const excluded = region.getByRole("table", { name: "Claims" }).locator("tbody tr").filter({ hasText: claim });
  await expect(excluded.getByText(/Excluded: Duplicate of another claim/)).toBeVisible();
  await expect(region.getByText(/excluded claims? (is|are) left out/)).toBeVisible();

  // Include it again, so the twin's book is as it was.
  await excluded.getByRole("button", { name: "Include" }).click();
  const again = region.getByRole("form", { name: /Include claim/ });
  await again.getByRole("textbox").fill("Not a duplicate after all (browser test)");
  await Promise.all([summaryAfterClaimChange(), again.getByRole("button", { name: "Include" }).click()]);
  await expect(excluded.getByRole("button", { name: "Exclude" })).toBeVisible();

  // Picking a claim's source shows where it came from beside the table.
  await excluded.getByTitle("Show where this claim came from").click();
  await expect(page.getByRole("complementary", { name: "Where the claim came from" })).toBeVisible();
});

test("the Findings topic says what the rules found and what is missing", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=in_review"));
  await page.getByRole("table", { name: /Work queue/ }).getByRole("link").first().click();
  await page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: "Findings" }).click();
  const region = page.getByRole("region", { name: "Findings" });
  await expect(region.getByRole("heading", { name: "What the appetite rules found" })).toBeVisible();
  await expect(region.getByText(/Appetite guide version \d+/)).toBeVisible();
  await expect(region.getByRole("heading", { name: "What is missing" })).toBeVisible();
  await expect(region.getByRole("heading", { name: "Documents not received" })).toBeVisible();
  await expect(region.getByRole("heading", { name: "Waiting on", exact: true })).toBeVisible();
});

test("workplace safety is labelled synthetic with when it was fetched", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=in_review"));
  await page.getByRole("table", { name: /Work queue/ }).getByRole("link").first().click();
  await page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: "Workplace safety" }).click();
  const region = page.getByRole("region", { name: "Workplace safety" });
  await expect(region.getByText("Synthetic", { exact: true })).toBeVisible();
  await expect(region.getByText(/^Fetched /)).toBeVisible();
  await expect(region.getByRole("button", { name: "Refresh" })).toBeVisible();
});

test("with no model configured the summary card says so and shows nothing else", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=in_review"));
  // A file in review with no summary written yet (the seed writes one only where a
  // response is recorded), whatever order the queue shows them in.
  const links = page.getByRole("table", { name: /Work queue/ }).getByRole("link");
  await expect(links.first()).toBeVisible();
  const hrefs = await links.evaluateAll((all) => all.map((a) => a.getAttribute("href") ?? ""));
  const overview = page.getByRole("region", { name: "Overview" });
  for (const href of hrefs.filter((h) => h.startsWith("/submissions/"))) {
    await page.goto(href);
    await expect(overview.getByRole("heading", { name: "Summary" })).toBeVisible();
    // Loaded: either a summary written, or the card's word on why there is none.
    const written = overview.getByText("Written by AI").first();
    await expect(written.or(overview.getByText(/no summary/i).first())).toBeVisible();
    if (!(await written.isVisible())) break;
  }
  const health = await page.request.get("/api/health");
  if ((await health.json()).model === "not_configured") {
    await expect(overview.getByText("No language model is configured, so no summary is written.")).toBeVisible();
    await expect(overview.getByRole("button", { name: /Write/ })).toHaveCount(0);
  }
});

import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

/*
 * The portfolio's depth (lane m5g-portfolio): "Over time" narrowed to one underwriter, an
 * exposure view with its map, offices, and the Operations page opening the submissions
 * behind one figure. Every figure followed lands on the same count in the queue.
 */

/** Follows a count link and checks the queue opens on that many submissions. */
async function opensItsCount(page: import("@playwright/test").Page, link: import("@playwright/test").Locator) {
  const count = Number((await link.textContent())!.replace(/,/g, ""));
  expect(count).toBeGreaterThan(0);
  await link.click();
  await expect(page.getByRole("heading", { name: "Work queue", level: 1 })).toBeVisible();
  await expect(page.getByText(`${count} submission${count === 1 ? "" : "s"} match`)).toBeVisible();
}

test("over time, narrowed to one underwriter", async ({ page }) => {
  await signIn(page, "Silas Thorvaldsen");
  await page.goto("/portfolio/over-time");
  await expect(page.getByRole("figure", { name: "Quote rate by period" })).toBeVisible();
  await page.getByRole("combobox", { name: "Underwriter", exact: true }).selectOption({ label: "Priya Venkataraman" });
  await expect(page).toHaveURL(/underwriter=/);
  await page.getByRole("button", { name: "By quarter" }).click();
  await expect(page.getByRole("table", { name: "Each period's counts" }).getByRole("columnheader", { name: "Quarter" })).toBeVisible();
  const submissions = page
    .getByRole("table", { name: "Each period's counts" })
    .getByRole("link", { name: /submissions, Q\d \d{4}: open in the work queue/ })
    .first();
  await opensItsCount(page, submissions);
});

test("an exposure view with its map, and offices", async ({ page }) => {
  await signIn(page, "Silas Thorvaldsen");
  await page.goto("/portfolio/exposures?period=all&measure_line=property&measure=insured_value");
  const byState = page.getByRole("region", { name: "Total insured value by state" });
  await expect(byState.getByRole("img", { name: "Total insured value by state" })).toBeVisible();
  await expect(byState.getByText(/placed on the map/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Risks by size band" }).getByText(/Bands suggested from this view/)).toBeVisible();
  // Every cut carries its unknown; a part opens exactly its risks.
  await expect(page.getByRole("region", { name: "By construction" }).getByText("unknown", { exact: true })).toBeVisible();
  const band = page.getByRole("region", { name: "Risks by size band" }).getByRole("link").first();
  await opensItsCount(page, band);

  await page.goto("/portfolio/producers");
  await page.getByRole("button", { name: "Offices" }).click();
  await expect(page.getByRole("table", { name: "Offices" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Indicated", exact: true })).toBeVisible();
});

test("the operations page opens the submissions behind a figure", async ({ page }) => {
  await signIn(page, "Silas Thorvaldsen");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Operations" }).click();
  await expect(page.getByRole("heading", { name: "Operations", level: 1 })).toBeVisible();
  await expect(page.getByText("Nothing on this page changes a rule, a weight or a score.")).toBeVisible();
  const quoted = page
    .getByRole("table", { name: "Days from received to each milestone" })
    .getByRole("row", { name: /^Quoted/ });
  await expect(quoted.getByText(/days/)).toBeVisible();
  await opensItsCount(page, quoted.getByRole("link", { name: /with a time to quoted/ }));
  await expect(page.getByText("Quoted: time known")).toBeVisible();
});

test("an underwriter has neither the portfolio nor operations", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: "Operations" })).toHaveCount(0);
  await expect(menu.getByRole("link", { name: "Portfolio" })).toHaveCount(0);
});

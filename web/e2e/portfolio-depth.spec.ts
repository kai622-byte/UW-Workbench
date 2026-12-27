import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

/*
 * The portfolio's depth: "Over time" narrowed to one underwriter, an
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
  const origin = page.url();
  await opensItsCount(page, submissions);
  expect(new URL(page.url()).searchParams.get("returnTo")).toBe(new URL(origin).pathname + new URL(origin).search);
  await page.getByRole("link", { name: "Back to Portfolio" }).click();
  await expect(page).toHaveURL(origin);
  await expect(page.getByRole("combobox", { name: "Underwriter" })).toHaveCount(1);
  await expect(page.getByRole("button", { name: "By quarter" })).toHaveAttribute("aria-pressed", "true");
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
  const indicated = page.getByRole("columnheader", { name: "Indicated", exact: true });
  await expect(indicated).toHaveCount(0);
  await page.getByRole("combobox", { name: "Measures" }).selectOption("indications");
  await expect(indicated).toBeVisible();
  await expect(page).toHaveURL(/metrics=indications/);
  const origin = page.url();
  const offices = page.getByRole("table", { name: "Offices" });
  await opensItsCount(page, offices.getByRole("link", { name: /submissions from/ }).first());
  await page.getByRole("link", { name: "Back to Portfolio" }).click();
  await expect(page).toHaveURL(origin);
  await page.reload();
  await expect(indicated).toBeVisible();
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
  await page.getByRole("link", { name: "Back to Operations" }).click();
  await expect(page).toHaveURL(/\/operations$/);
});

test("an underwriter has neither the portfolio nor operations", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: "Operations" })).toHaveCount(0);
  await expect(menu.getByRole("link", { name: "Portfolio" })).toHaveCount(0);
});

test("annual targets separate the selected underwriter's contribution from company counts", async ({ page }) => {
  await signIn(page, "Silas Thorvaldsen");
  await page.goto("/portfolio/overview?period=last_quarter");
  const underwriter = page.getByRole("combobox", { name: "Underwriter" });
  const [selected] = await underwriter.selectOption({ label: "Priya Venkataraman" });
  await expect(underwriter).toHaveValue(selected!);
  await page.getByRole("link", { name: "Targets", exact: true }).click();
  const period = page.getByRole("combobox", { name: "Effective date" });
  await expect(period).toHaveCount(0);
  const selector = page.getByRole("combobox", { name: "Target year" });
  const year = String(Number(await selector.inputValue()) - 1);
  await selector.selectOption(year);
  await expect(selector).toHaveValue(year);
  const table = page.getByRole("table", { name: "Mix by line" });
  await expect(table.getByRole("columnheader", { name: "Priya Venkataraman’s submissions" })).toBeVisible();
  const contribution = table.getByRole("link", { name: /filtered submissions,/ }).first();
  const company = table.getByRole("link", { name: /company submissions,/ }).first();
  await expect(company).toHaveAttribute("href", /underwriter=anyone/);
  await expect(contribution).toHaveAttribute("href", /underwriter=/);
  const origin = page.url();
  await opensItsCount(page, contribution);
  const params = new URL(page.url()).searchParams;
  expect(params.get("effective_from")).toBe(`${year}-01-01`);
  expect(params.get("effective_to")).toBe(`${year}-12-31`);
  expect(params.get("underwriter")).toBe(selected);
  await page.getByRole("link", { name: "Back to Portfolio" }).click();
  await expect(page).toHaveURL(origin);
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await expect(period).toHaveValue("last_quarter");
  await expect(underwriter).toHaveValue(selected!);
});

test("active filters stay visible and main counts precede the detailed records", async ({ page }) => {
  await signIn(page, "Silas Thorvaldsen");
  await page.goto("/portfolio/overview?period=all");
  const filters = page.getByRole("button", { name: /More filters/ });
  const tier = page.getByRole("combobox", { name: "Tier", exact: true });
  await expect(tier).toHaveCount(0);
  await filters.click();
  await tier.selectOption("not_triaged");
  await filters.click();
  await expect(filters).toContainText("(1)");
  await page.reload();
  const remove = page.getByRole("button", { name: "Remove Tier filter, No tier recorded" });
  await expect(remove).toBeVisible();
  await remove.click();
  await expect(page).not.toHaveURL(/tier=/);
  const premiums = page.getByRole("table", { name: "Premiums reported" });
  await expect(premiums).toBeHidden();
  await page.getByText(/^Reported premiums \(/).click();
  await expect(premiums).toBeVisible();
  await page.getByText("Stages reached").click();
  await expect(page.getByRole("link", { name: /reached triaged/ })).toBeVisible();
});

test("a recorded-tier count stays limited to the selected tier", async ({ page }) => {
  await signIn(page, "Silas Thorvaldsen");
  await page.goto("/portfolio/over-time?tier=preferred&by=quarter");
  const table = page.getByRole("table", { name: "Each period's counts" });
  const tier = table.getByRole("link", { name: /tier recorded, Q/ }).first();
  await opensItsCount(page, tier);
  expect(new URL(page.url()).searchParams.get("tier")).toBe("preferred");
});

test("target rows outside the selected book show no matches", async ({ page }) => {
  await signIn(page, "Silas Thorvaldsen");
  await page.goto("/portfolio/targets");
  const states = page.getByRole("table", { name: "Mix by governing state" });
  // Which states have submissions in the year the page opens on depends on the day.
  const label = await states.getByRole("link", { name: /company submissions, [A-Z]{2}:/ }).first().getAttribute("aria-label");
  const state = label?.match(/submissions, ([A-Z]{2}):/)?.[1];
  await page.goto(`/portfolio/targets?state=${state}`);
  await expect(states.getByText("No matches").first()).toBeVisible();
  await expect(states.getByRole("link", { name: new RegExp(`filtered submissions, ${state}:`) })).toBeVisible();
});

test("an open count stays limited to the selected stage", async ({ page }) => {
  await signIn(page, "Silas Thorvaldsen");
  await page.goto("/portfolio/overview?stage=triaged");
  const status = page.getByRole("region", { name: "Current status" });
  await opensItsCount(page, status.getByRole("link", { name: /open, current status/ }));
  expect(new URL(page.url()).searchParams.get("stage")).toBe("triaged");
});

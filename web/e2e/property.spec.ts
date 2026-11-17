import { expect, test, type Page } from "@playwright/test";

/*
 * Property on the seeded book (lane m2i-property): the seed's property step fetched the
 * hazard and crime grades for each property submission in review. Such a submission
 * shows its insured values, how its buildings spread, its premises with their buildings,
 * and the grades, labelled synthetic. A submission with no property line shows the
 * property topics greyed. Runs on the twin with no model key.
 */

async function signIn(page: Page, name: string) {
  await page.goto("/");
  await page.getByText(name, { exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

/** Open the first submission in review whose lines do (or do not) include property. */
async function openInReview(page: Page, property: boolean) {
  await page.goto("/queue?tab=in_review");
  const rows = page.getByRole("table", { name: /Work queue/ }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  const wanted = property ? rows.filter({ hasText: "Property" }) : rows.filter({ hasNotText: "Property" });
  await expect(wanted.first()).toBeVisible();
  await wanted.first().getByRole("link").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

const topic = (page: Page, name: string) =>
  page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name, exact: true });

test("the four property topics on a seeded property submission in review", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, true);

  // The overview carries the total insured value and the grades.
  await expect(page.getByRole("heading", { name: "Insured values" })).toBeVisible();
  await expect(page.getByText(/premises, \d+ buildings?/).first()).toBeVisible();

  await topic(page, "Insured values").click();
  const values = page.getByRole("region", { name: "Insured values" });
  await expect(values.getByText("Average per building")).toBeVisible();
  await expect(values.getByRole("figure", { name: "Total insured value by premises" })).toBeVisible();
  await values.getByRole("combobox", { name: "Measure" }).selectOption("contents");
  await expect(values.getByRole("figure", { name: "Contents by premises" })).toBeVisible();

  await topic(page, "Construction and protection").click();
  const built = page.getByRole("region", { name: "Construction and protection" });
  await expect(built.getByRole("figure", { name: "Buildings by construction" })).toBeVisible();
  await expect(built.getByRole("figure", { name: "Buildings by sprinklered" })).toBeVisible();
  await expect(built.getByText("Year built")).toBeVisible();

  await topic(page, "Premises").click();
  const premises = page.getByRole("region", { name: "Premises" });
  const rows = premises.getByRole("table", { name: "Premises" }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  await rows.first().getByRole("button").first().click();
  await expect(premises.getByRole("region", { name: "Building 1" })).toBeVisible();
  await expect(premises.getByRole("region", { name: "Building 1" }).getByText("Building value")).toBeVisible();
  // A filter that matches nothing says so.
  await premises.getByRole("combobox", { name: "Sprinklered" }).selectOption("partly");
  await expect(premises.getByText(/No premises match these filters|of \d+ premises/).first()).toBeVisible();
  await premises.getByRole("button", { name: "Clear filters" }).click();

  await topic(page, "Hazard and crime grades").click();
  const grades = page.getByRole("region", { name: "Hazard and crime grades" });
  await expect(grades.getByText("Synthetic", { exact: true })).toBeVisible();
  await expect(grades.getByText(/^Fetched /)).toBeVisible();
  await expect(grades.getByRole("region", { name: "Hazards" }).getByText("Storm surge")).toBeVisible();
  await expect(grades.getByRole("region", { name: "Crime" }).getByText("Burglary")).toBeVisible();
  await grades.getByRole("button", { name: "Refresh" }).click();
  await expect(grades.getByText(/fetched \d+ times/)).toBeVisible();
});

test("a submission with no property line shows the property topics greyed", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, false);
  await expect(topic(page, "Insured values")).toBeDisabled();
  await expect(topic(page, "Construction and protection")).toBeDisabled();
  await expect(topic(page, "Hazard and crime grades")).toBeDisabled();
});

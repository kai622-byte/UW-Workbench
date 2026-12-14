import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

/*
 * The portfolio on the seeded book: the views behind one filter
 * bar, one count followed through to the work queue, and a target set by the CUO.
 */

test("the views, and a count followed through to the queue", async ({ page }) => {
  await signIn(page, "Silas Thorvaldsen");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Portfolio" }).click();
  await expect(page.getByRole("heading", { name: "Portfolio", level: 1 })).toBeVisible();
  await expect(page.getByLabel("Effective date")).toHaveValue("");

  // Overview: the flow, labelled as resting on the synthetic history.
  const flow = page.getByRole("region", { name: "From submissions to bound" });
  await expect(flow.getByText("Quoted", { exact: true })).toBeVisible();
  await expect(page.getByText("Synthetic history").first()).toBeVisible();

  // Exposures, the insured's figures: a measure by state and industry type, with what lacks it.
  await page.getByRole("link", { name: "Exposures" }).click();
  await page.getByRole("button", { name: "The insured's figures" }).click();
  await page.getByLabel("Measure").selectOption("total_insured_value");
  await expect(page.getByText(/do not request property/)).toBeVisible();
  await expect(page.getByRole("table", { name: /by governing state/i })).toBeVisible();

  // Targets: the seeded targets beside the counts.
  await page.getByRole("link", { name: "Targets" }).click();
  await expect(page.getByRole("table", { name: "Mix by line" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Mix by line" }).getByText("no target")).toHaveCount(0);

  // Team: a row opens to its months.
  await page.getByRole("link", { name: "Team" }).click();
  const team = page.getByRole("table", { name: "Underwriters" });
  await team.getByRole("button", { name: /Priya Venkataraman/ }).click();
  await expect(page.getByRole("table", { name: /Monthly counts by tier for Priya/ })).toBeVisible();

  // Producers: brokers with triage's hit ratio, then producers.
  await page.getByRole("link", { name: "Producers" }).click();
  const brokers = page.getByRole("table", { name: "Brokers" });
  await expect(brokers.getByText("not enough history").first()).toBeVisible();
  await page.getByRole("button", { name: "Producers" }).click();
  await expect(page.getByRole("table", { name: "Producers" })).toBeVisible();

  // The hand-off test can record a new bound outcome between reading the count
  // and opening the queue. Use the previous quarter's closed history for this comparison.
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(flow).toBeVisible();
  await page.getByLabel("Effective date").selectOption("last_quarter");
  const bound = page
    .getByRole("region", { name: "From submissions to bound" })
    .getByRole("link", { name: /^\d+ bound: open in the work queue$/ });
  await expect(bound).toHaveAttribute("href", /effective_to=/);
  const count = Number((await bound.textContent())!.replace(/,/g, ""));
  expect(count).toBeGreaterThan(0);
  await bound.click();
  await expect(page.getByRole("heading", { name: "Work queue", level: 1 })).toBeVisible();
  await expect(page.getByText("With a bound outcome")).toBeVisible();
  await expect(page.getByText(`${count} submission${count === 1 ? "" : "s"} match`)).toBeVisible();
});

test("the CUO sets a target and sees the mix against it", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");
  await page.goto("/cuo/targets");
  await expect(page.getByRole("heading", { name: "Portfolio targets" })).toBeVisible();
  const form = page.getByRole("form", { name: "Set a target" });
  await form.getByLabel("By", { exact: true }).selectOption("state");
  await form.getByLabel("For", { exact: true }).fill("NV");
  await form.getByLabel("Counting").selectOption("bound");
  await form.getByLabel(/^Target for/).fill("5");
  await form.getByRole("button", { name: "Set the target" }).click();
  await expect(form.getByText("Saved and logged")).toBeVisible();
  await expect(page.getByRole("table", { name: /Portfolio targets for/ }).getByRole("cell", { name: "NV", exact: true })).toBeVisible();

  await page.getByRole("link", { name: "Targets view" }).click();
  const states = page.getByRole("table", { name: "Mix by governing state" });
  // The target for the year, then what it expects by today beside it.
  await expect(states.getByRole("row").filter({ hasText: "NV" }).getByRole("cell", { name: /^5\s*\(/ }).first()).toBeVisible();
});

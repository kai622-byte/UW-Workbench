import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

/*
 * Clearance on the seeded book (lane m2a-clearance): the generator plants a competing
 * broker (and, from generator 0.6.0, two wholesale cases read as competing brokers), which
 * wait on a person in the clearance queue. Resolving it with "This one
 * proceeds" clears this submission and ends the other as blocked.
 */

test("resolving a competing-broker flag changes both submissions", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Clearance" }).click();
  await expect(page.getByRole("heading", { name: "Clearance", level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Waiting on a person \d+$/ })).toHaveAttribute(
    "aria-current",
    "page",
  );

  const row = page.getByRole("row").filter({ hasText: "Competing broker" }).first();
  await expect(row).toBeVisible();
  const links = row.getByRole("link");
  const thisName = (await links.nth(0).textContent())!;
  const thisHref = (await links.nth(0).getAttribute("href"))!;
  const otherHref = (await links.nth(1).getAttribute("href"))!;

  // Every choice needs a reason first.
  const proceeds = row.getByRole("button", { name: "This one proceeds" });
  await expect(proceeds).toBeDisabled();
  await row.getByPlaceholder("Why, for the log").fill("The insured named this broker of record");
  await proceeds.click();
  // Its row leaves the queue; the seeded book holds other competing-broker flags too
  // (generator 0.6.0's wholesale cases).
  await expect(
    page.getByRole("row").filter({ hasText: "Competing broker" }).filter({ hasText: thisName }),
  ).toHaveCount(0);

  await page.getByRole("button", { name: /^Resolved \d+$/ }).click();
  const resolved = page.getByRole("row").filter({ hasText: thisName });
  await expect(resolved.getByText("This one proceeds")).toBeVisible();
  await expect(resolved.getByText("The insured named this broker of record")).toBeVisible();

  await page.goto(thisHref);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(thisName);
  // Cleared, and triaged straight after once triage's listener has run (m2c-triage).
  await expect(page.locator("header").getByText(/^(Cleared|Triaged)$/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Clearance" })).toContainText("This one proceeds");

  await page.goto(otherHref);
  await expect(page.locator("header").getByText("Blocked at clearance")).toBeVisible();
});

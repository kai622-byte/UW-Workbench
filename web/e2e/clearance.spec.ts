import { expect, test, type Page } from "@playwright/test";

import { signIn } from "./helpers";

/*
 * Clearance on the seeded book (lane m2a-clearance): the generator plants a competing
 * broker (and, from generator 0.6.0, a wholesale case for a different retailer), which
 * wait on a person in the clearance queue. Resolving one with "The other proceeds" ends
 * this submission as blocked and leaves the other as it was. Letting this one proceed
 * displaces a cleared broker, which needs a broker of record letter
 * (clearance-depth.spec.ts).
 */

/** A plain competing-broker flag (no incumbent) on a file that carries no letter. */
async function plainCompeting(page: Page): Promise<string> {
  return page.evaluate(async () => {
    const headers = { "X-Workbench-Session": localStorage.getItem("uw.session.token") ?? "" };
    const queue = (await (await fetch("/api/clearance?tab=waiting&page_size=200", { headers })).json()) as {
      items: { submission: { insured_name: string; id: string }; item: { finding: { kind: string; basis: Record<string, unknown> } } }[];
    };
    for (const row of queue.items) {
      if (row.item.finding.kind !== "competing_broker" || row.item.finding.basis.incumbent) continue;
      const c = (await (await fetch(`/api/submissions/${row.submission.id}/clearance`, { headers })).json()) as {
        letter_documents: unknown[];
      };
      if (c.letter_documents.length === 0) return row.submission.insured_name;
    }
    throw new Error("no plain competing-broker flag without a letter in the seeded book");
  });
}

test("resolving a competing-broker flag changes both submissions", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Clearance" }).click();
  await expect(page.getByRole("heading", { name: "Clearance", level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Waiting on a person \d+$/ })).toHaveAttribute(
    "aria-current",
    "page",
  );

  const insured = await plainCompeting(page);
  const row = page.getByRole("row").filter({ hasText: "Competing broker" }).filter({ hasText: insured }).first();
  await expect(row).toBeVisible();
  const links = row.getByRole("link");
  const thisName = (await links.nth(0).textContent())!;
  const thisHref = (await links.nth(0).getAttribute("href"))!;

  // Every choice needs a reason first.
  const otherProceeds = row.getByRole("button", { name: "The other proceeds" });
  await expect(otherProceeds).toBeDisabled();
  await row.getByPlaceholder("Why, for the log").fill("The insured stays with the other broker");
  await otherProceeds.click();
  // Its row leaves the queue; the seeded book holds other competing-broker flags too.
  await expect(
    page.getByRole("row").filter({ hasText: "Competing broker" }).filter({ hasText: thisName }),
  ).toHaveCount(0);

  await page.getByRole("button", { name: /^Resolved \d+$/ }).click();
  const resolved = page.getByRole("row").filter({ hasText: thisName });
  await expect(resolved.getByText("The other proceeds").first()).toBeVisible();
  await expect(resolved.getByText("The insured stays with the other broker").first()).toBeVisible();

  await page.goto(thisHref);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(thisName);
  await expect(page.locator("header").getByText("Blocked at clearance")).toBeVisible();
  await expect(page.getByRole("region", { name: "Clearance" })).toContainText("The other proceeds");
});

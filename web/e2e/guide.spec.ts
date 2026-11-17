import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

/*
 * The appetite guide uploaded (`m2h-appetite-upload`), on the test twin, which never has a
 * model key: the configuration owner uploads the guide as a PDF, is told the rules could
 * not be drafted, and walks through its passages anyway: marks one as needing no rule and
 * adds a rule by hand from another. Then the draft is discarded, so a second run starts
 * from the same place. Drafting itself is tested in the API's tests with the answer-key
 * stand-in, which never runs in the product.
 */

const GUIDE_PDF = fileURLToPath(
  new URL("../../synth/uw_synth/inputs/appetite-guide.pdf", import.meta.url),
);

test.use({ trace: "retain-on-failure" });

async function signIn(page: Page, name: string) {
  await page.goto("/");
  await page.getByText(name, { exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

test("upload a guide and walk through its passages without a model", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: / view$/ }).click();
  await page.getByRole("navigation", { name: "Panels" }).getByRole("link", { name: "Appetite guide" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Appetite guide" })).toBeVisible();

  const uploaded = page.waitForResponse(
    (r) => r.url().endsWith("/api/guide/upload") && r.request().method() === "POST",
  );
  await page.getByLabel("Appetite guide file").setInputFiles(GUIDE_PDF);
  expect((await uploaded).status(), "the guide uploads").toBe(201);

  // No model on the twin: drafting says so, and offers to try again.
  await expect(page.getByText(/^The rules could not be drafted:/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("button", { name: "Draft again" })).toBeVisible();
  await expect(page.getByText(/passages 93, not covered 93/)).toBeVisible();

  // The first step: the sentences before the first class, as in the file.
  const walk = page.getByRole("region", { name: "Walk-through" });
  await expect(walk.getByText(/^Step 1 of 16:/)).toBeVisible();
  await expect(walk.getByRole("list", { name: "As in the file" })).toContainText("SYNTHETIC DEMO.");

  // One passage needs no rule.
  const first = walk.getByRole("listitem", { name: "Passage: SYNTHETIC DEMO." });
  await first.getByRole("button", { name: "No rule needed" }).click();
  await expect(first.getByText("No rule needed", { exact: true })).toBeVisible();
  await expect(page.getByText(/not covered 92, no rule needed 1/)).toBeVisible();

  // A rule by hand from the next one, worded by the API.
  await walk.getByRole("button", { name: "Next" }).click();
  await expect(walk.getByText(/^Step 2 of 16: Construction › Alarm contractors/)).toBeVisible();
  const item = walk.getByRole("listitem", { name: "Passage: Auto: Undesirable" });
  await item.getByRole("button", { name: "Add a rule" }).click();
  const form = item.getByRole("form", { name: "Add a rule" });
  await form.getByLabel("Name").fill("Alarm contractors: commercial auto");
  await form.getByLabel("Line").selectOption("commercial_auto");
  // With nothing drafted the draft has no industry types yet, so the rule tests another field.
  await form.getByLabel("Field 1").selectOption("governing_state");
  await form.getByLabel("Comparison 1").selectOption("equals");
  await form.getByLabel("Value 1").fill("NY");
  await form.getByLabel("Then").selectOption("decline");
  await form.getByLabel("Message").fill("Undesirable");
  await form.getByRole("button", { name: "Add the rule" }).click();
  await expect(item.getByRole("listitem", { name: "Rule: Alarm contractors: commercial auto" })).toContainText(
    "On commercial auto, when the governing state is NY: Adverse (suggest declining this line).",
  );

  // Coverage: every passage, covered by a rule, by a note, or not.
  const coverage = page.getByRole("region", { name: "Coverage" });
  await expect(coverage.getByText(/^1 of 93 passages covered · no rule needed 1 · not covered 91/)).toBeVisible();
  await coverage.getByRole("button", { name: "Show the coverage" }).click();
  await coverage.getByLabel("Only what is not covered").check();
  await expect(coverage.getByText("Covered by a rule")).toHaveCount(0);
  await expect(coverage.getByText("Not covered", { exact: true })).toHaveCount(91);

  await page.getByRole("button", { name: "Discard draft" }).click();
  await expect(page.getByText("Discarded", { exact: true }).first()).toBeVisible();
});

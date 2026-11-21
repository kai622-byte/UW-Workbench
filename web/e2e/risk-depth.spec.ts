import { expect, test, type Page } from "@playwright/test";

import { signIn } from "./helpers";

/*
 * The risk stage's depth (lane m5d-risk) on the seeded book: the Exposure topic with a row
 * removed and restored, a named insured added (and removed again), the developed and
 * trended view of the loss runs, and a draft for the broker written and copied. Nothing
 * is sent. Runs on the twin with no model key: nothing here asks a model.
 */

/** The last submission in review, opened: other files' tests take the first, and the
 * version guard would refuse one of two changes made at once to the same file. */
async function openInReview(page: Page, topicKey: string) {
  await page.goto("/queue?tab=in_review");
  const links = page.getByRole("table", { name: /Work queue/ }).getByRole("link");
  await expect(links.first()).toBeVisible();
  const href = await links.last().getAttribute("href");
  // Straight to the topic through the address, as a link to it would.
  await page.goto(`${href?.split("?")[0]}?topic=${topicKey}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

const stamp = () => Date.now().toString(36);

test("the Exposure topic removes a row with a reason and restores it", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, "liability_classes");
  const region = page.getByRole("region", { name: "Exposure" });
  await expect(region.getByRole("heading", { name: "Exposure", exact: true })).toBeVisible();
  await expect(region.getByText(/each measure apart/)).toBeVisible();
  const table = region.getByRole("table", { name: /exposure rows/ }).first();
  const row = table.locator("tbody tr").filter({ has: page.getByRole("button", { name: "Remove…" }) }).first();
  await row.getByRole("button", { name: "Remove…" }).click();
  const reason = `Counted twice (browser test ${stamp()})`;
  const form = region.getByRole("form", { name: /Why remove/ });
  await form.getByRole("textbox").fill(reason);
  await form.getByRole("button", { name: "Remove" }).click();
  const removed = table.locator("tbody tr").filter({ hasText: reason });
  await expect(removed.getByText(`Removed: ${reason}`)).toBeVisible();
  // Restore it, so the twin's book is as it was.
  await removed.getByRole("button", { name: "Restore" }).click();
  await expect(table.getByText(`Removed: ${reason}`)).toHaveCount(0);
});

test("a named insured is added under the first named insured, then removed", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, "named_insureds");
  const region = page.getByRole("region", { name: "Named insureds" });
  await region.getByRole("button", { name: "Add an organisation" }).click();
  const form = region.getByRole("form", { name: "Add an organisation to cover" });
  const name = `Browsertest Holdings ${stamp()} LLC`;
  await form.getByLabel(/Name/).fill(name);
  await form.getByLabel(/Relation/).selectOption("affiliate");
  await form.getByRole("button", { name: "Add" }).click();
  const added = region.getByRole("listitem").filter({ hasText: name });
  await expect(added).toBeVisible();
  await expect(added.getByText("affiliate")).toBeVisible();
  await expect(added.getByText(/Given by/)).toBeVisible();
  await added.getByRole("button", { name: "Remove…" }).click();
  const why = region.getByRole("form", { name: `Why remove ${name}` });
  await why.getByRole("textbox").fill("Added by the browser test");
  await why.getByRole("button", { name: "Remove" }).click();
  await expect(added.getByText("Removed: Added by the browser test")).toBeVisible();
});

test("the loss runs show a developed and trended view that names its factor table", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, "loss_runs");
  const region = page.getByRole("region", { name: "Loss runs" });
  await expect(region.getByRole("table", { name: "Losses by line and policy year" })).toBeVisible();
  await region.getByRole("button", { name: "Developed and trended" }).click();
  await expect(region.getByRole("table", { name: /developed and trended by line/ })).toBeVisible();
  await expect(region.getByText(/factor table \d+/)).toBeVisible();
  await expect(region.getByText(/never a premium/)).toBeVisible();
  await region.getByRole("button", { name: "As reported: undeveloped, untrended" }).click();
  await expect(region.getByRole("table", { name: "Losses by line and policy year" })).toBeVisible();
});

test("a draft for the broker is written from what is missing and copied; nothing is sent", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await signIn(page, "Priya Venkataraman");
  await openInReview(page, "drafts");
  const region = page.getByRole("region", { name: "Drafts for the broker" });
  await expect(region.getByRole("heading", { name: "What is missing" })).toBeVisible();
  const form = region.getByRole("form", { name: "Write a draft" });
  const before = await region.locator("[data-draft]").count();
  await form.getByLabel("Template").selectOption("missing_information");
  await form.getByRole("button", { name: "Write the draft" }).click();
  // The new draft comes first, above any written before it.
  await expect(region.locator("[data-draft]")).toHaveCount(before + 1);
  const draft = region.locator("[data-draft]").first();
  await expect(draft.getByText("Missing information")).toBeVisible();
  await expect(draft.getByText(/Thank you for the submission/)).toBeVisible();
  await draft.getByRole("button", { name: "Copy" }).click();
  await expect(draft.getByText(/^Copied/)).toBeVisible();
  await expect(draft.getByText("Not available yet")).toBeVisible();
  await expect(region.getByRole("button", { name: /send/i })).toHaveCount(0);
});

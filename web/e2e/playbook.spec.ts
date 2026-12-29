import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

import { plantedClaimFile, signIn, topic } from "./helpers";

/*
 * The playbook, on the test twin, which never has a model key. The seed
 * approved the expected playbook. The configuration owner uploads the playbook again, is
 * told it could not be drafted, and walks through it by hand: a rule that may only flag
 * or comment, written from a passage. The draft is then discarded, so a second run starts
 * from the same place. Then an underwriter opens the submission whose loss run holds the
 * planted claim: the Triage topic offers to read it for the playbook, and says plainly
 * that no model is configured to read it.
 *
 * A flag a model spotted cannot be seeded on the twin: the seed reads only from recorded
 * responses, which match the book only on the day they were recorded, and the twin is
 * built on another day. Spotting, confirming and dismissing are tested in the API's tests
 * with the answer-key stand-in, which never runs in the product.
 */

const PLAYBOOK = fileURLToPath(new URL("../../synth/uw_synth/inputs/playbook.xlsx", import.meta.url));

test.use({ trace: "retain-on-failure" });

test("upload the playbook and walk through it by hand without a model", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: / view$/ }).click();
  await page.getByRole("navigation", { name: "Panels" }).getByRole("link", { name: "Playbook" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Playbook" })).toBeVisible();

  const uploaded = page.waitForResponse(
    (r) => r.url().includes("/api/guide/upload?kind=playbook") && r.request().method() === "POST",
  );
  await page.getByLabel("Playbook file").setInputFiles(PLAYBOOK);
  expect((await uploaded).status(), "the playbook uploads").toBe(201);

  // No model on the twin: drafting says so, and every passage waits.
  await expect(page.getByText(/^The rules could not be drafted:/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/passages 109, not covered 109/)).toBeVisible();

  const walk = page.getByRole("region", { name: "Walk-through" });
  await expect(walk.getByText(/^Step 1 of \d+: All industries/)).toBeVisible();
  await expect(walk.getByRole("heading", { name: "In the playbook" })).toBeVisible();

  // A rule by hand from a passage: a playbook rule raises a red or a green flag, or comments.
  const item = walk.getByRole("listitem", { name: /^Passage: General Liability: Three or more general liability claims/ });
  await item.getByRole("button", { name: "Add a rule" }).click();
  const form = item.getByRole("form", { name: "Add a rule" });
  const then = form.getByLabel("Then");
  await expect(then.locator("option")).toHaveText(["Red flag", "Green flag", "Note"]);
  await expect(form.getByLabel("Points")).toHaveCount(0);
  await form.getByLabel("Name").fill("All industries: general liability");
  await form.getByLabel("Line").selectOption("general_liability");
  await form.getByLabel("Field 1").selectOption("claims_5y_count");
  await form.getByLabel("Comparison 1").selectOption("greater_than");
  await form.getByLabel("Value 1").fill("2");
  await then.selectOption("flag");
  await form.getByLabel("Message").fill("Three or more general liability claims in five years");
  await form.getByRole("button", { name: "Add the rule" }).click();
  await expect(
    item.getByRole("listitem", { name: "Rule: All industries: general liability" }),
  ).toBeVisible();
  await expect(page.getByText(/passages 109, not covered 108/)).toBeVisible();

  await page.getByRole("button", { name: "Discard draft" }).click();
  await expect(page.getByText("Discarded", { exact: true }).first()).toBeVisible();
});

test("the Triage topic offers to read the planted submission for the playbook", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const planted = await plantedClaimFile(page);
  await page.goto(`/submissions/${planted.id}`);
  await expect(page.getByRole("heading", { level: 1, name: planted.insured })).toBeVisible();
  await topic(page, "Triage").click();
  await page.getByRole("heading", { name: "Flags from the playbook", level: 4 }).click();
  const flags = page.getByRole("region", { name: "Flags from the playbook" });
  await expect(flags.getByText(/^Not read for the playbook yet\./)).toBeVisible();
  await flags.getByRole("button", { name: "Read for the playbook" }).click();
  await expect(flags.getByText(/No language model is configured/)).toBeVisible({ timeout: 30_000 });
});

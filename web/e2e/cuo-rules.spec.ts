import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

/*
 * The appetite rules end to end (`m2b-rules`): the configuration owner loads the
 * expected rules file, adds a rule by hand, confirms everything and submits; the head of
 * the profit centre approves, and it becomes the current version. Role titles are data,
 * so the test finds the view by its pattern, not by a title.
 */

const RULES_FILE = fileURLToPath(
  new URL("../../synth/uw_synth/inputs/appetite-rules.xlsx", import.meta.url),
);

// Keep a trace when it fails, so a failure on the Azure twin shows its network calls.
test.use({ trace: "retain-on-failure" });

async function signIn(page: Page, name: string) {
  await page.goto("/");
  await page.getByText(name, { exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

test("load, confirm and submit as the owner; approve as the approver", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: / view$/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: / view$/ })).toBeVisible();

  // Load the expected rules: a draft with 90 undecided rules.
  const loaded = page.waitForResponse(
    (r) => r.url().endsWith("/api/config/versions/load") && r.request().method() === "POST",
  );
  await page.getByLabel("Rules file").setInputFiles(RULES_FILE);
  expect((await loaded).status(), "the rules file loads").toBe(201);
  const summary = page.getByText(/^90 rules · undecided 90/);
  await expect(summary).toBeVisible();
  const name = (await page.getByText(/^Appetite rules v\d+$/).first().textContent()) ?? "";

  // Regression: ISSUE-002 — the version's SIC mapping rows could not be seen, only counted
  // Found by /qa on 2026-11-17
  await page.getByRole("button", { name: "Show the SIC codes" }).click();
  const mapping = page.getByRole("table", { name: /^SIC codes of / });
  await expect(mapping.getByRole("row")).toHaveCount(41); // the header and 40 codes
  await page.getByRole("button", { name: "Hide the SIC codes" }).click();

  // A rule of one's own, by hand.
  await page.getByRole("button", { name: "Add a rule" }).click();
  const form = page.getByRole("form", { name: "Add a rule" });
  await form.getByLabel("Name").fill("Old buildings");
  await form.getByLabel("Applies to").selectOption("building");
  await form.getByLabel("Field 1").selectOption("year_built");
  await form.getByLabel("Comparison 1").selectOption("less_than");
  await form.getByLabel("Value 1").fill("1950");
  await form.getByLabel("Then").selectOption("flag");
  await form.getByLabel("Message").fill("Built before 1950");
  // Regression: ISSUE-003 — negative points reached the API and came back as a bare
  // "Unprocessable Content"; the field now refuses them before the form is sent.
  // Found by /qa on 2026-11-17
  await form.getByLabel("Points").fill("-5");
  expect(await form.getByLabel("Points").evaluate((el: HTMLInputElement) => el.validity.valid)).toBe(false);
  await form.getByLabel("Points").fill("10");
  await form.getByRole("button", { name: "Add the rule" }).click();
  const row = page.getByRole("row", { name: /Old buildings/ });
  await page.getByLabel("Search rules").fill("old buildings");
  await expect(row).toContainText(
    "On any building (property), when the year built is less than 1950: Caution.",
  );
  await expect(row).toContainText("10 off");

  await page.getByRole("button", { name: "Confirm all undecided" }).click();
  await expect(page.getByText(/^91 rules · undecided 0/)).toBeVisible();
  await page.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText("Waiting for approval", { exact: true })).toBeVisible();

  // The approver sees it waiting and approves it.
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "Silas Thorvaldsen");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Approvals/ }).click();
  const waiting = page.getByRole("listitem").filter({ hasText: name });
  await expect(waiting).toContainText("submitted by Margarethe Oyelaran");
  await waiting.getByRole("button", { name: "Approve" }).click();
  await expect(waiting).toHaveCount(0);

  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: / view$/ }).click();
  // It is now the current version (an earlier run may have left other versions about).
  await expect(page.getByRole("combobox", { name: "Version" })).toContainText(`${name}: current`);
});

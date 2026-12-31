import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

import { everyonesQueue, openRolePicker, signIn } from "./helpers";

/*
 * Runs against a freshly deployed app with the seeded synthetic book and no language
 * model (the review link's test twin is never given an API key). It checks what a
 * reviewer relies on: signing in, the work queue, the submission and review screens,
 * the permissions the API reports, and that an uploaded email is stored and waits for
 * a person instead of being guessed at. Reading documents needs a model and is
 * measured by the accuracy report (make eval), not here.
 */

const EMAIL = fileURLToPath(
  new URL("./fixtures/broker-email.eml", import.meta.url),
);

test("the API answers with its database and document storage", async ({
  request,
}) => {
  const response = await request.get("/api/health");
  expect(response.ok()).toBeTruthy();
  const health = await response.json();
  expect(health).toMatchObject({ status: "ok", database: "ok" });
  // "ok" is Blob Storage on Azure; "local" is a folder, when rehearsing on a laptop.
  expect(["ok", "local"]).toContain(health.storage);
});

test("sign-in offers four main roles and one choice per role when expanded", async ({ page }) => {
  const { choices, more } = await openRolePicker(page);
  await expect(page.getByRole("heading", { name: "Choose a role", level: 1 })).toBeVisible();
  await expect(more).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByRole("button")).toHaveCount(5);
  const visible = [];
  for (const { name, button } of choices) {
    if (await button.isVisible()) visible.push(name);
  }
  expect(visible.sort()).toEqual(["Constance Achterberg", "Margarethe Oyelaran", "Priya Venkataraman", "Silas Thorvaldsen"]);

  await more.press("Enter");
  await expect(more).toHaveAttribute("aria-expanded", "true");
  expect(choices).toHaveLength(8);
  await expect(page.getByRole("button")).toHaveCount(choices.length + 1);
  for (const { name, email, button } of choices) {
    await expect(button).toBeVisible();
    await expect(page.getByText(name)).toHaveCount(0);
    await expect(page.getByText(email)).toHaveCount(0);
  }
});

test("an underwriter sees the seeded work queue and a submission", async ({
  page,
}) => {
  await signIn(page, "Priya Venkataraman");
  await page.getByRole("link", { name: "Work queue" }).click();
  // Every tab says how many it holds. Triage's seed step scored the cleared book, so there
  // is something ready to work.
  await expect(page.getByRole("button", { name: /^Arriving \d+$/ })).toBeVisible();
  await page.getByRole("button", { name: /^To work \d+$/ }).click();
  await expect(page.getByRole("button", { name: /^To work \d+$/ })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await page.getByRole("row").nth(1).getByRole("link").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  // The submission opens as a file: topics down the side, the overview first.
  const topics = page.getByRole("navigation", { name: "Topics" });
  await expect(topics.getByRole("button", { name: "Overview" })).toHaveAttribute(
    "aria-current",
    "location",
  );
  await topics.getByRole("button", { name: "Coverages" }).click();
  await expect(
    page.getByRole("region", { name: "Coverages" }).getByText("Coverages requested"),
  ).toBeVisible();
  await expect(topics.getByRole("button", { name: "Coverages" })).toHaveAttribute(
    "aria-current",
    "location",
  );
  // Whose it is shows in the header. "Assign to me" is only for the underwriter who
  // brought it in (depth contract section 11); the seeded book came in with no one's.
  await expect(page.locator("main header").getByText(/^SUB-\d{4}-\d+ · (Assigned to .+|Unassigned) · /)).toBeVisible();
});

test("a value is confirmed on the review screen", async ({ page }) => {
  await signIn(page, "Dexter Lindgren");
  await page.getByRole("link", { name: "Work queue" }).click();
  // Start with the seeded documents. Other tests deliver new files without
  // document evidence, which can take the top spot under the usual ordering.
  await page.goto(everyonesQueue("tab=arriving&sort=reference&order=asc"));
  await expect(page.getByRole("button", { name: /^Arriving \d+$/ })).toHaveAttribute("aria-current", "page");
  await page.getByRole("row").nth(1).getByRole("link").first().click();
  await page
    .getByRole("link", { name: "Review values against their source" })
    .click();
  const values = page.getByRole("region", { name: "Extracted values" });
  await expect(values).toBeVisible();

  const proposed = values.getByRole("button", { name: /From AI, not yet confirmed by a person$/ }).first();
  await proposed.click();
  await values.getByRole("button", { name: "Confirm", exact: true }).click();
  await expect(values.getByRole("button", { name: /Confirmed by a person$/ }).first()).toBeVisible();
});

test("a reader without the permission sees the evidence but no review actions", async ({
  page,
}) => {
  await signIn(page, "Ignatius Bello");
  await page.getByRole("link", { name: "Work queue" }).click();
  // A seeded file whose values were read from its documents (one delivered by another
  // test has none to review), whatever order the queue shows them in.
  await page.goto(everyonesQueue("tab=all&q=SUB-"));
  const links = page.getByRole("table", { name: /Work queue/ }).locator("tbody a[href^='/submissions/']");
  await expect(links.first()).toBeVisible();
  const hrefs = await links.evaluateAll((all) => all.map((a) => a.getAttribute("href") ?? ""));
  const values = page.getByRole("region", { name: "Extracted values" });
  for (const href of hrefs) {
    await page.goto(href);
    await page.getByRole("link", { name: "Review values against their source" }).click();
    const reviewable = values.getByRole("button", { name: /(From AI, not yet confirmed|Confirmed) by a person$/ }).first();
    await expect(reviewable.or(values.getByText("No source given").first())).toBeVisible();
    if (await reviewable.isVisible()) break;
  }
  await values
    .getByRole("button", { name: /(From AI, not yet confirmed|Confirmed) by a person$/ })
    .first()
    .click();
  await expect(values.getByText("Read by")).toBeVisible();
  await expect(
    values.getByRole("button", { name: "Confirm", exact: true }),
  ).toHaveCount(0);
  await expect(values.getByRole("button", { name: "Correct" })).toHaveCount(0);

  await page.getByRole("link", { name: "Intake" }).click();
  await expect(page.getByRole("heading", { name: "Intake" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Upload email/ })).toHaveCount(
    0,
  );
});

test("an uploaded email is stored and, with no model, waits for a person", async ({
  page,
  browser,
}) => {
  await signIn(page, "Dexter Lindgren");
  await page.getByRole("link", { name: "Intake" }).click();
  await expect(page.getByRole("status")).toContainText(
    "Automatic reading is unavailable",
  );

  await page.getByLabel("Email files to upload").setInputFiles(EMAIL);
  const row = page.getByRole("row").filter({ hasText: "Netherby Supply Co." });
  // The first email a fresh app reads takes longer while it warms up.
  await expect(row.getByText("Review needed")).toBeVisible({ timeout: 90_000 });
  await expect(row).toContainText("3 attachments");
  await expect(
    page.getByText(
      "The email has not been read: No language model is configured",
    ),
  ).toBeVisible();

  // The email has its own page: its attachments, stored but not read, and why it waits.
  await row.getByRole("link", { name: /Netherby Supply Co\./ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Netherby Supply Co.",
  );
  await expect(page.getByText("3 stored unchanged")).toBeVisible();
  await expect(page.getByText("Not classified yet")).toHaveCount(3);
  await expect(page.getByLabel("Why this email needs review")).toContainText(
    "No language model is configured",
  );

  // Each attachment can be looked at on the page, or saved unchanged.
  await page
    .getByRole("button", {
      name: "netherby_supply_co_application.pdf",
      exact: true,
    })
    .click();
  const pdf = page.getByRole("region", {
    name: "Preview of netherby_supply_co_application.pdf",
  });
  await expect(pdf.getByText(/Page 1 of \d+/).first()).toBeVisible();
  await page.getByRole("button", { name: "Hide preview" }).click();
  await page
    .getByRole("button", {
      name: "netherby_supply_co_statement_of_values.xlsx",
      exact: true,
    })
    .click();
  await expect(
    page
      .getByRole("region", { name: /statement_of_values/ })
      .getByRole("table"),
  ).toBeVisible();
  const saved = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download netherby_supply_co_loss_runs.pdf" })
    .click();
  expect((await saved).suggestedFilename()).toBe(
    "netherby_supply_co_loss_runs.pdf",
  );
  await page.getByRole("link", { name: "Intake" }).first().click();

  // The same email again is recognised and not stored twice.
  await page.getByLabel("Email files to upload").setInputFiles(EMAIL);
  await expect(
    page.getByText("had been received before and were not stored again"),
  ).toBeVisible();

  // Anyone else who presses delete is told who can.
  const other = await (await browser.newContext()).newPage();
  await signIn(other, "Priya Venkataraman");
  await other.getByRole("link", { name: "Intake" }).click();
  await other.getByRole("link", { name: /Netherby Supply Co\./ }).click();
  await expect(other.getByText("uploaded by Dexter Lindgren")).toBeVisible();
  await other.getByRole("button", { name: "Delete this email" }).click();
  await expect(other.getByRole("alert")).toContainText(
    "Only Dexter Lindgren, who uploaded this email, or an underwriting manager can delete it",
  );
  await other.context().close();

  // Whoever uploaded it can delete it, with a reason; it leaves the list.
  await row.getByRole("link", { name: /Netherby Supply Co\./ }).click();
  await page.getByRole("button", { name: "Delete this email" }).click();
  await page.getByLabel("Reason for deleting").fill("Browser test clean-up");
  await page.getByRole("button", { name: "Delete for good" }).click();
  await expect(
    page.getByText("The email was deleted, with its documents and every value read from it."),
  ).toBeVisible();
  await expect(
    page.getByRole("row").filter({ hasText: "Netherby Supply Co." }),
  ).toHaveCount(0);
});

test("light or dark is saved on the account and kept for the sign-in page", async ({
  page,
}) => {
  const theme = () =>
    page.evaluate(() => document.documentElement.dataset.theme);
  await page.emulateMedia({ colorScheme: "light" });
  await signIn(page, "Wendeline Marchetti");
  const account = page.getByRole("button", { name: /Account settings/ });
  await account.click();
  const choice = page.getByLabel("Theme");
  await choice.selectOption({ label: "Light" });
  await expect.poll(theme).toBe("light");

  // Wait for the save of "dark" itself: the save of "light" just before can still be
  // on its way back on a slow app.
  const saved = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/me") &&
      response.request().method() === "PATCH" &&
      response.request().postDataJSON()?.theme === "dark",
  );
  await choice.selectOption({ label: "Dark" });
  await expect.poll(theme).toBe("dark");
  expect((await saved).ok()).toBe(true);
  // It is on the account, not only in this browser.
  await page.evaluate(() => localStorage.removeItem("uw-theme"));
  await page.reload();
  await account.click();
  await expect(page.getByLabel("Theme")).toHaveValue("dark");
  await expect.poll(theme).toBe("dark");

  // Signed out, the sign-in page keeps the last choice made in this browser.
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Choose a role" })).toBeVisible();
  await expect.poll(theme).toBe("dark");

  // Leave the account as it was.
  await signIn(page, "Wendeline Marchetti");
  await account.click();
  await page.getByLabel("Theme").selectOption({ label: "Match my device" });
  await expect(page.getByLabel("Theme")).toHaveValue("device");
  await expect.poll(theme).toBe("light");
});

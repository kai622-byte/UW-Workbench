import { expect, test, type Locator } from "@playwright/test";

import { assignTo, everyonesQueue, fileId, sessionOf, signIn, topic } from "./helpers";

/*
 * Triage's depth on the seeded book: the manager's assignment rules
 * assigned the triaged book, and the file says which rule; an underwriter drops a line
 * with a reason and restores it; the CUO reads the seeded replay.
 */

test("an assignment rule assigned a triaged submission, and the file says which", async ({ page }) => {
  await signIn(page, "Constance Achterberg");
  await page.goto("/cuo/assignment");
  const panel = page.getByRole("region", { name: "Assignment rules" });
  await expect(panel.getByText(/^Rule 1: Commercial auto → a team taken in turn/)).toBeVisible();
  await expect(panel.getByText(/^Rule 2: segment .* → Priya Venkataraman/)).toBeVisible();

  // Keep the list as it is, through the editor: saved and logged, nothing else changes.
  await panel.getByRole("button", { name: "Change the rules" }).click();
  await expect(panel.getByRole("listitem", { name: "Rule 2" })).toBeVisible();
  await panel.getByRole("button", { name: "Save the rules" }).click();
  await expect(panel.getByText(/^Rule 1: Commercial auto/)).toBeVisible();

  // Assigned to is hidden at first: show every column to find her rows by name.
  // The rules assign what triage scored: her rule-assigned files wait in To work.
  await page.goto(everyonesQueue("tab=to_work&hide=none"));
  const rows = page.getByRole("row").filter({ hasText: "Priya Venkataraman" });
  await expect(rows.first()).toBeVisible();
  // A person may have given her a file too: open the first a rule gave her.
  const headers = await sessionOf(page, "Constance Achterberg");
  let ruled: Locator | null = null;
  for (const row of await rows.all()) {
    const link = row.getByRole("link").first();
    const id = (await link.getAttribute("href"))?.match(/^\/submissions\/([^/?]+)/)?.[1];
    if (!id) continue;
    const triage = (await (await page.request.get(`/api/submissions/${id}/triage`, { headers })).json()) as { assigned_by: unknown };
    if (triage.assigned_by) {
      ruled = link;
      break;
    }
  }
  expect(ruled, "a file in To work that an assignment rule gave her").toBeTruthy();
  await ruled!.click();
  await topic(page, "Triage").click();
  await page.getByText("Versions and assignment").click();
  await expect(
    page.getByRole("region", { name: "Triage" }).getByText(/Assigned to .* by assignment rule \d/),
  ).toBeVisible();
});

test("a line is dropped with a reason, leaves the score, and is restored", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=to_work&score_state=scored"));
  // A submission with two lines or more: its Lines cell lists a code for each.
  const rows = page.getByRole("table", { name: /Work queue/ }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  const count = await rows.count();
  let opened = false;
  for (let i = 0; i < count && !opened; i++) {
    if ((await rows.nth(i).getByRole("list", { name: "Lines" }).getByRole("listitem").count()) > 1) {
      await rows.nth(i).getByRole("link").first().click();
      opened = true;
    }
  }
  expect(opened).toBe(true);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await assignTo(page, fileId(page), "Priya Venkataraman");
  await topic(page, "Triage").click();
  const triage = page.getByRole("region", { name: "Triage" });
  await triage.getByRole("heading", { name: "How the tier was worked out" }).click();
  await triage.getByRole("button", { name: "Drop a line…" }).click();
  const choose = triage.getByRole("combobox", { name: "Line to drop" });
  const first = (await choose.locator("option").nth(1).textContent()) ?? "";
  await choose.selectOption({ index: 1 });
  await triage.getByPlaceholder("Why, for the log").fill("The broker placed this line elsewhere");
  await triage.getByRole("button", { name: "Drop the line" }).click();

  // The seed dropped a line of one submission already: look only at this one.
  const dropped = triage
    .getByRole("group", { name: "Dropped lines" })
    .getByRole("listitem")
    .filter({ hasText: "The broker placed this line elsewhere" });
  await expect(dropped.getByText(`${first}:`)).toBeVisible();
  await expect(dropped.getByText("Not in the tier, the score or what is missing.")).toBeVisible();

  await dropped.getByRole("button", { name: `Restore ${first.toLowerCase()}` }).click();
  await expect(dropped).toHaveCount(0);
});

test("the CUO reads a replay: how tiers and order would differ, each row opening its file", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");
  await page.goto("/cuo/replays");
  const panel = page.getByRole("region", { name: "Replays" });
  await expect(panel.getByRole("combobox", { name: "Replay" })).toContainText("closed history");
  await expect(panel.getByText(/\d+ submissions(: (\d+ change tier, )?\d+ move up, \d+ move down|, the chosen side alone)/)).toBeVisible();
  const table = panel.getByRole("table", { name: "Replayed submissions" });
  await expect(table.locator("tbody tr").first()).toBeVisible();
  await expect(panel.getByRole("region", { name: "Calibration memo" })).toBeVisible();

  const link = table.locator("tbody tr").first().getByRole("link").first();
  const name = (await link.textContent()) ?? "";
  await link.click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
});

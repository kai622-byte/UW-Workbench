import { expect, test } from "@playwright/test";

import { everyonesQueue, signIn } from "./helpers";

/*
 * The submission file as one long page (docs/screens.md section 12): every topic on the
 * page in the list's order, and several files open as tabs kept in the address.
 */

test("every topic follows on one page, and the list goes to one", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=in_review"));
  await page.getByRole("table").getByRole("link").first().click();
  await expect(page).toHaveURL(/\/submissions\//);
  await expect(page).toHaveTitle(/UW analysis/);

  // The topics after the overview are on the page, each in its own part.
  await expect(page.getByRole("region", { name: "Overview" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Activity" })).toBeAttached();

  const topics = page.getByRole("navigation", { name: "Topics" });
  await topics.getByRole("button", { name: "Activity" }).click();
  await expect(page.getByRole("region", { name: "Activity" }).getByRole("heading", { name: "Activity" })).toBeInViewport();
  await expect(page).toHaveURL(/topic=activity/);
  // The header stays in view.
  await expect(page.getByRole("heading", { level: 1 })).toBeInViewport();
});

test("files open as tabs, kept on reload; closing the last returns to the queue", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=in_review"));
  const rows = page.getByRole("table").getByRole("link");
  const first = (await rows.nth(0).textContent())!.trim();
  await rows.nth(0).click();
  await expect(page).toHaveURL(/\/submissions\/.+files=/);
  await expect(page.getByRole("heading", { level: 1 })).not.toHaveText("Work queue");
  const firstName = (await page.getByRole("heading", { level: 1 }).textContent())!;

  await page.goto(everyonesQueue("tab=in_review"));
  await page.getByRole("table").getByRole("link").nth(1).click();
  await expect(page).toHaveURL(/files=.+%2C/);
  await expect(page.getByRole("heading", { level: 1 })).not.toHaveText(firstName);
  const secondName = (await page.getByRole("heading", { level: 1 }).textContent())!;

  const tabs = page.getByRole("navigation", { name: "Open files" });
  await expect(tabs.getByRole("link")).toHaveText([firstName, secondName]);

  // Opening a file that is open already switches to its tab.
  await page.goto(everyonesQueue("tab=in_review"));
  await page.getByRole("table").getByRole("link", { name: first, exact: true }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(firstName);
  await expect(tabs.getByRole("link")).toHaveText([firstName, secondName]);

  // The address keeps the tabs.
  await page.reload();
  await expect(tabs.getByRole("link")).toHaveText([firstName, secondName]);

  // Closing the file shown moves to the tab beside it; closing the last, to the queue.
  await tabs.getByRole("button", { name: `Close ${firstName}` }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(secondName);
  await expect(tabs.getByRole("link")).toHaveText([secondName]);
  await tabs.getByRole("button", { name: `Close ${secondName}` }).click();
  await expect(page).toHaveURL(/\/queue/);
});

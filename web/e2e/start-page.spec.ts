import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

test("the account menu remembers the start page for this person only", async ({ page }) => {
  const account = page.getByRole("button", { name: /Account settings/ });
  const home = page.getByRole("combobox", { name: /Start page/ });
  await signIn(page, "Silas Thorvaldsen");
  await expect(page).toHaveURL(/\/queue/);
  await account.focus();
  await account.press("Enter");
  await home.selectOption({ label: "Portfolio" });
  await home.press("Escape");
  await expect(account).toBeFocused();
  await expect(home).toBeHidden();
  await account.click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "Priya Venkataraman");
  await expect(page).toHaveURL(/\/queue/);
  await account.click();
  await expect(home.locator("option")).toHaveText(["Work queue", "Brief"]);
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "Silas Thorvaldsen");
  await expect(page).toHaveURL(/\/portfolio\/overview/);
  await account.click();
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Work queue" }).click();
  await expect(home).toBeHidden();
  await page.reload();
  await expect(page).toHaveURL(/\/queue/);
});

import { expect, type Page } from "@playwright/test";

/*
 * Steps the browser tests share.
 */

/**
 * Sign in as a seeded person, by name, from the sign-in screen. A test that signs in as
 * more than one person passes `signOutFirst`, which clears the session before.
 */
export async function signIn(page: Page, name: string, { signOutFirst = false } = {}) {
  if (signOutFirst) {
    await page.goto("/");
    await page.evaluate(() => localStorage.removeItem("uw.session.token"));
  }
  await page.goto("/");
  await page.getByText(name, { exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

/** A topic's button in the open submission file's side list. */
export function topic(page: Page, name: string) {
  return page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name });
}

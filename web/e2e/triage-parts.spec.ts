import { expect, test } from "@playwright/test";

import { fileStage, fileToWork, signIn } from "./helpers";

// 90 characters with the number and "LLC" the setup adds.
const LONG = "Larkmoor Consolidated Hospitality and Entertainment Venues Management Co";

test("on a phone, by keyboard: Triage opens as a summary, and one click moves the file on", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  // A person who can assign may decide on a file that is nobody's, so no follow-up comes of it.
  await signIn(page, "Constance Achterberg");
  const { id } = await fileToWork(page, LONG, "excess", "property");
  await page.goto(`/submissions/${id}?topic=triage`);
  const triage = page.getByRole("region", { name: "Triage" });
  const parts = triage.locator("details[data-detail]");
  await expect(parts.first()).toBeVisible();
  await expect(triage.locator("details[data-detail][open]:not(#missing)")).toHaveCount(0);
  const sideways = () => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(await sideways()).toBeLessThanOrEqual(0);

  // Every title is reached with Tab, and Enter and Space open and close its part.
  await triage.getByRole("button", { name: "Withdraw…" }).focus();
  for (const part of await parts.all()) {
    const title = part.locator(":scope > summary");
    await expect(async () => {
      await page.keyboard.press("Tab");
      await expect(title).toBeFocused({ timeout: 50 });
    }).toPass({ timeout: 2500, intervals: [50] });
    expect(await title.evaluate((at) => getComputedStyle(at).outlineStyle)).not.toBe("none");
    const was = await part.evaluate((at: HTMLDetailsElement) => at.open);
    await page.keyboard.press("Enter");
    await expect(part).toHaveJSProperty("open", !was);
    await page.keyboard.press("Space");
    await expect(part).toHaveJSProperty("open", was);
  }

  // A link opens its part, and what it names is in view below the header.
  // General liability is N/A here: it weighs nothing, so the first premium asked for is the excess line's.
  await triage.getByRole("link", { name: "Enter it" }).first().click();
  const box = triage.locator("#premium-excess").getByRole("textbox");
  await expect(box).toBeFocused();
  await expect(box).toBeInViewport({ ratio: 1 });
  const header = await page.locator("main header").first().boundingBox();
  expect((await box.boundingBox())!.y).toBeGreaterThanOrEqual(header!.y + header!.height);
  expect(await sideways()).toBeLessThanOrEqual(0);

  // A form for a reason opens below the buttons and moves none of them.
  const decline = triage.getByRole("button", { name: "Decline…" });
  const before = await decline.evaluate((at: HTMLElement) => at.offsetTop);
  await decline.click();
  await expect(triage.getByPlaceholder("Why, for the log")).toBeVisible();
  expect(await decline.evaluate((at: HTMLElement) => at.offsetTop)).toBe(before);
  await triage.getByRole("button", { name: "Cancel" }).click();

  await triage.getByRole("button", { name: "Move on to review" }).click();
  await expect(fileStage(page, "In review")).toBeVisible();
  await expect(triage.getByText(/^In review since /)).toBeVisible();
  await expect(triage.getByText(/^Your decision:/)).toHaveCount(0);
});

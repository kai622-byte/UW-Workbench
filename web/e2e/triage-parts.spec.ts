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

  const readings = triage.locator("header > div").first();
  await expect(readings.getByText(/Documents haven’t been checked/)).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 844 });
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
      for (const row of [".type-label", "[data-tier], .type-metric, .type-value"]) {
        const centers = await readings.locator(row).evaluateAll((items) => items.map((item) => {
          const rect = item.getBoundingClientRect();
          return rect.top + rect.height / 2;
        }));
        expect(centers).toHaveLength(3);
        expect.soft(Math.max(...centers) - Math.min(...centers), `${colorScheme} ${width} ${row}`).toBeLessThanOrEqual(1);
      }
      expect(await sideways()).toBeLessThanOrEqual(0);
    }
  }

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
  await triage.getByRole("link", { name: "Enter the expiring premium for XS" }).click();
  const box = triage.locator("#premium-excess").getByRole("textbox");
  await expect(box).toBeFocused();
  await expect(box).toBeInViewport({ ratio: 1 });
  const header = await page.locator("main header").first().boundingBox();
  const bottom = header!.y + header!.height;
  expect((await box.boundingBox())!.y).toBeGreaterThanOrEqual(bottom);
  const row = await triage.locator("#line-excess").boundingBox();
  expect(row!.y).toBeGreaterThanOrEqual(bottom);
  expect(row!.y).toBeLessThanOrEqual(bottom + 24);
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

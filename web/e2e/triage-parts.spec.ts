import { expect, test } from "@playwright/test";

import { fileStage, fileToWork, signIn, topic } from "./helpers";

// 90 characters with the number and "LLC" the setup adds.
const LONG = "Larkmoor Consolidated Hospitality and Entertainment Venues Management Co";

test("on a phone, by keyboard: Triage opens as a summary, and one click starts the review", async ({ page }) => {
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

  await triage.getByRole("button", { name: "Start risk review" }).press("Enter");
  await expect(fileStage(page, "In review")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Continue review" })).toBeFocused();
  // By keyboard at once; the mouse goes on after a short pause (next-step.spec.ts).
  await topic(page, "Triage").press("Enter");
  await expect(triage.getByText(/^In review since /)).toBeVisible();
  await expect(triage.getByText(/^Your decision:/)).toHaveCount(0);
});

test("closing a second file while typing a reason leaves the tier closed and the page in place", async ({ page }) => {
  await signIn(page, "Constance Achterberg");
  const { id } = await fileToWork(page, "Westmere Dining", "excess", "property");
  const other = await fileToWork(page, "Alder Mill");
  await page.goto(`/submissions/${id}?topic=triage&files=${id},${other.id}`);
  const triage = page.getByRole("region", { name: "Triage" });
  await triage.getByRole("link", { name: "Enter the expiring premium for XS" }).click();
  const excess = triage.locator("#premium-excess");
  await excess.getByRole("textbox").fill("40000");
  await excess.getByRole("button", { name: "Enter", exact: true }).click();
  const link = triage.getByRole("link", { name: "Enter it" });
  await link.click();
  const premium = triage.locator("#premium-property").getByRole("textbox", { includeHidden: true });
  await expect(premium).toBeFocused();
  const tier = triage.locator("#tier");
  await tier.locator("summary").first().click();
  await triage.getByRole("button", { name: "Decline…" }).click();
  const reason = triage.getByPlaceholder("Why, for the log");
  await reason.fill("Outside");
  const close = page.getByRole("button", { name: /^Close Alder Mill/ });
  await page.setViewportSize({ width: 1280, height: 550 });
  await page.evaluate(() => window.scrollTo(0, 36));
  // Locator.click can scroll a sticky button into the middle of the viewport before mouse-down.
  await expect(close).toBeInViewport({ ratio: 1 });
  const { x, y, width, height } = (await close.boundingBox())!;
  const before = await page.evaluate(() => window.scrollY);
  expect(before).toBeGreaterThan(0);
  await page.mouse.click(x + width / 2, y + height / 2);
  await expect(close).toHaveCount(0);
  expect(await tier.evaluate((part: HTMLDetailsElement) => part.open)).toBe(false);
  expect(await page.evaluate(() => window.scrollY)).toBe(before);
  await expect(premium).not.toBeFocused();
  await expect(reason).toHaveValue("Outside");
  await reason.click();
  await reason.press("End");
  await page.keyboard.type(" the guide");
  await expect(reason).toHaveValue("Outside the guide");
});

test("the readings fit the box at phone, tablet and desktop widths, including both score chips", async ({ page }) => {
  await signIn(page, "Constance Achterberg");
  const { id } = await fileToWork(page, LONG, "excess", "property");
  // Keep the same file and the widest labels while varying the three screen states.
  for (const [state, label] of [
    ["scored", "50"], ["needs_information", "Needs information"], ["decline_suggested", "Decline suggested"],
  ] as const) {
    const route = `**/submissions/${id}/triage`;
    await page.route(route, async (request) => {
      const response = await request.fetch();
      const data = await response.json();
      data.score.state = state;
      data.score.value = state === "scored" ? "50" : null;
      data.tier.tier = "undesirable";
      data.likelihood_to_bind.level_words = "Not enough history";
      await request.fulfill({ response, json: data });
    });
    await page.goto(`/submissions/${id}?topic=triage`);
    const readings = page.locator("#topic-triage header > div").first();
    await expect(readings.getByText(label, { exact: true })).toBeVisible();
    if (state === "scored") await expect(readings.getByText(/Preliminary$/)).toBeVisible();
    await expect(readings.getByText("The AI check is not available here.")).toHaveCount(state === "scored" ? 1 : 0);
    await page.evaluate(() => document.fonts.ready);
    for (const width of [390, 768, 800, 1024, 1210, 1440, 2500]) {
      await page.setViewportSize({ width, height: 900 });
      for (const colorScheme of ["light", "dark"] as const) {
        await page.emulateMedia({ colorScheme });
        await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
        const { headings, results, note, overflow, right } = await readings.evaluate((box) => {
          const rects = (selector: string) => Array.from(box.querySelectorAll(selector), (e) => {
            const { top, bottom, left, right, height } = e.getBoundingClientRect();
            return { top, bottom, left, right, height };
          });
          return {
            headings: rects(".type-label"),
            results: rects("[data-tier], .type-metric, span:has(> svg), .type-value"),
            note: rects("p.text-xs.text-muted-foreground")[0] ?? null,
            overflow: document.documentElement.scrollWidth - window.innerWidth,
            right: box.getBoundingClientRect().right,
          };
        });
        const at = `${state} ${colorScheme} ${width}`;
        expect.soft(overflow, at).toBeLessThanOrEqual(0);
        expect(headings).toHaveLength(3);
        expect(results).toHaveLength(3);
        for (const [i, heading] of headings.entries()) {
          expect.soft(heading.height, at).toBeLessThanOrEqual(17);
          expect.soft(results[i]!.height, at).toBeLessThanOrEqual(28);
          expect.soft(results[i]!.top, at).toBeGreaterThanOrEqual(heading.bottom);
          expect.soft(results[i]!.left, at).toBe(heading.left);
          expect.soft(Math.max(heading.right, results[i]!.right), at).toBeLessThanOrEqual(right + 1);
        }
        if (width < 1024) {
          expect.soft(headings[1]!.top, at).toBeGreaterThan(results[0]!.bottom);
          if (note) expect.soft(note.top, at).toBeGreaterThanOrEqual(results[1]!.bottom);
          if (note) expect.soft(headings[2]!.top, at).toBeGreaterThanOrEqual(note.bottom);
        } else {
          for (const row of [headings, results]) {
            const tops = row.map((r) => r.top);
            expect.soft(Math.max(...tops) - Math.min(...tops), at).toBeLessThanOrEqual(1);
            expect.soft(row[1]!.left, at).toBeGreaterThan(row[0]!.right);
            expect.soft(row[2]!.left, at).toBeGreaterThan(row[1]!.right);
          }
        }
      }
    }
    await page.unrouteAll({ behavior: "wait" });
  }
});

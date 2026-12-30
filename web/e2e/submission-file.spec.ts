import { expect, test } from "@playwright/test";

import { everyonesQueue, openTopic, signIn } from "./helpers";

/*
 * The submission file (docs/screens.md section 12): one topic at a time, Overview first,
 * beside a list whose names never move; several files open as tabs kept in the address.
 */

test("one topic at a time, Overview first; the list goes to one and back keeps what was typed", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=in_review"));
  await page.getByRole("table").getByRole("link").first().click();
  await expect(page).toHaveURL(/\/submissions\//);
  await expect(page).toHaveTitle(/UW analysis/);

  const shown = page.locator("main section[id^='topic-']:visible");
  await expect(page.getByRole("region", { name: "Overview" })).toBeVisible();
  await expect(shown).toHaveCount(1);
  // A topic never chosen is not drawn.
  await expect(page.getByRole("region", { name: "Activity" })).not.toBeAttached();

  const topics = page.getByRole("navigation", { name: "Topics" });
  await openTopic(page, "Activity");
  await expect(page.getByRole("region", { name: "Activity" }).getByRole("heading", { name: "Activity" })).toBeInViewport();
  await expect(page).toHaveURL(/topic=activity/);
  await expect(shown).toHaveCount(1);
  await expect(page.getByRole("region", { name: "Overview" })).toBeHidden();
  // The header stays in view.
  await expect(page.getByRole("heading", { level: 1 })).toBeInViewport();

  // What was typed in a topic is still there after going to another and back (not sent).
  const note = page.getByRole("region", { name: "Activity" }).getByRole("textbox", { name: "Note" });
  await note.fill("Asked the broker for the loss runs");
  await topics.getByRole("button", { name: "Overview" }).click();
  await expect(note).toBeHidden();
  await openTopic(page, "Activity");
  await expect(note).toHaveValue("Asked the broker for the loss runs");

  // Where the band of the chosen topic lies beside its name, the name reaches across to it.
  await topics.getByRole("button", { name: "Triage" }).click();
  const current = topics.locator("[aria-current]");
  await expect(current).toHaveAttribute("data-joined");
  const band = page.locator("section[data-reading]");
  await expect(band).toHaveAttribute("aria-label", "Triage");
  await expect
    .poll(async () => {
      const [button, section] = await Promise.all([current.boundingBox(), band.boundingBox()]);
      return button && section ? Math.abs(button.x + button.width - section.x) : Infinity;
    })
    .toBeLessThanOrEqual(1);
});

test("the names stay where they are; a chosen topic's boxes sit beside its name", async ({ page }) => {
  // Tall enough for every name to be in view, so choosing one never scrolls the list.
  await page.setViewportSize({ width: 1440, height: 1100 });
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=in_review"));
  // The list hears from Findings whether it needs a person (a line under its name).
  const overview = page.waitForResponse((response) => /\/submissions\/[^/]+\/overview$/.test(new URL(response.url()).pathname));
  await page.getByRole("table").getByRole("link").first().click();
  const topics = page.getByRole("navigation", { name: "Topics" });
  await expect(page.getByRole("region", { name: "Overview" })).toBeVisible();
  await overview;
  await topics.getByRole("button", { name: /^More topics/ }).click();

  const namesAt = () =>
    page.evaluate(() => {
      const nav = document.querySelector('nav[aria-label="Topics"]')!;
      const tops = [...nav.querySelectorAll("button")].map((b) => b.getBoundingClientRect().top);
      return { tops, scrolled: nav.scrollTop };
    });
  let before: number[] = [];
  await expect
    .poll(
      async () => {
        const [last, now] = [before, (await namesAt()).tops];
        before = now;
        return JSON.stringify(now) === JSON.stringify(last);
      },
      { intervals: [500] },
    )
    .toBe(true);

  // Where the boxes are once the topic's data has come and the room above it is set.
  const measure = () =>
    page.evaluate(() => {
      const section = document.querySelector("section[data-reading]")!;
      const r = section.getBoundingClientRect();
      const name = document.querySelector('nav[aria-label="Topics"] [aria-current]')!.getBoundingClientRect();
      const nav = document.querySelector('nav[aria-label="Topics"]')!;
      // The band's top with no room added above it: 12px above the topics' row.
      const start = section.parentElement!.getBoundingClientRect().top + window.scrollY - 12;
      return {
        key: section.id.replace(/^topic-/, ""),
        shown: document.querySelectorAll("main section[id^='topic-']:not([hidden])").length,
        top: r.top,
        bottom: r.bottom,
        start,
        fits: r.height <= window.innerHeight - start - 12,
        offset: (r.top + r.bottom) / 2 - (name.top + name.bottom) / 2,
        window: window.innerHeight,
        scrollY: window.scrollY,
        names: [...nav.querySelectorAll("button")].map((b) => b.getBoundingClientRect().top),
        listScrolled: nav.scrollTop,
      };
    });
  const landing = async (key: string) => {
    await topics.locator(`[data-topic="${key}"]`).click();
    let last = "";
    await expect
      .poll(
        async () => {
          const now = JSON.stringify(await measure());
          const still = now === last;
          last = now;
          return still;
        },
        { intervals: [300] },
      )
      .toBe(true);
    const at = await measure();
    expect(at.key).toBe(key);
    expect(at.shown).toBe(1);
    expect(at.scrollY).toBe(0);
    expect(at.listScrolled).toBe(0);
    expect(Math.max(...at.names.map((top, i) => Math.abs(top - before[i]!)))).toBeLessThan(0.5);
    return at;
  };

  const keys = await topics
    .locator("button[data-topic]:enabled")
    .evaluateAll((buttons) =>
      buttons.map((b) => b.getAttribute("data-topic")!).filter((key) => key !== "overview" && key !== "triage"),
    );
  // Every topic whose boxes fit has their middle level with its name, or is held where it
  // starts or where its last box is 12px above the window's foot; every other starts at
  // its top.
  let fitted = 0;
  for (const key of keys) {
    const at = await landing(key);
    if (!at.fits) {
      expect(Math.abs(at.top - at.start), `${key}: too tall, at its top`).toBeLessThanOrEqual(1);
      continue;
    }
    fitted += 1;
    const held = Math.abs(at.top - at.start) <= 1 || Math.abs(at.bottom - (at.window - 12)) <= 1;
    expect(Math.abs(at.offset) <= 2 || held, `${key}: band ${at.top}-${at.bottom}, ${at.offset}px off its name`).toBe(
      true,
    );
    expect(at.top).toBeGreaterThanOrEqual(at.start - 1);
    expect(at.bottom).toBeLessThanOrEqual(at.window + 1);
  }
  expect(fitted, "a topic whose boxes fit on the screen").toBeGreaterThan(0);

  // Too tall for the screen: its first box is at the top, under the header.
  await topics.locator('[data-topic="triage"]').click();
  const parts = page.locator("#topic-triage details[data-detail]");
  await expect(parts.first()).toBeVisible();
  for (const part of await parts.all()) {
    if (!(await part.evaluate((at: HTMLDetailsElement) => at.open))) await part.locator(":scope > summary").click();
  }
  await landing(keys[0]!);
  const triage = await landing("triage");
  expect(triage.fits).toBe(false);
  expect(Math.abs(triage.top - triage.start)).toBeLessThanOrEqual(1);
});

test("More topics previews on hover, pins on click and keeps the chosen topic visible", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=in_review"));
  await page.getByRole("table").getByRole("link").first().click();
  await expect(page.getByRole("region", { name: "Overview" })).toBeVisible();

  const topics = page.getByRole("navigation", { name: "Topics" });
  const more = topics.getByRole("button", { name: /^More topics/ });
  const clearance = topics.locator('[data-topic="clearance"]');
  const area = page.getByRole("region", { name: "Overview" });
  const box = await area.boundingBox();
  await expect(clearance).toBeHidden();
  await expect(topics.locator('[data-topic="endorsements"]')).toBeVisible();
  await more.hover();
  await expect(clearance).toBeVisible();
  await expect(more).toHaveAttribute("aria-expanded", "true");
  expect((await area.boundingBox())?.x).toBe(box?.x);
  await page.mouse.move(0, 0);
  await expect(clearance).toBeHidden();
  await more.hover();
  await expect(clearance).toBeVisible();
  await more.click();
  await page.mouse.move(0, 0);
  await expect(clearance).toBeVisible();
  const keys = await topics.locator("button[data-topic]:enabled").evaluateAll((buttons) => buttons.map((b) => b.getAttribute("data-topic")));
  expect(keys.slice(-3)).toEqual(["activity", "clearance", "renewal"]);
  expect(keys).not.toContain("vehicles");
  expect(keys).toContain("casualty_exposures");

  await topics.locator('[data-topic="clearance"]').click();
  await expect(page.getByRole("region", { name: "Clearance" })).toBeVisible();
  await expect(page).toHaveURL(/topic=clearance/);
  await more.click();
  await expect(more).toHaveAttribute("aria-expanded", "false");
  await expect(clearance).toBeVisible();
  await expect(clearance).toHaveAttribute("aria-current", "location");
  await page.reload();
  await expect(clearance).toBeVisible();
  await expect(more).toHaveAttribute("aria-expanded", "false");
});

test.describe("Topics on a phone", () => {
  test.use({ hasTouch: true, viewport: { width: 390, height: 844 } });

  test("touch opens More topics without hover and keeps the selected topic when folded", async ({ page }) => {
    await signIn(page, "Priya Venkataraman");
    await page.goto(everyonesQueue("tab=in_review"));
    await page.getByRole("table").getByRole("link").first().tap();

    const topics = page.getByRole("navigation", { name: "Topics" });
    const more = topics.getByRole("button", { name: /^More topics/ });
    const activity = topics.getByRole("button", { name: "Activity" });
    await more.tap();
    await expect(more).toHaveAttribute("aria-expanded", "true");
    await activity.tap();
    await expect(page.getByRole("region", { name: "Activity" })).toBeVisible();
    await more.tap();
    await expect(more).toHaveAttribute("aria-expanded", "false");
    await expect(activity).toHaveAttribute("aria-current", "location");
    expect(await topics.evaluate((nav) => nav.scrollWidth <= nav.clientWidth)).toBe(true);
  });
});

test("files open as tabs, kept on reload; closing the last returns to the queue", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto(everyonesQueue("tab=in_review"));
  const rows = page.getByRole("table").getByRole("link");
  // The insured's name alone: the mark "Next" may stand beside it in the same link.
  const first = (await rows.nth(0).locator("span:not([aria-hidden])").textContent())!.trim();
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

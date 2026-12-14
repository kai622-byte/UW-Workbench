import { expect, test, type Locator, type Page } from "@playwright/test";

import { everyonesQueue, openPart, signIn } from "./helpers";

/*
 * Responsive table toolbars, viewport-contained Columns popover alignment, and retirement
 * of the Work queue Board by stage layout verified against real browser geometry.
 */

async function expectNoHorizontalOverflow(page: Page) {
  const { scrollWidth, clientWidth } = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  expect(scrollWidth, `expected no sideways overflow (${scrollWidth} > ${clientWidth})`).toBeLessThanOrEqual(
    clientWidth,
  );
}

async function boxOf(locator: Locator) {
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();
  return box!;
}

test("the underwriter can identify a submission without scrolling sideways", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto("/queue?tab=to_work");
  const table = page.getByRole("table", { name: "Work queue: To work" });
  await expect(table.getByRole("columnheader")).toHaveCount(7);
  const first = table.getByRole("link").first();
  await expect(first).toBeInViewport();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(table.getByRole("columnheader").first()).toHaveText("Insured");
  await expect(first).toBeInViewport({ ratio: 1 });
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(table.getByRole("columnheader").first()).toHaveText("Score");
  await expect(first).toBeInViewport({ ratio: 1 });
});

test("Work queue retires Layout/Board and stacks filters and view controls cleanly across widths", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");

  // Wide single-row layout: filters flush-left, view controls flush-right on the same row.
  await page.setViewportSize({ width: 1920, height: 900 });
  await page.goto(everyonesQueue("tab=to_work"));
  await expect(page.getByRole("table", { name: "Work queue: To work" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Layout" })).toHaveCount(0);
  await expect(page.getByText("Board by stage")).toHaveCount(0);

  const search = page.getByRole("textbox", { name: "Search insured or reference" });
  const options = page.getByRole("button", { name: "View options" });
  const savedViews = page.getByRole("combobox", { name: "Saved views" });
  const exportBtn = page.getByRole("button", { name: "Export" });
  const main = page.locator("main");
  await expect(options).toHaveAttribute("aria-expanded", "false");
  await expect(exportBtn).toBeHidden();
  const folded = await boxOf(options);
  await options.click();

  const [mainWide, searchWide, optionsWide, viewsWide] = await Promise.all([
    boxOf(main),
    boxOf(search),
    boxOf(options),
    boxOf(savedViews),
  ]);
  expect(optionsWide).toEqual(folded);
  expect(Math.abs(optionsWide.y - searchWide.y)).toBeLessThanOrEqual(8);
  expect(mainWide.x + mainWide.width - (optionsWide.x + optionsWide.width)).toBeLessThanOrEqual(4);
  expect(viewsWide.y).toBeGreaterThan(searchWide.y + 10);
  await expect(exportBtn).toBeVisible();
  await expectNoHorizontalOverflow(page);

  // Wrapped desktop widths: view controls drop to a flush-left row below the filters.
  for (const width of [1280, 1024]) {
    await page.setViewportSize({ width, height: 900 });
    const [searchBox, viewsBox] = await Promise.all([boxOf(search), boxOf(savedViews)]);
    expect(viewsBox.y, `actions row should wrap below filters at ${width}px`).toBeGreaterThan(searchBox.y + 10);
    expect(Math.abs(viewsBox.x - searchBox.x), `wrapped actions should align left at ${width}px`).toBeLessThanOrEqual(
      2,
    );
    await expectNoHorizontalOverflow(page);
  }

  // Expanding More filters and opening Save this view at 1280px keeps zero sideways overflow.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.getByRole("button", { name: "More filters" }).click();
  await expect(page.getByRole("group", { name: "More filters" })).toBeVisible();
  await page.getByRole("button", { name: "Save this view" }).click();
  await expect(page.getByRole("textbox", { name: "Name of the view" })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "More filters" }).click();
  await page.locator("details > summary", { hasText: "Columns" }).click();
  const columns = page.getByRole("group", { name: "Columns to show" });
  await expect(columns).toBeVisible();
  await columns.getByRole("checkbox", { name: "Office" }).focus();
  await page.keyboard.press("Escape");
  await expect(columns).toBeHidden();
  await expect(exportBtn).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(exportBtn).toBeHidden();
  await expect(options).toBeFocused();

  // Legacy ?layout=board URL renders the table with no Layout switcher and no Clear filters.
  await page.goto("/queue?tab=to_work&layout=board");
  await expect(page.getByRole("table", { name: "Work queue: To work" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Layout" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Clear filters" })).toHaveCount(0);
});

test("ColumnChooser stays inside the viewport, clears nested sidebars, and dismisses cleanly", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");

  // CUO Profitability has no SavedViews so Columns is first in the right group;
  // it fits on one row at 1920px and wraps flush-left beside the CUO panel nav at 1280px.
  await page.setViewportSize({ width: 1920, height: 900 });
  await page.goto("/cuo/profitability");
  const columnsTrigger = page.locator("details > summary", { hasText: "Columns" });
  const popover = page.getByRole("group", { name: "Columns to show" });
  const main = page.locator("main");
  await expect(columnsTrigger).toBeVisible();

  await columnsTrigger.click();
  await expect(popover).toBeVisible();
  const [mainWide, popWide, clientWide] = await Promise.all([
    boxOf(main),
    boxOf(popover),
    page.evaluate(() => document.documentElement.clientWidth),
  ]);
  expect(popWide.x).toBeGreaterThanOrEqual(mainWide.x - 1);
  expect(popWide.x + popWide.width).toBeLessThanOrEqual(clientWide);
  await expectNoHorizontalOverflow(page);

  // Outside click closes the popover.
  await page.getByRole("heading", { level: 1 }).click();
  await expect(popover).toBeHidden();

  // Escape closes the popover and returns focus to the Columns trigger, both from inside
  // the checkbox list and after focus moves outside <details> (for example to Export).
  await columnsTrigger.click();
  await expect(popover).toBeVisible();
  await popover.locator('input[type="checkbox"]').first().focus();
  await page.keyboard.press("Escape");
  await expect(popover).toBeHidden();
  await expect(columnsTrigger).toBeFocused();

  await columnsTrigger.click();
  await expect(popover).toBeVisible();
  await page.getByRole("button", { name: "Export" }).focus();
  await page.keyboard.press("Escape");
  await expect(popover).toBeHidden();
  await expect(columnsTrigger).toBeFocused();

  // At 1280px CUO Profitability wraps: Columns sits flush-left beside CUO's nested Panels nav.
  // Requiring popover.x >= trigger.x catches overlap onto the nested sidebar inside <main>.
  await page.setViewportSize({ width: 1280, height: 900 });
  const profSearch = page.getByRole("textbox", { name: "Search industry type or note" });
  const [profSearchBox, profTriggerBox] = await Promise.all([boxOf(profSearch), boxOf(columnsTrigger)]);
  expect(profTriggerBox.y).toBeGreaterThan(profSearchBox.y + 10);
  expect(Math.abs(profTriggerBox.x - profSearchBox.x)).toBeLessThanOrEqual(2);

  await columnsTrigger.click();
  await expect(popover).toBeVisible();
  const [popWrapped, clientWrapped] = await Promise.all([
    boxOf(popover),
    page.evaluate(() => document.documentElement.clientWidth),
  ]);
  expect(popWrapped.x).toBeGreaterThanOrEqual(profTriggerBox.x - 1);
  expect(popWrapped.x + popWrapped.width).toBeLessThanOrEqual(clientWrapped);
  await expectNoHorizontalOverflow(page);
  await page.keyboard.press("Escape");

  // Portfolio Producers also has no SavedViews: single-row at 1280px, wrapped at 768px.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/portfolio/producers");
  await expect(columnsTrigger).toBeVisible();
  await columnsTrigger.click();
  await expect(popover).toBeVisible();
  const [prodMainWide, prodPopWide, prodClientWide] = await Promise.all([
    boxOf(main),
    boxOf(popover),
    page.evaluate(() => document.documentElement.clientWidth),
  ]);
  expect(prodPopWide.x).toBeGreaterThanOrEqual(prodMainWide.x - 1);
  expect(prodPopWide.x + prodPopWide.width).toBeLessThanOrEqual(prodClientWide);
  await expectNoHorizontalOverflow(page);
  await page.keyboard.press("Escape");

  await page.setViewportSize({ width: 768, height: 900 });
  const prodTriggerNarrow = await boxOf(columnsTrigger);
  await columnsTrigger.click();
  await expect(popover).toBeVisible();
  const [prodPopNarrow, prodClientNarrow] = await Promise.all([
    boxOf(popover),
    page.evaluate(() => document.documentElement.clientWidth),
  ]);
  expect(prodPopNarrow.x).toBeGreaterThanOrEqual(prodTriggerNarrow.x - 1);
  expect(prodPopNarrow.x + prodPopNarrow.width).toBeLessThanOrEqual(prodClientNarrow);
  await expectNoHorizontalOverflow(page);
});

test("Narrow 768px panes and 375px mobile viewports keep toolbars and forms inside the viewport", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");

  // CUO Rules at 768px (narrow nested pane): Save this view wraps without horizontal overflow.
  await page.setViewportSize({ width: 768, height: 900 });
  await page.goto("/cuo/rules");
  await expect(page.getByRole("button", { name: "Save this view" })).toBeVisible();
  await page.getByRole("button", { name: "Save this view" }).click();
  const nameInput = page.getByRole("textbox", { name: "Name of the view" });
  await expect(nameInput).toBeVisible();
  const [nameBox, rulesClient] = await Promise.all([
    boxOf(nameInput),
    page.evaluate(() => document.documentElement.clientWidth),
  ]);
  expect(nameBox.x).toBeGreaterThanOrEqual(0);
  expect(nameBox.x + nameBox.width).toBeLessThanOrEqual(rulesClient);
  await expectNoHorizontalOverflow(page);

  // Mobile 375x812 on Work queue and Clearance: full-width search below sm, clean Columns popover, zero overflow.
  await page.setViewportSize({ width: 375, height: 812 });
  for (const [path, searchLabel] of [
    [everyonesQueue("tab=to_work"), "Search insured or reference"],
    ["/clearance", "Search insured or reference"],
  ] as const) {
    await page.goto(path);
    const search = page.getByRole("textbox", { name: searchLabel });
    await expect(search).toBeVisible();
    const [mainBox, searchBox] = await Promise.all([boxOf(page.locator("main")), boxOf(search)]);
    expect(mainBox.width - searchBox.width, `search input should span toolbar width on ${path}`).toBeLessThanOrEqual(4);

    if (path.startsWith("/queue")) {
      await expect(page.getByRole("columnheader").nth(1)).toHaveText("Insured");
      const insured = await boxOf(page.locator("tbody tr a").first());
      expect(insured.x + insured.width).toBeLessThanOrEqual(375);
      await page.getByRole("button", { name: "View options" }).click();
    }
    await page.getByRole("button", { name: "Save this view" }).click();
    await expect(page.getByRole("textbox", { name: "Name of the view" })).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await page.getByRole("button", { name: "Cancel" }).click();

    const trigger = page.locator("details > summary", { hasText: "Columns" });
    await trigger.click();
    const pop = page.getByRole("group", { name: "Columns to show" });
    await expect(pop).toBeVisible();
    const popBox = await boxOf(pop);
    expect(popBox.x).toBeGreaterThanOrEqual(0);
    expect(popBox.x + popBox.width).toBeLessThanOrEqual(375);
    await expectNoHorizontalOverflow(page);
    await page.keyboard.press("Escape");
  }

  // Property submission Premises topic (with ValueRange form) at 768px and 375px.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(everyonesQueue("tab=in_review"));
  const rows = page.getByRole("table", { name: /Work queue/ }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  const propertyRow = rows.filter({ has: page.locator('[title*="Property"]') }).first();
  await expect(propertyRow).toBeVisible();
  await propertyRow.getByRole("link").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const premises = await openPart(page, "Premises");
  await expect(premises.getByRole("textbox", { name: "Insured value from" })).toBeVisible();

  for (const [width, height] of [
    [768, 900],
    [375, 812],
  ] as const) {
    await page.setViewportSize({ width, height });
    const valueFrom = premises.getByRole("textbox", { name: "Insured value from" });
    const applyBtn = premises.getByRole("button", { name: "Apply" });
    const [fromBox, applyBox] = await Promise.all([boxOf(valueFrom), boxOf(applyBtn)]);
    expect(fromBox.x).toBeGreaterThanOrEqual(0);
    expect(applyBox.x + applyBox.width).toBeLessThanOrEqual(width);

    await premises.getByRole("button", { name: "Save this view" }).click();
    await expect(premises.getByRole("textbox", { name: "Name of the view" })).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await premises.getByRole("button", { name: "Cancel" }).click();

    const trigger = premises.locator("details > summary", { hasText: "Columns" });
    await trigger.click();
    const pop = premises.getByRole("group", { name: "Columns to show" });
    await expect(pop).toBeVisible();
    const popBox = await boxOf(pop);
    expect(popBox.x).toBeGreaterThanOrEqual(0);
    expect(popBox.x + popBox.width).toBeLessThanOrEqual(width);
    await expectNoHorizontalOverflow(page);
    await page.keyboard.press("Escape");
  }
});

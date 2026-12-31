import { expect, test, type Page } from "@playwright/test";

import { assignTo, fileToWork, sessionOf, signIn, waitForEntrance } from "./helpers";

/** The work queue's first view. Other tests give the same person files, so each test looks
 * for its own file by its name and counts nothing that it did not make. */
const PRIYA = "Priya Venkataraman";

async function fileOfPriya(page: Page, called: string) {
  await signIn(page, PRIYA);
  const { id } = await fileToWork(page, called);
  await assignTo(page, id, PRIYA);
  const manager = await sessionOf(page, "Constance Achterberg");
  const read = async () => (await (await page.request.get(`/api/submissions/${id}`, { headers: manager })).json()) as { version: number; insured: { legal_name: string } };
  /** Somebody else says who the file waits on, or that it waits no longer. */
  async function wait(end: "" | "/clear", data: object) {
    const headers = { ...manager, "X-Submission-Version": String((await read()).version) };
    const response = await page.request.post(`/api/submissions/${id}/waiting-on${end}`, { headers, data });
    expect(response.ok(), await response.text()).toBeTruthy();
  }
  return { id, name: (await read()).insured.legal_name, wait };
}

const list = (page: Page, name: string) => page.getByRole("table", { name, exact: true });
/** The numbers in the menu, on the tab and in the list, read in one moment. */
const numbers = (page: Page) =>
  page.evaluate(() => [
    Number(document.querySelector('nav[aria-label="Main"] a[href="/queue"] [aria-label]')?.textContent ?? 0),
    Number(document.querySelector('nav[aria-label="Your files"] button')!.textContent!.replace(/\D/g, "")),
    document.querySelectorAll('table[aria-label="Needs you"] tbody tr').length,
  ]);

test("a file comes up by itself when it waits for the reader, and no row moves under the pointer", async ({ page }) => {
  const { id, name, wait } = await fileOfPriya(page, "Larkmoor Grocer");
  await page.goto("/queue");
  await page.getByRole("button", { name: /^Moving/ }).click();
  await expect(list(page, "Moving").getByRole("row").filter({ hasText: name })).toContainText("Not started yet");

  await wait("", { party: "underwriter", thing: "the roof report" });
  await page.mouse.move(0, 0);
  const row = list(page, "Needs you").getByRole("row").filter({ hasText: name });
  await expect(row).toContainText("Waiting on you");
  await expect(row).toContainText("For the roof report");
  await expect(list(page, "Moving").getByRole("row").filter({ hasText: name })).toHaveCount(0);
  await expect.poll(async () => new Set(await numbers(page)).size).toBe(1);

  const link = row.getByRole("link", { name });
  await link.hover();
  await waitForEntrance(row);
  const before = (await link.boundingBox())!;
  const nameTop = await link.locator("span").first().evaluate(e => e.getBoundingClientRect().top);
  const reasonTop = (await row.getByText("Waiting on you", { exact: true }).boundingBox())!.y;
  expect(Math.abs(nameTop - reasonTop)).toBeLessThanOrEqual(1);
  await wait("/clear", {});
  await expect(page.getByRole("status").getByText("The list has changed.")).toBeVisible();
  expect(await link.boundingBox()).toEqual(before);
  await page.mouse.move(0, 0);
  await expect(row).toHaveCount(0);
  await expect(page.getByText("The list has changed.")).toHaveCount(0);

  // The group is as it was left, also after a look into the file.
  await list(page, "Moving").getByRole("link", { name }).click();
  await expect(page).toHaveURL(new RegExp(`/submissions/${id}`));
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Work queue/ }).click();
  await expect(list(page, "Moving").getByRole("link", { name })).toBeVisible();
});

test("the first view fits every width, with letters a little wider or narrower too", async ({ page }) => {
  const { name, wait } = await fileOfPriya(page, "Larkmoor Consolidated Refrigeration, Heating and Cooling Services of Greater Columbus");
  await wait("", { party: "underwriter", thing: "the signed supplemental application with the list of drivers" });
  await page.goto("/queue");
  const link = list(page, "Needs you").getByRole("link", { name });
  await expect(link).toBeVisible();
  await page.getByRole("button", { name: /^Moving/ }).click();
  await page.evaluate(() => document.fonts.ready);
  for (const spacing of ["0", "0.03em", "-0.02em"]) {
    await page.evaluate((value) => document.documentElement.style.setProperty("letter-spacing", value), spacing);
    for (const width of [390, 768, 1024, 1184, 1440, 2500]) {
      await page.setViewportSize({ width, height: width < 500 ? 844 : 900 });
      const small = width < 1184;
      await expect(list(page, "Needs you").getByRole("columnheader")).toHaveCount(small ? 1 : 5);
      const seen = await page.evaluate(() => {
        const box = (element: Element) => element.getBoundingClientRect();
        const rows = [...document.querySelectorAll('table[aria-label="Needs you"] tbody tr')];
        const starts = (table: string) =>
          [...document.querySelectorAll(`table[aria-label="${table}"] tbody tr:first-child td`)].map((cell) => Math.round(box(cell).left));
        return {
          sideways: document.documentElement.scrollWidth - window.innerWidth,
          first: box(rows[0]!).bottom,
          width: box(rows[0]!).width,
          starts: [starts("Needs you"), starts("Moving")],
          // A name that has to break stays in its place: over nothing beside or below it.
          clashes: rows.flatMap((row) => {
            const name = box(row.querySelector("a")!);
            const others = [...row.querySelectorAll("p, a ~ *, td > span, .flex-wrap > :not(:has(a))")];
            return others.map(box).filter((o) => o.width && o.left < name.right - 1 && o.right > name.left + 1 && o.top < name.bottom - 1 && o.bottom > name.top + 1);
          }).length,
        };
      });
      const at = `${width} px, letters ${spacing}`;
      expect(seen.sideways, at).toBeLessThanOrEqual(0);
      expect(seen.clashes, at).toBe(0);
      expect(seen.width, at).toBeLessThanOrEqual(1180);
      if (width === 390) expect(seen.first, at).toBeLessThanOrEqual(844);
      if (!small) expect(seen.starts[1], at).toEqual(seen.starts[0]);
    }
  }
  await wait("/clear", {});
});

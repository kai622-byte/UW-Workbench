import { expect, test, type Page } from "@playwright/test";

import { signIn } from "./helpers";

/*
 * Every number of the portfolio that can be pressed opens a list with exactly that many
 * submissions, on every view and under each choice of the filter bar. The number is the one
 * written in the link: "12 bound: open in the work queue", or for a rate "3 of 12", where
 * the list is what the rate rests on.
 */

const PER_VIEW = 7; // links tried per view and choice: one of each wording

function promised(words: string): number | null {
  const risks = words.match(/, ([\d,]+) risks?\b/); // a bar of an exposure: its amount, then how many files hold it
  const rate = [...words.matchAll(/[\d,]+ of ([\d,]+)/g)].at(-1);
  const count = words.match(/^([\d,]+) .*: open in the work queue$/i) ?? words.match(/: ([\d,]+)(?:, [^:]*)?\. Open in the work queue$/i);
  const found = (risks ?? rate ?? count)?.[1];
  return found === undefined ? null : Number(found.replace(/,/g, ""));
}

/** One link of each wording, numbers aside. */
function mixed<T extends { words: string }>(links: T[]): T[] {
  const seen = new Set<string>();
  return links
    .filter((l) => {
      // "2026-03: 45%, 12 of 26 submissions" and "31 of 140 quoted in Texas" by their last words
      const wording = l.words.replace(/[\d,.%]+/g, "#").split(" ").slice(-9).join(" ");
      return !seen.has(wording) && seen.add(wording);
    })
    .slice(0, PER_VIEW);
}

async function read<T>(page: Page, path: string): Promise<T> {
  const token = await page.evaluate(() => localStorage.getItem("uw.session.token"));
  const answer = await page.request.get(path, { headers: { "X-Workbench-Session": token ?? "" } });
  expect(answer.ok(), await answer.text()).toBeTruthy();
  return (await answer.json()) as T;
}

test("every number of the portfolio opens exactly its submissions", async ({ page }) => {
  test.setTimeout(300_000); // some thirty pages and a hundred lists
  await signIn(page, "Constance Achterberg");
  await page.goto("/portfolio");
  const views = page.getByRole("navigation", { name: "Portfolio views" }).getByRole("link");
  await expect(views.first()).toBeVisible();
  const paths = await views.evaluateAll((all) => all.map((a) => new URL((a as HTMLAnchorElement).href).pathname));
  const filters = await read<{ lines: string[]; states: string[] }>(page, "/api/portfolio/filters");
  const tiers = (await read<{ by_tier: { key: string; count: number }[] }>(page, "/api/portfolio/overview")).by_tier;
  const tier = tiers.find((t) => t.count > 0 && t.key !== "not_triaged")?.key;
  expect([tier, filters.lines[0], filters.states[0]], "a tier, a line and a state to choose").not.toContain(undefined);
  const choices = ["period=all", `period=all&tier=${tier}`, "period=all&stage=open", "period=all&stage=triaged", `period=all&line=${filters.lines[0]}&state=${filters.states[0]}`];

  const wrong: string[] = [];
  let tried = 0;
  const totals = new Map<string, number>();
  for (const path of paths) {
    const before = tried;
    for (const choice of choices) {
      await page.goto(`${path}?${choice}`);
      await page.waitForLoadState("networkidle");
      const links = await page.locator('a[href^="/queue"]').evaluateAll((all) =>
        all.map((a) => ({ href: a.getAttribute("href") ?? "", words: a.getAttribute("aria-label") ?? a.textContent ?? "" })),
      );
      for (const { href, words } of mixed(links)) {
        const count = promised(words);
        if (count === null) continue;
        if (!totals.has(href)) {
          const list = page.waitForResponse((r) => /\/api\/submissions(\/queue)?\?/.test(r.url()) && r.request().method() === "GET");
          await page.goto(href);
          const shown = (await (await list).json()) as { total: number } | { results: { total: number } };
          totals.set(href, "results" in shown ? shown.results.total : shown.total);
        }
        tried += 1;
        if (totals.get(href) !== count) wrong.push(`${path}?${choice}: "${words}" opens ${totals.get(href)}`);
      }
    }
    expect(tried - before, `numbers that can be read on ${path}`).toBeGreaterThan(10);
  }
  console.log(`${tried} numbers pressed on ${paths.length} views`);
  expect(tried).toBeGreaterThan(100);
  expect(wrong, wrong.join("\n")).toEqual([]);
});

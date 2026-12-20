import { expect, test, type Page } from "@playwright/test";

import { asPerson } from "./helpers";

/*
 * The brief's standing picture and paced follow-ups (depth contract 15),
 * the path the owner clicks. The seed leaves the seeded underwriter two open files at one
 * broker contact with things asked today. Today moves on eight days: one follow-up to that
 * contact, covering both files, is ready; it is read in place and copied, and nothing is
 * sent. Seven more days: a second, copied. Seven more: "two follow-ups copied, no reply",
 * and no third. A person who assigns reads the team's files; the configuration owner
 * changes one of the tick's numbers.
 *
 * It moves today forward, so it runs after the specs that do not (its own Playwright
 * project), and it picks its files by reference from the follow-up, never by their place
 * in a list.
 */

async function api<T>(page: Page, path: string): Promise<T> {
  return page.evaluate(async (path) => {
    const token = localStorage.getItem("uw.session.token") ?? "";
    const response = await fetch(`/api${path}`, { headers: { "X-Workbench-Session": token } });
    return (await response.json()) as T;
  }, path);
}

interface BriefNow {
  written: boolean;
  items: { kind: string; text: string; step?: number | null }[];
}

/** The day after a calendar date. */
function dayAfter(date: string): string {
  const day = new Date(`${date}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() + 1);
  return day.toISOString().slice(0, 10);
}

/** Move today forward one day with the Brief page's own control, as the administrator. */
async function moveOneDay(admin: Page) {
  const { today } = await api<{ today: string }>(admin, "/clock");
  await admin.goto("/brief");
  const form = admin.getByRole("region", { name: "Move today forward" });
  await form.getByLabel("New today").fill(dayAfter(today));
  const moved = admin.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/api/clock"));
  await form.getByRole("button", { name: "Move today forward" }).click();
  expect((await moved).status(), `today moved on from ${today}`).toBe(200);
}

/**
 * Move today on a day at a time until the person's brief says what `wanted` looks for:
 * the day a thing is first said, whatever day the book was seeded or other specs left
 * today on.
 */
async function moveUntil(admin: Page, person: Page, wanted: (brief: BriefNow) => boolean, most = 14) {
  for (let day = 0; day < most; day++) {
    await moveOneDay(admin);
    const brief = await api<BriefNow>(person, "/brief");
    expect(brief.written).toBe(true);
    if (wanted(brief)) return;
  }
  throw new Error(`the brief did not say it within ${most} days`);
}

const readyAt = (step: number) => (brief: BriefNow) =>
  brief.items.some((i) => i.kind === "follow_up_ready" && i.step === step && / 2 files, /.test(i.text));

async function openBrief(page: Page) {
  await page.goto("/brief");
  await expect(page.getByRole("heading", { name: "Brief", level: 1 })).toBeVisible();
  await expect(page.getByRole("region", { name: "Where your files stand" })).toBeVisible();
}

/** Open the follow-up the brief says is ready, check it names both files, and copy it.
 * Returns the files it covers, by reference and address. */
async function readAndCopy(page: Page, said: RegExp): Promise<{ reference: string; href: string }[]> {
  const item = page.getByRole("list", { name: "Brief items" }).getByRole("listitem").filter({ hasText: said }).first();
  await expect(item).toBeVisible();
  await item.getByRole("button", { name: "Read and copy" }).click();
  const text = item.locator("[data-follow-up]");
  await expect(text.getByText(/^Subject: Following up: /)).toBeVisible();
  await expect(text.getByText(/the workbench sends nothing/)).toBeVisible();
  await expect(item.getByRole("button", { name: /send/i })).toHaveCount(0);
  const files: { reference: string; href: string }[] = [];
  for (const link of await text.getByRole("link").all()) {
    const reference = (await link.textContent()) ?? "";
    if (reference.startsWith("SUB-")) files.push({ reference, href: (await link.getAttribute("href")) ?? "" });
  }
  expect(files).toHaveLength(2);
  for (const { reference } of files) await expect(text.locator("pre")).toContainText(reference);
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  const copied = page.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/copied"));
  await text.getByRole("button", { name: "Copy" }).click();
  expect((await copied).status()).toBe(200);
  await expect(item.getByText(/^Copied /)).toBeVisible();
  return files.sort((a, b) => a.reference.localeCompare(b.reference));
}

test.describe.configure({ mode: "serial" });

test("follow-ups to one contact, copied twice, then none: the owner's path", async ({ browser }) => {
  test.setTimeout(600_000);
  const admin = await asPerson(browser, "Rowan Castellane");
  const clock = await api<{ can_set: boolean }>(admin, "/clock");
  test.skip(!clock.can_set, "ALLOW_SET_DATE is off here: only a review link can move today forward");
  const priya = await asPerson(browser, "Priya Venkataraman");

  // A week and a day on: one follow-up to the contact, covering both files.
  await moveUntil(admin, priya, readyAt(1));
  await openBrief(priya);
  await expect(priya.getByRole("heading", { name: /^New since / })).toBeVisible();
  const files = await readAndCopy(priya, /^A follow-up to .+ is ready to copy: 2 files, \d+ things? asked/);
  const references = files.map((f) => f.reference);
  // A file nobody has touched for a week says so on its row.
  const needs = priya.getByRole("group", { name: "Needs you" });
  await expect(needs.getByText(/nothing has moved for \d+ calendar days/).first()).toBeVisible();
  // The file's Drafts panel says when the last follow-up to its contact was copied.
  await priya.goto(`${files[0]?.href ?? ""}?topic=drafts`);
  await expect(priya.getByText(/^A follow-up to .+ was last copied /)).toBeVisible();

  // A week on: the second follow-up, copied too.
  await moveUntil(admin, priya, readyAt(2));
  await openBrief(priya);
  const again = await readAndCopy(priya, /^A second follow-up to .+ is ready to copy: 2 files/);
  expect(again.map((f) => f.reference)).toEqual(references);

  // A week more: no third, and the brief says to call the broker or close the file, once.
  const words = "Two follow-ups copied, no reply: call the broker or close the file";
  await moveUntil(admin, priya, (brief) => brief.items.some((i) => i.text === words));
  await openBrief(priya);
  const items = priya.getByRole("list", { name: "Brief items" });
  await expect(items.getByText(/follow-up to .+ is ready to copy/)).toHaveCount(0);
  for (const reference of references) {
    await expect(items.getByRole("listitem").filter({ hasText: reference }).filter({ hasText: words })).toHaveCount(1);
    const row = priya.locator(`[data-standing="${reference}"]`);
    await expect(row).toContainText("two follow-ups copied, no reply: call the broker or close the file");
    await expect(row.locator("xpath=ancestor::*[@role='group'][1]")).toHaveAttribute("aria-label", "Needs you");
  }
  // The next brief: it stands on the row, is not said again, and no third is prepared.
  await moveUntil(admin, priya, () => true, 4);
  await openBrief(priya);
  await expect(priya.getByRole("list", { name: "Brief items" }).getByText(words)).toHaveCount(0);
  await expect(priya.getByText(/follow-up to .+ is ready to copy/)).toHaveCount(0);
  for (const reference of references) {
    await expect(priya.locator(`[data-standing="${reference}"]`)).toContainText("no reply: call the broker");
  }
});

test("a person who assigns reads the team's files, each opening the work queue", async ({ browser }) => {
  async function readOnBrief(page: Page, endpoint: "brief" | "clock") {
    const [response] = await Promise.all([page.waitForResponse(`**/api/${endpoint}`), page.goto("/brief")]);
    expect(response.status()).toBe(200);
    return response.json();
  }

  const manager = await asPerson(browser, "Constance Achterberg");
  const brief = await readOnBrief(manager, "brief") as { written: boolean; earlier: string[] };
  const priya = await asPerson(browser, "Priya Venkataraman");
  if (brief.written === false && !process.env.CI) {
    // Only the administrator's clock distinguishes a local stack from a review link.
    const admin = await asPerson(browser, "Rowan Castellane");
    const clock = await readOnBrief(admin, "clock");
    expect(clock.can_set, "Today's brief is required when the review clock is enabled").toBe(false);
    await priya.goto("/brief");
    const [date] = brief.earlier;
    for (const page of [manager, priya]) {
      await expect(page.getByText("Today's brief has not been written yet.")).toBeVisible();
      if (date === undefined) return test.skip(true, "No earlier brief on this local stack");
      await page.getByLabel("Brief for").selectOption(date);
      await expect(page.getByRole("region", { name: "Where your files stand" })).toBeVisible();
    }
  } else {
    expect(brief.written).toBe(true);
    await openBrief(priya);
  }
  const team = manager.getByRole("region", { name: "Where the team's files stand" });
  const table = team.getByRole("table", { name: "The team's files" });
  await expect(table).toBeVisible();
  const row = table.getByRole("row").filter({ hasText: "Priya Venkataraman" });
  await expect(row).toBeVisible();
  await row.getByRole("link", { name: "Priya Venkataraman" }).click();
  await expect(manager).toHaveURL(/\/queue\?underwriter=[0-9a-f-]{36}/);
  // An underwriter has no team section.
  await expect(priya.getByRole("region", { name: "Where the team's files stand" })).toHaveCount(0);
});

test("the configuration owner changes one of the tick's numbers", async ({ browser }) => {
  const owner = await asPerson(browser, "Margarethe Oyelaran");
  await owner.goto("/cuo/tick");
  const form = owner.getByRole("form", { name: "The tick's numbers" });
  await expect(form).toBeVisible();
  for (const label of [
    "Days after asking before a follow-up is prepared",
    "Days between two follow-ups to one broker contact",
    "Follow-ups for one thing asked, before the brief says to call",
    "Calendar days with nothing moving before a file says so",
    "Days to the effective date within which a file is effective soon",
    "Days after a quote with no outcome before the brief lists it",
    "Hour of the day the brief is written",
  ])
    await expect(form.getByLabel(label)).toBeVisible();
  const quiet = form.getByLabel("Calendar days with nothing moving before a file says so");
  const before = await quiet.inputValue();
  const next = before === "6" ? "5" : "6";
  await quiet.fill(next);
  const saved = owner.waitForResponse((r) => r.request().method() === "PUT" && r.url().endsWith("/tick/settings"));
  await form.getByRole("button", { name: "Save the numbers" }).click();
  expect((await saved).status()).toBe(200);
  await expect(owner.getByText(/^Last changed by Margarethe Oyelaran/)).toBeVisible();
  // Put it back, so the stack is left as the seed made it.
  await form.getByLabel("Calendar days with nothing moving before a file says so").fill(before);
  const restored = owner.waitForResponse((r) => r.request().method() === "PUT" && r.url().endsWith("/tick/settings"));
  await form.getByRole("button", { name: "Save the numbers" }).click();
  expect((await restored).status()).toBe(200);
});

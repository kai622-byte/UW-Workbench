import { expect, test, type Browser, type Page } from "@playwright/test";

/*
 * The depth contract's machinery (Part 1): the brief after the administrator moves
 * "today" forward on a review link; a suggestion written, restated (no model on the test
 * twin, so kept as written) and listed for the roles that read them; and an action on a
 * file that changed since it was opened, refused and reloaded.
 */

async function signIn(page: Page, name: string) {
  await page.goto("/");
  await page.getByText(name, { exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/;

function activity(page: Page) {
  return page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: "Activity" });
}

async function asPerson(browser: Browser, name: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await signIn(page, name);
  return page;
}

test("the brief is written for the day after today moves forward", async ({ browser }) => {
  const admin = await asPerson(browser, "Rowan Castellane");
  await admin.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Brief/ }).click();
  await expect(admin.getByRole("heading", { name: "Brief", level: 1 })).toBeVisible();
  // The organisation's today, as the page reads it, and the day after.
  const today: string = await admin.evaluate(async () => {
    const token = localStorage.getItem("uw.session.token") ?? "";
    const response = await fetch("/api/clock", { headers: { "X-Workbench-Session": token } });
    return ((await response.json()) as { today: string }).today;
  });
  // The next working day: briefs are written Monday to Friday.
  const next = new Date(`${today}T12:00:00Z`);
  do next.setUTCDate(next.getUTCDate() + 1);
  while (next.getUTCDay() === 0 || next.getUTCDay() === 6);
  const form = admin.getByRole("region", { name: "Move today forward" });
  await form.getByLabel("New today").fill(next.toISOString().slice(0, 10));
  await form.getByRole("button", { name: "Move today forward" }).click();
  await expect(admin.getByText(/moved forward here; the real date is/)).toBeVisible();

  // The underwriter's own brief for the new today: written, with items or saying so.
  const priya = await asPerson(browser, "Priya Venkataraman");
  const brief = priya.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Brief/ });
  await brief.click();
  await expect(priya.getByRole("heading", { name: "Brief", level: 1 })).toBeVisible();
  await expect(priya.getByText("Today's brief has not been written yet.")).toHaveCount(0);
  await expect(
    priya.getByRole("list", { name: "Brief items" }).or(priya.getByText("Nothing new today.")),
  ).toBeVisible();
  // Opened: the menu entry no longer waits on the reader.
  await expect(brief).not.toContainText("waiting");
});

test("a suggestion is written, kept and listed for the roles that read them", async ({ browser }) => {
  const words = `Show the broker's office on the file (${Date.now()})`;
  const priya = await asPerson(browser, "Priya Venkataraman");
  await priya.getByRole("button", { name: "Suggest" }).click();
  const panel = priya.getByRole("region", { name: "Suggest" });
  await panel.getByLabel("Your suggestion").fill(words);
  await panel.getByRole("button", { name: "Send" }).click();
  // The test twin has no model key: the words are kept as written, and it says so.
  await expect(
    panel.getByText("No model was available to restate it, so your words are kept as written.").or(
      panel.getByText(/Restated in the workbench's words/),
    ),
  ).toBeVisible();
  await panel.getByRole("button", { name: "Keep" }).click();
  await expect(panel.getByLabel("Your suggestion")).toBeVisible();

  const lead = await asPerson(browser, "Wendeline Marchetti");
  const menu = lead.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: /Work queue/ })).toHaveCount(0);
  await menu.getByRole("link", { name: "Suggestions" }).click();
  await expect(lead.getByRole("heading", { name: "Suggestions", level: 1 })).toBeVisible();
  await expect(lead.getByText(words)).toBeVisible();
});

test("an action on a file that changed since it was opened is refused and reloaded", async ({ browser }) => {
  const first = await asPerson(browser, "Priya Venkataraman");
  // A file no other browser test works on: not the clearance test's planted pair, and
  // not the first in review (the hand-off test's).
  await first.goto("/clearance");
  const taken = new Set<string>();
  const pair = first.getByRole("row").filter({ hasText: "Competing broker" }).first();
  // The table loads after the page; once the clearance test has resolved the pair it is
  // gone, and its blocked submission is no longer in review or to work.
  await pair.waitFor({ timeout: 15_000 }).catch(() => undefined);
  if (await pair.count()) {
    for (const link of await pair.getByRole("link").all()) {
      const id = (await link.getAttribute("href"))?.match(UUID)?.[0];
      if (id) taken.add(id);
    }
  }
  await first.goto("/queue?tab=to_work");
  await expect(first.getByRole("row").nth(1)).toBeVisible();
  const rows = (await first.getByRole("row").all()).slice(1).reverse();
  let picked = false;
  for (const row of rows) {
    const link = row.getByRole("link").first();
    const id = (await link.getAttribute("href"))?.match(UUID)?.[0];
    if (id && !taken.has(id)) {
      await link.click();
      picked = true;
      break;
    }
  }
  expect(picked, "a file to work outside the clearance pair").toBe(true);
  await expect(first.getByRole("heading", { level: 1 })).toBeVisible();
  const file = first.url();
  await activity(first).click();

  // Someone else adds a note to the same file after it was opened.
  const second = await asPerson(browser, "Halima Osei");
  await second.goto(file);
  await activity(second).click();
  await second.getByLabel("Note").fill("Called the broker");
  const secondSent = second.waitForRequest((r) => r.method() === "POST" && r.url().endsWith("/notes"));
  await second.getByRole("button", { name: "Add note" }).click();
  const secondVersion = (await secondSent).headers()["x-submission-version"];
  await expect(second.getByText("Called the broker").first()).toBeVisible();

  await first.getByLabel("Note").fill("Checked the loss runs");
  const sent = first.waitForRequest((r) => r.method() === "POST" && r.url().endsWith("/notes"));
  await first.getByRole("button", { name: "Add note" }).click();
  // The note carries the version this screen was drawn from, which the other person's
  // note has since moved past.
  const header = (await sent).headers()["x-submission-version"];
  expect(header, "the note sent the version the file was opened at").toBeDefined();
  expect(Number(header), "the other person's note moved the version on").toBeLessThan(
    Number(secondVersion) + 1,
  );
  await expect(
    first.getByText(
      "This file has changed since you opened it. It has been reloaded: check it and try again.",
    ).first(),
  ).toBeVisible();
  // Reloaded: the other person's note is on screen now.
  await expect(first.getByText("Called the broker").first()).toBeVisible();
  // Tried again on the reloaded file, it goes through.
  await first.getByRole("button", { name: "Add note" }).click();
  await expect(first.getByText("Checked the loss runs").first()).toBeVisible();
});

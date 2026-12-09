import { expect, test, type Browser, type Page } from "@playwright/test";
import { everyonesQueue } from "./helpers";

/*
 * The depth contract's machinery (Part 1): the brief after the administrator moves
 * "today" forward on a review link; a suggestion written with a pasted screenshot, sent
 * on a copy with no mail set up and listed for the roles that read them; and an action on
 * a file that changed since it was opened, refused and reloaded.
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
  const { today, can_set } = await admin.evaluate(async () => {
    const token = localStorage.getItem("uw.session.token") ?? "";
    const response = await fetch("/api/clock", { headers: { "X-Workbench-Session": token } });
    return (await response.json()) as { today: string; can_set: boolean };
  });
  // Only a review link switches ALLOW_SET_DATE on (deploy-review.sh); a local stack has
  // no form to move today forward.
  test.skip(!can_set, "ALLOW_SET_DATE is off here: only a review link can move today forward");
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

// A PNG of one transparent pixel.
const ONE_PIXEL_PNG =
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=";

test("a suggestion is sent with a pasted screenshot and listed for the roles that read them", async ({
  browser,
  request,
}) => {
  const { suggestion_mail: mail } = (await (await request.get("/api/health")).json()) as {
    suggestion_mail: "smtp" | "not_configured";
  };
  const words = `Show the broker's office on the file (${Date.now()})`;
  const priya = await asPerson(browser, "Priya Venkataraman");
  await priya.getByRole("button", { name: "Suggest" }).click();
  const panel = priya.getByRole("region", { name: "Suggest" });
  await expect(
    panel.getByText(mail === "smtp" ? /It is emailed as you wrote it/ : /has no mail set up, so nothing is emailed/),
  ).toBeVisible();
  const box = panel.getByLabel("Your suggestion");
  await box.fill(words);
  // A paste as the browser hands one over when the clipboard holds a screenshot: the
  // image and nothing else. The real clipboard is never read.
  await box.evaluate((target, png) => {
    const data = new DataTransfer();
    const bytes = Uint8Array.from(atob(png), (c) => c.charCodeAt(0));
    data.items.add(new File([bytes], "image.png", { type: "image/png" }));
    target.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
  }, ONE_PIXEL_PNG);
  const thumbnail = panel.getByRole("img", { name: "Screenshot 1 of 1" });
  await expect(thumbnail).toBeVisible();
  // The picture itself loaded, not only an element carrying its label.
  await expect
    .poll(() => thumbnail.evaluate((img: HTMLImageElement) => (img.complete ? img.naturalWidth : 0)))
    .toBeGreaterThan(0);
  await expect(box).toHaveValue(words);

  // On a stack whose mail is live, Send would email the owner's inbox.
  test.skip(mail === "smtp", "This stack emails suggestions: the browser tests send none");
  await panel.getByRole("button", { name: "Send suggestion" }).click();
  const outcome = "Listed. Not emailed: this copy has no mail set up.";
  await expect(panel.locator("p:not([role=status])", { hasText: outcome })).toBeVisible();
  await expect(panel.getByRole("status")).toHaveText(outcome);
  await expect(box).toHaveValue("");
  await expect(panel.getByRole("img", { name: /^Screenshot/ })).toHaveCount(0);

  const lead = await asPerson(browser, "Wendeline Marchetti");
  const menu = lead.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: /Work queue/ })).toHaveCount(0);
  await menu.getByRole("link", { name: "Suggestions" }).click();
  await expect(lead.getByRole("heading", { name: "Suggestions", level: 1 })).toBeVisible();
  const row = lead.getByRole("row").filter({ hasText: words });
  await expect(row).toBeVisible();
  await expect(row).toContainText("Not emailed: no mail set up");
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
  await first.goto(everyonesQueue("tab=to_work"));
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

  // Someone else adds a note to the same file after it was opened. Wait for the API to
  // have saved it: the words typed in the note box would match on screen before then.
  const second = await asPerson(browser, "Halima Osei");
  await second.goto(file);
  await activity(second).click();
  await second.getByLabel("Note").fill("Called the broker");
  const saved = second.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith("/notes"),
  );
  await second.getByRole("button", { name: "Add note" }).click();
  expect((await saved).status(), "the other person's note was saved").toBe(201);

  // This screen was drawn before that note: its change is refused and the file reloads.
  await first.getByLabel("Note").fill("Checked the loss runs");
  const refused = first.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith("/notes"),
  );
  await first.getByRole("button", { name: "Add note" }).click();
  const answer = await refused;
  expect(answer.status()).toBe(409);
  expect((await answer.json()).code).toBe("file_changed");
  await expect(
    first.getByText(
      "This file has changed since you opened it. It has been reloaded: check it and try again.",
    ).first(),
  ).toBeVisible();
  // Reloaded: the other person's note is in the activity now, not only in a note box.
  await expect(first.getByRole("listitem").filter({ hasText: "Called the broker" })).toBeVisible();
  // Tried again on the reloaded file, it goes through.
  const again = first.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith("/notes"),
  );
  await first.getByRole("button", { name: "Add note" }).click();
  expect((await again).status()).toBe(201);
  await expect(
    first.getByRole("listitem").filter({ hasText: "Checked the loss runs" }),
  ).toBeVisible();
});

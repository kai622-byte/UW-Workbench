import { expect, test, type Locator, type Page } from "@playwright/test";

import { aiCheck, doneCheck } from "../src/test/ai-check";
import { assignTo, fileToWork, openTopic, sessionOf, signIn, topic, waitForEntrance } from "./helpers";

/** The work queue's first view. Other tests give the same person files, so each test looks
 * for its own file by its name and counts nothing that it did not make. */
const PRIYA = "Priya Venkataraman";

/** The broker writes back, and an underwriting assistant ties the email to the file it answers. */
async function reply(page: Page, id: string) {
  const stamp = `${Date.now()}`;
  const lines = [
    "From: New Producer <new.producer@lakeside.example>", "To: submissions@quillfeather.example",
    `Subject: Loss runs ${stamp}`, `Date: ${new Date().toUTCString()}`, `Message-ID: <${stamp}@lakeside.example>`,
    "MIME-Version: 1.0", 'Content-Type: multipart/mixed; boundary="part"', "",
    "--part", "Content-Type: text/plain", "", "The loss runs you asked for are attached.",
    "--part", "Content-Type: text/plain", `Content-Disposition: attachment; filename="loss runs ${stamp}.txt"`, "", `Loss runs of ${stamp}`,
    "--part--", "",
  ];
  const headers = await sessionOf(page, "Dexter Lindgren");
  const file = { name: `${stamp}.eml`, mimeType: "message/rfc822", buffer: Buffer.from(lines.join("\r\n")) };
  const sent = await page.request.post("/api/intake/emails", { headers, multipart: { file } });
  expect(sent.ok(), await sent.text()).toBeTruthy();
  const email = `/api/intake/emails/${((await sent.json()) as { id: string }).id}`;
  const status = async () => ((await (await page.request.get(email, { headers })).json()) as { status: string }).status;
  await expect.poll(status, { timeout: 60_000 }).toBe("needs_review");
  const tied = await page.request.post(`${email}/resolve`, { headers, data: { kind: "follow_up", submission_id: id } });
  expect(tied.ok(), await tied.text()).toBeTruthy();
}

// A last refresh can still be reading the real response when the assertions finish.
test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: "wait" });
});

/** The one thing that carries "Next" on the page. */
const next = (page: Page) => page.locator("[aria-describedby=next-step]").filter({ visible: true });

/** "Next" stands at this, and leads on from it. */
async function follow(page: Page, name: string | RegExp) {
  await expect(next(page)).toHaveAccessibleName(name);
  await next(page).click();
}

/** As when somebody comes back to the window: the list is asked for at once. Its rows hold still
 * under a resting pointer, so move the pointer away before waiting for one to change. */
const look = (page: Page) => page.evaluate(() => window.dispatchEvent(new Event("visibilitychange")));

async function fileOfPriya(page: Page, called: string) {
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

/** The endorsements of a file that went into review are recommended in the background, a moment
 * after the answer. Before that a file cannot be handed off, and a value corrected is no change since. */
async function recommended(page: Page, id: string, headers: Record<string, string>) {
  const read = async () => (await (await page.request.get(`/api/submissions/${id}/handoff`, { headers })).json()) as { lines: { selections: unknown[] }[] };
  await expect.poll(async () => (await read()).lines.some((line) => line.selections.length > 0)).toBe(true);
}

/** The list itself, without the files of the sample book and of other tests. `old` was handed
 * off just now and stands as if that was days ago: not looked at today until this page opens it. */
async function only(page: Page, files: { id: string }[], old?: { id: string }) {
  let opened = false;
  page.on("requestfinished", (request) => { opened ||= request.url().endsWith(`/submissions/${old?.id}/opened`); });
  await page.route("**/api/submissions/needs-you", async (route) => {
    const response = await route.fetch();
    const answer = (await response.json()) as { files: { id: string; looked: boolean }[] };
    const shown = answer.files.filter((f) => files.some(({ id }) => id === f.id))
      .map((f) => ({ ...f, looked: f.looked && (f.id !== old?.id || opened) }));
    await route.fulfill({ response, json: { ...answer, files: shown } });
  });
}

const list = (page: Page, name: string) => page.getByRole("table", { name, exact: true });
/** The numbers in the menu, on the tab and in the list, read in one moment. */
const numbers = (page: Page) =>
  page.evaluate(() => [
    Number(document.querySelector('nav[aria-label="Main"] a[href="/queue"] [aria-label]')?.textContent ?? 0),
    Number(document.querySelector('nav[aria-label="Your files"] button')!.textContent!.replace(/\D/g, "")),
    document.querySelectorAll('table[aria-label="Needs you"] tbody tr').length,
  ]);

test("a file is new until it is opened, comes up by itself when it waits for the reader, and no row moves under the pointer", async ({ page }) => {
  await signIn(page, PRIYA);
  const { id, name, wait } = await fileOfPriya(page, "Larkmoor Grocer");
  await page.goto("/queue");
  const row = list(page, "Needs you").getByRole("row").filter({ hasText: name });
  await expect(row).toContainText("Assigned to youNewBy Constance Achterberg");
  await row.getByRole("link", { name }).click();
  await expect(page).toHaveURL(new RegExp(`/submissions/${id}`));
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Work queue/ }).click();
  await page.getByRole("button", { name: /^Moving/ }).click();
  await expect(list(page, "Moving").getByRole("row").filter({ hasText: name })).toContainText("Not started yet");
  await expect(row).toHaveCount(0);

  await wait("", { party: "underwriter", thing: "the roof report" });
  await page.mouse.move(0, 0);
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
  await expect(page.getByRole("status").getByText(`${name} no longer needs you.`)).toBeVisible();
  expect(await link.boundingBox()).toEqual(before);
  await page.mouse.move(0, 0);
  await expect(row).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Update the list" })).toHaveCount(0);

  // The group is as it was left, also after a look into the file.
  await list(page, "Moving").getByRole("link", { name }).click();
  await expect(page).toHaveURL(new RegExp(`/submissions/${id}`));
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Work queue/ }).click();
  await expect(list(page, "Moving").getByRole("link", { name })).toBeVisible();
});

test("a broker's answer is said wherever its underwriter is, until they open the file", async ({ page }) => {
  await signIn(page, PRIYA);
  const other = await fileOfPriya(page, "Larkmoor Bakery");
  const { id, name, wait } = await fileOfPriya(page, "Larkmoor Florist");
  await wait("", { party: "broker", thing: "loss runs" });
  await page.goto(`/submissions/${id}?files=${id},${other.id}`);
  const tab = page.getByRole("link", { name: new RegExp(`^${name}`) });
  await expect(tab).toHaveAttribute("aria-current", "page");
  await page.getByRole("link", { name: new RegExp(`^${other.name}`) }).click();
  await expect(tab).not.toHaveAttribute("aria-current", "page");

  await reply(page, id);
  await expect(async () => {
    await look(page);
    await expect(tab).toContainText("Broker replied", { timeout: 3_000 });
  }).toPass({ timeout: 60_000 });
  await tab.click();
  const said = page.locator("[data-changed]").filter({ visible: true });
  await expect(said).toContainText("The broker replied. 1 document arrived.");
  // The documents are the first step, once: then the file's own.
  await expect(page.getByRole("link", { name: "Open the documents" }).filter({ visible: true })).toHaveCount(1);
  await follow(page, "Open the documents");
  await expect(page).toHaveURL(/topic=files/);
  await expect(page.getByText(/^loss runs \d+\.txt$/).first()).toBeVisible();
  await expect(next(page)).toHaveAccessibleName("Triage");
  await topic(page, "Overview").click();
  await expect(said).toContainText("The broker replied. 1 document arrived.");
  await expect(next(page)).toHaveAccessibleName("Go to Triage");

  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Work queue/ }).click();
  const row = list(page, "Needs you").getByRole("row").filter({ hasText: name });
  const last = list(page, "Needs you").getByRole("row").last();
  await expect(last).toBeVisible();
  await expect(row).toHaveCount(0);

  // It answers once more while the pointer is in the list: the line says so, and the rows wait,
  // also where the sentence is longer than the line it takes the place of.
  await page.setViewportSize({ width: 768, height: 900 });
  await wait("", { party: "broker", thing: "the lease" });
  await last.hover();
  await waitForEntrance(last);
  const before = (await last.boundingBox())!;
  await reply(page, id);
  const line = page.getByRole("status").filter({ hasText: `${name} is back: Broker replied, you waited for the lease, 1 document arrived.` });
  await expect(async () => {
    await look(page);
    await expect(line).toBeVisible({ timeout: 3_000 });
  }).toPass({ timeout: 60_000 });
  expect(await last.boundingBox()).toEqual(before);
  await expect(row).toHaveCount(0);
  await page.getByRole("button", { name: /^Show (it|them)$/ }).click();
  await expect(row).toContainText("Broker repliedNewYou waited for the lease · 1 document arrived · ");
  await expect.poll(async () => new Set(await numbers(page)).size).toBe(1);

  // The next email answers nothing anybody waits for: it is said as well, until the file is opened.
  await row.getByRole("link", { name }).click();
  await expect(said).toContainText("The broker replied. 1 document arrived.");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Work queue/ }).click();
  await expect(last).toBeVisible();
  await expect(row).toHaveCount(0);
  await page.mouse.move(0, 0);
  await reply(page, id);
  await expect(async () => {
    await look(page);
    await expect(row).toContainText("Email arrivedNewWith 1 document · ", { timeout: 3_000 });
  }).toPass({ timeout: 60_000 });
  await row.getByRole("link", { name }).click();
  await expect(said).toContainText("An email arrived with 1 document.");
  await expect(next(page)).toHaveAccessibleName("Open the documents");
});

test("what comes in while its file is in front is said on every page of it", async ({ page }) => {
  await signIn(page, PRIYA);
  const { id, wait } = await fileOfPriya(page, "Larkmoor Joinery");
  const line = page.locator("#next-bar");
  const said = page.locator("[data-changed]").filter({ visible: true });
  /** Not behind the header or the bar at the lower edge, and not said a second time there. */
  async function seen() {
    await expect(said).toBeInViewport({ ratio: 1 });
    await expect.poll(() => said.evaluate((row) => {
      const { top, bottom } = row.getBoundingClientRect();
      return top >= document.querySelector("main header")!.getBoundingClientRect().bottom
        && bottom <= document.querySelector("#next-bar")!.getBoundingClientRect().top;
    })).toBe(true);
    await expect(line).not.toContainText("See what changed");
  }
  async function comes(words: string, beside?: Locator) {
    await expect(async () => {
      await look(page);
      await expect(line).toContainText(words, { timeout: 3_000 });
    }).toPass({ timeout: 60_000 });
    const way = line.getByRole("link", { name: "See what changed" });
    // What leads on stands under it, not behind it. A trial click would reach the bar, which then
    // takes no press for a moment.
    await beside?.hover({ trial: true });
    if (beside) expect((await way.boundingBox())!.y).toBeLessThan((await beside.boundingBox())!.y);
    await way.click();
    await expect(said).toContainText(words);
    await seen();
  }

  await wait("", { party: "broker", thing: "loss runs" });
  await page.goto(`/submissions/${id}/review`);
  await expect(page.getByRole("region", { name: "Extracted values" })).toBeVisible();
  await reply(page, id);
  await comes("The broker replied. 1 document arrived.");

  // On a phone the row lies behind the bar with "Next", also when the page has just opened.
  await page.setViewportSize({ width: 390, height: 664 });
  await page.goto(`/submissions/${id}`);
  await expect(line.getByText("Next", { exact: true })).toBeVisible();
  await reply(page, id);
  await comes("An email arrived with 1 document.", line.getByRole("link", { name: "Open the documents" }));

  // From the values, with three files open there: the header grows with them after the page has opened.
  const [second, third] = [await fileToWork(page, "Larkmoor Joinery"), await fileToWork(page, "Larkmoor Joinery")];
  await page.goto(`/submissions/${id}/review?files=${id},${second.id},${third.id}`);
  await expect(page.getByRole("region", { name: "Extracted values" })).toBeVisible();
  await reply(page, id);
  await comes("An email arrived with 1 document.");
  await expect(page.locator("main header").getByRole("link", { name: /Larkmoor Joinery/ })).toHaveCount(3);

  // The page "AI check" has a bar of its own there, as if AI were on.
  const manager = await sessionOf(page, "Constance Achterberg");
  const { version } = (await (await page.request.get(`/api/submissions/${id}`, { headers: manager })).json()) as { version: number };
  const started = await page.request.post(`/api/submissions/${id}/triage/move-to-review`, { headers: { ...manager, "X-Submission-Version": String(version) }, data: {} });
  expect(started.ok(), await started.text()).toBeTruthy();
  await page.route(`**/api/submissions/${id}/ai-check`, (route) => route.fulfill({ json: aiCheck() }));
  await page.goto(`/submissions/${id}?topic=agent`);
  const cost = line.getByRole("button", { name: "See its button and what it costs" });
  await expect(cost).toBeVisible();
  await reply(page, id);
  await comes("An email arrived with 1 document.", cost);

  // Where the row can be read when it comes, nothing is said twice.
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/submissions/${id}`);
  await expect(page.getByRole("region", { name: "Overview" })).toBeVisible();
  await reply(page, id);
  await expect(async () => {
    await look(page);
    await expect(said).toContainText("An email arrived with 1 document.", { timeout: 3_000 });
  }).toPass({ timeout: 60_000 });
  await seen();
});

test("Next leads from a hand-off to the next file, also after a value was corrected just before it", async ({ page }) => {
  await signIn(page, PRIYA);
  const manager = await sessionOf(page, "Constance Achterberg");
  const other = await fileOfPriya(page, "Larkmoor Printer");
  await other.wait("", { party: "underwriter", thing: "a decision" });
  const { id, name } = await fileOfPriya(page, "Larkmoor Tailor");
  const send = async (path: string, headers: Record<string, string>, data: object, on = `/api/submissions/${id}`) => {
    const { version } = (await (await page.request.get(`/api/submissions/${id}`, { headers })).json()) as { version: number };
    const response = await page.request.post(`${on}${path}`, { headers: { ...headers, "X-Submission-Version": String(version) }, data });
    expect(response.ok(), await response.text()).toBeTruthy();
  };
  const corrects = async (headers: Record<string, string>, value: string) => {
    const read = (await (await page.request.get(`/api/submissions/${id}/facts`, { headers })).json()) as { facts: { id: string; field: string }[] };
    await send("/override", headers, { value, reason: "The broker said so" }, `/api/facts/${read.facts.find((fact) => fact.field === "sic_code")!.id}`);
  };
  await only(page, [other, { id }]);
  await send("/triage/move-to-review", manager, {});
  await recommended(page, id, manager);
  const mine = await sessionOf(page, PRIYA);
  await corrects(mine, "1711");

  await page.goto(`/submissions/${id}?topic=endorsements`);
  // What the click settles stands above it, and afterwards in Activity.
  const section = page.locator("#hand-off");
  await expect(section).toContainText("1 warning. Handing off settles it:");
  await expect(section).toContainText(/SIC code: before \d{4}, now 1711\. Changed after triage and after the endorsements were recommended\./);
  await page.getByRole("button", { name: "Hand off ready for rating" }).click();
  const said = page.locator("[data-changed]").filter({ visible: true });
  await expect(said).toContainText("Warnings: before 1, now 0, kept in Activity.");
  await page.goto(`/submissions/${id}?topic=activity`);
  await expect(page.getByText(/1 warning settled: SIC code changed after triage and after the endorsements were recommended/).filter({ visible: true })).toBeVisible();
  await page.goto(`/submissions/${id}`);
  await expect(next(page)).toHaveAccessibleName("Back to the work queue");
  await next(page).click();
  // The queue opens on the next file, and that one opens: never the file just handed off.
  const row = list(page, "Needs you").getByRole("row").filter({ hasText: name });
  await expect(list(page, "Needs you").getByRole("row").filter({ hasText: other.name })).toBeVisible();
  await expect(row).toHaveCount(0);
  await expect(next(page)).toHaveAccessibleName(/./);
  await next(page).click();
  await expect(page).toHaveURL(/\/submissions\/[^/]+$/);
  // The path alone: what follows it lists the open tabs, the last file among them.
  expect(new URL(page.url()).pathname).not.toBe(`/submissions/${id}`);

  // A colleague changes the value after the hand-off: now the file is back, once.
  await corrects(manager, "1731");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Work queue/ }).click();
  await expect(row).toContainText("Changed since the hand-offNewSIC code 1711, now 1731 · by Constance Achterberg · just now");
  await row.getByRole("link", { name }).click();
  await expect(page.locator("[data-changed]").filter({ visible: true })).toContainText("SIC code: before 1711, now 1731, changed by Constance Achterberg after the hand-off.");
  // First to the value, then to the next file.
  await follow(page, "Check the value and its source");
  await expect(page.getByRole("button", { name: /^SIC code/, expanded: true })).toBeVisible();
  await follow(page, "Back to the file");
  await follow(page, "Back to the work queue");
  await expect(list(page, "Needs you").getByRole("row").filter({ hasText: other.name })).toBeVisible();
  await expect(row).toHaveCount(0);

  // The value once more, and a document: each of them once, and the underwriter corrects the value on the way.
  await page.mouse.move(0, 0);
  await corrects(manager, "1741");
  await reply(page, id);
  await expect(async () => {
    await look(page);
    await expect(row).toContainText("SIC code 1731, now 1741 · by Constance Achterberg · ", { timeout: 3_000 });
    await expect(row).toContainText("Also: an email arrived");
  }).toPass({ timeout: 60_000 });
  await row.getByRole("link", { name }).click();
  await expect(page.getByRole("link", { name: "Open the documents" })).toHaveCount(0);
  await follow(page, "Check the value and its source");
  await follow(page, "Back to the file");
  await follow(page, "Open the documents");
  await expect(page).toHaveURL(/topic=files/);
  await follow(page, "Overview");
  await expect(next(page)).toHaveAccessibleName("Back to the work queue");
  await corrects(mine, "1751");
  await follow(page, "Back to the work queue");
  await expect(list(page, "Needs you").getByRole("row").filter({ hasText: other.name })).toBeVisible();
  await expect(row).toHaveCount(0);

  // And what a colleague changes after that is news again.
  await page.mouse.move(0, 0);
  await corrects(manager, "1761");
  await expect(async () => {
    await look(page);
    await expect(row).toContainText("Changed since the hand-offNewSIC code 1751, now 1761", { timeout: 3_000 });
  }).toPass({ timeout: 60_000 });
  await other.wait("/clear", {});
});

test("who clicks nothing but Next comes to every file with a step of its own, and to an end", async ({ page }) => {
  test.setTimeout(120_000);
  await signIn(page, PRIYA);
  const manager = await sessionOf(page, "Constance Achterberg");
  const mine = await sessionOf(page, PRIYA);
  const send = async (id: string, path: string, headers: Record<string, string>, data: object = {}) => {
    const { version } = (await (await page.request.get(`/api/submissions/${id}`, { headers })).json()) as { version: number };
    const response = await page.request.post(`/api/submissions/${id}${path}`, { headers: { ...headers, "X-Submission-Version": String(version) }, data });
    expect(response.ok(), await response.text()).toBeTruthy();
  };
  const inReview = async (called: string) => {
    const made = await fileOfPriya(page, called);
    await send(made.id, "/triage/move-to-review", manager);
    await recommended(page, made.id, manager);
    return made;
  };
  // Both stand on top, for the list puts the same day in the order of the numbers. The first
  // was handed off and waits on the reader since: work the opening does not take away.
  const handed = await inReview("Larkmoor Handed");
  await send(handed.id, "/hand-off", mine, { note: "Ready" });
  await handed.wait("", { party: "underwriter", thing: "a word with the broker" });
  // The second waits on somebody else, and something on it needs attention all the same.
  const waiting = await inReview("Larkmoor Waiting");
  const read = (await (await page.request.get(`/api/submissions/${waiting.id}/facts`, { headers: manager })).json()) as { facts: { id: string; field: string }[] };
  const { version } = (await (await page.request.get(`/api/submissions/${waiting.id}`, { headers: manager })).json()) as { version: number };
  const corrected = await page.request.post(`/api/facts/${read.facts.find((fact) => fact.field === "sic_code")!.id}/override`, {
    headers: { ...manager, "X-Submission-Version": String(version) }, data: { value: "1711", reason: "The broker said so" },
  });
  expect(corrected.ok(), await corrected.text()).toBeTruthy();
  await waiting.wait("", { party: "manager", thing: "an answer" });
  const others = [];
  for (const called of ["Larkmoor First", "Larkmoor Second"]) {
    const made = await inReview(called);
    await made.wait("", { party: "underwriter", thing: "a decision" });
    others.push(made);
  }
  const files = [handed, waiting, ...others];
  for (const { id } of files) await page.request.post(`/api/submissions/${id}/opened`, { headers: mine });
  await only(page, files, handed);

  await page.goto("/queue");
  const rows = list(page, "Needs you").getByRole("row").filter({ has: page.getByRole("link") });
  await expect(rows).toHaveText(files.map(({ name }) => new RegExp(name)));
  await expect(rows.first()).toContainText(/Waiting on you.*Also: (.* · )?handed off on \w+ \d+/);
  const steps = [handed, ...others];
  const visited = new Set<string>();
  const queue = () => new URL(page.url()).pathname === "/queue";
  for (let clicks = 0; clicks < 30; clicks++) {
    if (queue()) {
      await expect(rows.first()).toBeVisible();
      if (visited.size === steps.length) break;
    }
    const stands = async () => `${page.url()} ${(await next(page).allTextContents()).join()}`;
    const before = await stands();
    // After a click in the bar the page takes no press for a moment.
    await expect(page.locator("[data-settling]")).toHaveCount(0);
    // At a value it stands before two buttons, "Confirm" and "Correct". A page just opened can
    // still take the thing away that the last one showed: then nothing was clicked.
    const thing = next(page).and(page.locator("a, button")).or(next(page).getByRole("button").first()).first();
    await expect(() => thing.click({ timeout: 1_000 })).toPass();
    await expect.poll(stands).not.toBe(before);
    const [, id] = /submissions\/([^/]+)/.exec(new URL(page.url()).pathname) ?? [];
    if (id) visited.add(id);
  }
  // Handed off and with work on it: led to once, for it was not looked at today.
  expect([...visited]).toEqual(steps.map(({ id }) => id));
  // What is left keeps its row, and nobody is sent round in a circle.
  await expect(rows).toHaveText([handed, waiting].map(({ name }) => new RegExp(name)));
  await expect(next(page)).toHaveCount(0);

  // Opened once more that day, by the name: the page knows what was looked at, and once it is
  // settled there, says so at once.
  const box = page.getByRole("region", { name: "Next step" });
  await rows.first().getByRole("link", { name: handed.name }).click();
  await expect(box).toContainText("This file stays in “Needs you”. The next one is in your work queue.");
  await openTopic(page, "Findings");
  await page.locator("#waiting").getByRole("button", { name: "Clear wait" }).click();
  await expect(page.locator("#waiting")).not.toContainText("Waiting on");
  await follow(page, "Overview");
  await expect(box).toContainText("This file is done for now. The next one is in your work queue.", { timeout: 3_000 });
  await follow(page, "Back to the work queue");
  await expect(rows).toHaveText([new RegExp(waiting.name)]);
  await waiting.wait("/clear", {});
});

test("documents that come in during a review are looked at once, and what says so covers nothing at the end of a page", async ({ page }) => {
  await signIn(page, PRIYA);
  const { id } = await fileOfPriya(page, "Larkmoor Upholsterer");
  const manager = await sessionOf(page, "Constance Achterberg");
  const { version } = (await (await page.request.get(`/api/submissions/${id}`, { headers: manager })).json()) as { version: number };
  const started = await page.request.post(`/api/submissions/${id}/triage/move-to-review`, { headers: { ...manager, "X-Submission-Version": String(version) }, data: {} });
  expect(started.ok(), await started.text()).toBeTruthy();
  const line = page.locator("#next-bar");
  const said = page.locator("[data-changed]").filter({ visible: true });
  /** At the very end of the page the last of it stands above the line, not behind it. */
  async function free(last: Locator) {
    await page.evaluate(() => {
      window.scrollTo(0, document.documentElement.scrollHeight);
      for (const part of document.querySelectorAll('[aria-label="Extracted values"] *')) part.scrollTop = part.scrollHeight;
    });
    // The line itself, not its frame, which has no height of its own around something that floats.
    const text = line.getByRole("link", { name: "See what changed" }).locator("..");
    await expect(text).toBeVisible();
    await expect.poll(async () => (await last.boundingBox())!.y + (await last.boundingBox())!.height - (await text.boundingBox())!.y).toBeLessThanOrEqual(0);
  }
  await page.goto(`/submissions/${id}`);
  await expect(next(page)).toHaveAccessibleName(/./);
  const own = (await next(page).innerText()).replace(/^Next\s*/, "");

  await page.goto(`/submissions/${id}/review`);
  const values = page.getByRole("region", { name: "Extracted values" });
  await expect(values).toBeVisible();
  await reply(page, id);
  await expect(async () => {
    await look(page);
    await expect(line).toContainText("An email arrived with 1 document.", { timeout: 3_000 });
  }).toPass({ timeout: 60_000 });
  // The first document brings a panel above the values, a moment after the line.
  await expect(page.getByRole("region", { name: "Document", exact: true })).toBeVisible();
  for (const [width, height] of [[1440, 900], [390, 664]] as const) {
    await page.setViewportSize({ width, height });
    await free(values.locator("[data-group]").last());
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await line.getByRole("link", { name: "See what changed" }).click();
  await expect(said).toContainText("An email arrived with 1 document.");
  // Who opens them from the menu still sees the step, until they follow it.
  await openTopic(page, "Files");
  await follow(page, "Overview");
  await follow(page, "Open the documents");
  await expect(page).toHaveURL(/topic=files/);
  await follow(page, "Overview");
  await expect(next(page)).toHaveAccessibleName(own);
  await expect(page.getByRole("link", { name: "Open the documents" })).toHaveCount(0);

  // A check that ends on its own page is told on that page, where its row stands.
  let check = aiCheck({ running: true, id: "c1", parts: doneCheck().parts });
  await page.route(`**/api/submissions/${id}/ai-check`, (route) => route.fulfill({ json: check }));
  await page.setViewportSize({ width: 390, height: 420 });
  await page.goto(`/submissions/${id}?topic=agent`);
  const card = page.getByRole("region", { name: "AI check" });
  await expect(card).toContainText("Running.");
  await page.evaluate(() => window.scrollTo(0, 0));
  check = doneCheck({ gap: "incomplete" });
  await expect(line).toContainText("The AI check is not complete.");
  await free(card.getByRole("link", { name: "Back to the review" }));
  await page.evaluate(() => window.scrollTo(0, 0));
  await line.getByRole("link", { name: "See what changed" }).click();
  await expect(page).toHaveURL(/topic=agent/);
  await expect(card.locator("[data-changed]")).toBeInViewport({ ratio: 1 });
  await expect(line).not.toContainText("See what changed");

  // The name of a paper can be one long word. It breaks, above the button and under "Conflicts".
  const message = `loss_run_${"of_the_larkmoor_upholsterer_".repeat(4)}2026.xlsx: Loss run needs to be by line of business`;
  const note = { code: "loss_run_not_by_line", message, text: message, severity: "warning", fields: [], stays: null, settled: false };
  await page.route(`**/api/submissions/${id}/*`, async (route) => {
    const part = route.request().url().split("/").at(-1);
    if (part !== "handoff" && part !== "overview") return route.fallback();
    const response = await route.fetch();
    const answer = await response.json() as { submission: object };
    await route.fulfill({ response, json: part === "handoff" ? { ...answer, warnings: [note] }
      : { ...answer, submission: { ...answer.submission, conflicts: [note] } } });
  });
  for (const [width, height] of [[390, 664], [1440, 900]] as const) {
    await page.setViewportSize({ width, height });
    for (const topic of ["endorsements", "overview"]) {
      await page.goto(`/submissions/${id}?topic=${topic}`);
      const words = page.getByText(message).filter({ visible: true });
      await expect(words).toBeVisible();
      const over = await words.evaluate((text) => {
        const card = text.closest("section, [data-slot=card]")!.getBoundingClientRect();
        const range = document.createRange();
        range.selectNodeContents(text);
        return Math.max(range.getBoundingClientRect().right - card.right, document.documentElement.scrollWidth - window.innerWidth);
      });
      expect(over, `${topic} at ${width}`).toBeLessThanOrEqual(0);
    }
  }
});

test("the first view fits every width, with letters a little wider or narrower too", async ({ page }) => {
  await signIn(page, PRIYA);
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

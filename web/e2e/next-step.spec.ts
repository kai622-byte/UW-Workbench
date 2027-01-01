import { expect, test, type Locator, type Page } from "@playwright/test";

import { assignTo, fileInReview, fileStage, fileToWork, openTopic, sessionOf, signIn, topic } from "./helpers";

/** The first card of the Overview, which says what comes next: the innermost box with that heading. */
const card = (page: Page, heading: string) => page.locator("section").filter({ has: page.getByRole("heading", { name: heading, exact: true }) }).last();
// The bar can repeat a link and its sentence while the original is outside the window.
const values = (page: Page) => page.getByRole("region", { name: "Extracted values" });
const backToQueue = (page: Page) => card(page, "Ready for rating").getByRole("link", { name: "Back to the work queue" });
/** Every decision sent about a file. */
function decisions(page: Page) {
  const sent: string[] = [];
  page.on("request", (request) => {
    const what = /\/(move-to-review|hand-off)$/.exec(request.url())?.[1];
    if (request.method() === "POST" && what) sent.push(what);
  });
  return sent;
}
/** The one thing on the page that carries "Next", itself or in the bar, in the window without scrolling. */
async function next(page: Page) {
  await expect(page.locator("[data-next-tag]:not(.invisible)").filter({ visible: true })).toHaveCount(1);
  const thing = page.locator("[aria-describedby=next-step]").filter({ visible: true });
  await expect(thing).toHaveCount(1);
  await expect(thing).toBeInViewport({ ratio: 0.9 });
  return thing;
}
/** On a usual laptop's window the page leads to this, and to nothing else. */
async function leadsTo(page: Page, name: string) {
  const before = page.viewportSize()!;
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(await next(page)).toHaveAccessibleName(name);
  await page.setViewportSize(before);
}
/** What plays on the page now of the ring and the label's step: read from the browser, not waited for. */
const movement = (page: Page) =>
  page.evaluate(() => [...new Set(document.getAnimations().map((a) => (a as CSSAnimation).animationName).filter((name) => name?.startsWith("next-")))].sort());
const NARROW = [{ width: 768, height: 900 }, { width: 390, height: 844 }];
/** On half a small laptop's screen, then on a phone. */
async function noSidewaysScroll(page: Page) {
  for (const size of NARROW) {
    await page.setViewportSize(size);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `at ${size.width}`).toBeLessThanOrEqual(0);
  }
}

/** "Next" stands beside the frame it points at, at the same height, however the buttons wrap. */
async function labelBesideFrame(page: Page) {
  for (const size of NARROW) {
    await page.setViewportSize(size);
    const label = (await page.locator("[data-next-tag=right]").boundingBox())!;
    const frame = (await page.getByRole("group", { name: "Triage decisions" }).boundingBox())!;
    expect(label.x + label.width, `at ${size.width}`).toBeLessThan(frame.x);
    expect(Math.abs(label.y + label.height / 2 - (frame.y + frame.height / 2)), `at ${size.width}`).toBeLessThan(1);
  }
}

/** A real click where the thing stands: the locator's own might scroll the page first. */
async function press(page: Page, thing: Locator) {
  const { x, y, width, height } = (await thing.boundingBox())!;
  await page.mouse.click(x + width / 2, y + height / 2);
}

async function besideItsText(page: Page, link: Locator) {
  const original = page.viewportSize()!;
  for (const width of [2500, 1440, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    const gap = await link.evaluate((element) => {
      const row = element.parentElement!;
      const words = row.firstElementChild!;
      const range = document.createRange();
      const end = Math.max(...Array.from(words.children, (child) => {
        range.selectNodeContents(child);
        return range.getBoundingClientRect().right;
      }));
      const box = element.getBoundingClientRect();
      const text = words.getBoundingClientRect();
      return box.top >= text.bottom
        ? Math.max(box.top - text.bottom, Math.abs(box.left - text.left))
        : box.left - end;
    });
    expect(gap, `distance from text at ${width}`).toBeLessThanOrEqual(24);
  }
  await page.setViewportSize(original);
}

/** A real click on a scrolled page, so the locator cannot move the page for us. */
async function clickScrolled(page: Page, element: Locator, twice = false) {
  await expect(page.locator("[data-settling]")).toHaveCount(0);
  await expect(element).toBeVisible();
  await element.evaluate((node) => {
    const top = node.getBoundingClientRect().top + window.scrollY;
    window.scrollTo(0, Math.max(12, top - window.innerHeight / 2));
  });
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
  await clickInView(page, element, twice);
}

async function clickInView(page: Page, element: Locator, twice = false) {
  await expect(element).toBeInViewport({ ratio: 1 });
  const { x, y, width, height } = (await element.boundingBox())!;
  if (twice) await page.mouse.dblclick(x + width / 2, y + height / 2);
  else await page.mouse.click(x + width / 2, y + height / 2);
}

test("from the queue to the hand-off by doing what each page says", async ({ page }) => {
  await page.setViewportSize({ width: 1200, height: 620 });
  await signIn(page, "Priya Venkataraman");
  const { id } = await fileToWork(page, "Larkmoor Bakery", "property");
  await assignTo(page, id, "Priya Venkataraman");
  const { insured } = (await (await page.request.get(`/api/submissions/${id}`, { headers: await sessionOf(page, "Priya Venkataraman") })).json()) as { insured: { legal_name: string } };
  const sent = decisions(page);
  await page.goto(`/queue?q=${encodeURIComponent(insured.legal_name)}`);
  // Every click from here to the queue is on what carries "Next", and on nothing else.
  await leadsTo(page, insured.legal_name);
  await page.getByRole("table", { name: /Work queue/ }).getByRole("link", { name: insured.legal_name }).click();

  // The second click of a double click starts nothing and opens nothing.
  await leadsTo(page, "Go to Triage");
  await besideItsText(page, card(page, "Start here").getByRole("link", { name: "Go to Triage" }));
  await card(page, "Start here").getByRole("link", { name: "Go to Triage" }).click();
  await leadsTo(page, "Triage decisions");
  await clickScrolled(page, page.getByRole("button", { name: "Start risk review" }), true);
  const review = page.getByRole("heading", { name: "Continue review" });
  await expect(review).toBeFocused();
  await expect(review).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  expect(new URL(page.url()).searchParams.has("topic")).toBe(false);
  await expect(card(page, "Continue review")).toContainText(/Risk review started by Priya Venkataraman on /);
  expect(sent).toEqual(["move-to-review"]);
  // For a moment after a decision a click does nothing; the page shows when that has passed.
  await expect(page.locator("[data-settling]")).toHaveCount(0);

  // A value to check comes first, and its row stands open with its source.
  await leadsTo(page, "Check the value and its source");
  await clickScrolled(page, card(page, "Continue review").getByRole("link", { name: "Check the value and its source" }));
  await expect(page.getByRole("button", { name: "Confirm", exact: true })).toBeInViewport({ ratio: 1 });
  await leadsTo(page, "Confirm or correct");
  let release!: () => void;
  const wait = new Promise<void>((resolve) => { release = resolve; });
  const findings = `**/submissions/${id}/findings`;
  await page.route(findings, async (route) => {
    await wait;
    await route.fulfill({ status: 409, json: { detail: "Findings are unavailable" } });
  });
  // What is still open is read again at once, for the row that says what changed.
  const pending = page.waitForRequest((r) => r.url().endsWith(`/${id}/findings`));
  await page.getByRole("button", { name: "Confirm", exact: true }).click();
  await expect(page.locator("[data-changed]")).toContainText("Confirmed by you. SIC code is still 7642. The score is being worked out again.");
  await leadsTo(page, "Back to the review");
  const first = card(page, "Continue review");
  try {
    await values(page).getByRole("link", { name: "Back to the review" }).click();
    await pending;
    await expect(first).toBeVisible();
    expect(await first.getByRole("link", { name: "Check the value and its source" }).count()).toBe(0);
  } finally {
    release();
  }
  await expect(first).toContainText("Could not load findings.");
  await expect(first).not.toContainText("Nothing else is open.");
  await expect(first).not.toContainText("No open findings.");
  await page.unroute(findings);
  await first.getByRole("button", { name: "Try again" }).click();

  // The recommendations come by themselves, and the row leads to them.
  await expect(card(page, "Continue review")).toContainText(/Look through the \d+ recommended endorsements?, then hand the file off\./);
  const endorsements = card(page, "Continue review").getByRole("link", { name: "Endorsements and hand-off" });
  await leadsTo(page, "Endorsements and hand-off");
  await besideItsText(page, endorsements);
  await clickScrolled(page, endorsements);
  await expect(page.getByRole("heading", { name: "Endorsements and hand-off" })).toBeVisible();
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  // Another topic only points back at the way; the hand-off is where it was.
  await page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name: /^Coverages/ }).click();
  await leadsTo(page, "Overview");
  // The list cuts off what lies outside it, and the ring reaches 10 pixels around the first topic's name.
  expect(await page.getByRole("navigation", { name: "Topics" }).evaluate((list) => {
    const edge = list.getBoundingClientRect(), name = list.querySelector("[data-topic=overview] > span")!.getBoundingClientRect();
    return Math.min(name.top - edge.top, name.left - edge.left);
  })).toBeGreaterThanOrEqual(10);
  await press(page, await next(page));
  await leadsTo(page, "Endorsements and hand-off");
  await press(page, endorsements);
  await leadsTo(page, "Hand off ready for rating");
  await clickScrolled(page, page.getByRole("button", { name: "Hand off ready for rating" }), true);
  const done = page.getByRole("heading", { name: "Ready for rating" });
  await expect(done).toBeFocused();
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  await expect(page.locator("[data-settling]")).toHaveCount(0);
  await expect(fileStage(page, "Ready for rating")).toBeVisible();
  await expect(card(page, "Ready for rating")).toContainText("This file is done for now. The next one is in your work queue.");
  expect(sent).toEqual(["move-to-review", "hand-off"]);
  await leadsTo(page, "Back to the work queue");
  await backToQueue(page).click();
  await expect(page).toHaveURL(/\/queue$/);
});

/** What plays on one element, and the look of its ring or step at a time of that: no second is waited for. */
const rhythm = (thing: Locator) => thing.evaluate((element) => {
  const plays = element.getAnimations();
  const at = (time: number) => {
    for (const one of plays) one.currentTime = time;
    const { outlineColor, translate } = getComputedStyle(element);
    return element.matches("[data-next-tag]") ? /[1-9]/.test(translate) : !/\b0\)$/.test(outlineColor);
  };
  const shown = Object.fromEntries([120, 1120, 5000, 9120, 13_000, 17_120].map((time) => [time, at(time)]));
  return { plays: plays.map((one) => { const { duration, delay, iterations } = one.effect!.getTiming(); return [duration, delay, iterations]; }), shown };
});
/** When it began: the same after a click elsewhere, and another one if it has begun again. The browser
 * begins it a frame or more after the mark is there, and has no time for it until then. */
const began = (thing: Locator) => thing.evaluate((element) =>
  Promise.all(element.getAnimations().map(async (one) => (await one.ready).startTime)));

/** Small steps of the wheel until the label stands at the thing, and a few more as a trackpad runs out. */
async function glideTo(page: Page, thing: Locator) {
  const { width, height } = page.viewportSize()!;
  await page.mouse.move(width / 2, height / 2);
  await expect.poll(async () => {
    await page.mouse.wheel(0, 50);
    return thing.getAttribute("aria-describedby");
  }, { intervals: [25] }).toBe("next-step");
  for (let n = 0; n < 5; n += 1) await page.mouse.wheel(0, 3);
}

test("the label moves at every step until its thing is clicked", async ({ page, browser }) => {
  await signIn(page, "Priya Venkataraman");
  const { id } = await fileToWork(page, "Larkmoor Pantry", "property");
  await assignTo(page, id, "Priya Venkataraman");
  const { id: person, organisation } = (await (await page.request.get("/api/me", { headers: await sessionOf(page, "Priya Venkataraman") })).json()) as { id: string; organisation: { id: string } };
  // What the count of files left in a browser after the tenth: the labels had gone.
  await page.evaluate((name) => localStorage.setItem(name, "off"), `uw.next.${organisation.id}.${person}`);
  await page.goto(`/submissions/${id}?topic=triage`);
  await expect(await next(page)).toHaveAttribute("data-moving", "true");
  expect(await movement(page)).toEqual(["next-ring", "next-step"]);
  // The letter that makes the label rest stays in the box, and the label goes on to the button.
  await page.getByRole("button", { name: "Decline…" }).click();
  const reason = page.getByPlaceholder("Why, for the log");
  await expect(reason).toHaveAttribute("data-moving", "true");
  await page.keyboard.type("Not for us.");
  await expect(reason).toHaveValue("Not for us.");
  await expect(await next(page)).toHaveAccessibleName("Decline");
  await expect(await next(page)).not.toHaveAttribute("data-moving");
  await expect(await next(page)).toHaveAttribute("data-moving", "true");
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "Start risk review" }).click();
  await expect(await next(page)).toHaveAccessibleName("Check the value and its source");
  await expect(await next(page)).toHaveAttribute("data-moving", "true");
  expect(await page.evaluate(() => Object.keys(localStorage).filter((name) => name.startsWith("uw.next.")))).toEqual([]);

  // A button far down the page: the bar moves, then the button once the page stands still, and nothing else ends it.
  await page.setViewportSize({ width: 1440, height: 420 });
  await page.goto(`/submissions/${id}?topic=endorsements`);
  await expect(await next(page)).toHaveAccessibleName("Go to the hand-off");
  await expect(await next(page)).toHaveAttribute("data-moving", "true");
  const handOff = page.getByRole("button", { name: "Hand off ready for rating" });
  await glideTo(page, handOff);
  await expect(handOff).toHaveAttribute("data-moving", "true");
  const start = await began(handOff);
  await page.mouse.wheel(0, -10);
  await page.getByText("Note for the log (optional)").hover();
  await page.getByRole("heading", { name: "Hand-off", exact: true }).click();
  await page.keyboard.press("Shift");
  expect(await began(handOff)).toEqual(start);
  // Twice at the start, then once every eight seconds without end, ring and label alike.
  const label = page.locator("[data-next-tag]:not(.invisible)");
  for (const part of [handOff, label]) expect(await rhythm(part)).toEqual({
    plays: [[8000, 0, 1], [8000, 1000, Infinity]],
    shown: { 120: true, 1120: true, 5000: false, 9120: true, 13_000: false, 17_120: true },
  });

  // While the keyboard is on the button its focus ring stays, and the label alone moves.
  await page.getByLabel("Note for the log (optional)").focus();
  await page.keyboard.press("Tab");
  await expect(handOff).toBeFocused();
  await expect(handOff).toHaveAttribute("data-moving", "true");
  expect(await movement(page)).toEqual(["next-step"]);
  await page.keyboard.press("Shift+Tab");
  await expect.poll(() => movement(page)).toEqual(["next-ring", "next-step"]);

  // With motion switched off on the device the label is there and nothing plays.
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(await next(page)).toHaveAttribute("data-moving", "true");
  expect(await movement(page)).toEqual([]);
  await page.emulateMedia({ reducedMotion: "no-preference" });

  // The switch takes the labels away, for this person in this browser, and brings them back.
  const choose = async () => {
    await page.getByRole("button", { name: /^Account settings/ }).click();
    await page.getByRole("switch", { name: "Show the next step on this browser" }).click();
    await page.keyboard.press("Escape");
  };
  await choose();
  await page.reload();
  await expect(handOff).toBeAttached();
  await expect(page.locator("[data-next-tag]")).toHaveCount(0);
  await choose();
  await page.reload();
  await expect(await next(page)).toHaveAttribute("data-moving", "true");
  expect(await movement(page)).toEqual(["next-ring", "next-step"]);

  // A manager's buttons work on somebody else's file, and nothing points at them.
  const other = await browser.newPage();
  await signIn(other, "Constance Achterberg", { signOutFirst: true });
  const { id: theirs } = await fileToWork(other, "Larkmoor Dairy", "property");
  await assignTo(other, theirs, "Priya Venkataraman");
  await other.goto(`/submissions/${theirs}?topic=triage`);
  await expect(other.getByRole("button", { name: "Start risk review" })).toBeEnabled();
  await expect(other.locator("[data-next-tag]")).toHaveCount(0);
  await other.close();
});

test("on a phone: a decision refused, already made or without an answer is said once, where the file stands", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  // A person who can assign may decide on a file that is nobody's, so no follow-up comes of it.
  await signIn(page, "Constance Achterberg");
  const { id, version } = await fileToWork(page, "Larkmoor Creamery", "property");
  const sent = decisions(page);
  await page.goto(`/submissions/${id}?topic=triage`);
  const start = page.getByRole("button", { name: "Start risk review" });
  await expect(start).toBeVisible();
  await noSidewaysScroll(page);
  // The buttons are below the window: the bar leads to them and decides nothing.
  await expect(await next(page)).toHaveAccessibleName("Go to your decision");
  const from = await page.evaluate(() => window.scrollY);
  await press(page, await next(page));
  await expect(start).toBeFocused();
  await expect(await next(page)).toHaveAccessibleName("Triage decisions");
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(from);
  expect(sent).toEqual([]);
  await labelBesideFrame(page);

  // The request never arrives.
  await page.route("**/move-to-review", (route) => route.abort());
  await start.click();
  await expect(page.getByText("Review was not started. The workbench did not answer.", { exact: true })).toBeVisible();
  await expect(start).toBeEnabled();
  // The message comes first: the label stands still beside it, a second later too.
  await expect(await next(page)).toHaveAccessibleName("Triage decisions");
  await page.waitForTimeout(1000);
  await expect(page.locator("[data-moving]")).toHaveCount(0);
  expect(sent).toHaveLength(1);
  await page.unroute("**/move-to-review");

  // Somebody else starts it: this person's click finds it started, and the page goes on.
  const other = { ...(await sessionOf(page, "Margarethe Oyelaran")) };
  const mine = await page.request.post(`/api/submissions/${id}/assign`, {
    headers: { ...other, "X-Submission-Version": String(version) }, data: { underwriter_id: await idOf(page, "Priya Venkataraman") },
  });
  expect(mine.ok(), await mine.text()).toBeTruthy();
  const { version: now } = await mine.json();
  const started = await page.request.post(`/api/submissions/${id}/triage/move-to-review`, {
    headers: { ...(await sessionOf(page, "Priya Venkataraman")), "X-Submission-Version": String(now) }, data: {},
  });
  expect(started.ok(), await started.text()).toBeTruthy();
  await start.click();
  await expect(card(page, "Continue review")).toContainText("This review had already been started.");
  await noSidewaysScroll(page);

  // The value to check, with its source beside it on a wide window and below it here.
  await page.goto(`/submissions/${id}/review?field=sic_code`);
  await expect(page.getByRole("button", { name: "Confirm", exact: true })).toBeVisible();
  await noSidewaysScroll(page);

  // The hand-off arrives, its answer does not: the file is read again, and the page goes on.
  await page.goto(`/submissions/${id}?topic=endorsements`);
  await expect(page.getByText(/^Recommended under endorsement rules v\d+/)).toBeVisible();
  await noSidewaysScroll(page);
  await page.route("**/hand-off", async (route) => {
    await route.fetch();
    await route.abort();
  });
  await page.getByRole("button", { name: "Hand off ready for rating" }).click();
  await expect(card(page, "Ready for rating")).toContainText(/Handed off ready for rating by Constance Achterberg on /);
  expect(sent.filter((what) => what === "hand-off")).toHaveLength(1);
  await noSidewaysScroll(page);
});

async function idOf(page: Page, name: string) {
  const me = await page.request.get("/api/me", { headers: await sessionOf(page, name) });
  return ((await me.json()) as { id: string }).id;
}

// Put the quoted value on the second page, out of sight in the document until it scrolls.
async function deliverWithSource(page: Page) {
  const stamp = String(Date.now());
  const name = `Larkmoor Tools ${stamp} LLC`;
  await page.setContent(`<p style="break-after:page">${name}</p><p style="padding-top:300px">SIC code: 7642</p>`);
  const pdf = await page.pdf();
  const admin = await sessionOf(page, "Rowan Castellane");
  const product = "Browser test ingestor";
  const sender = await page.request.post("/api/ingestion/senders", { headers: admin, data: { name, product } });
  expect(sender.ok(), await sender.text()).toBeTruthy();
  const brokers = await page.request.get("/api/ingestion/brokers", { headers: admin });
  const { email_domain } = (await brokers.json()).find((b: { email_domain: string | null }) => b.email_domain);
  const document = "larkmoor_tools_llc_application.pdf";
  const delivery = await page.request.post("/api/ingestion/deliveries", {
    headers: { "X-Workbench-Sender-Key": (await sender.json()).key },
    data: {
      product, external_id: `application-${stamp}`, broker: { name: "New Producer", email: `new.producer@${email_domain}` },
      documents: [{ name: document, content_type: "application/pdf", content_base64: pdf.toString("base64") }],
      values: [
        { path: "insured.legal_name", value: name },
        { path: "insured.tax_id", value: `00-${stamp.slice(-7)}` },
        { path: "insured.street", value: `${stamp} Larkmoor Way` },
        { path: "insured.city", value: "Columbus" },
        { path: "insured.state", value: "OH" },
        { path: "insured.postal_code", value: "43215" },
        { path: "insured.sic_code", value: "7642", evidence: { document, page: 2, quote: "7642" } },
        { path: "submission.lines", value: ["general_liability"] },
        { path: "submission.effective_date", value: new Date(Date.now() + 40 * 86_400_000).toISOString().slice(0, 10) },
        { path: "coverage.general_liability.governing_state", value: "OH" },
      ],
    },
  });
  expect(delivery.ok(), await delivery.text()).toBeTruthy();
  const { submission_id } = await delivery.json();
  const path = `/submissions/${submission_id}`;
  await expect.poll(async () => (await (await page.request.get("/api" + path, { headers: admin })).json()).stage).toBe("triaged");
  return path;
}

for (const size of [{ width: 768, height: 900 }, { width: 390, height: 844 }]) {
  test(`at ${size.width} a linked value stays in view when its PDF arrives`, async ({ page }) => {
    const path = await deliverWithSource(page);
    await page.setViewportSize(size);
    await signIn(page, "Dexter Lindgren");
    await page.goto(path);
    const release = await holdDocument(page);
    const row = page.getByRole("button", { name: /^SIC code .*7642/ });
    const confirm = page.getByRole("button", { name: "Confirm", exact: true });
    let position: number;
    try {
      await clickScrolled(page, card(page, "Start here").getByRole("link", { name: "Check the value and its source" }));
      await expect(row).toBeFocused();
      await expect(confirm).toBeInViewport({ ratio: 1 });
      position = await page.evaluate(() => window.scrollY);
      if (size.width === 390) {
        await page.mouse.move(4, 4);
        await page.mouse.wheel(0, -32);
        await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(position);
        position = await page.evaluate(() => window.scrollY);
      }
    } finally {
      release();
    }

    const mark = await passageInView(page);
    expect(await page.evaluate(() => window.scrollY)).toBe(position);
    await expect(row).toBeInViewport({ ratio: 1 });
    await expect(confirm).toBeInViewport({ ratio: 1 });

    // Selecting the same row by hand still brings the passage into view.
    await clickScrolled(page, row);
    await expect(mark).toHaveCount(0);
    await clickScrolled(page, row);
    await expect(mark).toBeInViewport({ ratio: 1 });
  });

  for (const action of ["Confirm", "Correct"]) {
    for (const late of [false, true]) {
      test(`at ${size.width} ${action} keeps the linked row in view with a ${late ? "late" : "drawn"} PDF`, async ({ page }) => {
        const path = await deliverWithSource(page);
        const manager = await sessionOf(page, "Constance Achterberg");
        const { version } = await (await page.request.get("/api" + path, { headers: manager })).json();
        const start = await page.request.post(`/api${path}/triage/move-to-review`, {
          headers: { ...manager, "X-Submission-Version": String(version) }, data: {},
        });
        expect(start.ok(), await start.text()).toBeTruthy();
        await page.setViewportSize(size);
        await signIn(page, "Dexter Lindgren");
        await page.goto(path);
        const release = late ? await holdDocument(page) : undefined;
        const row = page.getByRole("button", { name: /^SIC code /, expanded: true });
        const back = values(page).getByRole("link", { name: "Back to the review" });
        try {
          await clickScrolled(page, card(page, "Continue review").getByRole("link", { name: "Check the value and its source" }));
          await expect(row).toBeFocused();
          const position = await page.evaluate(() => window.scrollY);
          if (!late) await passageInView(page);
          await expectPageHeld(page, position);
          await clickInView(page, page.getByRole("button", { name: action, exact: true }));
          if (action === "Correct") {
            const input = page.getByLabel("Correct value");
            await expect(input).toBeVisible();
            await expectPageHeld(page, position);
            await clickInView(page, input);
            await expect(input).toBeFocused();
            await page.keyboard.press("ControlOrMeta+a");
            await page.keyboard.insertText("7643");
            await expect(input).toHaveValue("7643");
            await expectPageHeld(page, position);
            const reason = page.getByLabel("Reason for the correction");
            await clickInView(page, reason);
            await expect(reason).toBeFocused();
            await page.keyboard.insertText("Corrected on the application");
            await expect(reason).toHaveValue("Corrected on the application");
            await expectPageHeld(page, position);
            await clickInView(page, page.getByRole("button", { name: "Save correction" }));
          }
          const changed = page.locator("[data-changed]");
          await expect(changed).toContainText(action === "Confirm" ? "Confirmed by you. SIC code is still 7642." : "SIC code: before 7642, now 7643.");
          await expect(changed).toBeInViewport({ ratio: 1 });
          await expect(back).toBeFocused();
          await expectPageHeld(page, position);
          release?.();
          await passageInView(page);
          await expectPageHeld(page, position);
          await expect(row).toBeInViewport({ ratio: 1 });
          // The new score arrives later and makes the row longer: the link below it needs room for that.
          await expect(changed).toContainText(/score is still|Score: before/);
          await expect(changed).toBeInViewport({ ratio: 1 });
          expect(await back.evaluate((link) =>
            link.closest("section")!.lastElementChild!.getBoundingClientRect().bottom - link.getBoundingClientRect().bottom,
          )).toBeGreaterThanOrEqual(32);
          await clickInView(page, back);
          await expect(page.getByRole("heading", { name: "Continue review" })).toBeVisible();
        } finally {
          release?.();
        }
      });
    }
  }
}

async function holdDocument(page: Page) {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/documents/*/content", async (route) => {
    await pending;
    await route.continue();
  });
  return release;
}

async function passageInView(page: Page) {
  const mark = page.getByTestId("source-highlight").first();
  await expect(mark).toBeVisible();
  await expect.poll(() => mark.evaluate((element) => {
    const box = element.getBoundingClientRect();
    const pane = element.closest("section")!.lastElementChild!.getBoundingClientRect();
    return box.top >= pane.top && box.bottom <= pane.bottom;
  })).toBe(true);
  return mark;
}

// A smooth scroll may start on the next paint, after the target is visible.
async function expectPageHeld(page: Page, position: number) {
  const positions = await page.evaluate(async () => {
    const samples = [window.scrollY];
    for (let paint = 0; paint < 3; paint++) {
      await new Promise(requestAnimationFrame);
      samples.push(window.scrollY);
    }
    return samples;
  });
  expect(positions).toEqual([position, position, position, position]);
}

// Both widths leave the hand-off on its own line, clear of the wrap point beside the note.
for (const width of [390, 480]) {
  test(`a second tap on the bar never hands off the file at ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 800 });
    await signIn(page, "Constance Achterberg");
    const id = await fileInReview(page, "property", "excess");
    const sent = decisions(page);
    const handOff = page.getByRole("button", { name: "Hand off ready for rating" });
    for (const delay of [120, 400]) {
      await page.goto(`/submissions/${id}?topic=endorsements`);
      const go = page.locator("#next-bar").getByRole("button", { name: "Go to the hand-off" });
      await expect(go).toBeInViewport();
      await page.mouse.wheel(0, 150);
      await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
      const box = (await go.boundingBox())!;
      const x = box.x + box.width / 2;
      const y = box.y + box.height / 2;
      await page.mouse.click(x, y);
      await page.waitForTimeout(delay);
      await page.mouse.click(x, y);
      await expect(page.locator("[data-settling]")).toHaveCount(0);
      expect(sent).toEqual([]);
      const button = (await handOff.boundingBox())!;
      const inset = 8;
      expect(x).toBeGreaterThan(button.x + inset);
      expect(x).toBeLessThan(button.x + button.width - inset);
      expect(y).toBeGreaterThan(button.y + inset);
      expect(y).toBeLessThan(button.y + button.height - inset);
    }
    await press(page, handOff);
    await expect(fileStage(page, "Ready for rating")).toBeVisible();
    expect(sent).toEqual(["hand-off"]);
  });
}

test("pressing Enter twice or holding it on the bar cannot start a review", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "Constance Achterberg");
  const { id } = await fileToWork(page, "North Hill Dairy", "property");
  const sent = decisions(page);
  const start = page.getByRole("button", { name: "Start risk review" });
  for (const hold of ["neither", "first", "second"]) {
    await page.goto(`/submissions/${id}?topic=triage`);
    await page.locator("#next-bar").getByRole("button", { name: "Go to your decision" }).focus();
    await page.keyboard.down("Enter");
    if (hold !== "first") await page.keyboard.up("Enter");
    await expect(start).toBeFocused();
    await page.keyboard.down("Enter");
    await expect(page.locator("[data-settling]")).toHaveCount(0);
    if (hold !== "neither") await page.keyboard.down("Enter");
    await page.keyboard.up("Enter");
    await expect(start).toBeFocused();
    expect(sent).toEqual([]);
  }
  await page.keyboard.press("Enter");
  await expect(card(page, "Continue review")).toBeVisible();
  expect(sent).toEqual(["move-to-review"]);
});

test("the bar on Overview leaves with its link to Triage and comes back on Overview", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await signIn(page, "Constance Achterberg");
  const { id } = await fileToWork(page, "North Hill Bakery", "property", "excess");
  await page.goto(`/submissions/${id}`);
  const bar = page.locator("#next-bar");
  await expect(await next(page)).toHaveAccessibleName("Go to Triage");
  await page.keyboard.press("End");
  await expect(bar.getByRole("link", { name: "Go to Triage" })).toBeInViewport();
  await press(page, await next(page));
  await expect(page.getByRole("group", { name: "Triage decisions" })).toBeVisible();
  await expect(bar).toBeEmpty();
  await expect(await next(page)).toHaveAccessibleName("Triage decisions");
  await openTopic(page, "Overview");
  await expect(await next(page)).toHaveAccessibleName("Go to Triage");
});

for (const phone of [true, false]) {
  const from = phone ? "Triage" : "Endorsements, hand-off";
  const to = phone ? "Coverages" : "Findings";
  test(`the bar belongs only to the open topic from ${from} to ${to} and back`, async ({ page }) => {
    await page.setViewportSize(phone ? { width: 390, height: 844 } : { width: 1440, height: 900 });
    await signIn(page, "Constance Achterberg");
    const id = phone ? (await fileToWork(page, "North Hill Creamery")).id : await fileInReview(page, "property", "excess");
    await page.goto(`/submissions/${id}?topic=${phone ? "triage" : "endorsements"}`);
    const go = phone ? "Go to your decision" : "Go to the hand-off";
    const marked = phone ? from : "Overview";
    await expect(await next(page)).toHaveAccessibleName(go);
    const button = topic(page, marked);
    const height = (await button.boundingBox())!.height;
    await openTopic(page, to);
    await expect(page.locator("#next-bar")).toBeEmpty();
    await expect(await next(page)).toHaveAccessibleName(marked);
    expect((await button.boundingBox())!.height).toBe(height);
    expect(height).toBe(36);
    await openTopic(page, from);
    await expect(await next(page)).toHaveAccessibleName(go);
  });
}

test("the bar goes for good once the decision is in view, also where Triage ends with it", async ({ page }) => {
  // The page gets shorter when the bar goes, and scrolls back by that much. On a slow phone that scroll is
  // heard before React has taken its listener away. Here it is heard at once, every time.
  await page.addInitScript(() => {
    const Real = window.IntersectionObserver;
    window.IntersectionObserver = class extends Real {
      constructor(report: IntersectionObserverCallback, options?: IntersectionObserverInit) {
        super((entries, me) => { report(entries, me); window.dispatchEvent(new Event("scroll")); }, options);
      }
    };
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "Constance Achterberg");
  const { id } = await fileToWork(page, "North Hill Weavers", "property");
  // Without a score Triage has nothing below the decisions.
  await page.route(`**/api/submissions/${id}/triage`, async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), score: null } });
  });
  await page.goto(`/submissions/${id}?topic=triage`);
  const bar = page.locator("#next-bar");
  const go = bar.getByRole("button", { name: "Go to your decision" });
  await expect(go).toBeVisible();
  const long = await page.evaluate(() => document.documentElement.scrollHeight);
  await go.click();
  await expect(page.getByRole("button", { name: "Start risk review" })).toBeFocused();
  await expect(page.locator("[data-settling]")).toHaveCount(0);
  await expect(bar).toBeEmpty();
  await expect(page.getByRole("group", { name: "Triage decisions" })).toBeInViewport({ ratio: 1 });
  // The page stands at its end, and that end has moved up by the bar.
  const { height, end } = await page.evaluate(() => ({ height: document.documentElement.scrollHeight, end: window.scrollY + window.innerHeight }));
  expect(height).toBeLessThan(long);
  expect(end).toBeCloseTo(height, 0);
});

test("queue names align with brokers without making the marked row taller", async ({ page }) => {
  await signIn(page, "Constance Achterberg");
  await fileToWork(page, "North Hill Coffee");
  await page.goto("/queue");
  await expect(page.locator("tbody").getByText("Renewal", { exact: true }).first()).toBeVisible();
  for (const width of [390, 1440, 2500]) {
    // High enough for the whole page of the list: for a file below the window the bar carries "Next".
    await page.setViewportSize({ width, height: 3000 });
    await expect(page.locator("tbody [aria-describedby=next-step]")).toHaveCount(1);
    const rows = await page.locator("tbody tr:has([data-file])").evaluateAll((rows) => rows.map((row) => {
      const link = row.querySelector("[data-file]")!;
      const columns = [...row.closest("table")!.querySelectorAll("thead th")];
      const broker = row.children[columns.findIndex((th) => th.textContent === "Broker")]!.firstElementChild!;
      return {
        height: Math.round(row.getBoundingClientRect().height),
        offset: link.firstElementChild!.getBoundingClientRect().top - broker.getBoundingClientRect().top,
        marked: link.hasAttribute("aria-describedby"),
      };
    }));
    const other = rows.find((r) => !r.marked)!;
    expect(rows.find((r) => r.marked)!.height).toBe(other.height);
    expect(other.height).toBe(42);
    expect(Math.max(...rows.map((r) => Math.abs(r.offset)))).toBeLessThan(1);
  }
});

test("the hand-off stays beside the note while the answer is on its way", async ({ page }) => {
  await page.setViewportSize({ width: 1200, height: 720 });
  await signIn(page, "Constance Achterberg");
  const id = await fileInReview(page, "property");
  await page.goto(`/submissions/${id}?topic=endorsements`);
  const handOff = page.getByRole("button", { name: "Hand off ready for rating" });
  await expect(handOff).toBeEnabled();
  await page.keyboard.press("End");
  await expect(handOff).toBeInViewport({ ratio: 1 });
  await expect(await next(page)).toHaveAccessibleName("Hand off ready for rating");
  const before = (await handOff.boundingBox())!;
  let release!: () => void;
  const wait = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/hand-off", async (route) => {
    await wait;
    await route.continue();
  });
  try {
    await press(page, handOff);
    await expect(page.getByText("Handing off", { exact: true })).toBeVisible();
    await expect(handOff).toBeDisabled();
    expect((await handOff.boundingBox())!.x).toBe(before.x);
  } finally {
    release();
  }
  await expect(fileStage(page, "Ready for rating")).toBeVisible();
});

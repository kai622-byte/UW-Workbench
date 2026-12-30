/** What a click changed: the old value crossed out, the new one beside it, said once (docs/screens.md, "What a click changed"). */
import { expect, test, type Locator, type Page } from "@playwright/test";

import { asPerson, assignTo, fileInReview, fileToWork, openTopic, sessionOf, signIn, topic } from "./helpers";

const row = (page: Page) => page.locator("[data-changed]").filter({ visible: true });
/** The row as a person reads it: ~~old~~ **new**, without the words only a screen reader hears. */
const read = (page: Page) => row(page).evaluateAll((rows) => rows.map((element) => {
  const copy = element.cloneNode(true) as Element;
  copy.querySelectorAll(".sr-only").forEach((hidden) => hidden.remove());
  copy.querySelectorAll("del").forEach((old) => old.replaceWith(`~~${old.textContent}~~`));
  copy.querySelectorAll("ins").forEach((now) => now.replaceWith(`**${now.textContent}**`));
  return copy.textContent!.replace(/\s+/g, " ").trim();
}));
const said = (page: Page) => page.locator("main > [role=status]");
const header = (page: Page) => page.locator("header").filter({ has: page.getByRole("heading", { level: 1 }) });

/** The topics in the list, each with its size: a mark at one of them moves none. */
const topics = (page: Page) => page.getByRole("navigation", { name: "Topics" }).locator("[data-topic]:visible").evaluateAll((all) =>
  all.map((one) => `${one.getAttribute("data-topic")} ${(one as HTMLElement).offsetWidth} × ${(one as HTMLElement).offsetHeight}`));

// The topic enters from 2 px above its final position. A trial click can see two
// identical frames there, and the font can still change the button's width.
async function waitForEntrance(button: Locator) {
  await button.evaluate(async (element) => {
    await document.fonts.ready;
    const entrance = element.closest(".animate-enter")?.getAnimations() ?? [];
    await Promise.all(entrance.map((animation) => animation.finished));
  });
}

async function readyToScore(page: Page) {
  // The comparison also needs the opening count of items to review.
  await expect(topic(page, "Findings")).toHaveAttribute("title", /items? to review/);
  const score = page.getByRole("button", { name: "Re-score" });
  await waitForEntrance(score);
  return score;
}

async function press(page: Page, target: Locator) {
  await expect(target).toBeVisible();
  const box = (await target.boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
}

/** The browser reports animationstart on a paint after the change reaches the page. */
async function movements(page: Page) {
  await page.evaluate(() => {
    const started: string[] = ((window as unknown as { started: string[] }).started = []);
    document.addEventListener("animationstart", (event) => started.push(event.animationName), true);
  });
  return () => page.evaluate(() => [...new Set((window as unknown as { started: string[] }).started)].filter((name) => /cross-out|appear/.test(name)).sort());
}

test("each click of a review says what it changed, to this person in this window alone", async ({ page, browser }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await signIn(page, "Priya Venkataraman");
  const { id } = await fileToWork(page, "Larkmoor Pottery", "property");
  await assignTo(page, id, "Priya Venkataraman");
  await page.goto(`/submissions/${id}?topic=triage`);
  const moved = await movements(page);
  const start = page.getByRole("button", { name: "Start risk review" });
  await start.evaluate((button) => button.scrollIntoView({ block: "center" }));
  await press(page, start);

  // The start: the stage, and the results as they come.
  await expect.poll(() => read(page)).toEqual([expect.stringMatching(
    /^What changed ?You started the review\. Stage: ~~Triaged~~ \*\*In review\*\*\. In the work queue it is now under In review\. New: \*\*\d+ endorsements? recommended\.\*\*/)]);
  await expect(page.getByRole("heading", { name: "Continue review" })).toBeFocused();
  await expect(header(page).locator("del")).toHaveText("Triaged");
  await expect(topic(page, "Endorsements")).toContainText("New");
  await expect(said(page)).toHaveText(/^You started the review\. Stage: before Triaged, now In review\./);
  await expect.poll(moved).toEqual(["appear", "cross-out"]);
  // One second later than on a page where nothing has changed: a delay for each of its two movements.
  await expect(page.locator("[data-moving]").first()).toHaveCSS("animation-delay", "1.5s, 9s");
  await expect(page.getByRole("heading", { name: "Earlier work (0)" })).toBeVisible();
  await expect(page.locator("[data-settling]")).toHaveCount(0);
  const withNew = await topics(page);
  expect(withNew.find((one) => one.startsWith("endorsements"))).toMatch(/ 36$/);

  // A value: below its buttons, and again on the page the person goes back to.
  await page.setViewportSize({ width: 390, height: 844 });
  const endorsements = topic(page, "Endorsements");
  await expect(endorsements).toBeVisible();
  const space = await endorsements.evaluate((button) => {
    const name = button.firstElementChild!.getBoundingClientRect();
    const mark = button.lastElementChild!.firstElementChild!.getBoundingClientRect();
    return mark.top - name.bottom;
  });
  expect(space).toBeGreaterThanOrEqual(0);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.locator("#topic-overview").getByRole("link", { name: "Check the value and its source" }).click();
  const confirm = page.getByRole("button", { name: "Confirm", exact: true });
  await expect(confirm).toBeVisible();
  await expect(row(page)).toHaveCount(0);
  await confirm.evaluate((button) => button.scrollIntoView({ block: "center" }));
  await press(page, confirm);
  await expect.poll(() => read(page)).toEqual([expect.stringMatching(
    /^What changed ?~~Unconfirmed~~ \*\*Confirmed by you\*\*\. SIC code is still 7642\..*(the score is still|Score: )/)]);
  await page.getByRole("link", { name: "Back to the review" }).click();
  await expect(page.getByRole("heading", { name: "Earlier work (1)" })).toBeVisible();
  await expect(row(page)).toContainText("Confirmed by you");
  await expect(header(page).locator("del")).toHaveCount(0);
  await expect(topic(page, "Findings").locator("del")).toBeVisible();
  const withNumber = await topics(page);

  // Somebody else sees the new state and who did it, and no mark; nor does this window after a reload.
  const other = await asPerson(browser, "Constance Achterberg");
  await other.goto(`/submissions/${id}`);
  await expect(other.getByText("Confirmed SIC code")).toBeVisible();
  await expect(other.locator("[data-changed], main del")).toHaveCount(0);
  await other.context().close();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Earlier work (1)" })).toBeVisible();
  await expect(page.locator("[data-changed], main del")).toHaveCount(0);
  const plain = await topics(page);
  expect([withNew, withNumber]).toEqual([plain, plain]);

  // An endorsement taken out: the row and the number on its line; then the hand-off.
  await openTopic(page, "Endorsements");
  await page.getByRole("button", { name: "Remove…" }).first().click();
  await page.getByPlaceholder("Why, for the log").fill("Not needed here");
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(row(page)).toContainText(/You removed “.+”\. .+: before \d+, now \d+ endorsements?\./);
  await page.getByRole("button", { name: "Hand off ready for rating" }).click();
  await expect(row(page)).toContainText("You handed the file off. Stage: before In review, now Ready for rating");
  await expect(topic(page, "Outcomes")).toContainText("New");
  await expect(page.getByRole("navigation", { name: "Topics" }).getByText("New", { exact: true })).toHaveCount(1);

  // Away from the file and back: the change is no longer the last thing this person did here.
  await page.getByRole("link", { name: "Back to the work queue" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Work queue" })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Ready for rating" })).toBeVisible();
  await expect(page.locator("[data-changed], main del")).toHaveCount(0);
});

test("on a phone: a change is claimed only when it was saved, and the keyboard keeps a place", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signIn(page, "Constance Achterberg");
  const { id } = await fileToWork(page, "Larkmoor Weavers", "property", "excess");
  const file = `/submissions/${id}`;
  await page.goto(`${file}?topic=triage`);
  const again = await readyToScore(page);
  await expect(again).toBeVisible();
  await again.evaluate((button) => button.scrollIntoView({ block: "center" }));
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
  const place = (await again.boundingBox())!;
  const moved = await movements(page);
  const sent: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST") sent.push(request.url()); });
  const scored = () => sent.filter((url) => url.endsWith("/triage/rescore")).length;

  // It never arrives.
  await page.route("**/triage/rescore", (route) => route.abort());
  await press(page, again);
  await expect(page.getByRole("alert")).toHaveText("Nothing changed. The workbench did not answer.");
  await expect(row(page)).toHaveCount(0);
  expect(await again.boundingBox()).toEqual(place);
  await page.unroute("**/triage/rescore");

  // It arrives, neither its answer nor the file can be read; trying again only reads.
  await page.route("**/triage/rescore", async (route) => { await route.fetch(); await route.abort(); });
  await page.route(`**/api${file}`, (route) => route.abort());
  await press(page, again);
  await expect(page.getByRole("alert")).toHaveText("Could not confirm whether this was saved. The workbench did not answer. Try again");
  await expect(row(page)).toHaveCount(0);
  await page.unroute(`**/api${file}`);
  await press(page, page.getByRole("alert").getByRole("button", { name: "Try again" }));
  await expect.poll(() => read(page)).toEqual([expect.stringMatching(/^What changed ?The file was scored again\..*Tier, score and open items are unchanged\.$/)]);
  expect(scored()).toBe(2);
  // The row stands below the buttons: no other button comes under the finger.
  expect(await again.boundingBox()).toEqual(place);
  await page.unroute("**/triage/rescore");

  // The bar brings the decision up and lets no second tap through. What followed from the click
  // before arrives meanwhile, and moves nothing under the finger.
  let answer!: () => void;
  const late = new Promise<void>((resolve) => { answer = resolve; });
  await page.route(/\/(triage|findings)$/, async (route) => { await late; await route.continue(); });
  await press(page, again);
  await expect(row(page)).toContainText("The score is being worked out again.");
  await page.keyboard.press("End");
  // "End" glides. A tap before the page stands would be carried on by that movement.
  await expect.poll(() => page.evaluate(async () => {
    const at = window.scrollY;
    await new Promise((done) => setTimeout(done, 150));
    return window.scrollY - at;
  })).toBe(0);
  const bar = (await page.locator("#next-bar").getByRole("button", { name: "Go to your decision" }).boundingBox())!;
  const tap = () => page.mouse.click(bar.x + bar.width / 2, bar.y + bar.height / 2);
  const decision = page.getByRole("group", { name: "Triage decisions" });
  await tap();
  const there = await decision.boundingBox();
  await tap();
  answer();
  await expect(row(page)).toContainText("Tier, score and open items are unchanged.");
  await expect(page.locator("[data-settling]")).toHaveCount(0);
  expect(await decision.boundingBox()).toEqual(there);
  expect(sent.filter((url) => /move-to-review|decline|withdraw/.test(url))).toEqual([]);
  await expect(page.getByRole("alert")).toHaveCount(0);

  // The form is gone after a decline: the keyboard goes on from the row, which is said once.
  await page.getByRole("button", { name: "Decline…" }).click();
  await page.getByPlaceholder("Why, for the log").fill("Outside the appetite");
  const decline = page.getByRole("button", { name: "Decline", exact: true });
  await decline.evaluate((button) => button.scrollIntoView({ block: "center" }));
  await press(page, decline);
  await expect(row(page)).toContainText("You declined this file.");
  await expect(row(page).getByText("What changed", { exact: true })).toBeFocused();
  await expect(row(page)).toBeInViewport();
  await expect(said(page)).toHaveText("You declined this file. Stage: before Triaged, now Declined. In the work queue it is now under Closed, in “History and all files”.");
  // Give even the last change two paints to report an unwanted animation.
  await page.evaluate(() => new Promise<void>((resolve) => {
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
  }));
  await expect.poll(moved).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
});

test("on a phone the whole answer stays above the bar after Start and Remove", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "Priya Venkataraman");
  const { id } = await fileToWork(page, "Netherby Contracting and Commercial Maintenance Ltd.", "property", "excess");
  await assignTo(page, id, "Priya Venkataraman");
  await page.goto(`/submissions/${id}?topic=triage`);
  const start = page.getByRole("button", { name: "Start risk review" });
  await start.evaluate((e) => e.scrollIntoView({ block: "center" }));
  await press(page, start);
  await expect(row(page)).toContainText("endorsements recommended");
  await expect(page.locator("[data-settling]")).toHaveCount(0);
  const bar = page.locator("#next-bar");
  const clearance = async () => {
    const answer = (await row(page).boundingBox())!;
    return (await bar.boundingBox())!.y - (answer.y + answer.height);
  };
  await expect(bar.getByRole("link")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Continue review" })).toBeFocused();
  await expect.poll(clearance).toBeGreaterThanOrEqual(0);
  await openTopic(page, "Endorsements");
  await page.getByRole("button", { name: "Remove…" }).first().click();
  await page.getByPlaceholder("Why, for the log").fill("Not required");
  const remove = page.getByRole("button", { name: "Remove", exact: true });
  // The confirmation is low in a scrolled window and the bar points at the hand-off below.
  await remove.evaluate((e) => window.scrollBy(0, e.getBoundingClientRect().bottom - 726));
  await expect(bar.getByRole("button")).toBeVisible();
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
  await press(page, remove);
  await expect(row(page)).toContainText("You removed");
  await expect(row(page).getByRole("heading")).toBeFocused();
  await expect(row(page)).toHaveAttribute("data-changed", "");
  await expect.poll(clearance).toBeGreaterThanOrEqual(0);
});

test("the keyboard stays with Re-score and with the button to run recommendations again", async ({ page }) => {
  await signIn(page, "Constance Achterberg");
  const { id } = await fileToWork(page, "Northmere Timber", "property", "excess");
  await page.goto(`/submissions/${id}?topic=triage`);
  const score = await readyToScore(page);
  await score.evaluate((button) => button.scrollIntoView({ block: "center" }));
  await score.click({ trial: true });
  await score.focus();
  const position = await score.boundingBox();
  await page.keyboard.press("Enter");
  await expect(row(page)).toContainText("Tier, score and open items are unchanged.");
  await expect(score).toBeFocused();
  await expect.poll(() => score.boundingBox()).toEqual(position);
  await page.getByRole("button", { name: "Start risk review" }).click();
  await expect(row(page)).toContainText("endorsements recommended");
  await expect(page.locator("[data-settling]")).toHaveCount(0);
  await openTopic(page, "Endorsements");
  const again = page.getByRole("button", { name: "Run the recommendations again" });
  await again.focus();
  await page.keyboard.press("Enter");
  await expect(row(page)).toContainText("Ran again under endorsement rules");
  await expect(again).toBeFocused();
});

test("clearing a wait on Overview leaves the keyboard on the answer", async ({ page }) => {
  const who = "Constance Achterberg";
  await signIn(page, who);
  const { id, version } = await fileToWork(page, "Mosswater Garden Centre");
  const wait = await page.request.post(`/api/submissions/${id}/waiting-on`, {
    headers: { ...await sessionOf(page, who), "X-Submission-Version": String(version) },
    data: { party: "broker", thing: "Plans", due_on: null },
  });
  expect(wait.ok(), await wait.text()).toBeTruthy();
  await page.goto(`/submissions/${id}`);
  const clear = page.getByRole("button", { name: "Clear wait" });
  await clear.evaluate((e) => e.scrollIntoView({ block: "center" }));
  await press(page, clear);
  await expect(row(page)).toContainText("The wait on the broker has ended.");
  await expect(row(page).getByRole("heading")).toBeFocused();
  await expect(row(page)).toBeInViewport({ ratio: 1 });
});

for (const values of [false, true]) {
  test(`a premium leaves its answer clear of the ${values ? "values panel border" : "bar on a laptop"}`, async ({ page }) => {
    await signIn(page, "Constance Achterberg");
    const { id } = await fileToWork(page, "Westlake Works", "excess", "property");
    await page.goto(`/submissions/${id}${values ? "/review" : "?topic=triage"}`);
    if (!values) await page.getByRole("heading", { name: "How the tier was worked out" }).click();
    const input = page.getByRole("form", { name: /expiring premium/ }).first().getByRole("textbox");
    await input.fill("12500.75");
    if (!values) await input.evaluate((box) => window.scrollBy(0, box.getBoundingClientRect().top - 700));
    await page.keyboard.press("Enter");
    const answer = row(page);
    await expect(answer).toContainText("$12,500.75");
    await expect(answer.getByRole("heading")).toBeFocused();
    await expect(answer).toHaveAttribute("data-changed", "");
    if (values) {
      await expect.poll(() => answer.evaluate((e) => {
        const panel = e.closest("section")!.getBoundingClientRect();
        const heading = e.querySelector("h3")!;
        const style = getComputedStyle(heading);
        const frame = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
        return Math.min(e.getBoundingClientRect().left - panel.left, panel.right - heading.getBoundingClientRect().right - frame);
      })).toBeGreaterThan(1);
    } else {
      const bar = page.locator("#next-bar");
      await expect(bar.getByRole("button")).toBeVisible();
      await expect.poll(async () => {
        const text = (await answer.boundingBox())!;
        return (await bar.boundingBox())!.y - (text.y + text.height);
      }).toBeGreaterThanOrEqual(0);
    }
  });
}

async function answerInView(page: Page) {
  await expect.poll(() => row(page).evaluate((answer) => {
    const top = document.querySelector("main header")!.getBoundingClientRect().bottom;
    const bottom = Math.min(innerHeight, document.querySelector("#next-bar")!.getBoundingClientRect().top);
    const box = answer.getBoundingClientRect();
    return Math.min(box.top - top, bottom - box.bottom);
  }), { timeout: 3_000 }).toBeGreaterThanOrEqual(0);
}

// Playwright sends the repeat flag on each subsequent down, but doesn't generate repeats itself.
async function hold(page: Page, key: "Enter" | "Space") {
  const end = Date.now() + 1_500;
  await page.keyboard.down(key);
  while (Date.now() < end) {
    await page.waitForTimeout(100);
    await page.keyboard.down(key);
  }
  await page.keyboard.up(key);
}

for (const width of [390, 1440]) {
  for (const gesture of ["Enter twice", "hold Enter", "hold Space", "second click"]) {
    test(`recording a quote at ${width}px with ${gesture} records one outcome`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await signIn(page, "Constance Achterberg");
      const id = await fileInReview(page, "property");
      await page.goto(`/submissions/${id}?topic=endorsements`);
      await page.getByRole("button", { name: "Hand off ready for rating" }).click();
      await expect(page.getByRole("heading", { name: "Ready for rating" })).toBeVisible();
      await page.goto(`/submissions/${id}?topic=outcomes`);
      await page.getByRole("textbox", { name: "Premium as reported" }).fill("12000.50");
      const quote = page.getByRole("button", { name: "Record quoted" });
      const bind = page.getByRole("button", { name: "Record bound" });
      await waitForEntrance(quote);
      await quote.evaluate((b) => b.scrollIntoView({ block: "center" }));
      await quote.click({ trial: true });
      await quote.focus();
      const sent: string[] = [];
      page.on("request", (request) => {
        if (request.method() === "POST" && request.url().endsWith("/outcomes")) sent.push(request.postDataJSON().kind);
      });
      if (gesture === "second click") {
        const box = (await quote.boundingBox())!;
        const tap = () => page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
        await tap();
        await expect(row(page)).toContainText("$12,000.50");
        await expect(row(page).getByRole("heading")).toBeFocused();
        await tap();
        await expect(page.locator("[data-settling]")).toHaveCount(1, { timeout: 1_000 });
        await press(page, bind);
        await expect(page.locator("[data-settling]")).toHaveCount(0);
      } else if (gesture === "Enter twice") {
        await page.keyboard.press("Enter");
        await page.waitForTimeout(1_200);
        await page.keyboard.press("Enter");
      } else await hold(page, gesture === "hold Space" ? "Space" : "Enter");
      await expect(row(page)).toHaveAttribute("data-changed", "");
      expect(sent).toEqual(["quoted"]);
      if (gesture !== "second click") await expect(row(page).getByRole("heading")).toBeFocused();
      await answerInView(page);
      await expect(bind).toBeEnabled();
      await expect(page.locator("[data-outcome]")).toHaveCount(1);
    });
  }

  test(`Re-score keeps its answer in view from three positions at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await signIn(page, "Constance Achterberg");
    const { id } = await fileToWork(page, "Northmere Timber", "property", "excess");
    await page.goto(`/submissions/${id}?topic=triage`);
    const score = await readyToScore(page);
    // The desktop fixture normally starts at 439px. Leave room above the topic to scroll it to 800px.
    if (width === 1440) await page.addStyleTag({ content: "#topic-triage { padding-top: 500px }" });
    await score.click({ trial: true });
    for (const y of [420, 700, 800]) {
      await score.evaluate((button, top) => window.scrollBy(0, button.getBoundingClientRect().top - top), y);
      await expect.poll(async () => Math.round((await score.boundingBox())!.y)).toBe(y);
      await score.focus();
      const before = (await score.boundingBox())!;
      const [previous] = await row(page).elementHandles();
      const response = page.waitForResponse((r) => r.url().endsWith("/triage/rescore"));
      await page.keyboard.press("Enter");
      expect((await response).ok()).toBeTruthy();
      await previous?.waitForElementState("hidden");
      await expect(row(page)).toContainText("Tier, score and open items are unchanged.");
      await expect(row(page)).toHaveAttribute("data-changed", "");
      await expect(score).toBeFocused();
      await answerInView(page);
      await expect(score).toBeInViewport({ ratio: 1 });
      if (y === 420) await expect.poll(() => score.boundingBox()).toEqual(before);
    }
  });
}

for (const action of ["Re-score", "Run the recommendations again"]) {
  test(`holding a key on ${action} sends once per press`, async ({ page }) => {
    const score = action === "Re-score";
    await signIn(page, "Constance Achterberg");
    const id = score ? (await fileToWork(page, "Northmere Timber", "property")).id : await fileInReview(page, "property");
    await page.goto(`/submissions/${id}?topic=${score ? "triage" : "endorsements"}`);
    const button = page.getByRole("button", { name: action });
    await button.click({ trial: true });
    await button.focus();
    let sent = 0;
    page.on("request", (request) => {
      if (request.method() === "POST" && request.url().endsWith(score ? "/triage/rescore" : "/endorsements/run-again")) sent++;
    });
    await hold(page, "Enter");
    await expect(row(page)).toContainText(score ? "The file was scored again." : "Ran again under endorsement rules");
    await expect(button).toBeFocused();
    expect(sent).toBe(1);
    await hold(page, "Space");
    await expect.poll(() => sent).toBe(2);
    await expect(button).toBeFocused();
  });
}

test("the reason stays with the endorsement while Remove is saving and after refusal", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await signIn(page, "Constance Achterberg");
  const id = await fileInReview(page, "property");
  await page.goto(`/submissions/${id}?topic=endorsements`);
  await page.getByRole("button", { name: "Remove…" }).first().click();
  const reason = page.getByPlaceholder("Why, for the log");
  await reason.fill("Terms changed");
  const remove = page.getByRole("button", { name: "Remove", exact: true });
  const cancel = page.getByRole("button", { name: "Cancel" });
  let release!: () => void;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/endorsements", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    await pending;
    await route.fulfill({ status: 409, json: { detail: "Cannot adjust" } });
  });
  await waitForEntrance(remove);
  await remove.click({ trial: true });
  const box = (await remove.boundingBox())!;
  const tap = () => page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await tap();
  await expect(page.getByText("Saving", { exact: true })).toBeVisible();
  await expect.soft(cancel).toBeDisabled({ timeout: 1_000 });
  await tap();
  release();
  const warning = page.getByRole("alert").filter({ hasText: "Nothing changed." });
  await expect(warning).toBeVisible();
  await expect.poll(async () => {
    const add = (await page.getByRole("button", { name: "Add an endorsement…" }).first().boundingBox())!;
    return (await warning.boundingBox())!.y - (add.y + add.height);
  }, { timeout: 2_000 }).toBeGreaterThanOrEqual(8);
  await expect(reason).toHaveValue("Terms changed");
  await expect(cancel).toBeEnabled();
});

test("running the recommendations again brings the answer into view on the phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "Constance Achterberg");
  const id = await fileInReview(page, "property");
  await page.goto(`/submissions/${id}?topic=endorsements`);
  const run = page.getByRole("button", { name: "Run the recommendations again" });
  await waitForEntrance(run);
  await run.click({ trial: true });
  await run.evaluate((b) => window.scrollBy(0, b.getBoundingClientRect().top - 780));
  await expect.poll(async () => Math.round((await run.boundingBox())!.y)).toBe(780);
  await run.focus();
  await page.keyboard.press("Enter");
  await expect(row(page)).toContainText("Ran again under endorsement rules");
  await expect(run).toBeFocused();
  await answerInView(page);
  await expect(run).toBeInViewport({ ratio: 1 });
});

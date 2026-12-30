/**
 * The AI check (docs/screens.md, "The AI check"): the start of a review runs no AI, one button
 * does, and every page says what stands behind the score. No model is called: with AI off the
 * stack answers as it is, and what a check would bring is put into the API's answers here.
 */
import { expect, test, type Page, type Route } from "@playwright/test";

import type { AiCheck } from "../src/lib/api/agent";
import { aiCheck, doneCheck, part } from "../src/test/ai-check";
import { assignTo, everyonesQueue, fileInReview, fileToWork, hold, openTopic, sessionOf, signIn, waitForEntrance } from "./helpers";

const changed = (page: Page) => page.locator("[data-changed]").filter({ visible: true });
const card = (page: Page, name: string) => page.locator("div").filter({ has: page.getByRole("heading", { name, exact: true }) }).last();
const score = (page: Page) => page.getByRole("region", { name: "Overview" }).locator("div").filter({ has: page.getByRole("heading", { name: "Score", exact: true }) }).last().locator("..");
const PAID = /\(paid\)$/;

/** Answers for one file as if AI were on: the check held in `check`, and the score with it. */
async function simulate(page: Page, id: string, check: AiCheck) {
  const held = { check, value: "50.00", started: [] as unknown[] };
  const triage = (body: { score: { value: string; state: string } }) => ({ ...body, score: { ...body.score, state: "scored", value: held.value } });
  const change = (into: (body: never) => object) => async (route: Route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: into((await response.json()) as never) });
  };
  await page.route(`**/api/submissions/${id}/ai-check`, async (route) => {
    if (route.request().method() === "POST") held.started.push(route.request().postDataJSON());
    await route.fulfill({ status: 200, json: held.check });
  });
  await page.route(`**/api/submissions/${id}/triage`, change(triage));
  await page.route(`**/api/submissions/${id}/overview`, change((body: { triage: never }) => ({ ...body, triage: triage(body.triage), ai_check: held.check })));
  return held;
}

test("the start of a review runs no AI, and with AI off the page says so and the hand-off works", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const { id } = await fileToWork(page, "Larkmoor Lanterns");
  await assignTo(page, id, "Priya Venkataraman");
  const asked: string[] = [];
  page.on("request", (r) => { if (r.method() === "POST") asked.push(new URL(r.url()).pathname); });
  // Before the start nothing offers the check, and nothing says that no flag was found.
  await page.goto(`/submissions/${id}?topic=agent`);
  const topic = page.getByRole("region", { name: "AI check" });
  await expect(topic).toContainText("The AI check can run once the review has started.");
  await expect(topic.getByRole("button")).toHaveCount(0);
  await openTopic(page, "Triage");
  await page.getByRole("heading", { name: "Flags from the playbook", level: 4 }).click();
  const flags = page.getByRole("region", { name: "Flags from the playbook" });
  await expect(flags).toHaveText("The documents have not been checked against the playbook. Not available here.");
  await expect(page.getByText(/^Start risk review records .* No AI runs and nothing is charged\./)).toBeVisible();
  await page.getByRole("button", { name: "Start risk review" }).click();
  await expect(changed(page)).toContainText("No AI was started and nothing was charged.");
  const row = card(page, "AI check");
  await expect(row).toContainText("Not available here: AI is off. The score of 50 stays preliminary. That does not hold up the review.");
  await expect(row.getByRole("link")).toHaveCount(0);
  await expect(score(page).getByText("Preliminary", { exact: true })).toBeVisible();

  await openTopic(page, "AI check");
  await expect(topic).toContainText("Not available here: AI is off. The review and the hand-off work without it.");
  await expect(topic.getByRole("button")).toHaveCount(0);

  await page.goto(everyonesQueue(`tab=in_review&q=${encodeURIComponent("Larkmoor Lanterns")}`));
  await expect(page.locator("tbody tr").filter({ has: page.locator(`a[href*="${id}"]`) }).getByText("Preliminary", { exact: true })).toBeVisible();

  await page.goto(`/submissions/${id}?topic=endorsements`);
  await expect(page.getByText(/the score of 50 is preliminary\. You can hand off anyway\.$/i)).toBeVisible();
  await page.getByRole("button", { name: "Hand off ready for rating" }).click();
  await expect(page.getByRole("heading", { name: "Ready for rating" })).toBeVisible();
  await expect(score(page)).toContainText("The AI check was not run.");
  expect(asked.filter((path) => /ai-check|agent|summary|flags/.test(path))).toEqual([]);
});

for (const width of [1440, 390]) {
  test(`one click starts the check once, and every page says what it brought: ${width} wide`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await signIn(page, "Constance Achterberg");
    const id = await fileInReview(page);
    const held = await simulate(page, id, aiCheck());
    await page.goto(`/submissions/${id}`);
    const row = card(page, "AI check");
    await expect(row).toContainText("Optional, costs money. Not run yet");
    await expect(page.getByRole("button", { name: PAID })).toHaveCount(0);
    // The row says how far the check is; the score beside it only what it is.
    await expect(score(page).getByText("Preliminary", { exact: true })).toBeVisible();
    await expect(page.getByText("The AI check has not run yet.").filter({ visible: true })).toHaveCount(0);
    await row.getByRole("link", { name: "See what it does and costs" }).click();

    const topic = page.getByRole("region", { name: "AI check" });
    // "Next" leads back to the way through the file and stands on nothing that costs money.
    const labels = page.locator("[data-next-tag]:not(.invisible)").filter({ visible: true });
    if (width === 1440) await expect(page.locator("[data-topic=overview]").locator(labels)).toHaveCount(1);
    await expect(topic.locator(labels)).toHaveCount(0);
    const button = topic.getByRole("button", { name: "Run the AI check (paid)" });
    // On a phone both stand below the fold: the bar says so and leads there, and starts nothing.
    const lead = page.locator("#next-bar").getByRole("button", { name: "See its button and what it costs" });
    if (width === 390) {
      await lead.focus();
      await hold(page, "Enter");
      // The keyboard is on the box with the button and the cost, not on the button.
      await expect(page.locator(":focus")).toContainText("What it costs");
      await page.evaluate(() => window.scrollTo(0, 0));
      await lead.dblclick();
    }
    await expect(button).toBeInViewport({ ratio: 1 });
    await expect(topic.getByText("The agent: a limit of $3.00. The last step of the run can go over it.")).toBeInViewport({ ratio: 1 });
    await expect(lead).toHaveCount(0);
    expect(held.started).toEqual([]);
    // A click meant for what stood here a moment ago starts nothing; a double click starts one.
    await page.waitForTimeout(700);
    held.check = aiCheck({ id: "c1", running: true, parts: [part("casualty", "working"), part("playbook", "waiting"), part("summary", "waiting")] });
    await button.dblclick();
    await expect(topic).toContainText("Running. You can go on working.");
    expect(held.started).toEqual([{ parts: ["casualty", "playbook", "summary"], seen: null, again: false }]);
    await expect(topic.getByRole("button", { name: PAID })).toHaveCount(0);

    // Elsewhere in the file nothing moves: the bar says it, and leads to what changed.
    await openTopic(page, "Triage");
    const box = page.locator("#topic-triage header").first();
    await expect(box).toContainText("The AI check is running.");
    const file = await (await page.request.get(`/api/submissions/${id}`, { headers: await sessionOf(page, "Constance Achterberg") })).json();
    await waitForEntrance(box);
    const place = (await box.boundingBox())!.y;
    held.value = "35.00";
    held.check = doneCheck({ version: file.version + 1 });
    const bar = page.locator("#next-bar");
    await expect(bar).toContainText("The AI check is done. Score 50, now 35.");
    await expect(box.locator("del")).toHaveText(["50", "Preliminary"]);
    await expect(box).toContainText("50 before the AI check.");
    await expect.poll(async () => (await box.boundingBox())!.y).toBe(place);
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await bar.getByRole("link", { name: "See what changed" }).click();
    await expect(changed(page)).toHaveText(/The AI check is done\. Score: before 50, now 35, before Preliminary, now Recalculated, because 1 red flag counted\. New: a summary and 2 findings\.$/);
    await expect(card(page, "AI check")).toContainText(/Done on .+: 1 red flag counted, not yet confirmed\./);
    await expect(score(page)).toContainText("50 before the AI check.");
    await expect(bar.getByText(/The AI check is done/)).toHaveCount(0);

    // Loaded again the plain fact stays, without a mark; the paid buttons are folded away.
    await page.reload();
    await expect(score(page).getByText("Recalculated", { exact: true })).toBeVisible();
    await expect(page.locator("[data-changed], main del")).toHaveCount(0);
    await openTopic(page, "AI check");
    await expect(topic).toContainText("2 findings. They change nothing by themselves.");
    await expect(topic.getByRole("button", { name: PAID })).toHaveCount(0);
    await topic.getByText("Run a part again").click();
    await expect(topic.getByRole("button", { name: PAID })).toHaveCount(3);
    expect(held.started).toHaveLength(1);
  });
}

test("a part that failed: one click starts only what is missing, and a lost answer starts nothing twice", async ({ page }) => {
  await signIn(page, "Constance Achterberg");
  const id = await fileInReview(page, "property");
  const held = await simulate(page, id, doneCheck({
    gap: "incomplete", gap_words: "The AI check is not complete.", after: "50.00", red: 0, undecided: 0,
    parts: [part("casualty", "done", { findings: 2 }), part("property", "failed", { reason: "The model is overloaded" }), part("playbook", "done"), part("summary", "done")],
  }));
  await page.goto(`/submissions/${id}`);
  await expect(card(page, "AI check")).toContainText("Not complete: the property agent failed. The score of 50 stays preliminary.");
  await openTopic(page, "AI check");
  const topic = page.getByRole("region", { name: "AI check" });
  await expect(topic).toContainText("Failed. The model is overloaded.");
  await expect(topic).toContainText("One click starts what is missing:");
  await expect(topic).toContainText("What failed costs again.");
  await page.route(`**/api/submissions/${id}/ai-check`, (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 409, json: { detail: "What this file needs has changed since you opened it" } }) : route.fallback());
  const button = topic.getByRole("button", { name: "Run the AI check again (paid)" });
  await button.press("Enter");
  await expect(topic.getByRole("alert")).toHaveText("Nothing was started. What this file needs has changed since you opened it.");
  // The request never arrives, and the page looks twice before it says so.
  let arrives = false;
  await page.route(`**/api/submissions/${id}/ai-check`, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    if (arrives) {
      held.started.push(route.request().postDataJSON());
      held.check = { ...held.check, id: "c2", running: true };
    }
    await route.abort();
  });
  await button.press("Enter");
  await expect(topic.getByRole("alert")).toHaveText("Nothing was started so far. The workbench did not answer. You can try again: it starts only once.");
  // It arrives and only the answer is lost: the page shows the check at work, and a held key sent it once.
  arrives = true;
  await button.focus();
  await hold(page, "Enter");
  await expect(topic).toContainText("Running. You can go on working.");
  await expect(topic.getByRole("alert")).toHaveCount(0);
  await expect(topic.getByRole("button", { name: PAID })).toHaveCount(0);
  expect(held.started).toEqual([{ parts: ["property"], seen: "c1", again: false }]);
});

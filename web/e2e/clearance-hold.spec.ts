import { expect, test, type Page } from "@playwright/test";

import { asPerson, assignTo, fileInReview, sessionOf, signIn, topic } from "./helpers";

/**
 * An open clearance flag holds the hand-off (docs/screens.md, sections 3 and 7): the way from the
 * flag to the hand-off by "Next" alone, a flag that comes while the page is open, and a colleague.
 * Everybody sees all files here; an office where people see only their own is held by the API's tests.
 */
const PRIYA = "Priya Venkataraman";

async function get<T>(page: Page, path: string, by = PRIYA): Promise<T> {
  const answer = await page.request.get(`/api/submissions/${path}`, { headers: await sessionOf(page, by) });
  expect(answer.ok(), await answer.text()).toBeTruthy();
  return answer.json() as Promise<T>;
}
type File = { version: number; insured: { legal_name: string; tax_id: string }; hold: { what: string; count: number } | null };

/** Sent once more where clearance or triage, running again by themselves, had changed the file meanwhile. */
async function post(page: Page, id: string, path: string, by: string, data: unknown) {
  const headers = await sessionOf(page, by);
  await expect(async () => {
    const { version } = await get<File>(page, id);
    const answer = await page.request.post(`/api${path}`, { headers: { ...headers, "X-Submission-Version": String(version) }, data });
    expect(answer.ok(), await answer.text()).toBeTruthy();
  }).toPass({ timeout: 30_000 });
}

/** Two files of the test's own in review, the later one Priya's and with nothing left to check. */
async function twoFiles(page: Page) {
  const { insured: other } = await get<File>(page, await fileInReview(page));
  const id = await fileInReview(page);
  await assignTo(page, id, PRIYA);
  const values = () => get<{ facts: { id: string; field: string }[] }>(page, `${id}/facts`);
  const { missing } = await get<{ missing: { kind: string; field: string | null }[] }>(page, `${id}/findings`);
  const open = missing.filter((m) => m.kind === "proposed_value").map((m) => m.field!.split(".").pop());
  const ids = (await values()).facts.filter((f) => open.includes(f.field)).map((f) => f.id);
  await post(page, id, `/submissions/${id}/facts/confirm`, PRIYA, { fact_ids: ids });
  const { insured } = await get<File>(page, id);

  /** A colleague corrects the tax ID to that of the earlier file, and clearance asks whether they are one insured. */
  async function flag() {
    const fact = (await values()).facts.find((f) => f.field === "tax_id")!.id;
    await post(page, id, `/facts/${fact}/override`, "Constance Achterberg", { value: other.tax_id, reason: "The broker said so" });
    await expect.poll(async () => (await get<File>(page, id)).hold).toMatchObject({ what: "flag", count: 1 });
  }
  return { id, name: insured.legal_name, about: `possibly the same insured as ${other.legal_name}`, flag };
}

/** The one thing that carries "Next", in the window without scrolling. */
async function next(page: Page) {
  await expect(page.locator("[data-settling]")).toHaveCount(0);
  await expect(page.locator("[data-next-tag]:not(.invisible)").filter({ visible: true })).toHaveCount(1);
  const thing = page.locator("[aria-describedby=next-step]").filter({ visible: true });
  await expect(thing).toHaveCount(1);
  await expect(thing).toBeInViewport({ ratio: 0.9 });
  return thing;
}

/** A real click on what "Next" stands at, and only if that is `name`. */
async function follow(page: Page, name: string) {
  await expect(await next(page)).toHaveAccessibleName(name);
  const { x, y, width, height } = (await (await next(page)).boundingBox())!;
  await page.mouse.click(x + width / 2, y + height / 2);
}

/** Decide the flag in its frame: the reason letter by letter on the keyboard, from while the frame moves. */
async function decide(page: Page, about: string) {
  const frame = page.getByRole("group", { name: /^Resolve: / });
  await expect(frame).toHaveAttribute("aria-describedby", "next-step");
  await expect(page.getByRole("list", { name: "Open flags" })).toContainText(about.replace(/.* as /, ""));
  const box = frame.getByPlaceholder("Why, for the log");
  await box.click();
  for (const words of ["Another owner,", " said the broker."]) {
    await expect(frame).toHaveAttribute("data-moving", "true");
    await page.keyboard.type(words);
  }
  await expect(box).toHaveValue("Another owner, said the broker.");
  await frame.getByRole("button", { name: "Not the same insured" }).click();
  await expect(page.getByRole("list", { name: "Resolved flags" })).toContainText("Another owner, said the broker.");
}

test("a clearance flag by what each page says: decided, handed off, back in the queue", async ({ page }) => {
  await signIn(page, PRIYA);
  const { id, name, about, flag } = await twoFiles(page);
  await flag();
  const places: string[] = [];
  page.on("framenavigated", () => places.push(new URL(page.url()).searchParams.get("topic") ?? new URL(page.url()).pathname));

  await page.goto(`/submissions/${id}`);
  await expect(page.getByText(`This file cannot be handed off yet. Decide the clearance flag first: ${about}.`)).toBeVisible();
  await follow(page, "Decide the flag");
  await decide(page, about);
  await follow(page, "Overview");
  await follow(page, "Endorsements and hand-off");
  await follow(page, "Hand off ready for rating");
  await expect(page.getByRole("heading", { name: "Ready for rating", exact: true })).toBeVisible();
  await follow(page, "Back to the work queue");
  await expect(page).toHaveURL(/\/queue$/);
  await expect(page.getByText(/open files? (is|are) assigned to you/)).toBeVisible();
  await expect(page.getByRole("table", { name: "Needs you" }).getByRole("link", { name })).toHaveCount(0);
  const here = `/submissions/${id}`;
  expect(places.filter((place, i) => place !== places[i - 1])).toEqual([here, "clearance", here, "endorsements", here, "/queue"]);
});

test("a flag that comes while a note is typed refuses the click in place, and the note stays", async ({ page }) => {
  await signIn(page, PRIYA);
  const { id, about, flag } = await twoFiles(page);
  await page.goto(`/submissions/${id}?topic=endorsements`);
  const handOff = page.getByRole("button", { name: "Hand off ready for rating" });
  const note = page.getByLabel("Note for the log (optional)");
  await expect(handOff).toBeEnabled();
  await note.click();
  await page.keyboard.type("As agreed with the broker on the phone.");
  await flag();
  await follow(page, "Hand off ready for rating");

  const refusal = page.getByRole("alert").filter({ hasText: "Not handed off." });
  await expect(refusal).toContainText(`Not handed off. Decide the clearance flag first: ${about}.`);
  await expect(handOff).toHaveCount(0);
  await expect(note).toHaveCount(0);
  await expect(await next(page)).toHaveAccessibleName("Decide the flag");
  // Longer than typing keeps the label at rest: it is the refusal that does.
  await page.waitForTimeout(3_600);
  await expect(page.locator("[data-moving]")).toHaveCount(0);
  await expect(refusal).toBeVisible();

  await follow(page, "Decide the flag");
  await decide(page, about);
  await follow(page, "Overview");
  await follow(page, "Endorsements and hand-off");
  await expect(note).toHaveValue("As agreed with the broker on the phone.");
  await expect(refusal).toHaveCount(0);
  await expect(handOff).toHaveAttribute("data-moving", "true");
  await follow(page, "Hand off ready for rating");
  await expect(page.getByRole("heading", { name: "Ready for rating", exact: true })).toBeVisible();
  const log = await get<unknown>(page, `${id}/activity`);
  expect(JSON.stringify(log)).toContain("As agreed with the broker on the phone.");
});

test("an assistant may decide the flag on a colleague's file, and nothing leads them or hands it off", async ({ page, browser }) => {
  await signIn(page, PRIYA);
  const { id, about, flag } = await twoFiles(page);
  await flag();
  const assistant = await asPerson(browser, "Dexter Lindgren");
  await assistant.goto(`/submissions/${id}`);
  const way = assistant.getByRole("link", { name: "Decide the flag" });
  await expect(way).toBeVisible();
  await expect(assistant.getByText(`Decide the clearance flag first: ${about}.`)).toBeVisible();
  await way.click();
  await expect(assistant.getByRole("group", { name: /^Resolve: / }).getByRole("button", { name: "Not the same insured" })).toBeVisible();
  await topic(assistant, "Endorsements, hand-off").click();
  await expect(assistant.getByText(/^On hold\. Decide the clearance flag first: /)).toBeVisible();
  await expect(assistant.getByRole("button", { name: "Hand off ready for rating" })).toHaveCount(0);
  await expect(assistant.locator("[data-next-tag]")).toHaveCount(0);
  await assistant.context().close();
});

import { expect, test, type Page } from "@playwright/test";

import { sessionOf, signIn } from "./helpers";

/*
 * This spec changes the score settings: it approves a version with the hit ratio ticked
 * and re-scores the whole open book. It runs after every other spec (its own project in
 * playwright.config.ts, and last by its name), and the stack needs `make reseed` after it.
 *
 * The configuration owner ticks the hit ratio in a draft, replays it over the open book and
 * submits it; the approver approves it; a manager re-scores every open submission. Each
 * file's new score then stands in the order the replay said.
 */

interface SettingsOverview {
  waiting: { version: { id: string; number: number; status: string } } | null;
}

interface ReplayRow {
  submission_id: string;
  rank: number;
}

interface QueueRow {
  id: string;
  score: string | null;
  score_state: string | null;
  tier: string | null;
}

const STATE_ORDER: Record<string, number> = { scored: 0, needs_information: 1, decline_suggested: 2 };
const TIER_ORDER = ["preferred", "considered", "na", "undesirable", "none"];

/** The queue's priority (T21): the state, then the tier, then the score, highest first. */
function priority(row: QueueRow): [number, number, number] {
  const tier = TIER_ORDER.indexOf(row.tier ?? "none");
  return [
    STATE_ORDER[row.score_state ?? ""] ?? 3,
    tier === -1 ? TIER_ORDER.length - 1 : tier,
    -(row.score === null ? 0 : Number(row.score)),
  ];
}

function before(a: [number, number, number], b: [number, number, number]): boolean {
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i]! < b[i]!;
  return true;
}

async function everyPage<T>(page: Page, path: string, headers: Record<string, string>): Promise<T[]> {
  const rows: T[] = [];
  for (let n = 1; ; n++) {
    const response = await page.request.get(`${path}${path.includes("?") ? "&" : "?"}page=${n}&page_size=200`, {
      headers,
    });
    expect(response.ok(), await response.text()).toBeTruthy();
    const { items, total } = (await response.json()) as { items: T[]; total: number };
    rows.push(...items);
    if (items.length === 0 || rows.length >= total) return rows;
  }
}

test("a version of the score settings with the hit ratio ticked, replayed, approved and re-scored, orders the book as its replay did", async ({
  page,
}) => {
  test.setTimeout(600_000);

  // The configuration owner drafts the hit ratio into the score.
  await signIn(page, "Margarethe Oyelaran");
  await page.goto("/cuo/score");
  await expect(page.getByRole("heading", { name: "How the score is worked out" })).toBeVisible();
  const start = page.getByRole("button", { name: "Change the settings" });
  if (await start.isVisible()) await start.click();
  const form = page.getByRole("form", { name: "Draft score settings" });
  await expect(form).toBeVisible();
  const owner = await sessionOf(page, "Margarethe Oyelaran");
  const overview = (await (await page.request.get("/api/triage/settings", { headers: owner })).json()) as SettingsOverview;
  const draft = overview.waiting?.version;
  expect(draft?.status, "a draft of the score settings to edit").toBe("draft");

  const flags = form.getByRole("listitem", { name: "Flag score" });
  await flags.getByRole("textbox", { name: "Flag score weight" }).fill("80");
  const hit = form.getByRole("listitem", { name: "Hit ratio" });
  await hit.getByRole("checkbox").check();
  await hit.getByRole("textbox", { name: "Hit ratio weight" }).fill("20");
  await form.getByRole("button", { name: "Save the draft" }).click();
  await expect(form.getByText("Saved", { exact: true })).toBeVisible();
  // Not submitted until a replay holds the numbers it holds now (depth contract T15).
  await expect(form.getByText(/replay it first/)).toBeVisible();
  await expect(form.getByRole("button", { name: "Submit for approval" })).toBeDisabled();

  // Replayed over the open book before it is submitted, after its last edit.
  await form.getByRole("button", { name: "Save and replay this draft" }).click();
  await expect(page).toHaveURL(new RegExp(`/cuo/replays\\?score_settings=${draft!.id}$`));
  const panel = page.getByRole("region", { name: "Replays" });
  await expect(panel.getByRole("combobox", { name: "Score settings" })).toHaveValue(draft!.id);
  await panel.getByRole("combobox", { name: "Over" }).selectOption("open_book");
  const ran = page.waitForResponse((r) => r.url().endsWith("/api/triage/replays") && r.request().method() === "POST");
  await panel.getByRole("button", { name: "Run the replay" }).click();
  const started = await ran;
  expect(started.ok(), await started.text()).toBeTruthy();
  const runId = ((await started.json()) as { id: string }).id;
  await expect
    .poll(
      async () => {
        const answer = await page.request.get(`/api/triage/replays/${runId}?page_size=1`, { headers: owner });
        return ((await answer.json()) as { run: { status: string } }).run.status;
      },
      { timeout: 300_000, intervals: [2_000] },
    )
    .toBe("done");
  const replayed = await everyPage<ReplayRow>(page, `/api/triage/replays/${runId}?sort=rank&order=asc`, owner);
  expect(replayed.length, "the replay listed the open book").toBeGreaterThan(1);

  await page.goto("/cuo/score");
  const replayedForm = page.getByRole("form", { name: "Draft score settings" });
  await expect(replayedForm.getByRole("button", { name: "Submit for approval" })).toBeEnabled();
  await expect(replayedForm.getByText(/replay it first/)).toHaveCount(0);
  await replayedForm.getByRole("button", { name: "Submit for approval" }).click();
  const waiting = page.getByRole("region", { name: "Score settings waiting" });
  await expect(waiting).toContainText("waiting for approval");

  // The approver approves it.
  await signIn(page, "Silas Thorvaldsen", { signOutFirst: true });
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Approvals/ }).click();
  const item = page.getByRole("listitem").filter({ hasText: `Score settings v${draft!.number}` });
  await expect(item).toContainText("Hit ratio");
  await item.getByRole("button", { name: "Approve" }).click();
  await expect(item).toHaveCount(0);

  // A manager re-scores every open submission against it.
  await signIn(page, "Constance Achterberg", { signOutFirst: true });
  await page.goto("/cuo/score");
  const current = page.getByRole("region", { name: "Current score settings" });
  await expect(current).toContainText(`Score settings v${draft!.number}`);
  await expect(current.getByText(/^Hit ratio weight 20/)).toBeVisible();
  const rescored = page.waitForResponse((r) => r.url().endsWith("/api/triage/rescore") && r.request().method() === "POST", {
    timeout: 300_000,
  });
  await current.getByRole("button", { name: "Re-score all open submissions" }).click();
  expect((await rescored).ok()).toBeTruthy();
  await expect(current.getByText(/^Re-scored \d+ submissions? against the current versions/)).toBeVisible();

  // Each open file still triaged or in review stands in the order the replay gave it.
  const manager = await sessionOf(page, "Constance Achterberg");
  const queue = [
    ...(await everyPage<QueueRow>(page, "/api/submissions?underwriter=anyone&tab=to_work&sort=priority&order=desc", manager)),
    ...(await everyPage<QueueRow>(page, "/api/submissions?underwriter=anyone&tab=in_review&sort=priority&order=desc", manager)),
  ];
  const now = new Map(queue.filter((r) => r.score_state !== null).map((r) => [r.id, r]));
  const inBoth = replayed.filter((r) => now.has(r.submission_id)).sort((a, b) => a.rank - b.rank);
  expect(inBoth.length, "open files both in the replay and scored in the queue").toBeGreaterThan(1);
  for (let i = 1; i < inBoth.length; i++) {
    const higher = now.get(inBoth[i - 1]!.submission_id)!;
    const lower = now.get(inBoth[i]!.submission_id)!;
    expect(
      before(priority(higher), priority(lower)),
      `replay rank ${inBoth[i - 1]!.rank} (${higher.id}) stands before rank ${inBoth[i]!.rank} (${lower.id})`,
    ).toBeTruthy();
  }
});

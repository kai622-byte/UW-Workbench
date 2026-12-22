import { expect, test, type Page } from "@playwright/test";
import { pendingSkill } from "./approval-fixture";
import { sessionOf } from "./helpers";

const changed = "An approval changed. Review the new round before deciding.";
const ended = "This version is no longer awaiting a decision.";
const unconfirmed = "We couldn’t confirm your decision or refresh the status. Don’t submit again.";
const refused = "Your decision wasn’t applied.";
const oldNote = "Please verify the old wording";
type Surface = "approvals" | "skills";

async function outsideField(page: Page) {
  await page.evaluate(() => {
    const field = document.createElement("input");
    field.id = "outside";
    field.value = "draft elsewhere";
    document.body.prepend(field);
    field.focus();
    field.setSelectionRange(2, 7);
  });
  return page.locator("#outside");
}

async function open(page: Page, surface: Surface) {
  const fixture = await pendingSkill(page);
  const id = fixture.version.id;
  const path = surface === "approvals" ? "/approvals" : "/cuo/skills?version=" + id;
  const read = surface === "approvals" ? "/config/versions/" + id : "/agent/skill-files/" + id;
  const attempts: { round: number; comment: string | null }[] = [];
  page.on("request", request => {
    if (request.method() === "POST" && /\/(approve|return)$/.test(request.url())) attempts.push(request.postDataJSON());
  });
  const comment = page.getByRole("textbox", { name: "Comment", exact: true });
  const approve = page.getByRole("button", { name: "Approve", exact: true });
  const sendBack = page.getByRole("button", { name: "Return", exact: true });
  const heading = page.getByRole("heading", { name: /approval changed|wasn’t applied|couldn’t confirm|no longer awaiting/i });
  await page.clock.install();
  await page.goto(path);
  await comment.fill(oldNote);
  return { ...fixture, comment, approve, sendBack, heading, read, path, attempts };
}

test.describe("deciding the round shown", () => {
  test.use({ actionTimeout: 5000 });
  for (const surface of ["approvals", "skills"] as const) {
    test(surface + " passive removal preserves another field and announces only once", async ({ page }) => {
      const card = await open(page, surface);
      const field = await outsideField(page);
      const scroll = await page.evaluate(() => window.scrollY);
      card.version.status = "draft";
      card.version.approvals[0]!.decision = "returned";
      await page.clock.fastForward(61_000);
      await expect(card.heading).toHaveText(ended, { timeout: 3000 });
      const status = page.locator('[aria-live="polite"]').filter({ hasText: ended });
      await expect(status).toHaveCount(1);
      await status.evaluate(el => new MutationObserver(() => el.setAttribute("data-repeated", "true"))
        .observe(el, { childList: true, characterData: true, subtree: true }));
      await page.clock.fastForward(61_000);
      await expect(field).toBeFocused();
      expect(await field.evaluate((el: HTMLInputElement) => [el.selectionStart, el.selectionEnd, window.scrollY]))
        .toEqual([2, 7, scroll]);
      await expect(status).not.toHaveAttribute("data-repeated");
      expect(card.attempts).toEqual([]);
    });

    test(surface + " passive read that loses access clears the card and never decides", async ({ page }) => {
      const card = await open(page, surface);
      card.version.status = "draft";
      await page.route("**/api" + card.read, route => route.fulfill({ status: 404, json: {} }));
      await page.clock.fastForward(61_000);
      await expect(page).toHaveURL(/\/(queue|brief|portfolio)/, { timeout: 5000 });
      await expect(card.heading).toHaveCount(0);
      await expect(card.comment).toHaveCount(0);
      await expect(page.getByText(oldNote)).toHaveCount(0);
      expect(card.attempts).toEqual([]);
    });

    for (const recovered of [false, true]) {
      test(surface + " passive removal while typing " + (recovered ? "after recovery" : "initially"), async ({ page }) => {
        const card = await open(page, surface);
        if (recovered) {
          card.advance();
          await page.clock.fastForward(61_000);
          await page.getByRole("button", { name: "Review round 2" }).press("Enter");
          await card.comment.fill("Second draft");
        }
        card.version.status = "draft";
        card.version.approvals.at(-1)!.decision = "returned";
        await page.clock.fastForward(61_000);
        await expect(card.heading).toHaveText(ended, { timeout: 3000 });
        await expect(card.heading).toBeFocused();
        await expect(page.getByText(recovered ? "Second draft" : oldNote, { exact: true })).toBeVisible();
        await expect(card.approve).toHaveCount(0);
        await expect(card.sendBack).toHaveCount(0);
        await expect(page.getByRole("link", { name: /^Approvals \d/ })).toHaveCount(0);
        if (surface === "skills")
          await expect(page.getByRole("combobox", { name: "Version of the skill files" }).locator("option:checked"))
            .toHaveText("v" + card.version.number + " (draft)", { timeout: 2000 });
        await page.keyboard.press("Enter");
        await page.keyboard.press("Tab");
        const next = surface === "approvals" ? page.getByRole("link", { name: "Open", exact: true })
          : page.getByRole("navigation", { name: "Skills" }).getByRole("button").first();
        await expect(next).toBeFocused({ timeout: 2000 });
        await page.clock.fastForward(61_000);
        await expect(next).toBeFocused();
        await expect(card.heading).toHaveText(ended);
        expect(card.attempts).toEqual([]);
      });
    }

    for (const action of ["approve", "return"]) {
      test(surface + " stale keyboard " + action + " recovers once in place", async ({ page }) => {
        const card = await open(page, surface);
        let release!: () => void;
        const answer = new Promise<void>((resolve) => { release = resolve; });
        await page.route("**/api/config/versions/*/" + action, async (route) => {
          await answer;
          card.advance();
          await route.fulfill({ status: 409, json: { detail: "Reload the version" } });
        });
        const button = action === "approve" ? card.approve : card.sendBack;
        await button.press("Enter");
        await expect(card.approve).toBeDisabled();
        await expect(card.sendBack).toBeDisabled();
        release();
        await expect(card.heading).toBeFocused({ timeout: 3000 });
        await expect(card.heading).toContainText(refused);
        await expect(card.heading).toContainText(/round 2/i);
        await expect(page.getByText("Review revision 2", { exact: false })).toBeVisible();
        await expect(page.getByText(oldNote, { exact: true })).toBeVisible();
        await expect(card.comment).toHaveValue("");
        await expect(page.getByText(changed, { exact: true })).toHaveCount(0);
        await page.keyboard.press("Enter");
        await page.keyboard.press("Tab");
        const review = page.getByRole("button", { name: "Review round 2" });
        await expect(review).toBeFocused();
        await page.keyboard.press("Enter");
        await expect(card.comment).toBeFocused();
        await card.comment.fill("New choice");
        await page.clock.fastForward(61_000);
        await expect(card.comment).toBeFocused();
        await expect(card.comment).toHaveValue("New choice");
        expect(card.attempts).toEqual([{ round: 1, comment: oldNote }]);
        expect(await page.evaluate((note) => [localStorage, sessionStorage].some(s => JSON.stringify(s).includes(note)), oldNote)).toBe(false);
        await page.reload();
        await expect(card.comment).toHaveValue("");
        await expect(page.getByText(oldNote, { exact: true })).toHaveCount(0);
        expect(card.attempts).toHaveLength(1);
      });
    }

    for (const inside of [true, false]) {
      test(surface + " automatic change preserves typing " + (inside ? "inside" : "outside"), async ({ page }) => {
        const card = await open(page, surface);
        const outside = inside ? null : await outsideField(page);
        const scroll = await page.evaluate(() => window.scrollY);
        card.advance();
        await page.clock.fastForward(61_000);
        await expect(card.heading).toBeVisible({ timeout: 3000 });
        await expect(card.comment).toHaveValue("");
        await expect(page.getByText(oldNote, { exact: true })).toBeVisible();
        if (inside) {
          await expect(card.heading).toBeFocused();
          await page.keyboard.press("Tab");
          await expect(page.getByRole("button", { name: "Review round 2" })).toBeFocused();
        } else {
          await expect(outside!).toBeFocused();
          expect(await outside!.evaluate((el: HTMLInputElement) => [el.selectionStart, el.selectionEnd, window.scrollY])).toEqual([2, 7, scroll]);
          await expect(page.locator('[aria-live="polite"]').filter({ hasText: changed })).toHaveCount(1);
        }
        await page.clock.fastForward(61_000);
        await expect(card.heading).not.toBeFocused();
        expect(card.attempts).toEqual([]);
      });
    }

    for (const scenario of ["refused", "lost", "failed", "known failed"] as const) {
      test(surface + " disappearing row with " + scenario + " response", async ({ page }) => {
        const card = await open(page, surface);
        let failure = scenario.includes("failed");
        let reads = 0;
        await page.route("**/api" + card.read, async (route) => {
          reads++;
          if (failure) await route.fulfill({ status: 503, json: { detail: "Offline" } });
          else await route.fulfill({ json: card.version });
        });
        await page.route("**/api/config/versions/*/approve", async (route) => {
          card.version.status = "approved";
          card.version.approvals[0]!.decision = "approved";
          if (scenario === "refused" || scenario === "known failed")
            await route.fulfill({ status: 409, json: { detail: "Reload the version" } });
          else await route.abort("failed");
        });
        await card.approve.press("Enter");
        await expect(card.heading).toBeFocused({ timeout: 3000 });
        expect(reads).toBe(1);
        if (scenario === "refused" || scenario === "known failed") await expect(card.heading).toContainText(refused);
        if (failure) {
          await expect(card.heading).toContainText(scenario === "failed" ? unconfirmed : "We couldn’t refresh the status.");
          await expect(card.heading).not.toContainText(ended);
          await page.keyboard.press("Enter");
          await page.keyboard.press("Tab");
          const check = page.getByRole("button", { name: "Check status" });
          await expect(check).toBeFocused();
          failure = false;
          await check.press("Enter");
        }
        await expect(card.heading).toContainText(ended);
        await page.clock.fastForward(61_000);
        await expect(card.heading).toContainText(ended);
        await expect(card.approve).toHaveCount(0);
        await expect(card.sendBack).toHaveCount(0);
        await expect(card.heading).not.toContainText(/recorded|success|Silas|Margarethe/);
        expect(card.attempts).toEqual([{ round: 1, comment: oldNote }]);
      });
    }

    test(surface + " double click never replays and preserves deliberate focus elsewhere", async ({ page }) => {
      const card = await open(page, surface);
      let release!: () => void;
      const answer = new Promise<void>((resolve) => { release = resolve; });
      await page.route("**/api/config/versions/*/approve", async route => {
        await answer;
        card.advance();
        await route.fulfill({ status: 409, json: {} });
      });
      await card.approve.dblclick();
      const moved = page.getByRole("navigation", { name: "Main" }).getByRole("link").first();
      await moved.focus();
      release();
      await expect(card.heading).toBeVisible({ timeout: 3000 });
      await expect(moved).toBeFocused();
      await expect(page.locator('[aria-live="polite"]').filter({ hasText: changed })).toHaveCount(1);
      expect(card.attempts).toEqual([{ round: 1, comment: oldNote }]);
      const next = await sessionOf(page, "Priya Venkataraman");
      await page.evaluate(token => {
        localStorage.setItem("uw.session.token", token);
        dispatchEvent(new Event("storage"));
      }, next["X-Workbench-Session"]);
      await expect(page.getByRole("button", { name: /Account settings for Priya/ })).toBeVisible();
      await expect(card.heading).toHaveCount(0);
      await expect(page.getByText(oldNote)).toHaveCount(0);
    });
  }
});

test("score settings are read for the displayed round before permitting a decision", async ({ page }) => {
  const card = await pendingSkill(page);
  card.version.kind = "score_settings";
  let release!: () => void;
  const ready = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/triage/settings", async route => {
    const round = card.version.approvals.at(-1)!.round;
    if (round === 2) await ready;
    await route.fulfill({ json: {
      waiting: { version: card.version, settings: {
        structure: 1, version_id: card.version.id, weight_hit_ratio: String(round * 10),
      } },
    } });
  });
  await page.clock.install();
  await page.goto("/approvals");
  await expect(page.getByText(/Hit ratio none → 10/)).toBeVisible();
  await page.getByRole("textbox", { name: "Comment" }).fill(oldNote);
  card.advance();
  await page.clock.fastForward(61_000);
  await expect(page.getByRole("heading", { name: /approval changed/i })).toBeFocused();
  await expect(page.getByText(/Hit ratio none → 10/)).toHaveCount(0);
  const approve = page.getByRole("button", { name: "Approve", exact: true });
  await expect(approve).toHaveCount(0);
  release();
  await expect(page.getByText(/Hit ratio none → 20/)).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Review round 2" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(approve).toBeEnabled();
});

for (const surface of ["approvals", "skills"] as const) {
  test(surface + " access loss overrides a failed attempt and discards the note", async ({ page }) => {
    const card = await open(page, surface);
    await page.route("**/api/config/versions/*/approve", route => route.fulfill({ status: 409, json: {} }));
    await page.route("**/api" + card.read, route => route.fulfill({ status: 403, json: {} }));
    await card.approve.press("Enter");
    await expect(page).toHaveURL(/\/(queue|brief|portfolio)/, { timeout: 5000 });
    await expect(card.heading).toHaveCount(0);
    await expect(page.getByText(oldNote)).toHaveCount(0);
    await expect(card.comment).toHaveCount(0);
    expect(card.attempts).toHaveLength(1);
  });

  test(surface + " hidden refresh stays silent on return", async ({ page }) => {
    const card = await open(page, surface);
    await page.route("**/api/config/versions/*/return", async route => {
      card.advance();
      await page.evaluate(() => {
        Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
        document.dispatchEvent(new Event("visibilitychange"));
      });
      await route.fulfill({ status: 409, json: {} });
    });
    await card.sendBack.press("Enter");
    await expect(card.heading).toBeVisible();
    await page.evaluate(() => {
      Reflect.deleteProperty(document, "visibilityState");
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await expect(card.heading).not.toBeFocused();
    await expect(page.locator('[aria-live="polite"]').filter({ hasText: changed })).toHaveCount(0);
    expect(card.attempts).toHaveLength(1);
  });
}

test("reading another skill file inside the page does not pull focus into its approval card", async ({ page }) => {
  const card = await open(page, "skills");
  const file = page.getByRole("navigation", { name: "Skills" }).getByRole("button").first();
  await file.focus();
  card.advance();
  await page.clock.fastForward(61_000);
  await expect(card.heading).toBeVisible({ timeout: 3000 });
  await expect(file).toBeFocused({ timeout: 2000 });
  await expect(page.locator('[aria-live="polite"]').filter({ hasText: changed })).toHaveCount(1);
});

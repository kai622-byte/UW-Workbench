import { expect, test, type Browser, type Page } from "@playwright/test";

/*
 * File status and follow-ups (depth contract 18), the path the owner clicks. The
 * configuration owner switches it off in the top bar, which asks once in place; an
 * underwriter then reads "off" in plain words and has no switch, the brief says it is
 * switched off where "Where your files stand" was, no follow-up is ready to copy, and
 * the file's Drafts panel shows neither follow-up line, while a draft of the person's own
 * is still written and copied. Switched on again, the standing picture is back at once.
 *
 * It changes the organisation's switch, so it runs after the specs that read the Brief
 * page (its own Playwright project), and puts the switch back on when it ends.
 */

const LABEL = "File status and follow-ups";

async function signIn(page: Page, name: string) {
  await page.goto("/");
  await page.getByText(name, { exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

async function asPerson(browser: Browser, name: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await signIn(page, name);
  return page;
}

async function api<T>(page: Page, path: string, method = "GET", body?: unknown): Promise<T> {
  return page.evaluate(
    async ({ path, method, body }) => {
      const token = localStorage.getItem("uw.session.token") ?? "";
      const response = await fetch(`/api${path}`, {
        method,
        headers: { "X-Workbench-Session": token, "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      return (await response.json()) as T;
    },
    { path, method, body },
  );
}

interface BriefNow {
  written: boolean;
  items: { kind: string }[];
  standing: { switched_off?: boolean; files?: { submission_id: string; reference: string; open_asks: number }[] };
}

test.describe.configure({ mode: "serial" });

let owner: Page | undefined;

test.afterAll(async () => {
  // Leave the stack as the seed made it: switched on.
  if (owner) await api(owner, "/tick/switch", "PUT", { on: true });
});

test("the configuration owner switches file status and follow-ups off and on: the owner's path", async ({
  browser,
}) => {
  test.setTimeout(300_000);
  owner = await asPerson(browser, "Margarethe Oyelaran");
  const priya = await asPerson(browser, "Priya Venkataraman");
  const { organisation } = await api<{ organisation: string }>(owner, "/tick/switch");
  await api(owner, "/tick/switch", "PUT", { on: true });
  const before = await api<BriefNow>(priya, "/brief");
  // A file of hers with something asked of the broker, to follow up herself.
  const file = before.standing.files?.find((f) => f.open_asks > 0);
  // Said in the report, never passed over in silence: a day with no brief, or no file to follow up.
  if (!before.written) test.info().annotations.push({ type: "skipped", description: "today's brief is not written: its checks are left out" });
  if (!file) test.info().annotations.push({ type: "skipped", description: "no file of hers has something asked: the Drafts checks are left out" });

  // The top bar: a switch for the configuration owner, on.
  await owner.goto("/brief");
  const control = owner.getByRole("switch", { name: LABEL });
  await expect(control).toHaveAttribute("aria-checked", "true");
  // Switching off asks once, in place, naming the organisation; keeping it on changes nothing.
  await control.click();
  const asking = owner.getByRole("group", { name: "Switch off file status and follow-ups" });
  await expect(asking).toContainText(`Switch off for everyone at ${organisation}?`);
  await expect(asking).toContainText("Follow-ups prepared and not yet copied are withdrawn");
  await asking.getByRole("button", { name: "Keep it on" }).click();
  await expect(asking).toHaveCount(0);
  await expect(control).toHaveAttribute("aria-checked", "true");
  await control.click();
  const changed = owner.waitForResponse((r) => r.request().method() === "PUT" && r.url().endsWith("/tick/switch"));
  await owner.getByRole("button", { name: "Switch off" }).click();
  expect((await changed).status()).toBe(200);
  await expect(control).toHaveAttribute("aria-checked", "false");

  // The underwriter: "off" in plain words and no switch.
  await priya.goto("/brief");
  await expect(priya.getByRole("heading", { name: "Brief", level: 1 })).toBeVisible();
  await expect(priya.locator('[data-standing-switch="off"]')).toHaveText(`${LABEL}: off`);
  await expect(priya.getByRole("switch")).toHaveCount(0);
  // Nothing prepared stays ready to copy.
  expect((await api<{ ready: unknown[] }>(priya, "/follow-ups")).ready).toEqual([]);
  if (before.written) {
    await expect(priya.getByText(`File status and follow-ups are switched off for ${organisation}.`)).toBeVisible();
    await expect(priya.getByText("Switch it on in the top bar")).toHaveCount(0);
    await expect(priya.getByRole("region", { name: "Where your files stand" })).toHaveCount(0);
    await expect(priya.getByText(/is ready to copy/)).toHaveCount(0);
    // What is new stays.
    await expect(priya.getByRole("region", { name: "New since the last brief" })).toBeVisible();
    // The configuration owner is told where to switch it on.
    await expect(owner.getByText("Switch it on in the top bar.")).toBeVisible();
  }

  // On a file: neither follow-up line, and a follow-up of the person's own is written and copied.
  if (file) {
    await priya.goto(`/submissions/${file.submission_id}?topic=drafts`);
    const write = priya.getByRole("form", { name: "Write a draft" });
    await expect(write).toBeVisible();
    await expect(priya.getByRole("group", { name: "Follow-up to the contact" })).toHaveCount(0);
    await expect(priya.getByText(/follow-up to .+ (was last copied|has been copied yet)/)).toHaveCount(0);
    await write.locator("select").selectOption("follow_up");
    const written = priya.waitForResponse((r) => r.request().method() === "POST" && /\/drafts$/.test(r.url()));
    await write.getByRole("button", { name: "Write the draft" }).click();
    const response = await written;
    expect(response.status()).toBe(201);
    const made = ((await response.json()) as { drafts: { id: string; template: string; copied_at: string | null }[] })
      .drafts.find((d) => d.template === "follow_up" && !d.copied_at);
    expect(made, "the person's own follow-up was written").toBeTruthy();
    await priya.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    const draft = priya.locator(`[data-draft="${made?.id ?? ""}"]`);
    const copied = priya.waitForResponse((r) => r.request().method() === "POST" && /\/drafts\/[^/]+\/copy$/.test(r.url()));
    await draft.getByRole("button", { name: "Copy" }).click();
    expect((await copied).status()).toBe(200);
    await expect(draft.getByText(/^Copied /)).toBeVisible();
  }

  // The tick's numbers say which five have no effect.
  await owner.goto("/cuo/tick");
  const form = owner.getByRole("form", { name: "The tick's numbers" });
  await expect(form.getByText(/switched off: the 5 numbers marked below have no effect/)).toBeVisible();
  await expect(form.getByText("No effect while file status and follow-ups are switched off")).toHaveCount(5);

  // On again, without asking: the standing picture is back at once.
  const on = owner.waitForResponse((r) => r.request().method() === "PUT" && r.url().endsWith("/tick/switch"));
  await owner.getByRole("switch", { name: LABEL }).click();
  expect((await on).status()).toBe(200);
  await expect(owner.getByRole("switch", { name: LABEL })).toHaveAttribute("aria-checked", "true");
  await expect(form.getByText("No effect while file status and follow-ups are switched off")).toHaveCount(0);
  await priya.goto("/brief");
  await expect(priya.locator('[data-standing-switch="on"]')).toHaveText(`${LABEL}: on`);
  if (before.written) {
    await expect(priya.getByRole("region", { name: "Where your files stand" })).toBeVisible();
    await expect(priya.getByText(/are switched off for/)).toHaveCount(0);
  }
});

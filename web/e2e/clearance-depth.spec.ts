import { expect, test, type Page } from "@playwright/test";

import { signIn } from "./helpers";

/*
 * Clearance in depth (lane m5a-clearance) on the seeded book: a broker of record letter is
 * recorded and takes effect when "today" moves on five business days, which lets the new
 * broker proceed; a clearance is escalated by an underwriter and revoked by a person who
 * may revoke one; and a possible sanctions match is decided by a person. Moving today
 * needs the setting ALLOW_SET_DATE, which only a review link switches on
 * (deploy-review.sh); elsewhere the letter test is skipped before it records anything.
 */

async function api<T>(page: Page, path: string, init?: { method: string; body: unknown }): Promise<T> {
  return page.evaluate(
    async ({ path, init }) => {
      const response = await fetch(`/api${path}`, {
        method: init?.method ?? "GET",
        headers: {
          "X-Workbench-Session": localStorage.getItem("uw.session.token") ?? "",
          "Content-Type": "application/json",
        },
        body: init ? JSON.stringify(init.body) : undefined,
      });
      if (!response.ok) throw new Error(`${path}: ${response.status} ${await response.text()}`);
      return (await response.json()) as T;
    },
    { path, init },
  );
}

/** Move the organisation's today to `day`, as the administrator, through the API. */
async function moveToday(page: Page, day: string) {
  const login = await page.request.post("/api/auth/dev-login", {
    data: { email: "rowan.castellane@quillfeather.example" },
  });
  expect(login.ok(), await login.text()).toBeTruthy();
  const token = ((await login.json()) as { access_token: string }).access_token;
  const moved = await page.request.post("/api/clock", { headers: { "X-Workbench-Session": token }, data: { today: day } });
  expect(moved.ok(), await moved.text()).toBeTruthy();
}

interface Row {
  submission: { id: string; insured_name: string };
  item: { finding: { kind: string } } | null;
}

test("a broker of record letter is recorded and takes effect when today moves on", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const clock = await api<{ can_set: boolean }>(page, "/clock");
  test.skip(!clock.can_set, "ALLOW_SET_DATE is off here: only a review link can move today forward");
  // The competing broker's file that carries a letter nobody has recorded (generator 0.6.1).
  const queue = await api<{ items: Row[] }>(page, "/clearance?tab=waiting&page_size=200");
  let id = "";
  for (const row of queue.items) {
    if (row.item?.finding.kind !== "competing_broker") continue;
    const c = await api<{ letter_documents: unknown[] }>(page, `/submissions/${row.submission.id}/clearance`);
    if (c.letter_documents.length > 0) {
      id = row.submission.id;
      break;
    }
  }
  expect(id, "a file with an unrecorded broker of record letter").not.toBe("");
  const { today } = await api<{ today: string }>(page, "/clock");

  await page.goto(`/submissions/${id}?topic=clearance`);
  const form = page.getByRole("form", { name: "Record a broker of record letter" });
  await form.getByLabel("Received on").fill(today);
  await form.getByLabel("On the insured's letterhead").check();
  await form.getByLabel("Signed", { exact: true }).check();
  await form.getByLabel("Signed by").fill("Rosalind Underhill");
  await form.getByRole("button", { name: "Record the letter" }).click();

  const letters = page.getByRole("list", { name: "Letters" });
  await expect(letters.getByText(/^Pending: takes effect on /)).toBeVisible();
  const flag = page.getByRole("list", { name: "Open flags" }).getByRole("listitem").filter({ hasText: "Competing broker" });
  await flag.getByPlaceholder("Why, for the log").fill("The insured's letter took effect");
  await expect(flag.getByRole("button", { name: "This one proceeds" })).toBeDisabled();
  await expect(flag.getByText(/is pending: it takes effect on/)).toBeVisible();

  // Five business days on, the daily run makes it effective.
  const letter = (await api<{ letters: { on_this_file: boolean; effective_on: string }[] }>(page, `/submissions/${id}/clearance`))
    .letters.find((l) => l.on_this_file)!;
  await moveToday(page, letter.effective_on);
  await page.reload();
  await expect(page.getByRole("list", { name: "Letters" }).getByText(/^Effective since /)).toBeVisible();
  const ready = page.getByRole("list", { name: "Open flags" }).getByRole("listitem").filter({ hasText: "Competing broker" });
  await ready.getByPlaceholder("Why, for the log").fill("The insured's letter took effect");
  await ready.getByRole("button", { name: "This one proceeds" }).click();
  await expect(page.getByRole("region", { name: "Clearance" })).toContainText("This one proceeds");
});

test("an escalated clearance is revoked by a person who may revoke one", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  // A cleared file Priya may escalate.
  const listed = await api<{ items: { id: string }[] }>(page, "/submissions?tab=to_work&page_size=200");
  let id = "";
  for (const item of listed.items) {
    const detail = await api<{ allowed_actions: { name: string; allowed: boolean }[] }>(page, `/submissions/${item.id}`);
    if (detail.allowed_actions.some((a) => a.name === "escalate_clearance" && a.allowed)) {
      id = item.id;
      break;
    }
  }
  expect(id, "a cleared file to escalate").not.toBe("");
  await page.goto(`/submissions/${id}?topic=clearance`);
  const name = (await page.getByRole("heading", { level: 1 }).textContent())!;
  await page.getByText("Escalate: kept alive without substance").click();
  const escalate = page.getByRole("group", { name: "Escalate the clearance" });
  await escalate.getByPlaceholder("What the replies have lacked").fill("Three replies, none with the loss runs");
  await escalate.getByRole("button", { name: "Escalate the clearance" }).click();
  await expect(page.getByText(/^Escalated by Priya Venkataraman/)).toBeVisible();

  await signIn(page, "Margarethe Oyelaran", { signOutFirst: true });
  await page.goto("/clearance?tab=escalated");
  const row = page.getByRole("row").filter({ hasText: name });
  await expect(row.getByText("Three replies, none with the loss runs")).toBeVisible();
  await row.getByPlaceholder("Why the clearance no longer holds").fill("No substance since it was cleared");
  await row.getByRole("button", { name: "Revoke the clearance" }).click();
  await expect(page.getByRole("row").filter({ hasText: name })).toHaveCount(0);
  await page.goto(`/submissions/${id}?topic=clearance`);
  await expect(page.getByText(/^Clearance revoked by Margarethe/)).toBeVisible();
});

test("a possible sanctions match is decided by a person and ends nothing", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  await page.goto("/clearance?tab=sanctions");
  await expect(page.getByRole("button", { name: /^Sanctions \d+$/ })).toHaveAttribute("aria-current", "page");
  const row = page.getByRole("row").filter({ hasText: "Possible match, hand-off held" }).first();
  await expect(row).toBeVisible();
  await expect(row.getByText(/synthetic list/)).toBeVisible();
  const link = row.getByRole("link").first();
  const name = (await link.textContent())!;
  const href = (await link.getAttribute("href"))!;
  await row.getByPlaceholder("Why, for the log").fill("Another country and another trade");
  await row.getByRole("button", { name: "Not a match" }).click();
  await expect(page.getByRole("row").filter({ hasText: name }).filter({ hasText: "Possible match" })).toHaveCount(0);
  // On the file: decided, by whom and why; the submission is where it was.
  await page.goto(href);
  const screening = page.getByRole("list", { name: "Possible sanctions matches" });
  await expect(screening.getByText(/^Not a match: /)).toBeVisible();
  await expect(screening.getByText(/Another country and another trade/)).toBeVisible();
  await expect(page.locator("main header").getByText(/^(Declined|Blocked at clearance|Withdrawn)$/)).toHaveCount(0);
});

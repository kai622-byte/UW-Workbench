import { expect, type Browser, type Page } from "@playwright/test";

import type { DevUser } from "../src/lib/api/account";

/** Read the same role titles as the picker. An organisation may rename its roles. */
export async function openRolePicker(page: Page) {
  await page.goto("/");
  const response = await page.request.get("/api/auth/dev-users");
  expect(response.ok()).toBeTruthy();
  const users = (await response.json()) as DevUser[];
  const more = page.getByRole("button", { name: "More roles" });
  await expect(more).toBeVisible();
  const choices = users.map(({ name, email, roles }) => {
    const [role] = roles;
    if (!role) throw new Error(`No sign-in role for ${name}`);
    return { name, email, button: page.getByRole("button", { name: role.name, exact: true }) };
  });
  return { choices, more };
}

export async function signIn(page: Page, name: string, { signOutFirst = false } = {}) {
  if (signOutFirst) {
    // Leave the app before clearing storage. An in-flight response in the old
    // document would otherwise race the role picker with its own redirect.
    await page.goto("/api/auth/dev-users");
    await page.evaluate(() => localStorage.removeItem("uw.session.token"));
  }
  const { choices, more } = await openRolePicker(page);
  const choice = choices.find((user) => user.name === name)?.button;
  if (!choice) throw new Error(`No sign-in choice for ${name}`);
  if (!(await choice.isVisible())) await more.click();
  await choice.click();
  await expect(page.getByRole("button", { name: `Account settings for ${name}`, exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

export async function asPerson(browser: Browser, name: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await signIn(page, name);
  return page;
}

/** A topic's button in the open submission file's side list. */
export function topic(page: Page, name: string) {
  return page.getByRole("navigation", { name: "Topics" }).getByRole("button", { name });
}

/** A topic can be a shortcut for this file or under More topics. */
export async function openTopic(page: Page, name: string) {
  const nav = page.getByRole("navigation", { name: "Topics" });
  await expect(nav).toBeVisible();
  const item = topic(page, name);
  if (!(await item.isVisible())) await nav.getByRole("button", { name: /^More topics/ }).click();
  await item.click();
}

/** The tab of a part of a topic drawn in parts (Property exposures, by default). */
export function partTab(page: Page, name: string, of = "Property exposures") {
  return page.getByRole("tablist", { name: of }).getByRole("tab", { name, exact: true });
}

/** Open a part of a topic drawn in parts: its topic in the list, then its tab. */
export async function openPart(page: Page, name: string, of = "Property exposures") {
  await openTopic(page, of);
  await partTab(page, name, of).click();
  await expect(partTab(page, name, of)).toHaveAttribute("aria-selected", "true");
  return page.getByRole("tabpanel", { name });
}

/**
 * The open file's stage, in the header that stays in view, so a stage's name elsewhere on
 * the page (a topic, the activity) is not the stage.
 */
export function fileStage(page: Page, name: string) {
  return page.locator("main header").getByText(name, { exact: true });
}

/** The open file's id, from its address. */
export function fileId(page: Page): string {
  const id = new URL(page.url()).pathname.split("/")[2];
  if (!id) throw new Error(`not on a submission file: ${page.url()}`);
  return id;
}

export async function sessionOf(page: Page, name: string) {
  // The seeded people's addresses are their names, dotted, at the organisation's domain.
  const email = `${name.toLowerCase().replace(" ", ".")}@quillfeather.example`;
  const response = await page.request.post("/api/auth/dev-login", { data: { email } });
  expect(response.ok(), await response.text()).toBeTruthy();
  return { "X-Workbench-Session": ((await response.json()) as { access_token: string }).access_token };
}

/**
 * Setup: a person who can assign assigns the submission to `name`, through the API, and
 * the open page is reloaded. Deciding on a file is its assignee's (depth contract section
 * 11), and the seeded book came in with no underwriter's email, so no one claims it.
 */
export async function assignTo(page: Page, submissionId: string, name: string, by = "Constance Achterberg") {
  const me = (await (await page.request.get("/api/me", { headers: await sessionOf(page, name) })).json()) as {
    id: string;
  };
  const headers = await sessionOf(page, by);
  const file = await page.request.get(`/api/submissions/${submissionId}`, { headers });
  expect(file.ok(), await file.text()).toBeTruthy();
  const { version } = await file.json();
  const response = await page.request.post(`/api/submissions/${submissionId}/assign`, {
    headers: { ...headers, "X-Submission-Version": String(version) },
    data: { underwriter_id: me.id },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  if (page.url().includes(submissionId)) await page.reload();
}

/**
 * The work queue with everyone's work: an underwriter's queue opens on their own, and
 * these tests look for any submission in the seeded book. `query` is the rest of the
 * address ("tab=in_review").
 */
export function everyonesQueue(query: string): string {
  return `/queue?underwriter=anyone&${query}`;
}

/** The claim description uw_synth's `_plant_claim` writes for the playbook to find. */
const PLANTED_CLAIM_TEXT = "Visitor assaulted in parking lot; gate broken";

/**
 * The seeded open submission whose claim carries the playbook's planted text, found
 * through the API. Which insured it is depends on the day the book was seeded (the loss
 * draws count back from that day), so it is looked up, never named: the plant goes on a
 * habitational file with general liability, so only those are read.
 */
export async function plantedClaimFile(page: Page): Promise<{ id: string; insured: string }> {
  const headers = await sessionOf(page, "Priya Venkataraman");
  const list = await page.request.get(
    "/api/submissions?underwriter=anyone&open=true&industry_type=habitational&line=general_liability&page_size=200",
    { headers },
  );
  expect(list.ok(), await list.text()).toBeTruthy();
  const { items } = (await list.json()) as { items: { id: string; insured: { legal_name: string } }[] };
  for (const item of items) {
    const losses = await page.request.get(`/api/submissions/${item.id}/losses`, { headers });
    if ((await losses.text()).includes(PLANTED_CLAIM_TEXT)) return { id: item.id, insured: item.insured.legal_name };
  }
  throw new Error("no open submission carries the planted claim");
}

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
  return page.locator("header").filter({ has: page.getByRole("heading", { level: 1 }) }).getByText(name, { exact: true });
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

type OtherLine = "excess" | "property";

async function post(page: Page, path: string, headers: Record<string, string>, data: unknown) {
  const response = await page.request.post(path, { headers, data });
  expect(response.ok(), await response.text()).toBeTruthy();
  return response.json();
}

/** Nobody is assigned, so a test file in review never adds to a broker's follow-ups. */
export async function fileInReview(page: Page, ...more: OtherLine[]): Promise<string> {
  const { id, version } = await fileToWork(page, "Larkmoor Dining", ...more);
  const manager = await sessionOf(page, "Constance Achterberg");
  await post(page, `/api/submissions/${id}/triage/move-to-review`, { ...manager, "X-Submission-Version": String(version) }, {});
  return id;
}

/** Deliver a file of the test's own and wait for the listeners to clear and triage it. */
export async function fileToWork(page: Page, name: string, ...more: OtherLine[]) {
  const stamp = `${Date.now()}`;
  const product = "Browser test ingestor";
  const admin = await sessionOf(page, "Rowan Castellane");
  const { key } = await post(page, "/api/ingestion/senders", admin, { name: `Browser test ${stamp}`, product });
  const brokers = (await (await page.request.get("/api/ingestion/brokers", { headers: admin })).json()) as {
    email_domain: string | null;
  }[];
  const domain = brokers.find((b) => b.email_domain)!.email_domain;

  const day = (ahead: number) => new Date(Date.now() + ahead * 86_400_000).toISOString().slice(0, 10);
  const effective = day(40);
  const fiveYearsBefore = new Date(effective);
  fiveYearsBefore.setUTCFullYear(fiveYearsBefore.getUTCFullYear() - 5);
  const address = { street: `${stamp} Larkmoor Way`, city: "Columbus", state: "OH", postal_code: "43215" };
  // Two exposure rows and two claims, so that removing or excluding one leaves another; a
  // founding year, or that key figure reads "unknown"; and each line's loss run over the five
  // policy years, or no year of its loss table draws a figure. Every limit and value is given: with
  // one unknown the overview opens its limits and draws no button for the test to click. No
  // amount a check reads is matched by another or by a total, so showing the wrong one fails.
  const records: Record<string, Record<string, unknown>> = {
    insured: { legal_name: `${name} ${stamp} LLC`, tax_id: `00-${stamp.slice(-7)}`, ...address, sic_code: "7642", year_established: 2004, annual_revenue: "2500000" },
    submission: { effective_date: effective, lines: ["general_liability", ...more] },
    "coverage.general_liability": { governing_state: "OH", each_occurrence: "1000000", general_aggregate: "2000000" },
    "exposures[0]": { line: "general_liability", state: "OH", measure: "sales", amount: "1900000" },
    "exposures[1]": { line: "general_liability", state: "OH", measure: "payroll", amount: "800000" },
    // Neither claim number holds the other: a test picks a claim's row by its number.
    "claims[0]": { claim_number: `BT-${stamp}-A`, line: "general_liability", status: "closed", date_of_loss: day(-500), paid: "12000", reserved: "0" },
    "claims[1]": { claim_number: `BT-${stamp}-B`, line: "general_liability", status: "closed", date_of_loss: day(-100), paid: "1500", reserved: "0" },
  };
  for (const [i, line] of ["general_liability", ...more].entries()) {
    records[`loss_periods[${i}]`] = { line, period_start: fiveYearsBefore.toISOString().slice(0, 10), period_end: effective, valuation_date: day(0) };
  }
  if (more.includes("excess")) {
    records["coverage.excess"] = { governing_state: "OH", limit: "5000000" };
    records["underlying[0]"] = { line: "employers_liability", limit_each: "500000", limit_aggregate: "700000" };
  }
  if (more.includes("property")) {
    records["coverage.property"] = { governing_state: "OH", deductible: "10000" };
    records["buildings[0]"] = { location_number: 1, building_number: 1, ...address, building_value: "1500000", contents_value: "400000", business_income_value: "200000" };
  }
  const values = Object.entries(records).flatMap(([record, fields]) =>
    Object.entries(fields).map(([field, value]) => ({ path: `${record}.${field}`, value })),
  );
  const { submission_id: id } = await post(
    page,
    "/api/ingestion/deliveries",
    { "X-Workbench-Sender-Key": key },
    { external_id: `browser-${stamp}`, product, broker: { name: "New Producer", email: `new.producer@${domain}` }, values },
  );

  const manager = await sessionOf(page, "Constance Achterberg");
  let version = 0;
  await expect(async () => {
    const file = await (await page.request.get(`/api/submissions/${id}`, { headers: manager })).json();
    expect(file.stage).toBe("triaged");
    version = file.version;
  }).toPass({ timeout: 60_000 });
  return { id: id as string, version };
}

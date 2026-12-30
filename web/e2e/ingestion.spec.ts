import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { assignTo, fileStage, sessionOf, signIn, topic } from "./helpers";

/*
 * Ingestion as one replaceable stage. The administrator creates a
 * sender and copies its key, shown once; an outside product delivers with it. A fresh
 * delivery in each of the five lines lands, is cleared and triaged by the listeners,
 * is reviewed and is handed off ready for rating, like a submission that came by email.
 *
 * The deliveries are written here (the browser tests run without Python): invented
 * insureds, values sent without documents, so each is marked unevidenced.
 */

const LINES = ["general_liability", "commercial_auto", "workers_compensation", "excess", "property"] as const;
type Line = (typeof LINES)[number];

/** A new sender's key, created on the Ingestion page; and a known broker's address. */
async function newKey(page: Page): Promise<{ key: string; brokerEmail: string }> {
  await signIn(page, "Rowan Castellane", { signOutFirst: true });
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Ingestion" }).click();
  const form = page.getByRole("form", { name: "Create a sender" });
  await form.getByRole("textbox", { name: "Sender" }).fill(`Browser test ${Date.now()}`);
  await form.getByRole("textbox", { name: "Product" }).fill("Browser test ingestor");
  await form.getByRole("button", { name: "Create a sender" }).click();
  const shown = page.getByRole("region", { name: "The new key" });
  await expect(shown.getByText(/it is not shown again/)).toBeVisible();
  const key = (await shown.getByLabel("Key").textContent())!.trim();
  expect(key).toMatch(/^wbk_[0-9a-f]{8}_/);
  const brokers = (await page.evaluate(async () => {
    const response = await fetch("/api/ingestion/brokers", {
      headers: { "X-Workbench-Session": localStorage.getItem("uw.session.token") ?? "" },
    });
    return response.json();
  })) as { email_domain: string | null }[];
  const domain = brokers.find((b) => b.email_domain)!.email_domain;
  return { key, brokerEmail: `new.producer@${domain}` };
}

function isoDate(daysAhead: number): string {
  const day = new Date(Date.now() + daysAhead * 86_400_000);
  return day.toISOString().slice(0, 10);
}

// Invented insureds, each unlike the others, so clearance finds no clash between them.
const NAMES: Record<Line, string> = {
  general_liability: "Tamberlane Joinery",
  commercial_auto: "Osterbrook Haulage",
  workers_compensation: "Quillmont Fabrication",
  excess: "Vantreece Holdings",
  property: "Hessle Cold Storage",
};

function delivery(line: Line, brokerEmail: string, stamp: string) {
  const street = `${(Number(stamp.slice(-5)) % 9000) + 100 + LINES.indexOf(line)} ${NAMES[line].split(" ")[0]} Way`;
  const values: { path: string; value: unknown }[] = [
    { path: "insured.legal_name", value: `${NAMES[line]} ${stamp} LLC` },
    { path: "insured.tax_id", value: `00-${stamp.slice(-6)}${LINES.indexOf(line)}` },
    { path: "insured.street", value: street },
    { path: "insured.city", value: "Columbus" },
    { path: "insured.state", value: "OH" },
    { path: "insured.postal_code", value: "43215" },
    { path: "insured.sic_code", value: "7642" },
    { path: "insured.annual_revenue", value: "2500000" },
    { path: "insured.annual_payroll", value: "800000" },
    { path: "insured.employees", value: 18 },
    { path: "submission.effective_date", value: isoDate(40) },
    { path: "submission.lines", value: [line] },
    { path: `coverage.${line}.governing_state`, value: "OH" },
  ];
  const more: Record<Line, { path: string; value: unknown }[]> = {
    general_liability: [
      { path: "coverage.general_liability.each_occurrence", value: "1000000" },
      { path: "coverage.general_liability.general_aggregate", value: "2000000" },
    ],
    commercial_auto: [
      { path: "coverage.commercial_auto.liability_limit", value: "1000000" },
      { path: "vehicles[0].vehicle_type", value: "private_passenger" },
      { path: "vehicles[0].radius", value: "local" },
      { path: "vehicles[0].count", value: 4 },
    ],
    workers_compensation: [{ path: "coverage.workers_compensation.employers_liability_limit", value: "1000000" }],
    excess: [{ path: "coverage.excess.limit", value: "5000000" }],
    property: [
      { path: "coverage.property.deductible", value: "10000" },
      { path: "buildings[0].location_number", value: 1 },
      { path: "buildings[0].building_number", value: 1 },
      { path: "buildings[0].street", value: street },
      { path: "buildings[0].city", value: "Columbus" },
      { path: "buildings[0].state", value: "OH" },
      { path: "buildings[0].postal_code", value: "43215" },
      { path: "buildings[0].construction_type", value: "masonry_non_combustible" },
      { path: "buildings[0].year_built", value: 1998 },
      { path: "buildings[0].building_value", value: "1500000" },
    ],
  };
  return {
    external_id: `browser-${line}-${stamp}`,
    product: "Browser test ingestor",
    product_version: "1.0",
    broker: { name: "New Producer", email: brokerEmail },
    values: [...values, ...more[line]],
  };
}

async function deliver(request: APIRequestContext, key: string | null, body: unknown) {
  return request.post("/api/ingestion/deliveries", {
    headers: key ? { "X-Workbench-Sender-Key": key } : {},
    data: body,
  });
}

test("a delivery with no key or a wrong key is refused", async ({ page, request }) => {
  const { key, brokerEmail } = await newKey(page);
  const body = delivery("excess", brokerEmail, `${Date.now()}`);
  expect((await deliver(request, null, body)).status()).toBe(401);
  expect((await deliver(request, `${key.slice(0, -3)}xyz`, body)).status()).toBe(401);
  const first = await deliver(request, key, body);
  expect(first.status()).toBe(201);
  // The same reference again is answered with the first result, not taken in twice.
  const again = await deliver(request, key, body);
  expect(again.status()).toBe(200);
  expect((await again.json()).id).toBe((await first.json()).id);

  // The deliveries list shows it, with its product, version and what the checks found.
  await page.reload();
  await page.getByRole("textbox", { name: /Search reference/ }).fill(body.external_id);
  const table = page.getByRole("table", { name: "Deliveries" });
  const row = table.getByRole("row").filter({ hasText: body.external_id });
  await expect(row).toContainText("Browser test ingestor 1.0");
  await expect(row).toContainText("Imported");
  await row.getByRole("button", { name: body.external_id }).click();
  const detail = page.getByRole("region", { name: `Delivery ${body.external_id}` });
  await expect(detail.getByText(/value\(s\) came without a page, cell or quote/)).toBeVisible();
});

for (const line of LINES) {
  test(`a fresh ${line.replaceAll("_", " ")} delivery reaches ready for rating`, async ({ page, request, browser }) => {
    test.setTimeout(240_000);
    const { key, brokerEmail } = await newKey(page);
    const response = await deliver(request, key, delivery(line, brokerEmail, `${Date.now()}`));
    expect(response.status()).toBe(201);
    const landed = await response.json();
    expect(landed.status).toBe("processed");

    // Cleared and triaged by the listeners, as for any submission.
    await signIn(page, "Priya Venkataraman", { signOutFirst: true });
    const url = `/submissions/${landed.submission_id}`;
    await expect(async () => {
      await page.goto(url);
      await expect(fileStage(page, "Triaged")).toBeVisible({ timeout: 3_000 });
    }).toPass({ timeout: 90_000 });

    // Seeded files all have a premises. This auto-only delivery has no property
    // data and cannot add premises, so all parts of Property exposures are unavailable.
    if (line === "commercial_auto") {
      const file = await page.request.get(`/api/submissions/${landed.submission_id}`, {
        headers: await sessionOf(page, "Priya Venkataraman"),
      });
      expect(file.ok(), await file.text()).toBeTruthy();
      expect(await file.json()).toMatchObject({ lines: [line], locations: [] });
      const nav = page.getByRole("navigation", { name: "Topics" });
      await expect(topic(page, "Property exposures")).toBeHidden();
      await nav.getByRole("button", { name: /^Unavailable/ }).click();
      await expect(topic(page, "Property exposures")).toBeDisabled();
    }

    // Its values name the product that delivered them, marked as sent without a source.
    await page.goto(`${url}/review`);
    await expect(page.getByText("No source given").first()).toBeVisible();

    // Reviewed: moved on to review, or sent on by a manager if it needs information. The
    // delivery came from an outside product, not an underwriter's email: assigned first.
    await page.goto(url);
    await assignTo(page, landed.submission_id, "Priya Venkataraman");
    await topic(page, "Triage").click();
    const decisions = page.getByRole("group", { name: "Triage decisions" });
    const move = decisions.getByRole("button", { name: "Start risk review" });
    await expect(decisions.getByRole("button", { name: /^(Start risk review|Send on to review…)$/ })).toBeVisible();
    if (await move.isVisible()) {
      await move.click();
    } else {
      const manager = await browser.newPage();
      await signIn(manager, "Constance Achterberg", { signOutFirst: true });
      await manager.goto(url);
      await topic(manager, "Triage").click();
      await manager.getByRole("button", { name: "Send on to review…" }).click();
      await manager.getByRole("textbox").last().fill("Browser test: the missing values follow");
      await manager.getByRole("button", { name: "Send on to review", exact: true }).click();
      await expect(fileStage(manager, "In review")).toBeVisible();
      await manager.close();
      await page.reload();
    }
    await expect(fileStage(page, "In review")).toBeVisible();

    // Handed off ready for rating.
    await topic(page, "Endorsements, hand-off").click();
    const panel = page.getByRole("region", { name: "Endorsements, hand-off" });
    // The recommendations follow the move to review in the background, and the hand-off
    // is refused until they have run: try again, as a person would.
    await expect(async () => {
      const done = fileStage(page, "Ready for rating");
      if (!(await done.isVisible())) {
        await panel.getByRole("button", { name: "Hand off ready for rating" }).click({ timeout: 5_000 });
      }
      await expect(done).toBeVisible({ timeout: 10_000 });
    }).toPass({ timeout: 60_000 });
    await page.goto(`${url}?topic=endorsements`);
    await expect(panel.getByText(/Handed off ready for rating by Priya/)).toBeVisible();
  });
}

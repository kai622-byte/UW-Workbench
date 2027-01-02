import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";

import { openFile, session, type Findings, type Me, type Opened, type SubmissionDetail } from "@/lib/api";
import { showNextStep } from "@/lib/knows-way";
import { NEEDS_YOU } from "@/lib/needs-you";
import { lastChange } from "@/lib/what-changed";
import { aiCheck } from "@/test/ai-check";
import { changes, marked } from "@/test/changed";
import { later, testClock } from "@/test/clock";
import { moves, nexts } from "@/test/next";
import { SubmissionPage } from "@/pages/submission";

import { byKey } from "./shared";

let installed = false;
vi.mock("@/lib/api", async (load) => ({
  ...await load<typeof import("@/lib/api")>(),
  get installed() { return installed ? "rehearsal" : undefined; },
}));

const me = { id: "u1", name: "Priya Venkataraman", organisation: { id: "o1" }, permissions: [] };
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: me }) }));

const submission: SubmissionDetail = {
  id: "s1",
  reference: "SUB-2026-00001",
  insured: {
    id: "i1",
    legal_name: "Larchmere Kitchen LLC",
    dba: null,
    tax_id: "00-1234567",
    industry_code: "722511",
    industry_description: "Full-service restaurants",
    year_established: 2009,
    street: "12 Harbor St",
    city: "Savannah",
    state: "GA",
    postal_code: "31401",
    annual_revenue: "4100000",
    annual_payroll: null,
    employees: 40,
    sic_code: "7642",
  },
  broker: { id: "b1", name: "Aldergate Risk Partners", appointed: true,
    kind: "retailer", city: "Tulsa", state: "OK" },
  producer: null,
  lines: ["general_liability"],
  effective_date: "2027-01-01",
  expiration_date: "2028-01-01",
  stage: "triaged",
  stage_label: "Triaged",
  version: 1,
  stage_entered_at: new Date(Date.now() - 3_600_000).toISOString(),
  received_at: "2026-11-10T09:00:00Z",
  assigned_underwriter: null,
  waiting_on_broker_since: "2026-11-12T09:00:00Z",
  waiting_reason: "Asked for loss runs",
  sic_code: "5812",
  is_renewal: true,
  simulated: false,
  industry_type: { key: "restaurants", name: "Restaurants", segment: "Hospitality" },
  industry_missing: null,
  score: null,
  score_state: null,
  tier: null,
  reasons: [],
  prior_carrier: null,
  originating_email: null,
  requested_coverage: {
    general_liability: {
      each_occurrence: "1000000",
      general_aggregate: "2000000",
      products_aggregate: "2000000",
      deductible: "0",
      governing_state: "GA",
    },
  },
  total_insured_value: null,
  known_insured_value: "0",
  locations: [],
  exposures: [],
  exposure_periods: [],
  underlying_policies: [],
  named_insureds: [],
  vehicles: [],
  office: null,
  retail_broker: null,
  dropped_lines: [],
  losses: [],
  vehicle_groups: [],
  loss_periods: [],
  conflicts: [{ code: "values_disagree", severity: "warning", message: "Revenue differs", fields: [] }],
  custom_values: {},
  renewal_of_submission_id: null,
  fact_counts: { proposed: 12, confirmed: 0, overridden: 0 },
  attention: [
    { code: "values_disagree", severity: "warning", message: "Revenue differs", fields: [] },
  ],
  follow_up_ready: false,
  document_count: 2,
  allowed_actions: [],
};

// The shell forgets it when the person leaves the file; these tests have none.
afterEach(() => act(() => lastChange.set(null)));

/** What the API answers for the file; a test may change it. */
let shown: SubmissionDetail;
const findings: Findings = {
  triaged: true,
  state: "scored",
  appetite_version: 1,
  rules: [],
  comments: [],
  unevaluated: [],
  notes: [],
  missing: [{ kind: "proposed_value", label: "Check SIC code", line: null, field: "insured.sic_code" }],
  documents: [{ kind: "document", label: "Application", line: null, field: null }],
  proposed_total: 12,
  needs_attention: 2,
};

// The Key figures card's answer: the API's, drawn as it comes.
const amount = (value: string | null, known = value, unknown = 0) => ({ value, known, unknown, rows: 1 });
const keyFigures = {
  as_of: "2026-11-23",
  unknown: 0,
  losses_basis: "losses as reported: undeveloped, untrended",
  submission: [
    { key: "annual_revenue", label: "annual revenue, the insured's own", unit: "money", amounts: [amount("2100000")],
      note: null, topic: "insured", unconfirmed: false, out_of_line: null },
  ],
  lines: [
    {
      line: "property", label: "Property", asked_for: [], losses:
        { key: "property.losses", label: "losses", unit: "money", amounts: [amount(null)], note: "5 years with no loss run",
          topic: "loss_runs", unconfirmed: false, out_of_line: null },
      exposure: [
        { key: "property.insured_value", label: "insured value", unit: "money", amounts: [amount(null, "2500000", 1)],
          note: "1 premises, 2 buildings", topic: "insured_values", unconfirmed: false, out_of_line: null },
      ],
    },
  ],
}; // prettier-ignore

const node = (id: string, name: string, relation: string, depth: number, under: string | null) => ({
  id, name, relation, relation_words: relation === "first_named" ? "first named insured" : relation,
  relation_note: null, operations: relation === "first_named" ? null : "hotel operations", state: "GA", tax_id: null,
  under, depth, source: { label: "schedule of named insureds p1" }, proposed: [], removed_at: null, removed_reason: null,
}); // prettier-ignore

const namedInsureds = {
  supplied: true,
  schedule_arrived: true,
  count: 3,
  first_named: "Larchmere Kitchen LLC",
  first_named_id: "n1",
  nodes: [
    node("n1", "Larchmere Kitchen LLC", "first_named", 0, null),
    node("n2", "Larchmere Savannah LLC", "subsidiary", 1, "n1"),
    node("n3", "Harbor St Holdings LLC", "affiliate", 2, "n2"),
  ],
};

/** Triage, the endorsements and the summary with nothing worked out. */
const noTriage = { lines: [], missing: [], notes: [], reasons: [], runs: [], enterable: [], premiums: [], flags: null, score: null, tier: null };
const nothingYet: Record<string, unknown> = {
  triage: noTriage,
  handoff: { lines: [], waiting: null, version_number: 1, current_version_number: 1, version_is_current: true, ran_at: null, stale: [], handed_off: null, warnings: [], outcomes: [] },
  summary: { summary: null, model_configured: false },
  agent: { submission_version: 1, agents: [], has_runs: false, not_available_steps: [] },
};

beforeEach(() => {
  shown = submission;
  installed = false;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      // A part of Property exposures stays loading: what is drawn, and when, is the test.
      if (url.pathname.includes("/property/") || url.pathname.endsWith("/exposure")) return new Promise<Response>(() => {});
      const waiting = {
        current: {
          party: "broker", party_words: "the broker", thing: "Asked for loss runs",
          due_on: null, since: "2026-11-12T09:00:00Z", set_by: null, overdue: false,
        },
        parties: [],
      };
      if (url.pathname.endsWith("/activity") && shown.stage === "declined")
        return Response.json([{ action: "submission.stage_changed", actor_type: "user", actor_name: me.name,
          occurred_at: "2026-12-28T11:23:00Z", details: { to_stage: "declined", reason: "Outside the appetite" } }]);
      const body =
        url.pathname === "/api/submissions/s1"
          ? shown
          : url.pathname.endsWith("/overview")
            ? { submission: shown, key_figures: keyFigures, findings, waiting, triage: noTriage, ai_check: aiCheck() }
            : url.pathname.endsWith("/clearance")
              ? { findings: [], earlier: [], cleared_at: null, cleared_by: null }
              : url.pathname.endsWith("/waiting-on")
              ? waiting
              : url.pathname.endsWith("/renewal")
              ? { is_renewal: true, renewal_of: null, comparison: null, largest: [], candidates: [] }
              : url.pathname.endsWith("/key-figures")
              ? keyFigures
              : url.pathname.endsWith("/named-insureds")
              ? namedInsureds
              : url.pathname.endsWith("/findings")
              ? findings
              : url.pathname.endsWith("/ai-check")
              ? aiCheck()
              : nothingYet[url.pathname.split("/").pop()!] ?? [];
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function renderFile(path = "/submissions/s1", container?: HTMLElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 15_000 } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route
            path="/submissions/:id"
            element={
              <>
                <SubmissionPage />
                <Address />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
    { container },
  );
  return client;
}

/** The address's query, for a test to read what the page wrote into it. */
function Address() {
  return <output data-testid="address" hidden>{useLocation().search}</output>;
}
const topicInAddress = () => new URLSearchParams(screen.getByTestId("address").textContent ?? "").get("topic");

const rect = (left: number, top: number, right: number, bottom: number) =>
  ({ left, top, right, bottom, width: right - left, height: bottom - top, x: left, y: top, toJSON: () => ({}) }) as DOMRect;

describe("the submission file", () => {
  it("opens on the overview with the header and its cards", async () => {
    renderFile();
    expect(await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" })).toBeInTheDocument();
    // The header's line, and the overview's waiting card.
    const waits = await screen.findAllByText(/Waiting on the broker for/);
    expect(waits[0]).toHaveTextContent("Asked for loss runs");
    expect(screen.getByRole("region", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByText("1 conflict to check across the documents")).toBeInTheDocument();
    // Property is not requested, so there is no insured-values card.
    expect(screen.queryByRole("heading", { name: "Insured values" })).not.toBeInTheDocument();
    // The Key figures card holds what was asked for and the revenue (depth contract 19, K8):
    // no Coverages requested card, no metric row, and the first named insured's card does
    // not repeat them.
    expect(await screen.findByRole("heading", { name: "Key figures" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Coverages requested" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "At a glance" })).not.toBeInTheDocument();
    const insured = (await screen.findByRole("heading", { name: "First named insured" })).closest("section")!;
    expect(insured).not.toHaveTextContent(/Revenue/);
  });

  it("says Simulated in the header of a demonstration case, and nothing on any other", async () => {
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    expect(screen.queryByText("Simulated")).not.toBeInTheDocument();
    cleanup();
    shown = { ...submission, simulated: true };
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const mark = screen.getByText("Simulated");
    expect(mark).toHaveClass("text-muted-foreground");
    expect(mark.closest("[data-mark]")).toBeNull();
  });

  const headerOf = async () =>
    (await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" })).closest("header")!;

  it("shows the requested lines after the stage, each in its tier's colour as the queue draws them", async () => {
    shown = {
      ...submission,
      lines: ["general_liability", "commercial_auto", "excess"],
      structure: 2,
      line_tiers: [
        { line: "general_liability", label: "General liability", tier: "preferred" },
        { line: "commercial_auto", label: "Commercial auto", tier: "undesirable" },
        { line: "excess", label: "Excess", tier: "none" },
      ],
    };
    renderFile();
    const header = await headerOf();
    const lines = within(header).getByRole("list", { name: "Lines" });
    expect(within(lines).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["GL", "CA", "XS"]);
    const gl = within(lines).getByRole("img", { name: "General liability: Preferred" });
    expect(gl).toHaveClass("text-tier-preferred");
    expect(gl.className).not.toMatch(/\bbg-tier-/);
    expect(gl).toHaveAttribute("data-tier", "preferred");
    expect(gl).toHaveAttribute("title", "General liability: Preferred");
    expect(within(lines).getByRole("img", { name: "Commercial auto: Undesirable" })).toHaveClass("text-tier-undesirable");
    const xs = within(lines).getByRole("img", { name: "Excess: tier unknown" });
    expect(xs).toHaveAttribute("data-tier", "none");
    expect(xs.className).not.toMatch(/\bbg-tier-/);
    expect(lines).not.toHaveTextContent(/Preferred|Undesirable|Unknown/);
    expect(lines).toHaveAttribute(
      "title",
      "General liability: Preferred, Commercial auto: Undesirable, Excess: tier unknown",
    );
    expect(within(header).getByText("Triaged").nextElementSibling).toBe(lines);
    expect(lines.nextElementSibling).toHaveTextContent("Renewal");
    expect(header).toHaveTextContent("General liability, Commercial auto, Excess · Effective");
  });

  it("shows a line with no tier yet as a plain tag of its code", async () => {
    renderFile();
    const lines = within(await headerOf()).getByRole("list", { name: "Lines" });
    expect(within(lines).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["GL"]);
    expect(lines.querySelector("[data-tier]")).toBeNull();
    expect(lines).toHaveAttribute("title", "General liability");
  });

  it("shows a requested line triage left out as a plain tag beside the tiered ones", async () => {
    shown = {
      ...submission,
      lines: ["general_liability", "excess"],
      structure: 2,
      line_tiers: [{ line: "general_liability", label: "General liability", tier: "considered" }],
    };
    renderFile();
    const lines = within(await headerOf()).getByRole("list", { name: "Lines" });
    expect(within(lines).getByRole("img", { name: "General liability: Considered" })).toHaveClass("text-tier-considered");
    const dropped = within(lines).getByRole("img", { name: "Excess" });
    expect(dropped).toHaveTextContent("XS");
    expect(dropped.querySelector("[data-tier]")).toBeNull();
  });

  it("distinguishes internal checks from missing information and keeps the same Findings count", async () => {
    shown = { ...submission, waiting_on_broker_since: null, waiting_reason: null };
    renderFile();
    const review = await screen.findByRole("region", { name: "Review items" });
    expect(review).toHaveTextContent("2 items to review");
    expect(review).toHaveTextContent("Check in the file (1)Check SIC code");
    expect(review).toHaveTextContent("Missing information (1)Application");
    expect(within(review).queryByRole("button", { name: "Review broker requests" })).not.toBeInTheDocument();
    const topics = within(screen.getByRole("navigation", { name: "Topics" }));
    expect(topics.getByRole("button", { name: /^Findings/ })).toHaveTextContent("2 items to review");
  });

  it("greys out topics with nothing in them and marks one that needs attention", async () => {
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const topics = screen.getByRole("navigation", { name: "Topics" });
    const user = userEvent.setup();
    expect(within(topics).getByRole("button", { name: /^Files/ })).toHaveTextContent("1 thing to check");
    expect(within(topics).queryByRole("button", { name: "Property exposures" })).not.toBeInTheDocument();
    expect(within(topics).queryByRole("button", { name: "Loss runs" })).not.toBeInTheDocument();
    await user.click(within(topics).getByRole("button", { name: /^More topics/ }));
    await user.click(within(topics).getByRole("button", { name: /^Unavailable/ }));
    // Premises stays open on general liability, to add the first one (depth contract
    // 4.4), so Property exposures can be chosen though Insured values needs a property line.
    expect(screen.getByRole("button", { name: "Property exposures" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Insured values" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Loss runs" })).toBeDisabled();
    // Vehicles is a part of Casualty exposures, not a topic of its own: neither has
    // anything for general liability with no row and no vehicle.
    expect(within(topics).getByRole("button", { name: "Casualty exposures" })).toBeDisabled();
    expect(within(topics).queryByRole("button", { name: "Vehicles" })).not.toBeInTheDocument();
    // In the header, among the topics and as an overview card.
    expect(screen.getAllByText("Renewal").length).toBeGreaterThan(0);
  });

  it.each([
    ["alone", [], null],
    ["beside one that counts", submission.attention, "1 thing to check"],
  ] as const)("keeps a note settled by a mark readable under Files, and counts it nowhere: %s", async (_, counts, words) => {
    const settled = "loss.xlsx: Loss run needs to be by line of business. Marked as received Dec 30, 2026 by a person. The file still does not have them.";
    shown = { ...submission, attention: [...counts, { code: "loss_run_not_by_line", severity: "error", message: settled, fields: [], settled: true }] };
    renderFile("/submissions/s1?topic=files");
    const row = (await screen.findByText(settled)).closest("li")!;
    expect(row.querySelector("[data-mark]")).toBeNull();
    expect(row).not.toHaveAttribute("data-notice");
    expect(row.className).not.toMatch(/bg-|border/);
    expect(row).toHaveClass("text-muted-foreground");
    expect([...row.parentElement!.children].map((li) => li.querySelector("[data-mark]")?.getAttribute("data-mark") ?? null))
      .toEqual([...counts.map(() => "waiting"), null]);
    const files = within(screen.getByRole("navigation", { name: "Topics" })).getByRole("button", { name: /^Files/ });
    expect(files.textContent).toBe(`FilesFiles${words ?? ""}`);
    expect(files.querySelector("[data-mark]") !== null).toBe(words !== null);
    expect(screen.queryAllByText(/things? to check/)).toHaveLength(words ? 2 : 0);
  });

  it("keeps the room of a name's chosen form only for a name that can be chosen", async () => {
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const topics = within(screen.getByRole("navigation", { name: "Topics" }));
    const room = (name: string) => topics.getByRole("button", { name }).querySelector("[data-room]");
    await userEvent.setup().click(topics.getByRole("button", { name: /^Unavailable/ }));
    // Greyed: nothing for this submission, so never chosen and never heavier.
    expect(topics.getByRole("button", { name: "Casualty exposures" })).toBeDisabled();
    expect(room("Casualty exposures")).toBeNull();
    expect(room("Coverages")).toHaveTextContent("Coverages");
    expect(room("Coverages")).toHaveAttribute("aria-hidden");
    expect(room("Coverages")).toHaveClass("invisible", "font-semibold");
  });

  it("keeps attention visible and groups the remaining topics by availability", async () => {
    const user = userEvent.setup();
    renderFile();
    const topics = within(await screen.findByRole("navigation", { name: "Topics" }));
    const keys = () => topics.getAllByRole("button").map((b) => b.dataset.topic).filter(Boolean);
    const main = ["overview", "findings", "coverages", "drafts", "files"];
    expect(keys()).toEqual(main);
    const more = topics.getByRole("button", { name: "More topics (6)" });
    await user.click(more);
    expect(keys()).toEqual([...main, "named_insureds", "property_exposures", "agent", "activity", "clearance", "renewal"]);
    await user.click(more);
    await user.click(topics.getByRole("button", { name: "Unavailable (6)" }));
    expect(keys()).toEqual([...main, "triage", "casualty_exposures", "loss_runs", "workplace_safety", "endorsements", "outcomes"]);
  });

  it.each([
    ["extracted", "Clearance"],
    ["in_review", "Endorsements, hand-off"],
    ["ready_for_rating", "Outcomes"],
    ["bound", "Outcomes"],
  ] as const)("brings the relevant topic forward at %s", async (stage, name) => {
    shown = { ...submission, stage };
    renderFile("/submissions/s1?topic=coverages");
    const topics = within(await screen.findByRole("navigation", { name: "Topics" }));
    expect(topics.getByRole("button", { name })).toBeEnabled();
    expect(topics.getByRole("button", { name: /^More topics/ })).toHaveAttribute("aria-expanded", "false");
  });

  it("keeps the selected topic visible after Escape and restores keyboard focus", async () => {
    const user = userEvent.setup();
    renderFile();
    const topics = within(await screen.findByRole("navigation", { name: "Topics" }));
    const more = topics.getByRole("button", { name: /^More topics/ });
    more.focus();
    await user.keyboard("{Enter}{Tab}{Enter}");
    expect(topicInAddress()).toBe("named_insureds");
    await user.keyboard("{Escape}");
    expect(more).toHaveFocus();
    expect(more).toHaveAttribute("aria-expanded", "false");
    expect(topics.getByRole("button", { name: "Named insureds" })).toHaveAttribute("aria-current", "location");
    expect(topics.queryByRole("button", { name: "Activity" })).not.toBeInTheDocument();
  });

  it("opens a topic and keeps it in the address", async () => {
    const user = userEvent.setup();
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    await user.click(screen.getByRole("button", { name: /^More topics/ }));
    await user.click(screen.getByRole("button", { name: "Named insureds" }));
    const region = screen.getByRole("region", { name: "Named insureds" });
    expect(region).toHaveTextContent("00-1234567");
    expect(region).toHaveTextContent("Annual payrollunknown");
    expect(region).toHaveTextContent("Industry typeRestaurants · Hospitality");
    expect(region).toHaveTextContent("SIC code7642");
  });

  describe("one topic at a time", () => {
    const drawn = () => [...document.querySelectorAll("section[id^='topic-']")];
    const visible = () => drawn().filter((section) => !section.hasAttribute("hidden"));

    it("shows the overview alone at first and draws no other topic", async () => {
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      expect(drawn()).toHaveLength(1);
      expect(visible()[0]).toBe(screen.getByRole("region", { name: "Overview" }));
      expect(visible()[0]).toHaveAttribute("data-reading");
    });

    it("shows the chosen topic's part alone, on the reading fill, and names it in the address", async () => {
      const user = userEvent.setup();
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      const topics = within(screen.getByRole("navigation", { name: "Topics" }));
      await user.click(screen.getByRole("button", { name: /^More topics/ }));
      await user.click(topics.getByRole("button", { name: "Named insureds" }));
      const insured = screen.getByRole("region", { name: "Named insureds" });
      expect(visible()).toEqual([insured]);
      expect(screen.queryByRole("region", { name: "Overview" })).not.toBeInTheDocument();
      expect(insured).toHaveAttribute("data-reading");
      expect(insured).toHaveClass("-m-3", "p-3", "bg-reading");
      expect(topics.getByRole("button", { name: "Named insureds" })).toHaveAttribute("aria-current", "location");
      expect(topics.getByRole("button", { name: "Named insureds" })).toHaveClass("bg-reading");
      expect(topicInAddress()).toBe("named_insureds");

      await user.click(topics.getByRole("button", { name: "Coverages" }));
      const coverages = screen.getByRole("region", { name: "Coverages" });
      expect(visible()).toEqual([coverages]);
      expect(insured).toHaveAttribute("hidden");
      expect(insured).not.toHaveAttribute("data-reading");
      expect(topics.getByRole("button", { name: "Named insureds" })).not.toHaveClass("bg-reading");
      expect(topicInAddress()).toBe("coverages");

      // The overview is not named in the address: it is what a file opens on.
      await user.click(topics.getByRole("button", { name: "Overview" }));
      expect(visible()).toEqual([screen.getByRole("region", { name: "Overview" })]);
      expect(topicInAddress()).toBeNull();
    });

    it("opens the topic the address names, alone", async () => {
      renderFile("/submissions/s1?topic=coverages");
      const region = await screen.findByRole("region", { name: "Coverages" });
      expect(region).toHaveTextContent("$1M each occurrence");
      expect(region).toHaveTextContent("General liability · governing state GA");
      expect(drawn()).toEqual([region]);
    });

    it.each([
      ["a topic the file does not have", "nonsense"],
      ["a topic with nothing for this submission", "casualty_exposures"],
      ["a part with nothing for this submission", "vehicles"],
    ])("shows the overview for %s", async (_, key) => {
      renderFile(`/submissions/s1?topic=${key}`);
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      expect(visible()).toEqual([screen.getByRole("region", { name: "Overview" })]);
    });

    it("keeps a topic drawn, with what was typed in it, after going to another and back", async () => {
      const user = userEvent.setup();
      shown = {
        ...submission,
        allowed_actions: [
          { name: "add_note", label: "Add note", needs_person: true, allowed: true, reason: null, role_allows: true },
        ],
      };
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      const topics = within(screen.getByRole("navigation", { name: "Topics" }));
      await user.click(screen.getByRole("button", { name: /^More topics/ }));
      await user.click(topics.getByRole("button", { name: "Activity" }));
      await user.type(await screen.findByRole("textbox", { name: "Note" }), "Called the broker");
      const activity = screen.getByRole("region", { name: "Activity" });

      await user.click(topics.getByRole("button", { name: "Coverages" }));
      expect(activity).toHaveAttribute("hidden");
      await user.click(topics.getByRole("button", { name: "Activity" }));
      expect(screen.getByRole("region", { name: "Activity" })).toBe(activity);
      expect(screen.getByRole("textbox", { name: "Note" })).toHaveValue("Called the broker");
    });

    it("refreshes previously cached key figures after opening a link to a different topic", async () => {
      const user = userEvent.setup();
      const client = renderFile("/submissions/s1?topic=coverages");
      client.setQueryData(["key-figures", "s1"], { ...keyFigures, losses_basis: "Old figures" });
      const topics = within(await screen.findByRole("navigation", { name: "Topics" }));
      await user.click(topics.getByRole("button", { name: "Overview" }));
      await screen.findByText(keyFigures.losses_basis);
      expect(screen.queryByText("Old figures")).not.toBeInTheDocument();
    });

    it("fetches nothing for a topic never chosen, except what the list needs to say it needs a person", async () => {
      const user = userEvent.setup();
      const asked = () => vi.mocked(fetch).mock.calls.map(([input]) => new URL(String(input), "http://localhost").pathname);
      renderFile();
      await screen.findByRole("heading", { name: "Key figures" });
      expect(asked()).not.toContain("/api/submissions/s1/activity");
      expect(asked()).toContain("/api/submissions/s1/overview");
      for (const path of ["", "/key-figures", "/findings", "/triage", "/ai-check", "/waiting-on", "/renewal", "/property/grades"]) {
        expect(asked()).not.toContain(`/api/submissions/s1${path}`);
      }
      await user.click(screen.getByRole("button", { name: /^More topics/ }));
      await user.click(within(screen.getByRole("navigation", { name: "Topics" })).getByRole("button", { name: "Activity" }));
      await waitFor(() => expect(asked()).toContain("/api/submissions/s1/activity"));
    });
  });

  it.each([["cleared", false], ["in_review", true]])("reads the AI check of a file from triage on: %s", async (stage, read) => {
    shown = { ...submission, stage } as SubmissionDetail;
    renderFile("/submissions/s1?topic=activity");
    await screen.findByRole("navigation", { name: "Topics" });
    expect(vi.mocked(fetch).mock.calls.some(([input]) => String(input).endsWith("/ai-check"))).toBe(read);
  });

  it("joins the current topic's name to its band only while the band lies straight beside it", async () => {
    const user = userEvent.setup();
    let bandBottom = 900;
    const rects = vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
      if (this.matches("nav[aria-label='Topics']")) return rect(0, 0, 212, 800);
      if (this.matches("nav[aria-label='Topics'] [aria-current]")) return rect(0, 200, 212, 236);
      if (this.matches("section[data-reading]")) return rect(212, 100, 1000, bandBottom);
      return rect(0, 0, 0, 0);
    });
    try {
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      const topics = within(screen.getByRole("navigation", { name: "Topics" }));
      await user.click(topics.getByRole("button", { name: "Coverages" }));
      const coverages = topics.getByRole("button", { name: "Coverages" });
      await waitFor(() => expect(coverages).toHaveAttribute("data-joined"));
      expect(coverages).toHaveClass("md:rounded-r-none", "md:mr-0");
      expect(topics.getByRole("button", { name: "Overview" })).not.toHaveAttribute("data-joined");

      bandBottom = 220;
      window.dispatchEvent(new Event("scroll"));
      await waitFor(() => expect(coverages).not.toHaveAttribute("data-joined"));
      expect(coverages).not.toHaveClass("md:rounded-r-none");
      expect(coverages).toHaveClass("md:mr-3");
    } finally {
      rects.mockRestore();
    }
  });

  it("joins nothing where nothing has a size", async () => {
    const user = userEvent.setup();
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const topics = within(screen.getByRole("navigation", { name: "Topics" }));
    await user.click(topics.getByRole("button", { name: "Coverages" }));
    expect(topics.getByRole("button", { name: "Coverages" })).toHaveAttribute("aria-current", "location");
    expect(document.querySelectorAll("[data-joined]")).toHaveLength(0);
  });

  describe("the room above a topic's part, so its boxes sit beside its name", () => {
    // jsdom lays nothing out, and the page stays at its top: the topics' row starts at 200,
    // so the band's top is 188 with no room added, and the window is 768px (jsdom's own).
    // The boxes fit when the band is at most 768 - 188 - 12 = 568px tall.
    let name = { top: 400, bottom: 436 };
    let band = 300;
    let list = { left: 0, top: 200, right: 200, bottom: 768 };
    let row = { left: 212, top: 200 };
    let rects: { mockRestore: () => void } | null = null;

    function layOut(topic = "coverages") {
      rects = vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
        if (this.matches("nav[aria-label='Topics']")) return rect(list.left, list.top, list.right, list.bottom);
        if (this.matches(`nav[aria-label='Topics'] [data-topic='${topic}']`)) return rect(0, name.top, 200, name.bottom);
        if (this.id === `topic-${topic}`) return rect(row.left - 12, 0, 1000, band);
        if (this.tagName === "DIV" && this.querySelector(":scope > section[id^='topic-']")) {
          return rect(row.left, row.top, 1000, row.top + band);
        }
        return rect(0, 0, 0, 0);
      });
    }
    beforeEach(() => {
      name = { top: 400, bottom: 436 };
      band = 300;
      list = { left: 0, top: 200, right: 200, bottom: 768 };
      row = { left: 212, top: 200 };
    });
    afterEach(() => {
      rects?.mockRestore();
      rects = null;
    });

    async function roomAboveCoverages() {
      const user = userEvent.setup();
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      await user.click(within(screen.getByRole("navigation", { name: "Topics" })).getByRole("button", { name: "Coverages" }));
      const wrapper = screen.getByRole("region", { name: "Coverages" }).parentElement!;
      // Worked out once the topic is drawn: wait for the layout effect's answer to settle.
      await new Promise((done) => requestAnimationFrame(done));
      return wrapper.style.paddingTop;
    }

    it("puts the middle of boxes that fit level with the name", async () => {
      layOut();
      // The name's centre is 418, so the band's top goes to 418 - 150 = 268: 80px of room.
      expect(await roomAboveCoverages()).toBe("80px");
    });

    it("adds no room where centring would put the first box above where it starts", async () => {
      layOut();
      name = { top: 200, bottom: 236 };
      // Centred, the band's top would be at 68, above its own top of 188.
      expect(await roomAboveCoverages()).toBe("");
    });

    it("keeps the last box on the screen where centring would put it below", async () => {
      layOut();
      name = { top: 700, bottom: 736 };
      // Centred, the band's top would be at 568; its foot is held 12px above the window's:
      // 768 - 12 - 300 - 188 = 268.
      expect(await roomAboveCoverages()).toBe("268px");
    });

    it("adds no room where the boxes are too tall to fit", async () => {
      layOut();
      name = { top: 700, bottom: 736 };
      band = 569;
      expect(await roomAboveCoverages()).toBe("");
    });

    it("adds no room where the list is above the topics, not beside them", async () => {
      layOut();
      list = { left: 0, top: 200, right: 1000, bottom: 800 };
      row = { left: 0, top: 820 };
      name = { top: 400, bottom: 436 };
      expect(await roomAboveCoverages()).toBe("");
    });

    it("adds no room where the name is out of the list's view", async () => {
      layOut();
      list = { left: 0, top: 200, right: 200, bottom: 600 };
      name = { top: 700, bottom: 736 };
      expect(await roomAboveCoverages()).toBe("");
    });

    it("adds no room where the address names a place inside the topic", async () => {
      layOut();
      renderFile("/submissions/s1?topic=coverages#limits");
      const wrapper = (await screen.findByRole("region", { name: "Coverages" })).parentElement!;
      await new Promise((done) => requestAnimationFrame(done));
      expect(wrapper.style.paddingTop).toBe("");
    });

    // The pages on the file's way open at their top, wherever their name stands in the list.
    it.each(["overview", "triage", "endorsements", "outcomes"])("adds no room above %s", async (topic) => {
      shown = { ...submission, stage: "ready_for_rating", score_state: "scored" } as SubmissionDetail;
      layOut(topic);
      renderFile(`/submissions/s1?topic=${topic}`);
      await screen.findByRole("heading", { level: 1 });
      await new Promise((done) => requestAnimationFrame(done));
      expect(document.getElementById(`topic-${topic}`)!.parentElement!.style.paddingTop).toMatch(/^(0px)?$/);
    });

    it("adds no room where nothing has a size", async () => {
      expect(await roomAboveCoverages()).toBe("");
    });

    it("measures the room for another part before it is painted", async () => {
      const user = userEvent.setup();
      shown = { ...submission, lines: ["property"] };
      // The band is 300px with Premises chosen, 100px with Construction and protection.
      const height = () => (document.querySelector("#part-construction:not([hidden])") ? 100 : 300);
      rects = vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
        if (this.matches("nav[aria-label='Topics']")) return rect(0, 200, 200, 768);
        if (this.matches("nav[aria-label='Topics'] [data-topic='property_exposures']")) return rect(0, 400, 200, 436);
        if (this.id === "topic-property_exposures") return rect(200, 0, 1000, height());
        if (this.tagName === "DIV" && this.querySelector(":scope > section[id^='topic-']")) {
          return rect(212, 200, 1000, 200 + height());
        }
        return rect(0, 0, 0, 0);
      });
      renderFile("/submissions/s1?topic=premises");
      const wrapper = (await screen.findByRole("region", { name: "Property exposures" })).parentElement!;
      // The name's centre is 418: a 300px band's top goes to 268, 80px of room.
      await waitFor(() => expect(wrapper.style.paddingTop).toBe("80px"));
      await user.click(within(screen.getByRole("tablist", { name: "Property exposures" })).getByRole("tab", { name: "Construction and protection" }));
      // A 100px band's top goes to 368, 180px of room, in the same commit as the part.
      expect(wrapper.style.paddingTop).toBe("180px");
    });
  });
});

describe("named insureds", () => {
  it("holds the first named insured, the organisations under it, and the insured's other submissions", async () => {
    renderFile("/submissions/s1?topic=named_insureds");
    const region = await screen.findByRole("region", { name: "Named insureds" });
    await waitFor(() =>
      expect(within(region).getAllByRole("heading").map((h) => h.textContent)).toEqual([
        "First named insured",
        "Other named insureds",
        "Other submissions of this insured",
      ]),
    );
    expect(region).toHaveTextContent("2 organisations under Larchmere Kitchen LLC");
  });

  it("does not list the first named insured among the others, and starts those under it at the left", async () => {
    renderFile("/submissions/s1?topic=named_insureds");
    const table = await screen.findByRole("table", { name: "Other named insureds" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((row) => row.querySelector("td")!.textContent)).toEqual([
      "Larchmere Savannah LLC",
      "└Harbor St Holdings LLC",
    ]);
    expect(within(table).queryByText("first named insured")).not.toBeInTheDocument();
  });

  it("lists a second organisation marked first named under the first, and counts it", async () => {
    const twice = {
      ...namedInsureds,
      count: 4,
      nodes: [
        namedInsureds.nodes[0],
        node("n4", "Larchmere Kitchen Holdings LLC", "first_named", 1, "n1"),
        ...namedInsureds.nodes.slice(1),
      ],
    };
    const answer = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      String(input).endsWith("/named-insureds") ? new Response(JSON.stringify(twice)) : answer(input, init),
    );
    renderFile("/submissions/s1?topic=named_insureds");
    const table = await screen.findByRole("table", { name: "Other named insureds" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((row) => row.querySelector("td")!.textContent)).toEqual([
      "Larchmere Kitchen Holdings LLC",
      "Larchmere Savannah LLC",
      "└Harbor St Holdings LLC",
    ]);
    expect(rows[0]).toHaveTextContent("first named insured");
    expect(screen.getByRole("region", { name: "Named insureds" })).toHaveTextContent(
      "3 organisations under Larchmere Kitchen LLC",
    );
    // The API removes no row marked first named: it takes no box.
    shown = { ...submission, allowed_actions: [
      { name: "remove_row", label: "Remove row", needs_person: true, allowed: true, reason: null, role_allows: true },
    ] as unknown as SubmissionDetail["allowed_actions"] }; // prettier-ignore
    cleanup();
    renderFile("/submissions/s1?topic=named_insureds");
    const again = await screen.findByRole("table", { name: "Other named insureds" });
    await userEvent.setup().click(screen.getByRole("button", { name: "Remove rows" }));
    const boxes = within(again)
      .getAllByRole("row")
      .slice(1)
      .map((row) => within(row).queryByRole("checkbox") !== null);
    expect(boxes).toEqual([false, true, true]);
  });

  function answerNamedInsureds(view: object) {
    const answer = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      String(input).endsWith("/named-insureds") ? new Response(JSON.stringify(view)) : answer(input, init),
    );
  }
  const firstCard = async () =>
    (await screen.findByRole("heading", { name: "First named insured" })).closest("section")!;

  it("shows how the list names the first named insured, with its source, on the first card", async () => {
    renderFile("/submissions/s1?topic=named_insureds");
    const card = await firstCard();
    const field = (await within(card).findByText("Named on the list as")).parentElement!;
    expect(field).toHaveTextContent("Larchmere Kitchen LLC");
    expect(field).toHaveTextContent("schedule of named insureds p1 · GA");
    expect(within(field).queryByTitle(/From AI/)).toBeNull();
  });

  it("shows both names where the list names the first named insured otherwise, marked when unconfirmed", async () => {
    const other = { ...namedInsureds.nodes[0]!, name: "Larchmere Kitchen Co.", proposed: ["name"] };
    answerNamedInsureds({ ...namedInsureds, first_named: other.name, nodes: [other, ...namedInsureds.nodes.slice(1)] });
    renderFile("/submissions/s1?topic=named_insureds");
    const card = await firstCard();
    const field = (await within(card).findByText("Named on the list as")).parentElement!;
    expect(card).toHaveTextContent("Legal nameLarchmere Kitchen LLC");
    expect(field).toHaveTextContent("Larchmere Kitchen Co.");
    expect(within(field).getAllByTitle(/From AI/)).toHaveLength(1);
  });

  it("draws no list name on the first card where the list holds no first named insured", async () => {
    answerNamedInsureds({ ...namedInsureds, first_named: null, first_named_id: null, nodes: namedInsureds.nodes.slice(1) });
    renderFile("/submissions/s1?topic=named_insureds");
    await screen.findByRole("table", { name: "Other named insureds" });
    expect(within(await firstCard()).queryByText("Named on the list as")).not.toBeInTheDocument();
  });

  it("says so when no other named insured is held", async () => {
    const only = { ...namedInsureds, supplied: false, count: 1, nodes: [namedInsureds.nodes[0]] };
    const answer = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      String(input).endsWith("/named-insureds") ? new Response(JSON.stringify(only)) : answer(input, init),
    );
    renderFile("/submissions/s1?topic=named_insureds");
    const region = await screen.findByRole("region", { name: "Named insureds" });
    expect(await within(region).findByText("No other named insured is held.")).toBeInTheDocument();
    expect(region).toHaveTextContent("not supplied");
  });

  it("opens from an address that names the old Insured topic", async () => {
    renderFile("/submissions/s1?topic=insured");
    expect(await screen.findByRole("region", { name: "Named insureds" })).not.toHaveAttribute("hidden");
    const topics = within(screen.getByRole("navigation", { name: "Topics" }));
    expect(topics.getByRole("button", { name: "Named insureds" })).toHaveAttribute("aria-current", "location");
    expect(topics.queryByRole("button", { name: "Insured" })).not.toBeInTheDocument();
  });
});

describe("property exposures, one part at a time", () => {
  const property: SubmissionDetail = { ...submission, lines: ["property"] };
  const tab = (name: string) =>
    within(screen.getByRole("tablist", { name: "Property exposures" })).getByRole("tab", { name });

  it("chooses the tab of the part the address names, under one name in the list", async () => {
    shown = property;
    renderFile("/submissions/s1?topic=insured_values");
    const section = await screen.findByRole("region", { name: "Property exposures" });
    expect(section).not.toHaveAttribute("hidden");
    expect(section).toHaveAttribute("id", "topic-property_exposures");
    const topics = within(screen.getByRole("navigation", { name: "Topics" }));
    expect(topics.getByRole("button", { name: "Property exposures" })).toHaveAttribute("aria-current", "location");
    expect(tab("Insured values")).toHaveAttribute("aria-selected", "true");
    expect(tab("Insured values")).toHaveClass("bg-accent", "font-semibold", "text-foreground");
    expect(tab("Premises")).toHaveAttribute("aria-selected", "false");
    expect(tab("Premises")).toHaveClass("text-body");
    const panel = screen.getByRole("tabpanel", { name: "Insured values" });
    expect(panel).not.toHaveAttribute("hidden");
    expect(panel).toHaveTextContent("Loading the insured values");
    // Never chosen, so not drawn.
    expect(screen.queryByRole("tabpanel", { name: "Premises", hidden: true })).not.toBeInTheDocument();
  });

  it("opens the first part with something for this submission from the topic's own name", async () => {
    shown = property;
    renderFile("/submissions/s1?topic=property_exposures");
    await screen.findByRole("region", { name: "Property exposures" });
    expect(tab("Premises")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel", { name: "Premises" })).toBeInTheDocument();
  });

  it("greys a part with nothing for this submission, which cannot be chosen", async () => {
    renderFile("/submissions/s1?topic=property_exposures");
    await screen.findByRole("region", { name: "Property exposures" });
    for (const name of ["Insured values", "Construction and protection", "Hazard and crime grades"]) {
      expect(tab(name)).toBeDisabled();
      expect(tab(name)).toHaveAttribute("title", "Nothing here for this submission");
      expect(tab(name).querySelector("[data-room]")).toBeNull();
    }
    expect(tab("Premises")).toBeEnabled();
    expect(tab("Premises")).toHaveAttribute("aria-selected", "true");
  });

  it("writes the part chosen into the address, and keeps a part drawn after leaving it", async () => {
    const user = userEvent.setup();
    shown = property;
    renderFile("/submissions/s1?topic=insured_values");
    await screen.findByRole("region", { name: "Property exposures" });
    const values = screen.getByRole("tabpanel", { name: "Insured values" });
    await user.click(tab("Construction and protection"));
    expect(topicInAddress()).toBe("construction");
    expect(values).toHaveAttribute("hidden");
    expect(screen.getByRole("tabpanel", { name: "Construction and protection" })).not.toHaveAttribute("hidden");
    await user.click(tab("Insured values"));
    expect(screen.getByRole("tabpanel", { name: "Insured values" })).toBe(values);
    expect(values).not.toHaveAttribute("hidden");
  });

  it("moves between the parts that can be chosen with the arrow keys", async () => {
    const user = userEvent.setup();
    shown = property;
    renderFile("/submissions/s1?topic=premises");
    await screen.findByRole("region", { name: "Property exposures" });
    tab("Premises").focus();
    await user.keyboard("{ArrowRight}");
    expect(topicInAddress()).toBe("insured_values");
    expect(tab("Insured values")).toHaveFocus();
    // The grades need a premises: greyed, so passed over.
    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(topicInAddress()).toBe("premises");
    await user.keyboard("{End}");
    expect(topicInAddress()).toBe("construction");
  });

  it("fetches nothing for a part never chosen", async () => {
    const user = userEvent.setup();
    shown = property;
    const asked = () => vi.mocked(fetch).mock.calls.map(([input]) => new URL(String(input), "http://localhost").pathname);
    renderFile("/submissions/s1?topic=premises");
    await screen.findByRole("region", { name: "Property exposures" });
    expect(asked()).not.toContain("/api/submissions/s1/property/construction");
    await user.click(tab("Construction and protection"));
    await waitFor(() => expect(asked()).toContain("/api/submissions/s1/property/construction"));
  });
});

describe("casualty exposures, one part at a time", () => {
  const group = (id: string, vehicle_type: string, count: number) => ({
    id, vehicle_type, truck_size: null, radius: "local", count, unit: null, business_use: null,
    garaging_state: null, total_value: null, removed_at: null, removed_reason: null,
  }); // prettier-ignore
  const auto: SubmissionDetail = {
    ...submission,
    lines: ["general_liability", "commercial_auto"],
    vehicle_groups: [group("g1", "private_passenger", 7), group("g2", "special", 9)],
  };
  const tab = (name: string) =>
    within(screen.getByRole("tablist", { name: "Casualty exposures" })).getByRole("tab", { name });

  it("chooses Vehicles from the address that named the old Vehicles topic, under one name in the list", async () => {
    shown = auto;
    renderFile("/submissions/s1?topic=vehicles");
    const section = await screen.findByRole("region", { name: "Casualty exposures" });
    expect(section).not.toHaveAttribute("hidden");
    expect(section).toHaveAttribute("id", "topic-casualty_exposures");
    const topics = within(screen.getByRole("navigation", { name: "Topics" }));
    expect(topics.getByRole("button", { name: "Casualty exposures" })).toHaveAttribute("aria-current", "location");
    expect(topics.queryByRole("button", { name: "Vehicles" })).not.toBeInTheDocument();
    expect(tab("Vehicles")).toHaveAttribute("aria-selected", "true");
    expect(tab("Exposure by line")).toHaveAttribute("aria-selected", "false");
    const panel = screen.getByRole("tabpanel", { name: "Vehicles" });
    expect(panel).toHaveTextContent("16 vehicles in 2 groups");
    expect(panel).toHaveTextContent("Private passenger");
    expect(panel).toHaveTextContent("Special types");
  });

  it.each(["liability_classes", "casualty_exposures"])("opens Exposure by line from ?topic=%s", async (key) => {
    shown = { ...auto, exposures: [{ id: "e1" }] } as unknown as SubmissionDetail;
    renderFile(`/submissions/s1?topic=${key}`);
    await screen.findByRole("region", { name: "Casualty exposures" });
    expect(tab("Exposure by line")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel", { name: "Exposure by line" })).toHaveTextContent("Loading the exposure");
  });

  it("writes the part chosen into the address", async () => {
    const user = userEvent.setup();
    shown = auto;
    renderFile("/submissions/s1?topic=casualty_exposures");
    await screen.findByRole("region", { name: "Casualty exposures" });
    await user.click(tab("Vehicles"));
    expect(topicInAddress()).toBe("vehicles");
    await user.click(tab("Exposure by line"));
    expect(topicInAddress()).toBe("liability_classes");
  });

  it("greys Vehicles where neither commercial auto nor a vehicle group is held", async () => {
    shown = { ...submission, exposures: [{ id: "e1" }] } as unknown as SubmissionDetail;
    renderFile("/submissions/s1?topic=casualty_exposures");
    await screen.findByRole("region", { name: "Casualty exposures" });
    expect(tab("Exposure by line")).toHaveAttribute("aria-selected", "true");
    expect(tab("Vehicles")).toBeDisabled();
    expect(tab("Vehicles")).toHaveAttribute("title", "Nothing here for this submission");
  });
});

describe("opening the file", () => {
  it("records the opening once, even when React mounts the page twice, and holds the version", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { unmount } = render(
      <StrictMode>
        <QueryClientProvider client={client}>
          <MemoryRouter initialEntries={["/submissions/s1"]}>
            <Routes>
              <Route path="/submissions/:id" element={<SubmissionPage />} />
            </Routes>
          </MemoryRouter>
        </QueryClientProvider>
      </StrictMode>,
    );
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const calls = vi.mocked(fetch).mock.calls.filter(
      ([input, init]) => String(input) === "/api/submissions/s1/opened" && init?.method === "POST",
    );
    expect(calls).toHaveLength(1);
    expect(openFile.current).toEqual({ id: "s1", version: 1 });
    unmount();
    expect(openFile.current).toBeNull();
  });

  // On a file still arriving the overview has no card "Next step" to hold the row.
  it.each(["received", "extracted", "cleared", "triaged", "in_review", "ready_for_rating"])("says once that the broker replied, on a file that is %s", async (stage) => {
    shown = { ...submission, stage } as SubmissionDetail;
    const others = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) => String(input).endsWith("/opened")
      ? Response.json({ replied: true, documents: 2, emails: 0, email_documents: 0, changed: [] }) : others(input, init));
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    // The way to them stands once: in the row only where the file has no box with a step.
    const arriving = ["received", "extracted", "cleared"].includes(stage);
    await waitFor(() => expect(changes()).toEqual(["The broker replied. 2 documents arrived." + (arriving ? " Open the documents" : "")]));
    act(() => lastChange.set(null));
    expect(changes()).toEqual([]);
  });

  it("says at the lower edge of another topic what came back, and moves the page nowhere", async () => {
    const others = vi.mocked(fetch).getMockImplementation()!;
    const changed = [{ field: "sic_code", subject_id: "i1", label: "SIC code", was: "5812", now: "1711", by: "Constance Achterberg" }];
    vi.mocked(fetch).mockImplementation(async (input, init) => String(input).endsWith("/opened")
      ? Response.json({ replied: false, documents: null, emails: 1, email_documents: 2, changed }) : others(input, init));
    const scrolls = vi.spyOn(Element.prototype, "scrollIntoView").mockImplementation(() => {});
    const bar = document.body.appendChild(document.createElement("div"));
    bar.id = "next-bar";
    try {
      renderFile("/submissions/s1?topic=named_insureds");
      await waitFor(() => expect(bar).toHaveTextContent(
        "SIC code: 5812, now 1711, changed by Constance Achterberg after the hand-off. An email arrived with 2 documents.See what changedClose",
      ));
      expect(changes()).toEqual([]);
      await userEvent.click(within(bar).getByRole("link", { name: "See what changed" }));
      await waitFor(() => expect(changes()).toEqual([
        "SIC code: ~~5812~~ **1711**, changed by Constance Achterberg after the hand-off. An email arrived with 2 documents.",
      ]));
      expect(bar).toBeEmptyDOMElement();
      expect(screen.getByRole("heading", { name: "What changed" })).not.toHaveFocus();
      expect(scrolls).not.toHaveBeenCalled();
    } finally {
      cleanup();
      bar.remove();
      scrolls.mockRestore();
      act(() => lastChange.set(null));
    }
  });
});

describe("news that comes in while the file is in front", () => {
  const nothing: Opened = { replied: false, documents: null, emails: 0, email_documents: 0, changed: [] };
  let news: Opened, main: HTMLElement, bar: HTMLElement, layout: (() => void)[], scrolled: Element[];
  beforeEach(() => {
    news = nothing;
    [layout, scrolled] = [[], []];
    shown = { ...submission, stage: "in_review", stage_label: "In review" };
    main = document.body.appendChild(document.createElement("main"));
    bar = document.body.appendChild(document.createElement("div"));
    bar.id = "next-bar";
    const others = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) => String(input).endsWith("/opened") ? Response.json(news) : others(input, init));
    vi.spyOn(Element.prototype, "scrollIntoView").mockImplementation(function (this: Element) {
      scrolled.push(this);
      place(IN_WINDOW);
    });
    vi.stubGlobal("ResizeObserver", class {
      constructor(private report: () => void) { layout.push(report); }
      observe() {}
      disconnect() { layout = layout.filter((report) => report !== this.report); }
    });
  });
  afterEach(() => {
    cleanup();
    main.remove();
    bar.remove();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  /** jsdom lays nothing out. The header reaches down to 200, the window to 768. */
  function place(row: [number, number], bar = 768) {
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
      if (this.tagName === "HEADER") return rect(0, 0, 1000, 200);
      if (this.id === "next-bar") return rect(0, bar, 1000, 768);
      return this.matches("[data-changed]") ? rect(0, row[0], 1000, row[1]) : rect(0, 0, 0, 0);
    });
  }
  const IN_WINDOW: [number, number] = [300, 340];
  async function open(search = "") {
    const client = renderFile("/submissions/s1" + search, main);
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    return async (what: Partial<Opened>) => {
      news = { ...nothing, ...what };
      await act(async () => {
        client.setQueryData([...NEEDS_YOU, me.id], { on: true, files: [{ id: "s1", new: true, at: "10:00" }] });
        await new Promise((answered) => setTimeout(answered, 20));
      });
      expect(lastChange.get()?.bar).toBeTruthy();
    };
  }
  /** The header or the bar has another height now. */
  const grows = () => act(() => layout.forEach((changed) => changed()));
  const later = () => vi.spyOn(Date, "now").mockReturnValue(Date.now() + 1_500);
  const scroll = () => act(() => void fireEvent.scroll(window));
  const REPLY = { replied: true, documents: 1 };

  describe.each<[string, Partial<Opened>, string]>([
    ["the broker's answer", REPLY, "The broker replied. 1 document arrived."],
    ["an email", { emails: 1 }, "An email arrived. It has no document for this file."],
    ["a value a colleague changed", { changed: [{ field: "sic_code", subject_id: "i1", label: "SIC code", was: "5812", now: "1711", by: "Constance Achterberg" }] },
      "SIC code: 5812, now 1711, changed by Constance Achterberg after the hand-off."],
  ])("%s", (_, what, words) => {
    it.each<[string, string, [number, number], number]>([
      ["on the topic AI check", "?topic=agent", IN_WINDOW, 768],
      ["on another topic", "?topic=named_insureds", IN_WINDOW, 768],
      ["on the overview, scrolled down", "", [-474, -430], 768],
      ["on the overview, under the header", "", [180, 220], 768],
      ["on a phone, behind the bar with Next", "", [700, 740], 690],
    ])("is said at the lower edge where its row is not in the window: %s", async (_, search, row, edge) => {
      place(row, edge);
      const arrives = await open(search);
      expect(bar).toBeEmptyDOMElement();
      await arrives(what);
      expect(bar).toHaveTextContent(words + "See what changedClose");
    });
  });

  it("is said there on a file that is still arriving too, and asks for no AI check of it", async () => {
    shown = { ...submission, stage: "extracted" };
    await (await open("?topic=named_insureds"))(REPLY);
    expect(bar).toHaveTextContent("The broker replied. 1 document arrived.");
    expect(vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith("/ai-check"))).toEqual([]);
  });

  it("is said on another topic also where the overview was open before", async () => {
    place(IN_WINDOW);
    const arrives = await open();
    await userEvent.click(within(screen.getByRole("navigation", { name: "Topics" })).getByRole("button", { name: /^Coverages/ }));
    await arrives(REPLY);
    expect(bar).toHaveTextContent("The broker replied. 1 document arrived.");
  });

  it("is not said twice: where the row is in the window there is no line, also not after a scroll", async () => {
    place(IN_WINDOW);
    const arrives = await open();
    // Not even for a moment.
    const flash = vi.fn();
    new MutationObserver(flash).observe(bar, { childList: true });
    await arrives(REPLY);
    expect(changes()).toEqual(["The broker replied. 1 document arrived."]);
    expect(flash).not.toHaveBeenCalled();
    later();
    place([-474, -430]);
    scroll();
    expect(bar).toBeEmptyDOMElement();
  });

  it("goes from the lower edge once the row has come into the window, and does not come back", async () => {
    place([-474, -430]);
    await (await open())(REPLY);
    expect(bar).not.toBeEmptyDOMElement();
    place(IN_WINDOW);
    scroll();
    expect(bar).toBeEmptyDOMElement();
    later();
    place([-474, -430]);
    scroll();
    expect(bar).toBeEmptyDOMElement();
  });

  it("is said there as well when the bar with Next covers the row a moment after the page", async () => {
    place([700, 740]);
    await (await open())(REPLY);
    expect(bar).toBeEmptyDOMElement();
    place([700, 740], 690);
    grows();
    expect(bar).toHaveTextContent("The broker replied. 1 document arrived.");
  });

  it.each([
    ["on the overview", "", 690],
    ["from another page, before the bar with Next has come", "?topic=agent", 768],
  ])("See what changed brings the row into the window: %s", async (_, search, edge) => {
    place([700, 740], edge);
    await (await open(search))(REPLY);
    expect(scrolled).toEqual([]);
    await userEvent.click(within(bar).getByRole("link", { name: "See what changed" }));
    expect(changes()).toEqual(["The broker replied. 1 document arrived."]);
    expect(scrolled).toEqual([document.querySelector("[data-changed]")]);
    expect(bar).toBeEmptyDOMElement();
  });

  /** The header holds the open files, which come a moment after the page. */
  async function followed() {
    place(IN_WINDOW);
    await (await open("?topic=agent"))(REPLY);
    await userEvent.click(within(bar).getByRole("link", { name: "See what changed" }));
    expect(changes()).toEqual(["The broker replied. 1 document arrived."]);
    expect(scrolled).toEqual([]);
    return () => {
      place([150, 190]);
      grows();
    };
  }

  it("the row comes out again from under a header that grows after the page has opened, and then the page is left alone", async () => {
    const covers = await followed();
    covers();
    expect(scrolled).toEqual([document.querySelector("[data-changed]")]);
    await waitFor(() => expect(lastChange.get()?.line).toBe("closed"), { timeout: 3_000 });
    covers();
    const topics = within(screen.getByRole("navigation", { name: "Topics" }));
    await userEvent.click(topics.getByRole("button", { name: /^Coverages/ }));
    await userEvent.click(topics.getByRole("button", { name: /^Overview/ }));
    expect(scrolled).toHaveLength(1);
    expect(bar).toBeEmptyDOMElement();
  });

  it.each(["pointerDown", "wheel", "touchMove", "keyDown"] as const)("the page never moves under a hand: %s", async (hand) => {
    const covers = await followed();
    act(() => void fireEvent[hand](document.body));
    covers();
    expect(scrolled).toEqual([]);
    expect(bar).toBeEmptyDOMElement();
  });

  it("closes for good", async () => {
    place([-474, -430]);
    await (await open())(REPLY);
    await userEvent.click(within(bar).getByRole("button", { name: "Close" }));
    scroll();
    expect(bar).toBeEmptyDOMElement();
  });

  // On its own page the row stands beside what was started: the way leads to that one.
  it.each([["", "overview"], ["?topic=named_insureds", "overview"], ["?topic=agent", "agent"]])("how an AI check ended is said there too, and leads to the nearest row: %s", async (search, topic) => {
    place([-474, -430]);
    await open(search);
    act(() => lastChange.set({ file: "s1", at: "agent/check", check: "c1", time: Date.now(), did: ["The AI check is done."], bar: "The AI check is done.", followed: [], seen: {}, marks: {} }));
    expect(bar).toHaveTextContent("The AI check is done.See what changedClose");
    const way = within(bar).getByRole("link", { name: "See what changed" });
    expect(way).toHaveAttribute("href", expect.stringContaining("topic=" + topic));
    await userEvent.click(way);
    expect(changes()).toEqual(["The AI check is done."]);
    expect(scrolled.map((row) => row.closest("section[id]")!.id)).toEqual(["topic-" + topic]);
    expect(bar).toBeEmptyDOMElement();
  });

  it("how an AI check ended is not said there while its own page shows the row", async () => {
    place(IN_WINDOW);
    await open("?topic=agent");
    act(() => lastChange.set({ file: "s1", at: "agent/check", check: "c1", time: Date.now(), did: ["The AI check is done."], bar: "The AI check is done.", followed: [], seen: {}, marks: {} }));
    expect(changes()).toEqual(["The AI check is done."]);
    expect(bar).toBeEmptyDOMElement();
  });
});

describe("insured values", () => {
  it("leaves its total to the Key figures card, which says what is known", async () => {
    Object.assign(submission, {
      lines: ["property"],
      total_insured_value: null,
      known_insured_value: "2500000",
    });
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const card = (await screen.findByRole("heading", { name: "Insured values" })).closest("section")!;
    // The overview shows each figure once (depth contract 19, K8).
    expect(card).not.toHaveTextContent("$");
    expect(card).not.toHaveTextContent(/premises, \d+ building/);
    const figures = (await screen.findByRole("heading", { name: "Key figures" })).closest("section")!;
    expect(await within(figures).findByText(/at least \$2.5M/)).toBeInTheDocument();
    expect(figures).toHaveTextContent("insured value, 1 unknown, 1 premises, 2 buildings");
    Object.assign(submission, { lines: ["general_liability"], known_insured_value: "0" });
  });
});

describe("byKey", () => {
  it("lets a later entry replace an earlier one in its place", () => {
    const entries = byKey([
      { key: "a", v: 1 },
      { key: "b", v: 2 },
      { key: "a", v: 3 },
    ]);
    expect(entries).toEqual([
      { key: "a", v: 3 },
      { key: "b", v: 2 },
    ]);
  });
});

describe("what comes next, on the page", () => {
  const action = (name: string) => ({ name, label: name, needs_person: true, allowed: true, reason: null, role_allows: true });
  const mine = { ...submission, score_state: "scored", assigned_underwriter: { id: "u1", name: "Priya Venkataraman" }, allowed_actions: ["move_to_review", "decline", "withdraw", "adjust_endorsements", "hand_off", "review_facts"].map(action) } as unknown as SubmissionDetail;
  const started = { ...mine, stage: "in_review", stage_label: "In review", version: 2 } as SubmissionDetail;

  /** The decision answers with what the test gives. */
  function answering(decision: () => Promise<Response>) {
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "POST" && /(move-to-review|send-on|decline|claim|assign)$/.test(path)) return decision();
      return usual(input, init);
    });
  }
  const answer = (file: SubmissionDetail) => () => { shown = file; return Promise.resolve(new Response(JSON.stringify(file))); };

  it("opens Triage from the overview with other files on an installed workbench, once", async () => {
    installed = true;
    shown = mine;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      if (String(input).endsWith("/s2")) return Response.json({ insured: { legal_name: "Westmere" } });
      const response = await usual(input, init);
      if (!String(input).endsWith("/overview")) return response;
      return Response.json({ ...await response.json(), waiting: { current: null, parties: [] } });
    });
    renderFile("/submissions/s1?files=s1,s2&loss_runs.page=2");
    await userEvent.click(await screen.findByRole("link", { name: "Go to Triage" }));
    const search = new URLSearchParams(screen.getByTestId("address").textContent ?? "");
    expect(search.get("files")).toBe("s1,s2");
    expect(search.get("loss_runs.page")).toBe("2");
    expect(search.get("topic")).toBe("triage");
    await userEvent.click(await screen.findByRole("button", { name: "Decline…" }));
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside");
    const scroll = vi.spyOn(window, "scrollTo");
    try {
      await userEvent.click(screen.getByRole("button", { name: "Close Westmere" }));
      expect(scroll).not.toHaveBeenCalled();
      expect(screen.getByDisplayValue("Outside")).toBeVisible();
      expect(topicInAddress()).toBe("triage");
    } finally {
      scroll.mockRestore();
    }
  });

  it("opens the wait on Findings once, without losing the other open files", async () => {
    installed = true;
    shown = { ...started, allowed_actions: [...started.allowed_actions, action("set_waiting_on")] } as SubmissionDetail;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      String(input).endsWith("/s2") ? Response.json({ insured: { legal_name: "Westmere" } }) : usual(input, init));
    renderFile("/submissions/s1?files=s1,s2&loss_runs.page=2");
    const value = await screen.findByRole("link", { name: "Check the value and its source" });
    const params = new URL(value.getAttribute("href")!, "http://localhost").searchParams;
    expect(params.get("files")).toBe("s1,s2");
    expect(params.get("field")).toBe("insured.sic_code");
    await userEvent.click(await screen.findByRole("link", { name: "Manage wait" }));
    const spot = await screen.findByRole("region", { name: "Findings" });
    await waitFor(() => expect(spot.querySelector("#waiting")).toHaveFocus());
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    try {
      scroll.mockClear();
      await userEvent.click(screen.getByRole("button", { name: "Close Westmere" }));
      expect(scroll).not.toHaveBeenCalled();
      expect(topicInAddress()).toBe("findings");
      expect(screen.getByTestId("address")).toHaveTextContent("loss_runs.page=2");
    } finally {
      scroll.mockRestore();
    }
  });

  it("stops showing a cleared wait as the next step while the new list is on its way", async () => {
    shown = { ...mine, allowed_actions: [...mine.allowed_actions, action("set_waiting_on")] } as unknown as SubmissionDetail;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    let release!: (answer: Response) => void;
    const fresh = new Promise<Response>((resolve) => { release = resolve; });
    let cleared = false;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const path = String(input);
      if (path.endsWith("/waiting-on/clear")) {
        cleared = true;
        return Response.json({ ...shown, version: 2 });
      }
      if (cleared && path.endsWith("/waiting-on")) return fresh;
      return usual(input, init);
    });
    const client = renderFile();
    await screen.findByText("This file waits on the broker.");
    await userEvent.click(screen.getByRole("button", { name: /^Findings/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Clear wait" }));
    await waitFor(() => expect(client.isFetching({ queryKey: ["waiting", "s1"] })).toBe(1));
    await userEvent.click(screen.getByRole("button", { name: /^Overview/ }));
    expect(screen.queryByText("This file waits on the broker.")).toBeNull();
    release(Response.json({ current: null, parties: [] }));
    expect(await screen.findByRole("link", { name: "Go to Triage" })).toBeVisible();
  });

  it("blocks only repeating Enter and Space on a button and leaves typing alone", async () => {
    shown = mine;
    renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Decline…" }));
    const input = screen.getByPlaceholderText("Why, for the log");
    await userEvent.type(input, "Outside");
    const button = screen.getByRole("button", { name: "Decline" });
    for (const key of ["Enter", " "]) {
      expect(fireEvent.keyDown(button, { key })).toBe(true);
      expect(fireEvent.keyDown(button, { key, repeat: true })).toBe(false);
      expect(fireEvent.keyDown(input, { key, repeat: true })).toBe(true);
    }
    expect(fireEvent.keyDown(button, { key: "Tab", repeat: true })).toBe(true);
  });

  it("points only to available decisions when a refused form stays open", async () => {
    shown = { ...mine, allowed_actions: [action("send_on_to_review"), action("decline")] } as SubmissionDetail;
    answering(async () => {
      shown = { ...mine, version: 2 };
      return Response.json({ code: "file_changed", submission_id: "s1" }, { status: 409 });
    });
    renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Send on to review…" }));
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside");
    await userEvent.click(screen.getByRole("button", { name: "Send on to review" }));
    await screen.findByRole("alert");
    await userEvent.clear(screen.getByDisplayValue("Outside"));
    expect(nexts()).toEqual(["Start risk review, Decline…, Withdraw…"]);
    expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled();
  });

  it("keeps the reason and offers another try after a later failure to read the score", async () => {
    shown = mine;
    const client = renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Decline…" }));
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside");
    vi.mocked(fetch).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await client.refetchQueries({ queryKey: ["triage", "s1"] });
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the score.");
    expect(screen.getByDisplayValue("Outside")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Start risk review" })).toBeNull();
    expect(nexts()).toEqual([]);
    expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled();
    expect(screen.queryByText("Saving")).toBeNull();
    expect(screen.queryByRole("button", { name: "Decline" })).toBeNull();
    await userEvent.clear(screen.getByPlaceholderText("Why, for the log"));
    expect(nexts()).toEqual([]);
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: "Decline" })).toBeEnabled();
    expect(nexts()).toEqual(["Decline"]);
    expect(screen.getByDisplayValue("Outside")).toBeVisible();
  });

  it.each([
    [1, null],
    [3, null],
    [4, "1 more is on the review page."],
    [5, "2 more are on the review page."],
  ] as const)("lists the first three of %i conflicts and no other note", async (count, more) => {
    const note = (code: string, message: string) => ({ code, severity: "warning" as const, message, fields: [] });
    const conflicts = Array.from({ length: count }, (_, n) => note("address_differs", `Address ${n + 1} differs`));
    shown = { ...mine, conflicts, attention: [note("premium_unclear", "The premium is unclear"), ...conflicts] };
    renderFile();
    const card = (await screen.findByRole("heading", { name: "Conflicts" })).closest("section")!;
    expect(within(card).queryByText(/on the review page/)?.textContent ?? null).toBe(more);
    expect(within(card).getAllByRole("listitem").map((row) => row.textContent)).toEqual(
      conflicts.slice(0, 3).map((item) => item.message),
    );
    const noun = count === 1 ? "conflict" : "conflicts";
    expect(within(card).getByText(`${count} ${noun} to check across the documents`)).toBeVisible();
  });

  it.each([
    [1, 1, "1 conflict to check", "1 thing to check"],
    [2, 1, "2 conflicts to check", "2 things to check"],
    [0, 2, "2 conflicts", null],
  ] as const)("counts the %i open conflicts beside %i settled, as the menu does", async (open, settled, words, menu) => {
    const conflicts = Array.from({ length: open + settled }, (_, n) => ({
      code: "paper_differs", severity: "error" as const, message: `scan_${n + 1}.pdf differs`, fields: [], settled: n >= open,
    }));
    shown = { ...mine, stage: "ready_for_rating", document_count: 3, conflicts, attention: conflicts };
    renderFile();
    const card = (await screen.findByRole("heading", { name: "Conflicts" })).closest("section")!;
    expect(within(card).getByText(`${words} across the documents`)).toBeVisible();
    expect(within(card).getAllByRole("listitem")).toHaveLength(open + settled);
    const topics = screen.getByRole("navigation", { name: "Topics" }).textContent;
    expect(/\d+ things? to check/.exec(topics)?.[0] ?? null).toBe(menu);
  });

  it("lists a conflict that a hand-off settled, without asking to check it", async () => {
    const message = "Address differs · settled by the hand-off on Dec 31, 2026";
    shown = { ...mine, conflicts: [{ code: "address_differs", severity: "warning", message, fields: [], settled: true }] };
    renderFile();
    const card = (await screen.findByRole("heading", { name: "Conflicts" })).closest("section")!;
    expect(within(card).getByText("1 conflict across the documents")).toBeVisible();
    expect(within(card).getByRole("listitem")).toHaveTextContent(message);
  });

  it("keeps the way to the conflicts only while there is a conflict", async () => {
    shown = mine;
    const client = renderFile();
    expect(await screen.findByRole("link", { name: "Review conflicts" })).toBeVisible();
    shown = { ...mine, conflicts: [] };
    await client.invalidateQueries({ queryKey: ["submission", "s1"] });
    await screen.findByText("No conflicting values found.");
    expect(screen.queryByRole("link", { name: /Review conflicts|View sources/ })).toBeNull();
  });

  it("keeps the note and leads to Activity once from a refused hand-off on an installed workbench", async () => {
    installed = true;
    shown = started;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      if (String(input).endsWith("/s2")) return Response.json({ insured: { legal_name: "Westmere" } });
      if (String(input).endsWith("/hand-off")) {
        shown = { ...started, version: 3 };
        return Response.json({ code: "file_changed", detail: "Changed", submission_id: "s1" }, { status: 409 });
      }
      return usual(input, init);
    });
    renderFile("/submissions/s1?topic=endorsements&files=s1,s2&loss_runs.page=2");
    await userEvent.type(await screen.findByLabelText("Note for the log (optional)"), "Review complete");
    await userEvent.click(screen.getByRole("button", { name: "Hand off ready for rating" }));
    await userEvent.click(await screen.findByRole("link", { name: "Activity" }));
    const scroll = vi.spyOn(window, "scrollTo");
    try {
      scroll.mockClear();
      await userEvent.click(screen.getByRole("button", { name: "Close Westmere" }));
      expect(scroll).not.toHaveBeenCalled();
      expect(topicInAddress()).toBe("activity");
      expect(screen.getByTestId("address")).toHaveTextContent("loss_runs.page=2");
      await userEvent.click(screen.getByRole("button", { name: /^Endorsements, hand-off/ }));
      expect(screen.getByDisplayValue("Review complete")).toBeVisible();
    } finally {
      scroll.mockRestore();
    }
  });

  it("leads to the overview after the start: its first card has the focus, is said once, and takes no second click", async () => {
    shown = mine;
    answering(answer(started));
    renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Start risk review" }));
    const heading = await screen.findByRole("heading", { name: "Continue review" });
    expect(topicInAddress()).toBeNull();
    await waitFor(() => expect(heading).toHaveFocus());
    expect(changes()).toEqual([expect.stringMatching(/^You started the review\. Stage: /)]);
    // For a moment a click lands on nothing, or the second one of a double click would open this.
    const link = await screen.findByRole("link", { name: "Check the value and its source" });
    const page = link.closest("[data-settling]")!;
    await expect(userEvent.click(link)).rejects.toThrow(/pointer-events/);
    link.focus();
    expect(link).toHaveFocus();
    await waitFor(() => expect(page).not.toHaveAttribute("data-settling"));
    await userEvent.click(link);
    expect(screen.queryByRole("heading", { name: "Continue review" })).toBeNull();
  });

  it("after “Assign to me” takes no second click either, where the start of the review now stands", async () => {
    shown = { ...mine, assigned_underwriter: null, allowed_actions: [action("claim")] } as unknown as SubmissionDetail;
    answering(answer({ ...mine, version: 2 } as SubmissionDetail));
    renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Assign to me" }));
    const start = await screen.findByRole("button", { name: "Start risk review" });
    const page = start.closest("[data-settling]")!;
    await expect(userEvent.click(start)).rejects.toThrow(/pointer-events/);
    await waitFor(() => expect(page).not.toHaveAttribute("data-settling"));
    answering(answer(started));
    await userEvent.click(start);
    expect(await screen.findByRole("heading", { name: "Continue review" })).toBeVisible();
  });

  it("keeps the focus where the person takes it, though the file is read again", async () => {
    shown = mine;
    answering(answer(started));
    const client = renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Start risk review" }));
    await screen.findByRole("heading", { name: "Continue review" });
    const link = await screen.findByRole("link", { name: "Check the value and its source" });
    link.focus();
    shown = { ...started, version: 3 };
    await client.invalidateQueries({ queryKey: ["submission", "s1"] });
    expect(link).toHaveFocus();
  });

  it("reloads a changed wait in Triage and the file header after a refusal", async () => {
    shown = mine;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) => {
      if (String(input).endsWith("/move-to-review")) {
        shown = { ...mine, version: 2, waiting_on_broker_since: null, waiting_reason: null };
        return Promise.resolve(Response.json({ code: "file_changed", submission_id: "s1" }, { status: 409 }));
      }
      if (shown.version === 2 && String(input).endsWith("/waiting-on"))
        return Promise.resolve(Response.json({ current: { party: "other", party_words: "the adjuster", thing: "a report", since: "2026-12-10" }, parties: [] }));
      return usual(input, init);
    });
    renderFile("/submissions/s1?topic=triage");
    await screen.findByText(/Waiting on the broker for Asked for loss runs/);
    await userEvent.click(await screen.findByRole("button", { name: "Start risk review" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("It has been reloaded");
    expect(await screen.findByText("This file waits on the adjuster. You can decide now anyway.")).toBeVisible();
    expect(screen.getByText("Waiting on the adjuster for a report").closest("header")).toContainElement(screen.getByRole("heading", { level: 1 }));
    expect(screen.queryByText(/This file waits on the broker|Waiting on the broker/)).toBeNull();
  });

  it.each([["Decline", "Not declined."], ["Withdraw", "Not withdrawn."]])("keeps the reason when %s meets a hand-off", async (label, refused) => {
    shown = started;
    const post = vi.fn(async () => {
      shown = { ...started, version: 3, stage: "ready_for_rating", stage_label: "Ready for rating", allowed_actions: [] };
      return Response.json({ code: "file_changed", submission_id: "s1" }, { status: 409 });
    });
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) =>
      init?.method === "POST" && String(input).endsWith("/" + label.toLowerCase()) ? post() : usual(input, init));
    renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: label + "…" }));
    const why = "Outside the appetite";
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), why);
    await userEvent.click(screen.getByRole("button", { name: label }));
    expect(await screen.findByRole("alert")).toHaveTextContent(refused + " This file was handed off meanwhile.");
    expect(topicInAddress()).toBe("triage");
    expect(screen.getByText("Ready for rating")).toBeVisible();
    expect(screen.queryByRole("button", { name: label })).toBeNull();
    const reason = screen.getByDisplayValue(why);
    expect(reason).toBeVisible();
    await userEvent.type(reason, "{Enter}");
    expect(post).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByDisplayValue(why)).toBeNull();
  });

  it("stays in Triage after a decline, with the reason", async () => {
    shown = mine;
    answering(answer({ ...mine, version: 2, stage: "declined", stage_label: "Declined", allowed_actions: [] } as SubmissionDetail));
    renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Decline…" }));
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside the appetite");
    await userEvent.click(screen.getByRole("button", { name: "Decline" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Decline…" })).not.toBeInTheDocument());
    expect(topicInAddress()).toBe("triage");
    expect(await screen.findByText("Reason: Outside the appetite")).toBeVisible();
    expect(screen.getByRole("link", { name: "Back to the work queue" })).toBeVisible();
    expect(changes()).toEqual([expect.stringMatching(/^You declined this file\. Stage: /)]);
    // The form is gone: the keyboard goes on from the row that says what changed.
    await waitFor(() => expect(document.activeElement).toHaveTextContent(/^What changed$/));
    expect(screen.getByText(/Declined by Priya/)).toBeVisible();
    expect(topicInAddress()).toBe("triage");
    expect(document.querySelector("[data-settling]")).toBeNull();
  });

  it.each([["the button", true], ["the button", false], ["Enter", true], ["Enter", false]])("gives the keyboard to what changed, even if the next frame comes before the form goes (by %s, with labels: %s)", async (by, labels) => {
    const frames = vi.spyOn(window, "requestAnimationFrame").mockImplementation((draw) => { queueMicrotask(() => draw(0)); return 0; });
    showNextStep(me as unknown as Me, labels);
    onTestFinished(() => {
      frames.mockRestore();
      showNextStep(me as unknown as Me, true);
    });
    shown = mine;
    answering(answer({ ...mine, version: 2, stage: "declined", stage_label: "Declined", allowed_actions: [] } as SubmissionDetail));
    renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Decline…" }));
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside the appetite" + (by === "Enter" ? "{Enter}" : ""));
    if (by === "the button") await userEvent.click(screen.getByRole("button", { name: "Decline" }));
    expect(await screen.findByText("Reason: Outside the appetite")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Decline…" })).not.toBeInTheDocument();
    expect(document.activeElement).toHaveTextContent(/^What changed$/);
  });

  it.each(["declined", "withdrawn"] as const)("leads back only for the person who closed the unassigned file (%s)", async (stage) => {
    shown = { ...mine, stage, stage_label: stage, assigned_underwriter: null, allowed_actions: [] };
    const usual = vi.mocked(fetch).getMockImplementation()!;
    let name = "Halima Osei";
    vi.mocked(fetch).mockImplementation((input, init) => String(input).endsWith("/activity")
      ? Promise.resolve(Response.json([{ action: "submission.stage_changed", actor_type: "user", actor_name: name,
          occurred_at: "2026-12-28T11:23:00Z", details: { to_stage: stage } }])) : usual(input, init));
    const client = renderFile("/submissions/s1?topic=triage");
    await screen.findByText(/by Halima Osei on/);
    expect(nexts()).toEqual([]);
    name = me.name;
    await act(() => client.refetchQueries({ queryKey: ["activity", "s1"] }));
    await screen.findByText(/by Priya Venkataraman on/);
    expect(nexts()).toEqual(["Back to the work queue"]);
  });

  it("leads nobody from a colleague's declined file", async () => {
    shown = { ...mine, stage: "declined", stage_label: "Declined", assigned_underwriter: { id: "u2", name: "Halima Osei" }, allowed_actions: [] } as unknown as SubmissionDetail;
    renderFile("/submissions/s1?topic=triage");
    expect(await screen.findByText("Reason: Outside the appetite")).toBeVisible();
    expect(nexts()).toEqual([]);
    expect(screen.queryByRole("link", { name: "Back to the work queue" })).toBeNull();
  });

  const take = { name: "Assign to me" };
  for (const stage of [mine, started]) {
    it.each(["overview", "triage", "coverages"])("keeps a colleague’s claimable " + stage.stage + " file in the header on %s", async (topic) => {
      const refused = { allowed: false, reason: "Assigned to someone else" };
      shown = { ...stage, assigned_underwriter: { id: "u2", name: "Halima Osei" },
        allowed_actions: [action("claim"), { ...action("decline"), ...refused }, { ...action("adjust_endorsements"), ...refused }] } as SubmissionDetail;
      renderFile("/submissions/s1?topic=" + topic);
      await screen.findByText(/Assigned to Halima Osei/);
      expect(screen.getByRole("button", take).closest("header")).toContainElement(screen.getByRole("heading", { level: 1 }));
    });
  }

  it.each([
    ["overview", "findings", started, "Could not load findings."],
    ["triage", "triage", mine, "Could not load the score."],
  ] as const)("moves the only claim to the header on %s if the row fails to load", async (topic, read, file, message) => {
    shown = { ...file, assigned_underwriter: null, allowed_actions: [action("claim")] } as SubmissionDetail;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    let fail = true;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      if (String(input).endsWith("/overview")) return new Response("", { status: 503 });
      if (fail && String(input).endsWith("/" + read)) {
        await pending;
        return new Response("", { status: 503 });
      }
      return usual(input, init);
    });
    renderFile("/submissions/s1?topic=" + topic);
    const title = await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", take)).toBeNull();
    release();
    const alert = (await screen.findAllByRole("alert")).find((node) => node.textContent?.includes(message));
    expect(alert).toBeVisible();
    expect(screen.getByRole("button", take).closest("header")).toContainElement(title);
    fail = false;
    await userEvent.click(within(alert!).getByRole("button", { name: "Try again" }));
    await screen.findByText(/Assign (this file|it) to yourself/);
    expect(screen.getByRole("button", take).closest("header")).not.toBe(title.closest("header"));
  });

  it("recovers a cached score without updating the file header during Triage’s render", async () => {
    shown = { ...mine, assigned_underwriter: null, allowed_actions: [action("claim")] } as SubmissionDetail;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    let fail = true;
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      fail && String(input).endsWith("/triage") ? new Response("", { status: 503 }) : usual(input, init),
    );
    const client = renderFile("/submissions/s1?topic=triage");
    client.setQueryData(["triage", "s1"], noTriage, { updatedAt: 1 });
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Could not load the score.");
    expect(screen.getByRole("button", take).closest("header")).toContainElement(screen.getByRole("heading", { level: 1 }));
    fail = false;
    const errors = vi.spyOn(console, "error");
    try {
      await act(async () => {
        within(alert).getByRole("button", { name: "Try again" }).click();
      });
      await screen.findByText(/Assign (this file|it) to yourself/);
      expect(errors.mock.calls.flat().join(" ")).not.toMatch(/Cannot update a component .*while rendering a different component/);
    } finally {
      errors.mockRestore();
    }
  });

  it("leaves no empty refusal paragraph in Triage when nobody has the file", async () => {
    shown = { ...mine, assigned_underwriter: null, allowed_actions: [] };
    renderFile("/submissions/s1?topic=triage");
    const words = await screen.findByText("Somebody who can assign files gives this one to an underwriter.");
    expect(words.parentElement!.querySelector("p:empty")).toBeNull();
  });

  it("marks what the start changed in the header and in the topic list, and nothing once the file has moved on", async () => {
    shown = mine;
    answering(answer(started));
    const client = renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Start risk review" }));
    await screen.findByRole("heading", { name: "Continue review" });
    const header = screen.getByRole("heading", { level: 1 }).closest("header")!;
    const topics = screen.getByRole("navigation", { name: "Topics" });
    expect(marked(header)).toContain("~~Triaged~~ **In review**");
    expect(within(topics).getByRole("button", { name: /^Endorsements/ })).toHaveTextContent(/New$/);
    expect(within(topics).getByRole("button", { name: /^Coverages/ })).not.toHaveTextContent("New");
    // A reason to look says more, and there is one line for either.
    shown = { ...started, attention: [{ code: "endorsement_unplaced", severity: "warning", message: "", fields: [] }] };
    await client.invalidateQueries({ queryKey: ["submission", "s1"] });
    await waitFor(() => expect(within(topics).getByRole("button", { name: /^Endorsements/ })).toHaveTextContent(/hand-off ?A recommendation names no line$/));
    // A colleague hands it off meanwhile: that is not what this person's click led to.
    shown = { ...started, version: 3, stage: "ready_for_rating", stage_label: "Ready for rating" } as SubmissionDetail;
    await client.invalidateQueries({ queryKey: ["submission", "s1"] });
    await waitFor(() => expect(header).toHaveTextContent("Ready for rating"));
    expect(marked(header)).not.toMatch(/~~|\*\*/);
    expect(changes()).toEqual([]);
  });

  it("marks the open items in the topic list while their number is the one the click led to", async () => {
    shown = { ...mine, waiting_on_broker_since: null, waiting_reason: null };
    renderFile();
    const topics = await screen.findByRole("navigation", { name: "Topics" });
    const findings = within(topics).getByRole("button", { name: /^Findings/ });
    await waitFor(() => expect(findings).toHaveTextContent("2 items to review"));
    const change = (now: string) => act(() => lastChange.set({ file: "s1", at: "review/f1", time: 1, did: [], followed: [], seen: {}, marks: { open: { was: "5", now } } }));
    change("2");
    expect(marked(findings)).toMatch(/~~5~~ \*\*2 items to review\*\*$/);
    change("1");
    expect(marked(findings)).not.toContain("~~");
  });

  it.each([
    ["nobody's file, on another topic", "coverages", null, false],
    ["a colleague's file", "overview", { id: "u2", name: "Halima Osei" }, false],
    ["nobody's file, and the row could not be read", "overview", null, true],
  ])("“Assign to me” in the header says so there, marks the name, and the keyboard goes on from there: %s", async (_where, topic, owner, unread) => {
    shown = { ...started, assigned_underwriter: owner, allowed_actions: [action("claim")] } as unknown as SubmissionDetail;
    answering(answer({ ...started, version: 3 } as SubmissionDetail));
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      unread && /\/(overview|findings)$/.test(String(input)) ? new Response("", { status: 503 }) : usual(input, init));
    renderFile("/submissions/s1?topic=" + topic);
    const button = await screen.findByRole("button", { name: "Assign to me" });
    const header = screen.getByRole("heading", { level: 1 }).closest("header")!;
    expect(header).toContainElement(button);
    await userEvent.click(button);
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).endsWith("/claim"))).toBe(true));
    await waitFor(() => expect(changes()).toEqual([`This file is assigned to you now${owner ? ", no longer to Halima Osei" : ""}. In the work queue it is now one of your open files.`]));
    expect(header.querySelector("[data-changed]")).not.toBeNull();
    expect(marked(header)).toContain(`Assigned to ~~${owner?.name ?? "nobody"}~~ **Priya Venkataraman**`);
    // The button is gone.
    await waitFor(() => expect(document.activeElement).toHaveTextContent(/^What changed$/));
    expect(header).toContainElement(document.activeElement as HTMLElement);
  });

  it.each(["overview", "triage"])("“Assign to me” in the next step says so there, and not in the header: %s", async (topic) => {
    shown = { ...mine, assigned_underwriter: null, allowed_actions: [action("claim"), { ...action("decline"), allowed: false }] } as unknown as SubmissionDetail;
    answering(answer({ ...shown, version: 2, assigned_underwriter: { id: "u1", name: "Priya Venkataraman" } } as SubmissionDetail));
    renderFile("/submissions/s1?topic=" + topic);
    const button = await screen.findByRole("button", { name: "Assign to me" });
    const header = screen.getByRole("heading", { level: 1 }).closest("header")!;
    expect(header).toHaveTextContent("Unassigned");
    expect(header).not.toHaveTextContent("Assigned to");
    expect(header).not.toContainElement(button);
    await userEvent.click(button);
    await waitFor(() => expect(changes()).toEqual(["This file is assigned to you now. In the work queue it is now one of your open files."]));
    expect(header.querySelector("[data-changed]")).toBeNull();
    expect(lastChange.get()?.at).toBe(topic === "triage" ? "triage/decisions" : "overview");
  });

  it("offers “Assign to me” in the header before the file is triaged, where no next step holds it", async () => {
    shown = { ...mine, stage: "cleared", stage_label: "Cleared", assigned_underwriter: null, allowed_actions: [action("claim")] } as unknown as SubmissionDetail;
    renderFile();
    expect((await screen.findByRole("button", { name: "Assign to me" })).closest("header")).not.toBeNull();
    expect(document.querySelector("[aria-label='Next step']")).toBeNull();
  });

  it.each(["claim", "assign", "unassign", "wrong target in the entry"])("an earlier assignment does not prove the new %s was saved", async (which) => {
    const priya = { id: "u1", name: "Priya Venkataraman" };
    const colleague = { id: "u2", name: "Halima Osei" };
    const claim = which === "claim";
    shown = { ...mine, version: 1, assigned_underwriter: claim ? colleague : priya, allowed_actions: [action(claim ? "claim" : "assign")] } as SubmissionDetail;
    const wrongTarget = which === "wrong target in the entry";
    answering(async () => {
      shown = { ...shown, version: 2, assigned_underwriter: wrongTarget ? colleague : shown.assigned_underwriter } as SubmissionDetail;
      throw new TypeError("Failed to fetch");
    });
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) => String(input).endsWith("/submissions/filters")
      ? Promise.resolve(Response.json({ underwriters: [priya, colleague] }))
      : String(input).endsWith("/s1/activity") ? Promise.resolve(Response.json([
          { action: "submission.document_added", actor_type: "system", actor_name: "Intake", details: {} },
          { action: which === "unassign" ? "submission.unassigned" : "submission.assigned", actor_type: "user", actor_name: priya.name,
            details: { to_user_id: which === "unassign" ? null : claim || wrongTarget ? priya.id : colleague.id } },
        ])) : usual(input, init));
    const client = renderFile("/submissions/s1?topic=coverages");
    client.setQueryData(["queue-filters"], { underwriters: [priya, colleague] });
    if (claim) await userEvent.click(await screen.findByRole("button", { name: "Assign to me" }));
    else await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Assign underwriter" }), which === "unassign" ? "" : colleague.name);
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
    expect(lastChange.get()).toBeNull();
  });

  it.each(["claim", "assign", "unassign"])("uses the assignment entry when the %s reply was lost", async (actionName) => {
    const priya = { id: "u1", name: "Priya Venkataraman" };
    const colleague = { id: "u2", name: "Halima Osei" };
    const claim = actionName === "claim";
    const target = actionName === "unassign" ? null : claim ? priya : colleague;
    shown = { ...mine, version: 1, assigned_underwriter: claim ? colleague : priya, allowed_actions: [action(claim ? "claim" : "assign")] } as unknown as SubmissionDetail;
    answering(async () => {
      shown = { ...shown, version: 2, assigned_underwriter: target } as SubmissionDetail;
      throw new TypeError("Failed to fetch");
    });
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) => String(input).endsWith("/s1/activity")
      ? Promise.resolve(Response.json([{ action: target ? "submission.assigned" : "submission.unassigned", actor_type: "user", actor_name: priya.name, details: { to_user_id: target?.id ?? null } }]))
      : usual(input, init));
    const client = renderFile("/submissions/s1?topic=coverages");
    client.setQueryData(["queue-filters"], { underwriters: [priya, colleague] });
    if (claim) await userEvent.click(await screen.findByRole("button", { name: "Assign to me" }));
    else await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Assign underwriter" }), target?.name ?? "");
    await waitFor(() => expect(lastChange.get()?.marks.assigned).toEqual({
      was: claim ? colleague.name : priya.name, now: target?.name ?? "Unassigned",
    }));
  });

  it("another underwriter chosen in the header is marked there, without a row, and the keyboard stays in the list", async () => {
    shown = { ...mine, allowed_actions: [action("assign")] } as unknown as SubmissionDetail;
    let release!: () => void;
    const saved = answer({ ...shown, version: 2, assigned_underwriter: { id: "u2", name: "Halima Osei" } } as SubmissionDetail);
    answering(() => new Promise<void>((resolve) => { release = resolve; }).then(saved));
    const client = renderFile();
    client.setQueryData(["queue-filters"], { underwriters: [{ id: "u1", name: "Priya Venkataraman" }, { id: "u2", name: "Halima Osei" }] });
    const list = await screen.findByRole("combobox", { name: "Assign underwriter" });
    await waitFor(() => expect(list).toBeEnabled());
    await userEvent.selectOptions(list, "Halima Osei");
    const header = screen.getByRole("heading", { level: 1 }).closest("header")!;
    // A list that is switched off while it is saved would lose the keyboard's place.
    await waitFor(() => expect(release).toBeDefined());
    expect(list).toBeEnabled();
    await userEvent.selectOptions(list, "Unassigned");
    expect(marked(header)).not.toContain("~~");
    release();
    await waitFor(() => expect(marked(header)).toContain("Assigned to ~~Priya Venkataraman~~ **Halima Osei**"));
    expect(changes()).toEqual([]);
    expect(list).toHaveFocus();
    await userEvent.selectOptions(list, "Unassigned");
    const sent = () => vi.mocked(fetch).mock.calls.filter(([path]) => String(path).endsWith("/assign")).map(([, init]) => JSON.parse(String(init!.body)));
    await waitFor(() => expect(sent()).toEqual([{ underwriter_id: "u2" }, { underwriter_id: null }]));
  });

  it("refused, says why in the header and marks nothing", async () => {
    shown = { ...mine, allowed_actions: [action("assign")] } as unknown as SubmissionDetail;
    answering(() => Promise.resolve(Response.json({ detail: "This underwriter has left" }, { status: 409 })));
    const client = renderFile();
    client.setQueryData(["queue-filters"], { underwriters: [{ id: "u1", name: "Priya Venkataraman" }, { id: "u2", name: "Halima Osei" }] });
    const list = await screen.findByRole("combobox", { name: "Assign underwriter" });
    await waitFor(() => expect(list).toBeEnabled());
    await userEvent.selectOptions(list, "Halima Osei");
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed. This underwriter has left.");
    expect(marked(screen.getByRole("heading", { level: 1 }).closest("header")!)).not.toContain("~~");
    expect(list).toHaveValue("u1");
  });

  it("a refusal beside “Assign underwriter” goes when the file is taken instead, and the other way round", async () => {
    shown = { ...mine, assigned_underwriter: { id: "u2", name: "Halima Osei" }, allowed_actions: [action("assign"), action("claim")] } as unknown as SubmissionDetail;
    let times = 0;
    const saved = answer({ ...shown, version: 2 } as SubmissionDetail);
    answering(() => times++ % 2 ? saved() : Promise.resolve(Response.json({ detail: "Not now" }, { status: 409 })));
    const client = renderFile();
    client.setQueryData(["queue-filters"], { underwriters: [{ id: "u1", name: "Priya Venkataraman" }, { id: "u2", name: "Halima Osei" }] });
    const list = await screen.findByRole("combobox", { name: "Assign underwriter" });
    await waitFor(() => expect(list).toBeEnabled());
    const assign = () => userEvent.selectOptions(list, "Unassigned");
    const take = () => userEvent.click(screen.getByRole("button", { name: "Assign to me" }));
    for (const [first, second] of [[take, assign], [assign, take]]) {
      await first!();
      expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed. Not now.");
      await second!();
      await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    }
  });

  it("offers “Assign to me” once: on the card, or in the header where the page does not", async () => {
    shown = { ...submission, allowed_actions: [action("claim")] } as unknown as SubmissionDetail;
    answering(answer(started));
    renderFile();
    const button = await screen.findByRole("button", { name: "Assign to me" });
    expect(button.closest("section")).toHaveTextContent("Start hereThis file is assigned to nobody.");
    await userEvent.click(screen.getByRole("button", { name: /^Findings/ }));
    const inHeader = await screen.findByRole("button", { name: "Assign to me" });
    expect(inHeader.closest("section")).toBeNull();
  });

  it.each(["Decline", "Withdraw"])("leads nowhere while the form of “%s” is open in review", async (what) => {
    shown = { ...started, allowed_actions: ["decline", "withdraw", "adjust_endorsements", "hand_off", "review_facts"].map(action) } as unknown as SubmissionDetail;
    renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: `${what}…` }));
    const box = screen.getByPlaceholderText("Why, for the log");
    expect(nexts()).toEqual([]);
    await userEvent.type(box, "Outside");
    expect(nexts()).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(nexts()).toEqual(["Overview"]);
  });

  it("in review, nobody’s file offers Assign to me once, in the header on Triage and in the row on Overview", async () => {
    shown = { ...started, assigned_underwriter: null, allowed_actions: [action("claim")] } as unknown as SubmissionDetail;
    renderFile("/submissions/s1?topic=triage");
    expect(await screen.findByText(/^In review since/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Assign to me" }).closest("section")).toBeNull();
    expect(screen.queryByText(/to decide on it/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /^Overview/ }));
    const claim = await screen.findByRole("button", { name: "Assign to me" });
    expect(claim.closest("section")).toHaveTextContent("Assign it to yourself, then go on with the review.");
  });

  it("keeps the page when a later read fails, and offers another try when the first one does", async () => {
    let fail = true;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) =>
      fail && /\/s1(\/overview)?$/.test(new URL(String(input), "http://localhost").pathname) ? Promise.reject(new TypeError("Failed to fetch")) : usual(input, init));
    const client = renderFile();
    const again = await screen.findByRole("button", { name: "Try again" });
    fail = false;
    await userEvent.click(again);
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Larchmere Kitchen LLC");
    fail = true;
    await act(async () => {
      await client.refetchQueries({ queryKey: ["submission", "s1"] });
      // The page hears of it one turn later.
      await new Promise((done) => setTimeout(done));
    });
    expect(client.getQueryState(["submission", "s1"])!.status).toBe("error");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Larchmere Kitchen LLC");
  });
});

describe("the way through the file", () => {
  const action = (name: string, allowed = true) => ({ name, label: name, needs_person: true, allowed, reason: null, role_allows: true });
  const mine = { ...submission, stage: "in_review", assigned_underwriter: { id: "u1", name: "Priya Venkataraman" }, allowed_actions: [action("adjust_endorsements"), action("hand_off"), action("review_facts")] } as unknown as SubmissionDetail;

  it("carries one label on the page: on the overview, and on another topic at the way back to it", async () => {
    testClock({ runs: true });
    shown = mine;
    renderFile();
    expect(await screen.findByRole("link", { name: "Check the value and its source" })).toBeVisible();
    expect(nexts()).toEqual(["Check the value and its source"]);
    const list = screen.getByRole("navigation", { name: "Topics" });
    await userEvent.click(within(list).getByRole("button", { name: /^Coverages/ }));
    expect(nexts()).toEqual(["Overview"]);
    expect(within(list).getByText("Overview", { selector: ".link" })).toBeVisible();
    await later(500);
    expect(moves()).toEqual(["Overview"]);
    await userEvent.click(within(list).getByRole("button", { name: "Overview" }));
    expect(nexts()).toEqual(["Check the value and its source"]);
    expect(within(list).queryByText("Overview", { selector: ".link" })).toBeNull();
    // Switched off, it is gone from the list too.
    act(() => showNextStep(me as unknown as Me, false));
    await userEvent.click(within(list).getByRole("button", { name: /^Coverages/ }));
    expect(nexts()).toEqual([]);
    act(() => showNextStep(me as unknown as Me, true));
  });

  it("asks for the file again every 30 seconds while somebody else has to decide, and not without that", async () => {
    testClock({ runs: true });
    const reads = () => vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith("/submissions/s1")).length;
    shown = { ...mine, hold: { what: "flag", count: 0, reason: "An underwriting manager decides a clearance flag first, because it is about a file you cannot open" } };
    renderFile("/submissions/s1?topic=endorsements");
    expect(await screen.findByText(/^On hold\./)).toBeVisible();
    expect(nexts()).toEqual(["Back to the work queue"]);
    shown = mine;
    await later(25_000);
    expect(screen.getByText(/^On hold\./)).toBeVisible();
    await later(6_000);
    expect(await screen.findByRole("button", { name: "Hand off ready for rating" })).toBeEnabled();
    expect(nexts()).toEqual(["Hand off ready for rating"]);
    const read = reads();
    await later(90_000);
    expect(reads()).toBe(read);
  });

  describe("when somebody else decides what holds the file, and the list does not say so", () => {
    const about = "possibly the same insured as Fennimoor Investments Co.";
    const match = { what: "match", count: 1, reason: "A possible sanctions match waits on a person: decide it at clearance first" } as const;
    const waits = "Possible sanctions match: Karvella Shipping. The hand-off waits until a person decides.";
    const flag = (id: string, can_resolve: boolean, decided = false) => ({
      finding: { id, kind: can_resolve ? "same_insured" : null, status: decided ? "resolved" : "open", reason: null, resolved_by: null, resolved_at: decided ? "2027-01-01T17:05:00Z" : null },
      why: `Flag ${id}`, raised_at: "2027-01-01T11:00:00Z", other: null, other_insured: null, resolution_label: null, elsewhere: null, can_resolve,
      submission: { id: "s1", version: 1, stage: "in_review", stage_label: "In review", reference: "SUB-1", lines: [] },
      choices: can_resolve ? [{ resolution: "not_the_same", label: "Not the same insured", ends: null, allowed: true, waits_for: null }] : [],
    });
    /** What the page reads beside the file itself, each as the server has it now. */
    let answers: Record<string, () => Response>;
    const clearance = (...findings: object[]) => () => Response.json({ ...kept, findings });
    const handoff = (...warnings: string[]) => () => Response.json({
      ...nothingYet.handoff as object, ran_at: "2026-12-29T15:00:00Z", warnings: warnings.map((text) => ({ code: text, text, label: null, stays: "clearance" })) });
    const kept = { findings: [], sanctions: [], earlier: [], letters: [], letter_documents: [], file_documents: [], cleared_at: null, cleared_by: null, screening: null, letter_brokers: [],
      status: { status: "cleared", cleared_until: "2027-03-01", lapsed: false, revoked: false, manager_role: "Underwriting manager" } };
    const open = () => within(screen.getByRole("list", { name: "Open flags" })).getAllByText(/^Flag /).map((row) => row.textContent);

    beforeEach(() => {
      testClock({ runs: true });
      const usual = vi.mocked(fetch).getMockImplementation()!;
      vi.mocked(fetch).mockImplementation(async (input, init) => answers[String(input).split("/").pop()!]?.() ?? usual(input, init));
    });

    const FAILS = [["", false], [", also where the reading fails at first", true]] as const;
    const notReached = () => Response.json({ detail: "Not reached" }, { status: 503 });
    /** What is still shown may be old: that is said and read aloud, with a way to ask again. */
    async function asksAgain(what: string) {
      expect(await screen.findByRole("alert")).toHaveTextContent(`Could not load ${what}. Not reached. Try again`);
      await userEvent.click(screen.getByRole("button", { name: "Try again" }));
      await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    }

    it.each(FAILS)("reads the warnings anew with the button, and keeps the note%s", async (_where, fails) => {
      answers = { handoff: handoff(), "hand-off": () => {
        shown = { ...mine, version: 2, hold: match };
        answers.handoff = handoff(waits);
        return Response.json({ detail: match.reason }, { status: 409 });
      } };
      shown = mine;
      renderFile("/submissions/s1?topic=endorsements");
      await userEvent.type(await screen.findByRole("textbox", { name: /^Note for the log/ }), "As agreed");
      await userEvent.click(screen.getByRole("button", { name: "Hand off ready for rating" }));
      expect(await screen.findByText(/^Not handed off\./)).toBeVisible();
      expect(await screen.findByText(waits)).toBeVisible();
      shown = { ...mine, version: 3 };
      const decided = handoff("Confirmed sanctions match: Karvella Shipping. This stays open after the hand-off.");
      answers.handoff = fails ? notReached : decided;
      await later(31_000);
      if (fails) {
        await screen.findByRole("alert");
        answers.handoff = decided;
        await asksAgain("the endorsements");
      }
      expect(await screen.findByRole("button", { name: "Hand off ready for rating" })).toBeEnabled();
      expect(await screen.findByText(/^Confirmed sanctions match/)).toBeVisible();
      expect(screen.queryByText(waits)).toBeNull();
      expect(screen.getByRole("textbox", { name: /^Note for the log/ })).toHaveValue("As agreed");
    });

    it("says the same to who is not its underwriter", async () => {
      shown = { ...mine, assigned_underwriter: { id: "u2", name: "Halima Osei", title: null }, hold: match };
      answers = { handoff: handoff(waits) };
      renderFile("/submissions/s1?topic=endorsements");
      expect(await screen.findByText(waits)).toBeVisible();
      shown = { ...shown, version: 2, hold: null };
      answers.handoff = handoff();
      await later(31_000);
      expect(screen.queryByText(waits)).toBeNull();
    });

    // The one decided was about a file they cannot open: what the page says of the hold stays.
    it.each(FAILS)("takes the decided flag off Clearance and keeps the reason typed at another%s", async (_where, fails) => {
      shown = { ...mine, hold: { what: "flag", count: 1, reason: `Decide the clearance flag first: ${about}` } };
      answers = { clearance: clearance(flag("a", true), flag("b", false)) };
      renderFile("/submissions/s1?topic=clearance");
      await userEvent.type(await screen.findByRole("textbox", { name: "Reason (required)" }), "Another own");
      expect(open()).toEqual(["Flag a", "Flag b"]);
      shown = { ...shown, version: 2 };
      const decided = clearance(flag("a", true), flag("b", false, true));
      answers.clearance = fails ? notReached : decided;
      await later(31_000);
      if (fails) {
        await screen.findByRole("alert");
        answers.clearance = decided;
        await asksAgain("clearance");
      }
      await waitFor(() => expect(open()).toEqual(["Flag a"]));
      expect(within(screen.getByRole("list", { name: "Resolved flags" })).getByText("Flag b")).toBeVisible();
      expect(screen.getByRole("textbox", { name: "Reason (required)" })).toHaveValue("Another own");
    });
  });

  /** Every change is refused; what is read is what the tests above read, but for `more`. */
  function refuse(more: (path: string) => Response | undefined = () => undefined) {
    testClock({ runs: true });
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) => init?.method && init.method !== "GET"
      ? Response.json({ detail: "Not now" }, { status: 409 }) : more(String(input)) ?? usual(input, init));
  }
  const press = async (name: string | RegExp) => userEvent.click(await screen.findByRole("button", { name }));
  const topic = (name: RegExp) => userEvent.click(within(screen.getByRole("navigation", { name: "Topics" })).getByRole("button", { name, hidden: true }));

  it.each<[string, string, string, () => Promise<unknown>]>([
    ["a decision, and the form is cancelled", "triage", "decline", async () => {
      await press("Decline…");
      await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside our appetite");
      await press("Decline");
      await screen.findByRole("alert");
      await press("Cancel");
    }],
    ["an assignment in the head of the file", "coverages", "assign", async () => {
      await screen.findByRole("option", { name: "Halima Osei" });
      await userEvent.selectOptions(screen.getByRole("combobox", { name: "Assign underwriter" }), "Halima Osei");
    }],
    ["the start of the AI check", "agent", "run_agent", async () => fireEvent.click(await screen.findByRole("button", { name: "Run the AI check (paid)" }))],
    ["a note", "activity", "add_note", async () => {
      await userEvent.type(await screen.findByRole("textbox", { name: /note/i }), "Called the broker");
      await press("Add note");
    }],
    ["a renewal, which the page did not read out before", "renewal", "set_renewal", () => press("Not a renewal")],
  ])("stands still while the page says that this was refused, and only there: %s", async (_what, place, name, act) => {
    refuse((path) => path.endsWith("/queue-filters") || path.endsWith("/filters") ? Response.json({ underwriters: [{ id: "u2", name: "Halima Osei" }], offices: [] }) : undefined);
    shown = { ...mine, is_renewal: true, score_state: "scored", allowed_actions: [...mine.allowed_actions, action(name)] } as unknown as SubmissionDetail;
    renderFile("/submissions/s1?topic=" + place);
    await act();
    expect(await screen.findByRole("alert")).toHaveTextContent("Not now");
    await later(4000);
    expect(nexts()).toEqual(["Overview"]);
    expect(moves()).toEqual([]);
    if (place === "coverages") return;
    // The topic keeps its message, but nobody sees it from here.
    await topic(/^Coverages/);
    await later(1000);
    expect(moves()).toEqual(["Overview"]);
    await topic(new RegExp({ triage: "^Triage", agent: "^AI check", activity: "^Activity", renewal: "^Renewal" }[place]!));
    await later(1000);
    expect(moves()).toEqual([]);
  });

  it("moves beside an agent that failed and a card that could not be loaded, also after a refusal elsewhere", async () => {
    const failed = { id: "r1", agent: "casualty", status: "failed", steps: [], requested_by: { name: "Priya Venkataraman" }, requested_at: "2026-11-23T15:00:00Z", finished_at: "2026-11-23T15:02:00Z",
      seconds: 120, run_cap: "3.00", list_cost: "0.14", failure: "The model is overloaded", skill_files_version: 1, definition: null, is_current: true, findings: [], web_findings: [], web_answers: [], searches: 0 };
    refuse((path) => path.endsWith("/ai-check") ? new Response("", { status: 503 }) : path.endsWith("/agent")
      ? Response.json({ submission_version: 1, agents: [{ agent: "casualty", label: "Casualty", lines: [], runs: [failed] }], has_runs: true, not_available_steps: [] }) : undefined);
    shown = { ...mine, allowed_actions: [...mine.allowed_actions, action("add_note")] } as unknown as SubmissionDetail;
    renderFile("/submissions/s1?topic=activity");
    await userEvent.type(await screen.findByRole("textbox", { name: /note/i }), "Called the broker");
    await press("Add note");
    expect(await screen.findByRole("alert")).toHaveTextContent("Not now");
    await topic(/^AI check/);
    await waitFor(() => expect(screen.getAllByRole("alert").map((e) => e.textContent)).toEqual(
      [expect.stringContaining("Could not load the AI check."), expect.stringContaining("The model is overloaded")]));
    await later(4000);
    expect(moves()).toEqual(["Overview"]);
  });

  it("moves where the connection was lost for an action and then for a card with the same words: in doubt it goes on", async () => {
    testClock({ runs: true });
    const usual = vi.mocked(fetch).getMockImplementation()!;
    let lost = true;
    vi.mocked(fetch).mockImplementation((input, init) => lost && (init?.method === "POST" || String(input).endsWith("/named-insureds"))
      ? Promise.reject(new TypeError("Failed to fetch")) : usual(input, init));
    shown = { ...mine, allowed_actions: [...mine.allowed_actions, action("add_note")] } as unknown as SubmissionDetail;
    const client = renderFile("/submissions/s1?topic=activity");
    await userEvent.type(await screen.findByRole("textbox", { name: "Note" }), "Called the broker");
    await press("Add note");
    expect(await screen.findByRole("alert")).toHaveTextContent("Failed to fetch");
    await later(4000);
    expect(moves()).toEqual([]);
    // The refusal is not on this page, and what is there is no answer to anything.
    await topic(/^Named insureds/);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the named insureds: Failed to fetch");
    await later(1000);
    expect(moves()).toEqual(["Overview"]);
    await topic(/^Activity/);
    expect(screen.getByRole("alert")).toHaveTextContent("Failed to fetch");
    await later(1000);
    expect(moves()).toEqual(["Overview"]);
    // Once the card is there, the words can only be the answer.
    lost = false;
    await act(() => client.refetchQueries({ queryKey: ["named-insureds"] }));
    await later(1000);
    expect(moves()).toEqual([]);
  });

  it("takes the label off the open topic until the file has been read again", async () => {
    shown = mine;
    const client = renderFile();
    const link = await screen.findByRole("link", { name: "Check the value and its source" });
    expect(nexts()).toEqual(["Check the value and its source"]);
    vi.mocked(fetch).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const refetch = () => act(() => client.refetchQueries({ queryKey: ["submission", "s1"] }));
    await refetch();
    await waitFor(() => expect(nexts()).toEqual([]));
    expect(link).toBeVisible();
    await refetch();
    await waitFor(() => expect(nexts()).toEqual(["Check the value and its source"]));
  });

  it("no longer points along the topic list when the file itself fails to reload", async () => {
    shown = mine;
    installed = true;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) => String(input).endsWith("/s2")
      ? Promise.resolve(Response.json({ insured: { legal_name: "Westmere" } })) : usual(input, init));
    const client = renderFile("/submissions/s1?topic=coverages&files=s1,s2");
    await waitFor(() => expect(nexts()).toEqual(["Overview"]));
    vi.mocked(fetch).mockRejectedValue(new TypeError("Failed to fetch"));
    await act(() => client.refetchQueries({ queryKey: ["submission", "s1"] }));
    await waitFor(() => expect(nexts()).toEqual([]));
    expect(screen.getByRole("navigation", { name: "Topics" })).toBeVisible();
  });

  it("keeps an available assignment in the header after the decision row is gone", async () => {
    shown = { ...mine, stage: "declined", assigned_underwriter: null, allowed_actions: [action("claim")] } as unknown as SubmissionDetail;
    renderFile();
    const claim = await screen.findByRole("button", { name: "Assign to me" });
    expect(claim.closest("header")).not.toBeNull();
    expect(nexts()).toEqual([]);
  });

  it("keeps assignment out of the header when claim is unavailable", async () => {
    shown = mine;
    renderFile("/submissions/s1?topic=coverages");
    await waitFor(() => expect(nexts()).toEqual(["Overview"]));
    expect(screen.queryByRole("button", { name: "Assign to me" })).toBeNull();
  });

  it("points nowhere on somebody else's file", async () => {
    shown = { ...mine, assigned_underwriter: { id: "u2", name: "Halima Osei" } } as SubmissionDetail;
    renderFile();
    expect(await screen.findByText("Next step for Halima Osei")).toBeVisible();
    await userEvent.click(within(screen.getByRole("navigation", { name: "Topics" })).getByRole("button", { name: /^Coverages/ }));
    expect(nexts()).toEqual([]);
  });

  it("points at nothing when “Assign to me” stands in the header: a colleague has the file, or the row could not be read", async () => {
    const refused = { ...action("adjust_endorsements", false), reason: "Assigned to someone else" };
    shown = { ...mine, assigned_underwriter: { id: "u2", name: "Halima Osei" }, allowed_actions: [action("claim"), refused] } as unknown as SubmissionDetail;
    const file = renderFile();
    expect((await screen.findByRole("button", { name: "Assign to me" })).closest("header")).not.toBeNull();
    expect(await screen.findByText("Next step for Halima Osei")).toBeVisible();
    expect(nexts()).toEqual([]);
    file.clear();
    cleanup();
    shown = { ...shown, assigned_underwriter: null } as SubmissionDetail;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    let fail = true;
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      String(input).endsWith("/overview") || (fail && String(input).endsWith("/findings")) ? new Response("", { status: 503 }) : usual(input, init));
    renderFile();
    const alert = (await screen.findAllByRole("alert")).find((node) => node.textContent?.includes("Could not load findings."))!;
    expect(screen.getByRole("button", { name: "Assign to me" }).closest("header")).not.toBeNull();
    expect(nexts()).toEqual([]);
    fail = false;
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(nexts()).toEqual(["Assign to me"]));
  });

  it("goes back to what can still be done when a refusal leaves only the typed words of a form", async () => {
    testClock({ runs: true });
    const triaged = { ...mine, stage: "triaged", score_state: "needs_information", allowed_actions: [action("send_on_to_review"), action("decline"), action("withdraw")] } as unknown as SubmissionDetail;
    shown = triaged;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) => {
      if (!String(input).endsWith("/triage/send-on")) return usual(input, init);
      // Somebody entered the missing value meanwhile: the file can be started now.
      shown = { ...triaged, version: 2, score_state: "scored", allowed_actions: [action("move_to_review"), action("decline"), action("withdraw")] } as unknown as SubmissionDetail;
      return Promise.resolve(Response.json({ code: "file_changed", submission_id: "s1" }, { status: 409 }));
    });
    renderFile("/submissions/s1?topic=triage");
    await userEvent.click(await screen.findByRole("button", { name: "Send on to review…" }));
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "The broker is slow");
    expect(nexts()).toEqual(["Send on to review"]);
    await userEvent.click(screen.getByRole("button", { name: "Send on to review" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("It has been reloaded");
    expect(screen.getByDisplayValue("The broker is slow")).toBeVisible();
    await waitFor(() => expect(nexts()).toEqual(["Start risk review, Decline…, Withdraw…"]));
    expect(screen.queryByRole("button", { name: "Send on to review" })).toBeNull();
    await userEvent.clear(screen.getByPlaceholderText("Why, for the log"));
    await later(4000);
    expect(nexts()).toEqual(["Start risk review, Decline…, Withdraw…"]);
    expect(moves()).toEqual([]);
  });

  it("leads to assignment from the bar only while it is the step on the page", async () => {
    shown = { ...mine, stage: "triaged", score_state: "scored", assigned_underwriter: null, allowed_actions: [action("claim"), action("decline", false)] } as unknown as SubmissionDetail;
    const bar = document.createElement("div");
    bar.id = "next-bar";
    document.body.append(bar);
    vi.stubGlobal("IntersectionObserver", class {
      constructor(private readonly report: IntersectionObserverCallback) {}
      observe() {
        this.report([{ boundingClientRect: { width: 90, top: 1400 }, intersectionRatio: 0 } as IntersectionObserverEntry], this as never);
      }
      disconnect() {}
    });
    try {
      renderFile("/submissions/s1?topic=triage");
      expect(await within(bar).findByText("Assign this file to yourself to decide on it.")).toBeVisible();
      expect(nexts()).toEqual(["Go to “Assign to me”"]);
      await userEvent.click(screen.getByRole("button", { name: /^Coverages/ }));
      expect(screen.getByRole("button", { name: "Assign to me" }).closest("header")).not.toBeNull();
      expect(bar).toBeEmptyDOMElement();
    } finally {
      bar.remove();
      vi.unstubAllGlobals();
    }
  });

  it("points at taking a file that nobody has, where the page says so and not in the header", async () => {
    shown = { ...mine, stage: "triaged", score_state: "scored", assigned_underwriter: null, allowed_actions: [action("claim"), action("decline", false)] } as unknown as SubmissionDetail;
    renderFile();
    expect(await screen.findByRole("button", { name: "Assign to me" })).toBeVisible();
    expect(nexts()).toEqual(["Assign to me"]);
    const list = screen.getByRole("navigation", { name: "Topics" });
    // On another topic the button is in the header, and the label at the way back.
    await userEvent.click(within(list).getByRole("button", { name: /^Coverages/ }));
    expect(screen.getByRole("button", { name: "Assign to me" })).toBeVisible();
    expect(nexts()).toEqual(["Triage"]);
    // Nowhere while it is on its way.
    await userEvent.click(within(list).getByRole("button", { name: /^Overview/ }));
    vi.mocked(fetch).mockReturnValue(new Promise(() => {}));
    const button = screen.getByRole("button", { name: "Assign to me" });
    await userEvent.click(button);
    expect(nexts()).toEqual([]);
    expect(button.previousElementSibling).toHaveClass("invisible");
  });
});

describe("the way back from another topic before review", () => {
  const action = (name: string) => ({ name, label: name, allowed: true, role_allows: true, needs_person: true, reason: null });
  const mine = { ...submission, stage: "triaged", assigned_underwriter: me, score_state: "scored",
    allowed_actions: ["decline", "withdraw", "move_to_review", "set_waiting_on"].map(action) } as unknown as SubmissionDetail;
  const missing = { ...mine, score_state: "needs_information", allowed_actions: [action("decline"), action("withdraw")] } as unknown as SubmissionDetail;
  const broker = { party: "broker", party_words: "the broker", thing: "Loss runs", since: "2026-11-12T09:00:00Z", overdue: false };
  const waits = (current: typeof broker | null) => ({ current, parties: [{ value: "broker", label: "the broker" }] });

  function open(topic: string, wait: () => Promise<Response>) {
    installed = true;
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const path = String(input);
      if (path.endsWith("/s2")) return Response.json({ insured: { legal_name: "Westmere" } });
      if (path.endsWith("/ask")) return Response.json({ items: [], missing: [] });
      if (path.endsWith("/drafts")) return Response.json({ drafts: [] });
      if (path.endsWith("/waiting-on/clear") || (path.endsWith("/waiting-on") && init?.method === "POST"))
        return Response.json({ ...shown, version: shown.version + 1 });
      if (path.endsWith("/waiting-on")) return wait();
      const response = await usual(input, init);
      if (path.endsWith("/overview")) return Response.json({ ...await response.json(), waiting: await (await wait()).json() });
      return response;
    });
    return renderFile("/submissions/s1?files=s1,s2&topic=" + topic);
  }

  it.each([
    ["broker", broker, "Overview"],
    ["overdue", { ...broker, overdue: true }, "Triage"],
    ["underwriter", { ...broker, party: "underwriter" }, "Triage"],
    ["failed read", null, "Triage"],
  ] as const)("waits for the answer before pointing from Coverages, %s", async (_, current, next) => {
    shown = mine;
    let answer!: (value: Response) => void;
    const pending = new Promise<Response>((resolve) => { answer = resolve; });
    open("coverages", () => pending);
    await screen.findByRole("navigation", { name: "Topics" });
    expect(nexts()).toEqual([]);
    answer(current ? Response.json(waits(current)) : new Response("", { status: 503 }));
    await waitFor(() => expect(nexts()).toEqual([next]));
    if (next === "Overview") {
      await userEvent.click(screen.getByRole("button", { name: next }));
      await waitFor(() => expect(nexts()).toEqual(["Back to the work queue"]));
      await userEvent.click(screen.getByRole("button", { name: /^Triage/ }));
      await waitFor(() => expect(nexts()).toEqual(["Start risk review, Decline…, Withdraw…"]));
    }
  });

  it("drops the previous answer while recording and clearing a wait in Findings", async () => {
    shown = mine;
    let answer!: (value: Response) => void;
    let fresh = Promise.resolve(Response.json(waits(null)));
    open("findings", () => fresh);
    await waitFor(() => expect(nexts()).toEqual(["Triage"]));
    await userEvent.click(await screen.findByRole("button", { name: "Record who you’re waiting for" }));
    await userEvent.type(screen.getByPlaceholderText(/For example: loss runs/), "Loss runs");
    for (const [name, current, next, row] of [
      ["Save", broker, "Overview", "New: **the file waits on the broker for Loss runs.**"],
      ["Clear wait", null, "Triage", "The wait on the broker has ended."],
    ] as const) {
      fresh = new Promise<Response>((resolve) => { answer = resolve; });
      await userEvent.click(await screen.findByRole("button", { name }));
      await waitFor(() => expect(nexts()).toEqual([]));
      answer(Response.json(waits(current)));
      await waitFor(() => expect(nexts()).toEqual([next]));
      // What changed is said here, while the label already leads on.
      expect(changes()).toEqual([row]);
    }
  });

  it("follows the request to Drafts without pointing back to Triage", async () => {
    shown = missing;
    open("overview", async () => Response.json(waits(null)));
    const follow = async () => {
      await userEvent.click(await screen.findByRole("link", { name: "Review broker requests" }));
      await screen.findByText("No draft written yet.");
      expect(topicInAddress()).toBe("drafts");
      expect(screen.getByTestId("address")).toHaveTextContent("files=s1%2Cs2");
      expect(nexts()).toEqual([]);
    };
    await follow();
    await userEvent.click(screen.getByRole("button", { name: /^Coverages/ }));
    expect(nexts()).toEqual(["TriageNeeds information"]);
    await userEvent.click(screen.getByRole("button", { name: /^Triage/ }));
    await waitFor(() => expect(nexts()).toEqual(["Review broker requests"]));
    await follow();
  });

  it("stays in Findings to record a wait, then follows it until it becomes overdue", async () => {
    shown = { ...missing, allowed_actions: [...missing.allowed_actions, action("set_waiting_on")] } as SubmissionDetail;
    let current: typeof broker | null = null;
    const client = open("overview", async () => Response.json(waits(current)));
    const choose = async (name: RegExp) => {
      const nav = await screen.findByRole("navigation", { name: "Topics" });
      await userEvent.click(within(nav).getByRole("button", { name }));
    };
    const ask = async () => {
      await waitFor(() => expect(nexts()).toEqual(["Review broker requests"]));
      await userEvent.click(screen.getByRole("link", { name: "Review broker requests" }));
      await screen.findByText("No draft written yet.");
      expect(topicInAddress()).toBe("drafts");
      expect(nexts()).toEqual([]);
    };
    await ask();
    await choose(/^Findings/);
    const record = await screen.findByRole("button", { name: "Record who you’re waiting for" });
    expect(nexts()).toEqual([]);
    await userEvent.click(record);
    await userEvent.type(screen.getByPlaceholderText(/For example: loss runs/), "Loss runs");
    current = broker;
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(nexts()).toEqual(["Overview"]));
    await choose(/^Triage/);
    const link = await screen.findByRole("link", { name: "Review broker requests" });
    expect(nexts()).toEqual(["Overview"]);
    await userEvent.click(screen.getByRole("button", { name: "Decline…" }));
    expect(nexts()).toEqual(["(box)"]);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(nexts()).toEqual(["Overview"]);
    await userEvent.click(link);
    expect(nexts()).toEqual(["Overview"]);
    await choose(/^Overview/);
    await waitFor(() => expect(nexts()).toEqual(["Back to the work queue"]));
    await choose(/^Triage/);
    current = { ...broker, overdue: true };
    await act(() => client.refetchQueries({ queryKey: ["waiting", "s1"] }));
    await ask();
    await choose(/^Findings/);
    expect(nexts()).toEqual(["TriageNeeds information"]);
    await choose(/^Triage/);
    await ask();
  });

  it("leaves the broker link alone while waiting on someone else in Triage", async () => {
    shown = missing;
    open("triage", async () => Response.json(waits(broker)));
    await screen.findByRole("link", { name: "Review broker requests" });
    await waitFor(() => expect(nexts()).toEqual(["Overview"]));
  });

  it.each([
    ["the decisions", [...missing.allowed_actions, action("send_on_to_review")]],
    ["the link to the broker", missing.allowed_actions],
  ])("moves %s, then the box and its button in the open form, and the first again after “Cancel”", async (_what, allowed_actions) => {
    testClock({ runs: true });
    shown = { ...missing, allowed_actions } as SubmissionDetail;
    open("triage", async () => Response.json(waits(null)));
    await waitFor(() => expect(nexts()).toHaveLength(1));
    const before = nexts();
    await later(500);
    expect(moves()).toEqual(before);
    await userEvent.click(screen.getByRole("button", { name: "Decline…" }));
    await later(500);
    expect(moves()).toEqual(["(box)"]);
    // The first key hands the label on to the button, and the button waits for the last.
    fireEvent.input(screen.getByPlaceholderText("Why, for the log"), { target: { value: "Outside the appetite" } });
    expect(nexts()).toEqual(["Decline"]);
    expect(moves()).toEqual([]);
    await later(3000);
    expect(moves()).toEqual(["Decline"]);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await later(500);
    expect(moves()).toEqual(before);
  });

  it("names a follow-up that is ready in the menu, and at the top of no page", async () => {
    shown = { ...mine, follow_up_ready: true };
    open("drafts", async () => Response.json(waits(null)));
    await screen.findByText("No draft written yet.");
    const nav = screen.getByRole("navigation", { name: "Topics" });
    expect(within(nav).getByRole("button", { name: /^Drafts for the broker/ })).toHaveTextContent("Follow-up ready to copy");
    expect(screen.getAllByText("Follow-up ready to copy")).toHaveLength(1);
  });

  it.each([
    ["may send on", { ...missing, allowed_actions: [...missing.allowed_actions, action("send_on_to_review")] }, null, ["TriageNeeds information"]],
    ["scored", mine, null, ["Triage"]],
    ["waiting", missing, broker, ["Overview"]],
    ["a colleague's", { ...mine, assigned_underwriter: { id: "u2", name: "Halima Osei" } }, broker, []],
  ] as const)("on Drafts for the broker, %s", async (_, file, current, expected) => {
    shown = file as SubmissionDetail;
    open("drafts", async () => Response.json(waits(current)));
    await screen.findByText("No draft written yet.");
    await waitFor(() => expect(nexts()).toEqual(expected));
  });

  it.each(["declined", "withdrawn", "bound", "lost", "blocked", "ready_for_rating"] as const)(
    "on the Overview after the file is %s", async (stage) => {
      shown = { ...mine, stage, stage_label: stage };
      const usual = vi.mocked(fetch).getMockImplementation()!;
      vi.mocked(fetch).mockImplementation((input, init) => String(input).endsWith("/activity")
        ? Promise.resolve(Response.json([{ action: "submission.stage_changed", actor_type: "user", actor_name: me.name,
          occurred_at: "2026-12-28T11:23:00Z", details: { to_stage: stage } }])) : usual(input, init));
      open("overview", async () => Response.json(waits(null)));
      const card = await screen.findByRole("region", { name: "Next step" });
      await within(card).findByText(/Dec 28/);
      expect(nexts()).toEqual(stage === "ready_for_rating" ? ["Back to the work queue"] : []);
    },
  );
});

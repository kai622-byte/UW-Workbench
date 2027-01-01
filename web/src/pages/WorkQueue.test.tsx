import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type {
  Me,
  QueueFilters,
  QueueTabCount,
  SavedView,
  SubmissionListItem,
  SubmissionPage,
} from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { session } from "@/lib/api";
import { later, testClock } from "@/test/clock";
import { moves, nexts } from "@/test/next";
import { WorkQueuePage } from "@/pages/WorkQueue";
import { linesExportText, scoreExportText } from "@/pages/queue-score";

const me: Me = {
  id: "u1",
  name: "Priya Venkataraman",
  title: "Senior Underwriter",
  email: "priya@example.test",
  roles: [{ key: "underwriter", name: "Underwriter" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Test Carrier" },
  permissions: ["submission:read"],
};

function row(n: number, overrides: Partial<SubmissionListItem> = {}): SubmissionListItem {
  return {
    id: `s${n}`,
    reference: `SUB-2026-0000${n}`,
    insured: { id: `i${n}`, legal_name: `Insured ${n} LLC` },
    broker: { id: "b1", name: "Aldergate Risk Partners" },
    lines: ["property"],
    effective_date: "2026-12-01",
    stage: "triaged",
    stage_label: "Triaged",
    version: 1,
    stage_entered_at: new Date(Date.now() - 3 * 3_600_000).toISOString(),
    received_at: "2026-11-10T09:00:00Z",
    assigned_underwriter: null,
    waiting_on_broker_since: null,
    waiting_reason: null,
    is_renewal: false,
    simulated: false,
    sic_code: null,
    office: null,
    industry_type: null,
    industry_missing: "no_appetite_version",
    score: null,
    score_state: null,
    tier: null,
    reasons: [],
    ...overrides,
  };
}

const filters: QueueFilters = {
  stages: [
    { stage: "received", label: "Received", count: 1 },
    { stage: "triaged", label: "Triaged", count: 2 },
  ],
  lines: ["property", "general_liability"],
  brokers: [{ id: "b1", name: "Aldergate Risk Partners" }],
  offices: [],
  underwriters: [{ id: "u1", name: "Priya Venkataraman", title: null }],
};

const rows = [
  row(1, {
    assigned_underwriter: { id: "u1", name: "Priya Venkataraman", title: null },
    score: "50.00",
    score_state: "scored",
    tier: "considered",
    structure: 2,
    lines: ["property", "general_liability"],
    line_tiers: [
      { line: "property", label: "Property", tier: "undesirable" },
      { line: "general_liability", label: "General liability", tier: "preferred" },
    ],
    likelihood_to_bind: "Above average",
    likelihood_to_bind_words: "Aldergate bound 7 of 31 quotes in the last 24 months (23%). Book average 18%.",
    score_label: "preliminary",
    industry_type: { key: "hvac", name: "HVAC", segment: "Construction" },
    industry_missing: null,
    reasons: [
      { text: "Tier Considered: the average of property Undesirable, general liability Preferred.", helps: null, factor: "tier", link: "tier" },
      { text: "Red flag: a liquor claim (passage B4), not yet confirmed", helps: false, factor: "flags", link: "playbook:pb4" },
      { text: "Likelihood to bind above average: bound 7 of 31 quotes", helps: true, factor: "likelihood_to_bind", link: "broker:b1" },
    ],
  }),
  row(2, {
    simulated: true,
    lines: ["property", "general_liability"],
    score_state: "needs_information",
    tier: "none",
    industry_missing: "no_sic_code",
    reasons: [{ text: "Could not be evaluated: 6 rules need Industry type", helps: null, factor: "appetite", link: "missing" }],
  }),
  row(3, { stage: "received", stage_label: "Received" }),
  row(4, {
    stage: "in_review",
    stage_label: "In review",
    waiting_on_broker_since: "2026-11-12T09:00:00Z",
    waiting_reason: "Asked for loss runs",
    lines: ["property", "general_liability", "excess"],
    score_state: "decline_suggested",
    tier: "undesirable",
    structure: 2,
    line_tiers: [
      { line: "property", label: "Property", tier: "undesirable" },
      { line: "general_liability", label: "General liability", tier: "undesirable" },
      { line: "excess", label: "Excess", tier: "undesirable" },
    ],
    likelihood_to_bind: "Not enough history",
    score_label: "recalculated",
    reasons: [
      { text: "Property: Undesirable, suggested: decline this line (HVAC: property)", helps: false, factor: "tier", link: "rule:r1", decline: true },
      { text: "General liability: Undesirable, suggested: decline this line (HVAC: GL)", helps: false, factor: "tier", link: "rule:r2", decline: true },
      { text: "Excess: Undesirable, suggested: decline this line (HVAC: excess)", helps: false, factor: "tier", link: "rule:r3", decline: true },
      { text: "Likelihood to bind: not enough history", helps: null, factor: "likelihood_to_bind", link: "broker:b1" },
    ],
  }),
];

// Which rows each tab holds, as the API decides it.
const TAB_ROWS: Record<string, (r: SubmissionListItem) => boolean> = {
  arriving: (r) => r.stage === "received",
  to_work: (r) => r.stage === "triaged",
  in_review: (r) => r.stage === "in_review",
  waiting: (r) => r.waiting_on_broker_since !== null,
};
let tabs: QueueTabCount[] = [
  { key: "arriving", label: "Arriving", count: 1 },
  { key: "to_work", label: "To work", count: 2 },
  { key: "in_review", label: "In review", count: 0 },
  { key: "waiting", label: "Waiting on broker", count: 1 },
];

let requests: URL[];
/** The person's saved views of the queue, and the views saved or deleted during a test. */
let views: SavedView[] = [];
let saved: { name: string; state: Record<string, string> }[];
let deletedViews: string[];
let currentMe: Me;
let filtersFail = false;

beforeEach(() => {
  requests = [];
  views = [];
  saved = [];
  deletedViews = [];
  currentMe = me;
  filtersFail = false;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      requests.push(url);
      let body: unknown;
      if (url.pathname === "/api/views" && init?.method === "POST") {
        const view = JSON.parse(String(init.body)) as { name: string; state: Record<string, string> };
        saved.push(view);
        body = { id: "new", screen: "queue", created_at: "", ...view };
      } else if (url.pathname.startsWith("/api/views/") && init?.method === "DELETE") {
        const id = url.pathname.slice("/api/views/".length);
        deletedViews.push(id);
        views = views.filter((v) => v.id !== id);
        return new Response(null, { status: 204 });
      } else if (url.pathname === "/api/me") body = currentMe;
      else if (url.pathname === "/api/views") body = views;
      else {
        const params = url.searchParams;
        const options = params.get("include_filters") !== "false";
        if (filtersFail && options) return new Response(JSON.stringify({ detail: "The filters are down" }), { status: 500 });
        const tab = params.get("tab") ?? (tabs.find((t) => t.key === "to_work")?.count ? "to_work" : "arriving");
        const inTab = TAB_ROWS[tab] ?? (() => false);
        const broker = params.get("broker_id");
        const items = rows.filter((r) => inTab(r) && (!broker || r.broker.id === broker));
        const results = { items, total: items.length, page: 1, page_size: 50 } satisfies SubmissionPage;
        const own = options && !params.has("anyone") && !params.has("unassigned") && filters.underwriters.some((u) => u.id === currentMe.id);
        body = url.pathname === "/api/submissions/queue" ? {
          filters: options ? filters : null, tabs, tab, results,
          underwriter_id: params.get("underwriter_id") ?? (own ? currentMe.id : null),
          sort: params.get("sort") ?? (tab === "to_work" ? "priority" : "time_in_stage"),
          industries: [{ key: "hvac", name: "HVAC", segment: "Construction" }],
        } : results;
      }
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

/** The address the queue is at, as the page last wrote it, read back with `address()`. */
function AddressProbe() {
  return <output data-testid="address">{useLocation().search}</output>;
}
const address = () => new URLSearchParams(screen.getByTestId("address").textContent ?? "");

function renderQueue(path = "/queue") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <AddressProbe />
        <AuthProvider>
          <WorkQueuePage />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const lastQueueRequest = () =>
  requests.filter((url) => url.pathname === "/api/submissions/queue").at(-1)!.searchParams;

const optionsButton = () => screen.getByRole("button", { name: /^View options/ });
const compactHidden = "office,underwriter,time_in_stage,industry_type,sic_code,stage";

describe("WorkQueuePage", () => {
  it("opens To work with seven columns and the optional controls folded", async () => {
    renderQueue();
    expect(await screen.findByText("Insured 1 LLC")).toBeInTheDocument();
    expect(screen.getByText("2 submissions")).toBeInTheDocument();
    expect(lastQueueRequest().has("tab")).toBe(false);
    expect(requests.filter((url) => url.pathname.startsWith("/api/submissions")).map((url) => url.pathname))
      .toEqual(["/api/submissions/queue"]);
    expect(screen.getByRole("button", { name: "To work 2" })).toHaveAttribute("aria-current", "page");
    // A tab whose rows wait on a person shows its count with the waiting mark; others do not.
    expect(screen.getByRole("button", { name: "Arriving 1" }).querySelector('[data-mark="waiting"]')).not.toBeNull();
    expect(screen.getByRole("button", { name: "To work 2" }).querySelector("[data-mark]")).toBeNull();

    const headers = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual(["Score", "Tier", "Likelihood to bind", "Insured", "Broker", "Lines", "Effective"]);
    expect(optionsButton()).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("button", { name: "Export" })).not.toBeInTheDocument();

    const first = within(screen.getAllByRole("row")[1]!);
    // The reference is not a second line under the name: it is heard after the link, and
    // shown under the name on hover. The link's name stays the insured's.
    const link = first.getByRole("link", { name: "Insured 1 LLC" });
    expect(link).toHaveAttribute("href", "/submissions/s1");
    expect(link.parentElement).toHaveAttribute("title", "Insured 1 LLC\nSUB-2026-00001");
    expect(first.getByText("SUB-2026-00001")).toHaveClass("sr-only");
    expect(first.getByText("Aldergate Risk Partners")).toHaveAttribute("title", "Aldergate Risk Partners");
    expect(first.getByText("Dec 1, 2026")).toBeInTheDocument();
    expect(first.queryByText("Triaged")).not.toBeInTheDocument();
    expect(first.queryByText("Priya Venkataraman")).not.toBeInTheDocument();
  });

  it("says Simulated in plain words on a demonstration case's row, and nothing on any other", async () => {
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    const [, first, second] = screen.getAllByRole("row");
    expect(within(first!).queryByText("Simulated")).not.toBeInTheDocument();
    const mark = within(second!).getByText("Simulated");
    // A routine state, not a signal: no chip, no tint, no icon.
    expect(mark).toHaveClass("text-muted-foreground");
    expect(mark.closest("[data-mark]")).toBeNull();
    expect(mark.querySelector("svg")).toBeNull();
  });

  it("shows a short code for every line, each named in full on hover", async () => {
    renderQueue();
    const name = await screen.findByText("Insured 2 LLC");
    const lines = within(name.closest("tr")!).getByRole("list", { name: "Lines" });
    expect(within(lines).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Prop", "GL"]);
    expect(lines).toHaveAttribute("title", "Property, General liability");
  });

  it("shows a hidden column again from the column chooser", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    await user.click(optionsButton());
    await user.click(screen.getByText("Columns"));
    await user.click(screen.getByRole("checkbox", { name: "Assigned to" }));
    expect(screen.getByRole("columnheader", { name: "Assigned to" })).toBeInTheDocument();
    expect(within(screen.getAllByRole("row")[1]!).getByText("Priya Venkataraman")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Time in stage" })).not.toBeInTheDocument();
    expect(address().get("hide")).toBe("office,time_in_stage,industry_type,sic_code,stage");
    await user.click(screen.getByRole("checkbox", { name: "Assigned to" }));
    expect(address().get("hide")).toBeNull();
    for (const name of ["Assigned to", "Time in stage", "Office", "Industry type", "SIC code", "Stage"]) {
      await user.click(screen.getByRole("checkbox", { name }));
    }
    expect(address().get("hide")).toBe("none");
    expect(screen.getByRole("columnheader", { name: "Time in stage" })).toBeInTheDocument();
  });

  it("opens an underwriter's queue on their own work, and Anyone shows everyone's", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    expect(lastQueueRequest().has("anyone")).toBe(false);
    expect(lastQueueRequest().has("underwriter_id")).toBe(false);
    const select = screen.getByRole("combobox", { name: "Assigned to" });
    expect(select).toHaveValue("u1");
    expect(address().get("underwriter")).toBeNull();

    await user.selectOptions(select, "anyone");
    await waitFor(() => expect(lastQueueRequest().get("anyone")).toBe("true"));
    expect(address().get("underwriter")).toBe("anyone");
    // Back to their own work: the default, so the address says nothing.
    await user.selectOptions(select, "u1");
    await waitFor(() => expect(lastQueueRequest().has("anyone")).toBe(false));
    expect(address().get("underwriter")).toBeNull();
  });

  it("reads a view saved before the defaults as it meant then: anyone's work, every column", async () => {
    const user = userEvent.setup();
    views = [
      { id: "v1", screen: "queue", name: "Old view", state: { tab: "to_work" }, created_at: "2026-11-20T09:00:00Z" },
    ];
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    await user.click(optionsButton());
    await user.selectOptions(screen.getByRole("combobox", { name: "Saved views" }), "v1");
    await waitFor(() => expect(lastQueueRequest().get("underwriter_id")).toBeNull());
    expect(address().get("underwriter")).toBe("anyone");
    expect(address().get("hide")).toBe("none");
    expect(screen.getByRole("columnheader", { name: "Assigned to" })).toBeInTheDocument();
    // Applied, it is the view in use.
    expect(screen.getByRole("combobox", { name: "Saved views" })).toHaveValue("v1");
    await user.click(optionsButton());
    expect(optionsButton()).toHaveTextContent("Old view");
  });

  it("reads a view saved under the first column defaults with those three columns hidden", async () => {
    const user = userEvent.setup();
    views = [
      { id: "v2", screen: "queue", name: "Today's", state: { tab: "to_work" }, created_at: "2026-11-21T14:00:00Z" },
    ];
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    await user.click(optionsButton());
    await user.selectOptions(screen.getByRole("combobox", { name: "Saved views" }), "v2");
    await waitFor(() => expect(address().get("hide")).toBe("office,underwriter,time_in_stage"));
    expect(screen.queryByRole("columnheader", { name: "Office" })).not.toBeInTheDocument();
  });

  it("saves a view with whose work and which columns it shows", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    await user.click(optionsButton());
    await user.click(screen.getByRole("button", { name: "Save this view" }));
    await user.type(screen.getByRole("textbox", { name: "Name of the view" }), "Mine");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]!.state).toMatchObject({ underwriter: "u1", hide: compactHidden });
  });

  it("shows the queue, everyone's, when the filters cannot be loaded", async () => {
    filtersFail = true;
    renderQueue();
    expect(await screen.findByText("Insured 1 LLC")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/Could not load the filters, so the queue shows everyone/);
    expect(lastQueueRequest().get("underwriter_id")).toBeNull();
  });

  it("does not claim everyone's work when the address names whose, and the filters fail", async () => {
    filtersFail = true;
    renderQueue("/queue?underwriter=u1");
    await screen.findByText("Insured 1 LLC");
    expect(screen.getByRole("alert")).toHaveTextContent("Could not load the filters:");
    expect(screen.getByRole("alert")).not.toHaveTextContent(/everyone/);
    expect(lastQueueRequest().get("underwriter_id")).toBe("u1");
  });

  it("gives someone who is not an underwriter everyone's work and no office column", async () => {
    const before = filters.underwriters;
    filters.underwriters = [{ id: "u2", name: "Halima Osei", title: null }];
    try {
      renderQueue();
      await screen.findByText("Insured 1 LLC");
      expect(lastQueueRequest().get("underwriter_id")).toBeNull();
      expect(screen.getByRole("combobox", { name: "Assigned to" })).toHaveValue("anyone");
      expect(screen.queryByRole("option", { name: "Assigned to me" })).not.toBeInTheDocument();
      expect(screen.queryByRole("columnheader", { name: "Office" })).not.toBeInTheDocument();
      expect(screen.getByRole("columnheader", { name: "Industry type" })).toBeInTheDocument();
      expect(screen.getByRole("columnheader", { name: "Stage" })).toBeInTheDocument();
    } finally {
      filters.underwriters = before;
    }
  });

  it("opens More filters when the address brings a filter it holds", async () => {
    renderQueue("/queue?broker=b1");
    await screen.findByText("Insured 1 LLC");
    expect(screen.getByRole("combobox", { name: "Broker" })).toHaveValue("b1");
    expect(screen.getByRole("button", { name: "More filters, 1 in use" })).toHaveAttribute("aria-expanded", "true");
  });

  it("shows every column when the address says none is hidden", async () => {
    renderQueue("/queue?hide=none");
    await screen.findByText("Insured 1 LLC");
    const headers = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual([
      "Score", "Tier", "Likelihood to bind", "Insured", "Broker", "Office", "Lines", "Industry type", "SIC code",
      "Effective", "Stage", "Assigned to", "Time in stage",
    ]); // prettier-ignore
    const first = within(screen.getAllByRole("row")[1]!);
    expect(first.getByText("HVAC")).toBeInTheDocument();
    expect(within(screen.getAllByRole("row")[2]!).getByText("unknown: no SIC code")).toBeInTheDocument();
    expect(first.getByText("Priya Venkataraman")).toBeInTheDocument();
    expect(first.getByText("3h")).toBeInTheDocument();
    expect(screen.getAllByText("Unassigned").length).toBeGreaterThan(0);
  });

  it("orders To work by priority, and every other tab by time in stage", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    expect(lastQueueRequest().has("sort")).toBe(false);
    expect(lastQueueRequest().get("order")).toBe("desc");
    await user.click(screen.getByRole("button", { name: "Arriving 1" }));
    await waitFor(() => expect(lastQueueRequest().get("tab")).toBe("arriving"));
    expect(lastQueueRequest().has("sort")).toBe(false);
    expect(lastQueueRequest().get("order")).toBe("desc");
  });

  it("shows the tier, each line in its tier's colour, the score and the likelihood to bind, and the reasons on hover", async () => {
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    const first = within(screen.getAllByRole("row")[1]!);
    expect(first.getByText("50")).toBeInTheDocument();
    // A 50 no AI check stands behind says so.
    expect(first.getByText("Preliminary")).toBeInTheDocument();
    // The submission's tier in its own fill, with its word.
    expect(first.getByText("Considered")).toHaveAttribute("data-tier", "considered");
    expect(first.getByText("Considered")).toHaveClass("bg-tier-considered", "text-tier-ink");
    // Each line is its code alone in its tier's colour, with no fill; the tier's word is its
    // hover text and its name for a screen reader, never written in the cell.
    const lines = first.getByRole("list", { name: "Lines" });
    expect(within(lines).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Prop", "GL"]);
    expect(within(lines).queryByText(/Undesirable|Preferred/)).not.toBeInTheDocument();
    const property = within(lines).getByRole("img", { name: "Property: Undesirable" });
    expect(property).toHaveTextContent(/^Prop$/);
    expect(property).toHaveAttribute("title", "Property: Undesirable");
    expect(property).toHaveAttribute("data-tier", "undesirable");
    expect(property).toHaveClass("text-tier-undesirable");
    expect(property.className).not.toMatch(/\bbg-tier-/);
    expect(within(lines).getByLabelText("General liability: Preferred")).toHaveAttribute("data-tier", "preferred");
    expect(lines).toHaveAttribute("title", "Property: Undesirable, General liability: Preferred");
    expect(linesExportText(rows[0]!)).toBe("Property (Undesirable); General liability (Preferred)");
    expect(first.getByText("Above average")).toHaveAttribute("title", expect.stringContaining("bound 7 of 31"));
    // Hovering the score shows its reasons, one list for each reading.
    await userEvent.setup().hover(first.getByText("50"));
    const tooltip = await screen.findByRole("tooltip");
    expect(within(tooltip).getByText("Appetite tier")).toBeInTheDocument();
    expect(within(tooltip).getByText("Score")).toBeInTheDocument();
    expect(within(tooltip).getByText("Likelihood to bind")).toBeInTheDocument();
    expect(within(tooltip).getByText(/Red flag: a liquor claim/)).toBeInTheDocument();
    // In place of a score, the state in short words; the full words on hover and for
    // screen readers. Its tier is unknown, drawn plainly.
    const second = within(screen.getAllByRole("row")[2]!);
    expect(second.getByText("Needs info")).toHaveAttribute("aria-hidden");
    expect(second.getByText("Needs information")).toHaveClass("sr-only");
    expect(second.getByText("Unknown")).toHaveAttribute("data-tier", "none");
    expect(second.queryByText("Preliminary")).not.toBeInTheDocument();
    fireEvent.keyDown(first.getByText("50"), { key: "Escape" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("draws a line whose tier is unknown as its code in plain words, and says so", async () => {
    const unknown = row(5, {
      score: "50.00",
      score_state: "scored",
      tier: "preferred",
      structure: 2,
      lines: ["property", "general_liability"],
      line_tiers: [
        { line: "property", label: "Property", tier: "preferred" },
        { line: "general_liability", label: "General liability", tier: "none" },
      ],
      score_label: "recalculated",
    });
    rows.push(unknown);
    try {
      renderQueue();
      const cell = within((await screen.findByText("Insured 5 LLC")).closest("tr")!);
      const lines = cell.getByRole("list", { name: "Lines" });
      expect(within(lines).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Prop", "GL"]);
      const gl = within(lines).getByRole("img", { name: "General liability: tier unknown" });
      expect(gl).toHaveAttribute("title", "General liability: tier unknown");
      expect(gl).toHaveAttribute("data-tier", "none");
      expect(gl).toHaveClass("text-muted-foreground");
      expect(gl.className).not.toMatch(/bg-tier/);
    } finally {
      rows.pop();
    }
    expect(linesExportText(unknown)).toBe("Property (Preferred); General liability (tier unknown)");
  });

  it("says a score kept from the earlier structure is of the earlier structure, on screen and in the export", async () => {
    const kept = row(5, { score: "72.00", score_state: "scored", tier: "attractive", structure: 1, score_label: null });
    rows.push(kept);
    try {
      renderQueue();
      const cell = within((await screen.findByText("Insured 5 LLC")).closest("tr")!);
      expect(cell.getByText("72")).toBeInTheDocument();
      expect(cell.getByText("earlier structure")).toBeInTheDocument();
      const first = within(screen.getAllByRole("row")[1]!);
      expect(first.queryByText("earlier structure")).not.toBeInTheDocument();
    } finally {
      rows.pop();
    }
    expect(scoreExportText(kept)).toBe("72 (earlier structure)");
    expect(scoreExportText(rows[0]!)).toBe("50 (Preliminary)");
  });

  it("lists every line's decline reason on hovering \"decline suggested\"", async () => {
    renderQueue("/queue?tab=waiting");
    const name = await screen.findByText("Insured 4 LLC");
    const row = within(name.closest("tr")!);
    await userEvent.setup().hover(row.getByText("Decline?"));
    const tooltip = await screen.findByRole("tooltip");
    expect(within(tooltip).getByText("Decline suggested")).toBeInTheDocument();
    const listed = within(within(tooltip).getByRole("list", { name: "Every decline suggested" })).getAllByRole("listitem");
    expect(listed.map((li) => li.textContent)).toEqual([
      "Property: Undesirable, suggested: decline this line (HVAC: property)",
      "General liability: Undesirable, suggested: decline this line (HVAC: GL)",
      "Excess: Undesirable, suggested: decline this line (HVAC: excess)",
    ]);
  });

  it("offers the appetite guide's four tiers and unknown in the tier filter", async () => {
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    const options = within(screen.getByRole("combobox", { name: "Tier" })).getAllByRole("option");
    expect(options.map((o) => [o.getAttribute("value"), o.textContent])).toEqual([
      ["", "Any tier"],
      ["preferred", "Preferred"],
      ["considered", "Considered"],
      ["na", "N/A"],
      ["undesirable", "Undesirable"],
      ["none", "Unknown"],
    ]);
  });

  it("filters by industry type, tier, score and renewal through the API", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    await user.selectOptions(screen.getByRole("combobox", { name: "Tier" }), "undesirable");
    await waitFor(() => expect(lastQueueRequest().get("tier")).toBe("undesirable"));
    // Search, lines and tier are in view; the rest are behind "More filters".
    expect(screen.queryByRole("combobox", { name: "Score" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "More filters" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Score" }), "decline_suggested");
    await waitFor(() => expect(lastQueueRequest().get("score_state")).toBe("decline_suggested"));
    await user.selectOptions(screen.getByRole("combobox", { name: "Renewal" }), "true");
    await waitFor(() => expect(lastQueueRequest().get("renewal")).toBe("true"));
    await screen.findByRole("option", { name: "HVAC" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Industry type" }), "hvac");
    await waitFor(() => expect(lastQueueRequest().get("industry_type")).toBe("hvac"));
    // Closed again, the button counts the filters it holds that are in use.
    await user.click(screen.getByRole("button", { name: /More filters/ }));
    expect(screen.getByRole("button", { name: "More filters, 3 in use" })).toHaveAttribute("aria-expanded", "false");
  });

  it("sorts through the API when a column header is clicked", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");

    await user.click(screen.getByRole("button", { name: "Insured" }));
    await waitFor(() => expect(lastQueueRequest().get("sort")).toBe("insured"));
    expect(lastQueueRequest().get("order")).toBe("asc");
    expect(screen.getByRole("columnheader", { name: "Insured" })).toHaveAttribute(
      "aria-sort",
      "ascending",
    );

    await user.click(screen.getByRole("button", { name: "Insured" }));
    await waitFor(() => expect(lastQueueRequest().get("order")).toBe("desc"));
  });

  it("opens on the first tab with work when To work is empty", async () => {
    const before = tabs;
    tabs = tabs.map((t) => (t.key === "to_work" ? { ...t, count: 0 } : t));
    try {
      renderQueue();
      expect(await screen.findByText("Insured 3 LLC")).toBeInTheDocument();
      expect(lastQueueRequest().has("tab")).toBe(false);
      expect(screen.getByRole("button", { name: "Arriving 1" })).toHaveAttribute(
        "aria-current",
        "page",
      );
    } finally {
      tabs = before;
    }
  });

  describe("the way on", () => {
    const count = (counts: Partial<Record<string, number>>, others = 0) =>
      tabs.map((t) => ({ ...t, count: counts[t.key] ?? others }));
    const manager = { ...me, permissions: ["submission:read", "submission:assign", "triage:decide"] };
    beforeEach(() => {
      currentMe = { ...me, permissions: ["submission:read", "triage:decide", "handoff:decide"] };
    });
    const before = { tabs, rows: [...rows] };
    afterEach(() => {
      tabs = before.tabs;
      rows.splice(0, rows.length, ...before.rows);
    });
    const choose = "Choose a file: click the insured\u2019s name.";

    it("points behind the name of the first file that is the reader's, and says what to click", async () => {
      tabs = count({ to_work: 4, in_review: 3 });
      renderQueue();
      expect(await screen.findByText(choose)).toBeVisible();
      expect(nexts()).toEqual(["Insured 1 LLC"]);
      expect(screen.getByRole("link", { name: "Insured 1 LLC" }).lastElementChild).toHaveAttribute("data-next-tag", "left");
    });

    it("waits 150 milliseconds for a mouse anywhere in the row and cancels on leaving or closing", async () => {
      rows.push(row(6, { assigned_underwriter: rows[0]!.assigned_underwriter }));
      renderQueue();
      const row6 = (await screen.findByText("Insured 6 LLC")).closest("tr")!;
      const cell = within(row6).getByText("Aldergate Risk Partners");
      vi.useFakeTimers();
      try {
        fireEvent.pointerOver(cell, { pointerType: "mouse" });
        await act(() => vi.advanceTimersByTimeAsync(149));
        expect(nexts()).toEqual(["Insured 1 LLC"]);
        await act(() => vi.advanceTimersByTimeAsync(1));
        expect(nexts()).toEqual(["Insured 6 LLC"]);
        const outside = screen.getByRole("table").closest(".overflow-hidden")!.parentElement!;
        fireEvent.pointerLeave(outside);
        fireEvent.pointerOver(cell, { pointerType: "mouse" });
        fireEvent.pointerLeave(outside);
        await act(() => vi.advanceTimersByTimeAsync(150));
        expect(nexts()).toEqual(["Insured 1 LLC"]);
        const begin = vi.spyOn(window, "setTimeout");
        const end = vi.spyOn(window, "clearTimeout");
        fireEvent.pointerOver(cell, { pointerType: "mouse" });
        const pending = begin.mock.results.at(-1)!.value;
        end.mockClear();
        cleanup();
        expect(end).toHaveBeenCalledWith(pending);
      } finally {
        vi.restoreAllMocks();
        vi.useRealTimers();
      }
    });

    it("keeps a reader who cannot decide off the path even on a file still assigned to them", async () => {
      currentMe = me;
      renderQueue();
      await screen.findByText(choose);
      expect(nexts()).toEqual([]);
    });

    it("has the way to In review without a label for everyone’s files", async () => {
      tabs = count({ in_review: 2 });
      rows.length = 0;
      currentMe = { ...manager, id: "u8" };
      renderQueue("/queue?tab=to_work");
      expect(await screen.findByText("No files to decide right now. 2 files are in review.")).toBeVisible();
      expect(screen.getByRole("button", { name: "Open In review" })).toBeVisible();
      expect(nexts()).toEqual([]);
    });

    it("does the same in review", async () => {
      tabs = count({ in_review: 1 });
      rows.splice(0, rows.length, row(7, { stage: "in_review", assigned_underwriter: { id: "u1", name: "Priya Venkataraman", title: null } }));
      renderQueue("/queue?tab=in_review");
      expect(await screen.findByText(choose)).toBeVisible();
      expect(nexts()).toEqual(["Insured 7 LLC"]);
    });

    it("goes along with the pointer to the reader's other files only and back, and moves in each place", async () => {
      testClock({ runs: true });
      rows.push(row(6, { assigned_underwriter: rows[0]!.assigned_underwriter }));
      renderQueue();
      const link = (n: number) => screen.getByRole("link", { name: `Insured ${n} LLC` });
      await screen.findByText(choose);
      await later(500);
      expect(moves()).toEqual(["Insured 1 LLC"]);
      fireEvent.pointerOver(link(2), { pointerType: "mouse" });
      fireEvent.pointerOver(link(6), { pointerType: "touch" });
      expect(nexts()).toEqual(["Insured 1 LLC"]);
      fireEvent.pointerOver(link(6), { pointerType: "mouse" });
      await later(150);
      expect(nexts()).toEqual(["Insured 6 LLC"]);
      await later(500);
      expect(moves()).toEqual(["Insured 6 LLC"]);
      fireEvent.pointerOver(link(2), { pointerType: "mouse" });
      await later(300);
      expect(moves()).toEqual(["Insured 6 LLC"]);
      fireEvent.pointerLeave(screen.getByRole("table").closest(".overflow-hidden")!.parentElement!);
      expect(nexts()).toEqual(["Insured 1 LLC"]);
      await later(500);
      expect(moves()).toEqual(["Insured 1 LLC"]);
    });

    it("stands still beside the message that not every chosen file could be assigned", async () => {
      testClock({ runs: true });
      currentMe = manager;
      renderQueue();
      await userEvent.click(await screen.findByRole("checkbox", { name: "Choose SUB-2026-00001" }));
      await later(500);
      expect(moves()).toEqual(["Insured 1 LLC"]);
      const usual = vi.mocked(fetch).getMockImplementation()!;
      vi.mocked(fetch).mockImplementation((input, init) => init?.method === "POST"
        ? Promise.resolve(Response.json({ detail: "It was handed off" }, { status: 409 })) : usual(input, init));
      const assign = within(screen.getByRole("group", { name: "Assign the chosen submissions" }));
      await userEvent.selectOptions(assign.getByRole("combobox"), "nobody");
      await userEvent.click(assign.getByRole("button", { name: "Assign" }));
      expect(await screen.findByRole("alert")).toHaveTextContent("1 submission not assigned, still chosen: It was handed off");
      await later(1000);
      expect(nexts()).toEqual(["Insured 1 LLC"]);
      expect(moves()).toEqual([]);
    });

    it("goes along with the keyboard, and stays in the first row for a finger", async () => {
      testClock({ runs: true });
      rows.push(row(6, { assigned_underwriter: rows[0]!.assigned_underwriter }));
      renderQueue();
      await screen.findByText(choose);
      const link = screen.getByRole("link", { name: "Insured 6 LLC" });
      fireEvent.pointerOver(link, { pointerType: "touch" });
      await later(300);
      expect(nexts()).toEqual(["Insured 1 LLC"]);
      act(() => link.focus());
      await later(300);
      expect(nexts()).toEqual(["Insured 6 LLC"]);
      for (const name of [screen.getByRole("link", { name: "Insured 1 LLC" }), link]) {
        fireEvent.keyDown(document.activeElement!, { key: "Tab" });
        act(() => name.focus());
        await later(150);
        await later(500);
        expect(moves()).toEqual([name.firstElementChild!.textContent]);
      }
      // Another place in the table is not the way out of it.
      act(() => screen.getByRole("button", { name: "Insured" }).focus());
      await later(500);
      expect(moves()).toEqual(["Insured 6 LLC"]);
      act(() => screen.getByRole("textbox", { name: /Search/ }).focus());
      expect(nexts()).toEqual(["Insured 1 LLC"]);
      await later(500);
      expect(moves()).toEqual(["Insured 1 LLC"]);
    });

    it("goes on without a break under a pointer over the name that already has the label", async () => {
      testClock({ runs: true });
      renderQueue();
      const name = await screen.findByRole("link", { name: "Insured 1 LLC" });
      expect(name.closest(".overflow-hidden")!.parentElement).toHaveClass("[&_.insured]:min-w-60");
      await later(500);
      fireEvent.pointerOver(name, { pointerType: "mouse" });
      await later(150);
      expect(moves()).toEqual(["Insured 1 LLC"]);
    });

    it("reserves no extra room for the label with the switch off", async () => {
      localStorage.setItem("uw.next-step." + me.organisation.id + "." + me.id, "off");
      renderQueue();
      const name = await screen.findByRole("link", { name: "Insured 1 LLC" });
      expect(nexts()).toEqual([]);
      expect(name.closest(".overflow-hidden")!.parentElement).not.toHaveClass("[&_.insured]:min-w-60");
    });

    it("does not use the previous counts while the next queue loads", async () => {
      tabs = count({ in_review: 2 });
      rows.length = 0;
      renderQueue("/queue?tab=to_work");
      await screen.findByRole("button", { name: "Open In review" });
      vi.mocked(fetch).mockReturnValue(new Promise(() => {}));
      await userEvent.click(screen.getByRole("button", { name: "Insured" }));
      expect(screen.queryByRole("button", { name: "Open In review" })).toBeNull();
      expect(nexts()).toEqual([]);
    });

    it("does not say nothing waits on a different tab with work still to decide", async () => {
      tabs = count({ to_work: 2 });
      renderQueue("/queue?tab=waiting");
      await screen.findByRole("button", { name: "To work 2" });
      expect(screen.queryByText("Nothing waits for your decision right now.")).toBeNull();
      expect(nexts()).toEqual([]);
    });

    it("does not offer In review on a page beyond the last page of To work", async () => {
      tabs = count({ to_work: 1, in_review: 2 });
      rows.splice(0);
      renderQueue("/queue?tab=to_work&page=2");
      await screen.findByRole("button", { name: "To work 1" });
      expect(screen.getByText("Nothing in to work right now.")).toBeVisible();
      expect(screen.queryByRole("button", { name: "Open In review" })).toBeNull();
      expect(nexts()).toEqual([]);
    });

    it("keeps the name and the empty sentence before any tab is known", async () => {
      tabs = tabs.filter((tab) => tab.key !== "arriving");
      rows.splice(0);
      renderQueue("/queue?tab=arriving");
      await screen.findByText("Nothing here right now.");
      expect(screen.getByRole("table", { name: "Work queue" })).toBeVisible();
    });

    it("stays put when a manager reaches the checkbox of another eligible row", async () => {
      currentMe = manager;
      rows.push(row(6, { assigned_underwriter: rows[0]!.assigned_underwriter }));
      renderQueue();
      const name = await screen.findByText("Insured 6 LLC");
      const chooseRow = within(name.closest("tr")!).getByRole("checkbox");
      vi.useFakeTimers();
      try {
        act(() => chooseRow.focus());
        await act(() => vi.advanceTimersByTimeAsync(150));
        expect(nexts()).toEqual(["Insured 1 LLC"]);
      } finally {
        vi.useRealTimers();
      }
    });

    it("uses the right to hand off, not to start, for the In review tab", async () => {
      currentMe = manager;
      rows.push(row(7, { stage: "in_review", assigned_underwriter: rows[0]!.assigned_underwriter }));
      renderQueue("/queue?tab=in_review");
      await screen.findByText("Insured 7 LLC");
      expect(nexts()).toEqual([]);
    });

    it("does not offer a row from the previous queue as the next file", async () => {
      renderQueue("/queue?tab=to_work");
      await screen.findByText(choose);
      const usual = vi.mocked(fetch).getMockImplementation()!;
      vi.mocked(fetch).mockImplementation((input, init) =>
        String(input).includes("/submissions/queue") ? new Promise(() => {}) : usual(input, init));
      await userEvent.click(screen.getByRole("button", { name: "Insured" }));
      expect(screen.getByText("Insured 1 LLC")).toBeVisible();
      expect(screen.queryByText(choose)).toBeNull();
      expect(nexts()).toEqual([]);
    });

    it("is back in the first row when the one that was pointed at is no longer there", async () => {
      rows.push(row(6, { assigned_underwriter: rows[0]!.assigned_underwriter }));
      renderQueue();
      await screen.findByText(choose);
      fireEvent.pointerOver(screen.getByRole("link", { name: "Insured 6 LLC" }), { pointerType: "mouse" });
      await waitFor(() => expect(nexts()).toEqual(["Insured 6 LLC"]));
      rows.pop();
      fireEvent.click(screen.getByRole("button", { name: "Insured" }));
      await waitFor(() => expect(screen.queryByRole("link", { name: "Insured 6 LLC" })).toBeNull());
      expect(nexts()).toEqual(["Insured 1 LLC"]);
    });

    it("offers a manager without a file of their own the first that nobody has, and somebody who decides on none nothing", async () => {
      rows[0] = { ...rows[0]!, assigned_underwriter: { id: "u9", name: "Halima Osei", title: null } };
      currentMe = manager;
      renderQueue();
      await screen.findByText(choose);
      expect(nexts()).toEqual(["Insured 2 LLC"]);
      cleanup();
      currentMe = { ...manager, permissions: ["submission:read", "submission:assign"] };
      renderQueue();
      await screen.findByText(choose);
      expect(nexts()).toEqual([]);
    });

    it("leads a manager to their own file first, and an underwriter without one to nobody's", async () => {
      rows.splice(0, rows.length, row(2), row(6, { assigned_underwriter: { id: "u1", name: "Priya Venkataraman", title: null } }));
      currentMe = manager;
      renderQueue();
      await screen.findByText(choose);
      expect(nexts()).toEqual(["Insured 6 LLC"]);
      cleanup();
      rows.pop();
      currentMe = { ...me, permissions: ["submission:read", "triage:decide"] };
      renderQueue();
      await screen.findByText(choose);
      expect(nexts()).toEqual([]);
    });

    it("says nothing, and points at nothing, when the queue cannot be read", async () => {
      renderQueue("/queue?tab=to_work");
      await screen.findByText(choose);
      await userEvent.click(screen.getByRole("button", { name: "Arriving 1" }));
      await screen.findByText("Insured 3 LLC");
      const usual = vi.mocked(fetch).getMockImplementation()!;
      vi.mocked(fetch).mockImplementation(async (input, init) =>
        String(input).includes("/submissions/queue") ? new Response(JSON.stringify({ detail: "The queue is down" }), { status: 500 }) : usual(input, init));
      // Its rows from before are still in memory.
      await userEvent.click(screen.getByRole("button", { name: "To work 2" }));
      expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the queue: The queue is down");
      expect(screen.queryByText(choose)).toBeNull();
      expect(nexts()).toEqual([]);
    });

    it("on every other tab says nothing", async () => {
      rows.push(row(7, { stage: "received", assigned_underwriter: rows[0]!.assigned_underwriter }));
      renderQueue("/queue?tab=arriving");
      await screen.findByText("Insured 3 LLC");
      expect(screen.queryByText(choose)).toBeNull();
      expect(nexts()).toEqual([]);
    });

    it("leads to In review when nothing is left to decide", async () => {
      tabs = count({ in_review: 3 });
      rows.length = 0;
      renderQueue("/queue?tab=to_work");
      expect(await screen.findByText("No files to decide right now. 3 files are in review.")).toBeVisible();
      expect(nexts()).toEqual(["Open In review"]);
      expect(screen.queryByText(/^Nothing/)).toBeNull();
      await userEvent.click(screen.getByRole("button", { name: "Open In review" }));
      expect(address().get("tab")).toBe("in_review");
    });

    it("says that nothing waits for a decision, whatever tab opens", async () => {
      tabs = count({ arriving: 1 });
      rows.splice(0, 2);
      renderQueue();
      expect(await screen.findByText("Nothing waits for your decision right now.")).toBeVisible();
      expect(nexts()).toEqual([]);
      cleanup();
      rows.length = 0;
      renderQueue("/queue?tab=to_work");
      expect(await screen.findByText("Nothing waits for your decision right now.")).toBeVisible();
      expect(screen.queryByText(/^Nothing in/)).toBeNull();
      cleanup();
      tabs = count({ in_review: 1 });
      renderQueue("/queue?tab=waiting");
      expect(await screen.findByText("Nothing in waiting on broker right now.")).toBeVisible();
      expect(nexts()).toEqual([]);
      cleanup();
      renderQueue("/queue?tab=to_work");
      expect(await screen.findByText("No files to decide right now. 1 file is in review.")).toBeVisible();
    });

    it("tells somebody without any file how one comes to them", async () => {
      tabs = count({});
      rows.length = 0;
      renderQueue("/queue?tab=to_work");
      expect(await screen.findByText(/^No files are assigned to you yet\. A file comes to you when somebody assigns it to you/)).toBeVisible();
      expect(screen.queryByText("Nothing waits for your decision right now.")).toBeNull();
      expect(screen.queryByText(/^No files to decide/)).toBeNull();
      await userEvent.click(screen.getByRole("button", { name: "Show everyone\u2019s files" }));
      expect(address().get("underwriter")).toBe("anyone");
    });

    it("tells somebody who sees everybody's files, and there are none, nothing of files of their own", async () => {
      tabs = count({});
      rows.length = 0;
      currentMe = { ...manager, id: "u8" };
      renderQueue();
      expect(await screen.findByText("Nothing waits for your decision right now.")).toBeVisible();
      expect(screen.queryByText(/^No files are assigned to you yet/)).toBeNull();
    });

    it("keeps today's words for filters without a match", async () => {
      for (const counts of [{}, { waiting: 2 }, { in_review: 2 }]) {
        tabs = count(counts);
        renderQueue("/queue?tab=to_work&line=excess&broker=none");
        expect(await screen.findByText("0 submissions match")).toBeVisible();
        expect(screen.getByText("No submissions match these filters.")).toBeVisible();
        expect(screen.queryByText(/^(Nothing|No files)/)).toBeNull();
        expect(nexts()).toEqual([]);
        cleanup();
      }
    });
  });

  it("moves between tabs through the API", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");

    await user.click(screen.getByRole("button", { name: "Arriving 1" }));
    await waitFor(() => expect(screen.queryByText("Insured 1 LLC")).not.toBeInTheDocument());
    expect(screen.getByText("Insured 3 LLC")).toBeInTheDocument();
    expect(lastQueueRequest().get("tab")).toBe("arriving");

    await user.click(screen.getByRole("button", { name: "Waiting on broker 1" }));
    expect(await screen.findByText("Insured 4 LLC")).toBeInTheDocument();
    expect(screen.getByText("Waiting on broker", { selector: "span" })).toBeInTheDocument();
  });

  it("keeps the count and selection when switching between history and active work", async () => {
    const user = userEvent.setup();
    const before = tabs;
    tabs = [...before, { key: "bound", label: "Bound", count: 3 }, { key: "closed", label: "Closed", count: 5 }];
    try {
      renderQueue("/queue?tab=closed");
      const select = await screen.findByRole("combobox", { name: "History and all files" });
      expect(select).toHaveDisplayValue("Closed 5");
      await user.selectOptions(select, "bound");
      expect(lastQueueRequest().get("tab")).toBe("bound");
      expect(select).toHaveDisplayValue("Bound 3");
      await user.selectOptions(select, "all");
      expect(lastQueueRequest().get("tab")).toBe("all");
      expect(address().get("tab")).toBe("all");
      expect(select).toHaveDisplayValue("All 12");
      await user.click(screen.getByRole("button", { name: "To work 2" }));
      expect(select).toHaveValue("");
      expect(await screen.findByText("Insured 1 LLC")).toBeInTheDocument();
    } finally {
      tabs = before;
    }
  });

  it("preserves a portfolio return link while refining and clearing a queue", async () => {
    const user = userEvent.setup();
    currentMe = { ...me, permissions: [...me.permissions, "portfolio:read"] };
    const source = "/portfolio/over-time?by=quarter";
    renderQueue(`/queue?returnTo=${encodeURIComponent(source)}&triaged=false`);
    await screen.findByText("Insured 1 LLC");
    expect(screen.getByText("No triage result recorded")).toBeVisible();
    await user.selectOptions(screen.getByRole("combobox", { name: "Line of business" }), "property");
    expect(screen.getByRole("link", { name: "Back to Portfolio" })).toHaveAttribute("href", source);
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(screen.getByRole("link", { name: "Back to Portfolio" })).toHaveAttribute("href", source);
    expect(screen.queryByText("No triage result recorded")).not.toBeInTheDocument();
  });

  it("filters through the API and can clear the filters", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");

    await user.click(screen.getByRole("button", { name: "More filters" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Broker" }), "b1");
    await waitFor(() => expect(lastQueueRequest().get("broker_id")).toBe("b1"));
    expect(screen.getByText("2 submissions match")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => expect(lastQueueRequest().get("broker_id")).toBeNull());
  });

  it("does not bring old filters back after clearing them mid-search", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");

    await user.click(screen.getByRole("button", { name: "More filters" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Broker" }), "b1");
    await user.type(screen.getByLabelText("Search insured or reference"), "zz");
    // Clear before the delayed search update has fired, then filter again straight away.
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await user.selectOptions(screen.getByLabelText("Line of business"), "property");
    await new Promise((resolve) => setTimeout(resolve, 400));

    await waitFor(() => expect(lastQueueRequest().get("line")).toBe("property"));
    expect(lastQueueRequest().get("broker_id")).toBeNull();
    expect(lastQueueRequest().get("q")).toBeNull();
    expect(screen.getByRole("combobox", { name: "Broker" })).toHaveValue("");
    expect(screen.getByLabelText("Search insured or reference")).toHaveValue("");
  });

  it("lets a saved view applied mid-search win: the box shows the view's search, not what was typed", async () => {
    views = [
      { id: "v1", screen: "queue", name: "No search", state: { tab: "to_work", line: "property" }, created_at: "2026-11-22T09:00:00Z" },
      { id: "v2", screen: "queue", name: "Insured 1", state: { tab: "to_work", q: "Insured 1" }, created_at: "2026-11-22T09:00:00Z" },
    ];
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    await userEvent.setup().click(optionsButton());
    await screen.findByRole("option", { name: "No search" });
    const box = screen.getByLabelText("Search insured or reference");
    const savedViews = screen.getByRole("combobox", { name: "Saved views" });

    // Typed, and a view with no search applied before the box has written to the address.
    fireEvent.change(box, { target: { value: "zz" } });
    fireEvent.change(savedViews, { target: { value: "v1" } });
    await new Promise((resolve) => setTimeout(resolve, 400));
    await waitFor(() => expect(lastQueueRequest().get("line")).toBe("property"));
    expect(lastQueueRequest().get("q")).toBeNull();
    expect(box).toHaveValue("");

    // The same with a view that has a search of its own.
    fireEvent.change(box, { target: { value: "zz" } });
    fireEvent.change(savedViews, { target: { value: "v2" } });
    await new Promise((resolve) => setTimeout(resolve, 400));
    await waitFor(() => expect(lastQueueRequest().get("q")).toBe("Insured 1"));
    expect(box).toHaveValue("Insured 1");
    const searched = requests.filter((url) => url.pathname === "/api/submissions/queue").map((url) => url.searchParams.get("q"));
    expect(searched).not.toContain("zz");
  });

  it("keeps the text as typed when its own search comes back from the address", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    const box = screen.getByLabelText("Search insured or reference");
    await user.type(box, "insured ");
    await waitFor(() => expect(lastQueueRequest().get("q")).toBe("insured"));
    // The space typed last is still there to go on from.
    expect(box).toHaveValue("insured ");
  });

  it("offers an underwriter their own work and the unassigned pile", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    // In view, not behind "More filters": it is in use from the start.
    const select = screen.getByRole("combobox", { name: "Assigned to" });
    expect(within(select).getByRole("option", { name: "Assigned to me" })).toHaveValue("u1");

    await user.selectOptions(select, "unassigned");
    await waitFor(() => expect(lastQueueRequest().get("unassigned")).toBe("true"));
    expect(lastQueueRequest().get("underwriter_id")).toBeNull();
  });

  it("sends the session token with every request, never as Authorization", async () => {
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    const calls = vi.mocked(fetch).mock.calls;
    for (const [, init] of calls) {
      const headers = new Headers(init?.headers);
      expect(headers.get("X-Workbench-Session")).toBe("test-token");
      // Authorization belongs to Azure's sign-in layer in front of the review links.
      expect(headers.get("Authorization")).toBeNull();
    }
  });

  it("renders no Layout selector or Board by stage option", async () => {
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    expect(screen.queryByRole("combobox", { name: "Layout" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Board by stage" })).not.toBeInTheDocument();
  });

  it("renders the table with manager selection and clean filters when opened with layout=board", async () => {
    const user = userEvent.setup();
    currentMe = { ...me, permissions: ["submission:read", "submission:assign"] };
    renderQueue("/queue?tab=to_work&layout=board");
    await screen.findByText("Insured 1 LLC");

    expect(screen.getByRole("table", { name: "Work queue: To work" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Board by stage")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Clear filters" })).not.toBeInTheDocument();
    const moreFilters = screen.getByRole("button", { name: "More filters" });
    expect(moreFilters).toHaveAttribute("aria-expanded", "false");
    expect(moreFilters).toHaveAttribute("aria-controls", "more-filters");
    expect(document.getElementById("more-filters")).toHaveAttribute("hidden");

    expect(screen.getByRole("checkbox", { name: "Choose every row on this page" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Office" })).toBeInTheDocument();
    const chooseFirst = screen.getByRole("checkbox", { name: "Choose SUB-2026-00001" });
    expect(chooseFirst).toBeInTheDocument();
    await user.click(chooseFirst);
    expect(screen.getByRole("group", { name: "Assign the chosen submissions" })).toBeInTheDocument();
  });

  it("applies a saved view with layout=board as a table, stripping layout mid-search and preserving historical defaults", async () => {
    views = [
      {
        id: "v-board",
        screen: "queue",
        name: "Old board view",
        state: { tab: "to_work", layout: "board" },
        created_at: "2026-11-20T09:00:00Z",
      },
    ];
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    await userEvent.setup().click(optionsButton());
    await screen.findByRole("option", { name: "Old board view" });

    const box = screen.getByLabelText("Search insured or reference");
    const savedViews = screen.getByRole("combobox", { name: "Saved views" });

    fireEvent.change(box, { target: { value: "zz" } });
    fireEvent.change(savedViews, { target: { value: "v-board" } });
    await new Promise((resolve) => setTimeout(resolve, 400));

    await waitFor(() => expect(lastQueueRequest().get("underwriter_id")).toBeNull());
    expect(screen.getByRole("table", { name: "Work queue: To work" })).toBeInTheDocument();
    expect(address().get("layout")).toBeNull();
    expect(address().get("tab")).toBe("to_work");
    expect(address().get("underwriter")).toBe("anyone");
    expect(address().get("hide")).toBe("none");
    expect(address().get("q")).toBeNull();
    expect(box).toHaveValue("");
    expect(screen.getByRole("columnheader", { name: "Assigned to" })).toBeInTheDocument();
    expect(savedViews).toHaveValue("v-board");
    expect(screen.getByRole("button", { name: "Delete view" })).toBeInTheDocument();
    const searched = requests
      .filter((url) => url.pathname === "/api/submissions/queue")
      .map((url) => url.searchParams.get("q"));
    expect(searched).not.toContain("zz");
  });

  it("omits layout when saving a view from a URL that carries layout=board", async () => {
    const user = userEvent.setup();
    renderQueue("/queue?layout=board&returnTo=%2Fportfolio%2Foverview");
    await screen.findByText("Insured 1 LLC");

    await user.click(optionsButton());
    await user.click(screen.getByRole("button", { name: "Save this view" }));
    await user.type(screen.getByRole("textbox", { name: "Name of the view" }), "Table view");
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]!.state).toEqual({ underwriter: "u1", hide: compactHidden });
    expect(saved[0]!.state).not.toHaveProperty("layout");
  });

  it("deletes the selected legacy board view when another saved view shares the same table parameters", async () => {
    const user = userEvent.setup();
    views = [
      {
        id: "v-table",
        screen: "queue",
        name: "My queue",
        state: { tab: "to_work", underwriter: "u1", hide: "underwriter,time_in_stage" },
        created_at: "2026-11-25T09:00:00Z",
      },
      {
        id: "v-board",
        screen: "queue",
        name: "My queue (board)",
        state: { tab: "to_work", underwriter: "u1", hide: "underwriter,time_in_stage", layout: "board" },
        created_at: "2026-11-25T10:00:00Z",
      },
    ];
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    await user.click(optionsButton());
    await screen.findByRole("option", { name: "My queue (board)" });

    const savedViews = screen.getByRole("combobox", { name: "Saved views" });
    await user.selectOptions(savedViews, "v-board");
    await waitFor(() => expect(address().get("tab")).toBe("to_work"));
    expect(address().get("layout")).toBeNull();
    expect(savedViews).toHaveValue("v-board");

    await user.click(screen.getByRole("button", { name: "Delete view" }));
    await waitFor(() => expect(deletedViews).toEqual(["v-board"]));
    await waitFor(() => expect(screen.queryByRole("option", { name: "My queue (board)" })).not.toBeInTheDocument());
    expect(screen.getByRole("option", { name: "My queue" })).toBeInTheDocument();
  });
});

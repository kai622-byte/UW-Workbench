import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { openFile, session, type SubmissionDetail } from "@/lib/api";
import { SubmissionPage } from "@/pages/submission";

import { byKey } from "./shared";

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
  conflict_count: 1,
  custom_values: {},
  renewal_of_submission_id: null,
  fact_counts: { proposed: 12, confirmed: 0, overridden: 0 },
  attention: [
    { code: "values_disagree", severity: "warning", message: "Revenue differs", fields: [] },
  ],
  document_count: 2,
  allowed_actions: [],
};

/** What the API answers for the file; a test may change it. */
let shown: SubmissionDetail;

// The Key figures card's answer (m5m-key-figures): the API's, drawn as it comes.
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

beforeEach(() => {
  shown = submission;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      const body =
        url.pathname === "/api/submissions/s1"
          ? shown
          : url.pathname.endsWith("/clearance")
            ? { findings: [], earlier: [], cleared_at: null, cleared_by: null }
            : url.pathname.endsWith("/waiting-on")
              ? {
                  current: {
                    party: "broker", party_words: "the broker", thing: "Asked for loss runs",
                    due_on: null, since: "2026-11-12T09:00:00Z", set_by: null, overdue: false,
                  },
                  parties: [],
                } // prettier-ignore
              : url.pathname.endsWith("/renewal")
              ? { is_renewal: true, renewal_of: null, comparison: null, largest: [], candidates: [] }
              : url.pathname.endsWith("/key-figures")
              ? keyFigures
              : [];
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function renderFile(path = "/submissions/s1") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/submissions/:id" element={<SubmissionPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("the submission file", () => {
  it("opens on the overview with the header and its cards", async () => {
    renderFile();
    expect(await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" })).toBeInTheDocument();
    // The header's line, and the overview's waiting card.
    const waits = await screen.findAllByText(/Waiting on the broker for/);
    expect(waits[0]).toHaveTextContent("Asked for loss runs");
    expect(screen.getByRole("region", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByText("1 thing to check across the documents")).toBeInTheDocument();
    // Property is not requested, so there is no insured-values card.
    // (The Insured values topic is still listed, greyed.)
    expect(screen.queryByRole("heading", { name: "Insured values" })).not.toBeInTheDocument();
    // The Key figures card holds what was asked for and the revenue (depth contract 19, K8):
    // no Coverages requested card, no metric row, and the Insured card does not repeat them.
    expect(await screen.findByRole("heading", { name: "Key figures" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Coverages requested" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "At a glance" })).not.toBeInTheDocument();
    const insured = screen.getByRole("heading", { name: "Insured" }).closest("section")!;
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

  it("greys out topics with nothing in them and marks one that needs attention", async () => {
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const topics = screen.getByRole("navigation", { name: "Topics" });
    // Premises stays open on general liability, to add the first one (m5i-property, depth
    // contract 4.4); Insured values needs a property line.
    expect(screen.getByRole("button", { name: "Insured values" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Loss runs" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Vehicles" })).toBeDisabled();
    // In the header, among the topics and as an overview card.
    expect(screen.getAllByText("Renewal").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /^Files/ })).toHaveTextContent("1 thing to check");
    expect(topics).toBeInTheDocument();
  });

  it("opens a topic and keeps it in the address", async () => {
    const user = userEvent.setup();
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    await user.click(screen.getByRole("button", { name: "Insured" }));
    const region = screen.getByRole("region", { name: "Insured" });
    expect(region).toHaveTextContent("00-1234567");
    expect(region).toHaveTextContent("Annual payrollunknown");
    expect(region).toHaveTextContent("Industry typeRestaurants · Hospitality");
    expect(region).toHaveTextContent("SIC code7642");
  });

  it("opens the topic the address names", async () => {
    renderFile("/submissions/s1?topic=coverages");
    const region = await screen.findByRole("region", { name: "Coverages" });
    expect(region).toHaveTextContent("$1,000,000 each occurrence");
    expect(region).toHaveTextContent("General liability · governing state GA");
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
    const card = screen.getByRole("heading", { name: "Insured values" }).closest("section")!;
    // The overview shows each figure once (depth contract 19, K8).
    expect(card).not.toHaveTextContent("$");
    expect(card).not.toHaveTextContent(/premises, \d+ building/);
    const figures = (await screen.findByRole("heading", { name: "Key figures" })).closest("section")!;
    expect(await within(figures).findByText(/at least \$2,500,000/)).toBeInTheDocument();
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

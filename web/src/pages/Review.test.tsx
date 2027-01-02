import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";

import type {
  AllowedAction,
  DocumentInfo,
  Fact,
  FactList,
  Opened,
  Sheet,
  SubmissionDetail,
  Triage,
} from "@/lib/api";
import { session } from "@/lib/api";
import { ResultsSoFar } from "@/pages/submission/results";
import { ReviewPage } from "@/pages/Review";
import { lastChange } from "@/lib/what-changed";
import { aiCheck, doneCheck } from "@/test/ai-check";
import { changes, marked } from "@/test/changed";
import { later, testClock } from "@/test/clock";
import { moves, nexts } from "@/test/next";

const me = { id: "u1", name: "Priya Venkataraman", permissions: [], organisation: { id: "o1" } };
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: me }) }));

// The PDF renderer needs a real canvas. The test replaces it with a stand-in that says
// what it was asked to show; highlighting itself is tested in lib/locate.test.ts.
vi.mock("@/components/review/PdfViewer", () => ({
  PdfViewer: (props: { highlight: { page: number; quote: string; anchors: string[] } | null }) => (
    <div data-testid="pdf">
      {props.highlight
        ? `page ${props.highlight.page}: ${props.highlight.quote} [${props.highlight.anchors.join("|")}]`
        : "no highlight"}
    </div>
  ),
}));

const run = (provider: string, findings: DocumentInfo["latest_run"] = null) =>
  findings ?? {
    id: `run-${provider}`,
    slot: "submission_documents" as const,
    provider,
    provider_version: "1.0.0+claude-opus-5-5",
    status: "succeeded" as const,
    started_at: "2026-11-14T10:00:00Z",
    finished_at: "2026-11-14T10:00:20Z",
    error: null,
    findings: [],
    value_count: 3,
    confidence: "0.900",
    low_confidence_count: 0,
  };

const documents: DocumentInfo[] = [
  {
    id: "d-app",
    filename: "acme_application.pdf",
    content_type: "application/pdf",
    type: "application",
    format: "pdf",
    size_bytes: 20_000,
    page_count: 1,
    classification: null,
    classified_as: null,
    type_set_by_user_id: null,
    already_read: false,
    submission_id: "s1",
    inbound_email_id: "e1",
    latest_run: run("builtin"),
  },
  {
    id: "d-loss",
    filename: "acme_loss_runs.xlsx",
    content_type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    type: "loss_run",
    format: "spreadsheet",
    size_bytes: 9_000,
    page_count: 1,
    classification: null,
    classified_as: null,
    type_set_by_user_id: null,
    already_read: false,
    submission_id: "s1",
    inbound_email_id: "e1",
    latest_run: {
      ...run("builtin")!,
      slot: "loss_runs",
      findings: [
        {
          code: "totals_disagree",
          severity: "error",
          message: "Claims add up to 4,600.00 paid, but the loss run states 5,000.00",
          fields: ["loss_run.total_paid"],
        },
      ],
    },
  },
];

function fact(overrides: Partial<Fact>): Fact {
  return {
    id: "f",
    subject_type: "insured",
    subject_id: "i1",
    subject_label: "Insured",
    field: "legal_name",
    label: "Legal name",
    value: "Acme Print LLC",
    value_type: "text",
    choices: [],
    status: "proposed",
    confidence: "0.970",
    source_type: "document",
    document_id: "d-app",
    page: 1,
    cell: null,
    quote: "Acme Print LLC",
    provider: "builtin",
    provider_version: "1.0.0+claude-opus-5-5",
    evidence: "verified",
    flags: [],
    original_value: null,
    override_reason: null,
    reviewed_by: null,
    reviewed_at: null,
    ...overrides,
  };
}

const initialFacts: Fact[] = [
  fact({ id: "f-name" }),
  fact({
    id: "f-tax",
    field: "tax_id",
    label: "Federal tax ID",
    value: "00-0000001",
    quote: "00-0000001",
    evidence: "not_found",
    confidence: "0.300",
    flags: ["The quoted text was not found at page 1"],
  }),
  fact({
    id: "f-revenue",
    field: "annual_revenue",
    label: "Annual revenue",
    value: "1250000",
    value_type: "money",
    quote: "$1,250,000",
  }),
  fact({
    id: "f-paid",
    subject_type: "loss",
    subject_id: "l1",
    subject_label: "Claim LAR-23-39389",
    field: "paid",
    label: "Paid",
    value: "4600",
    value_type: "money",
    document_id: "d-loss",
    cell: "Claims!I2",
    quote: "4600",
  }),
  fact({
    id: "f-status",
    subject_type: "loss",
    subject_id: "l1",
    subject_label: "Claim LAR-23-39389",
    field: "status",
    label: "Status",
    value: "closed",
    value_type: "choice",
    choices: ["open", "closed", "reopened"],
    document_id: "d-loss",
    cell: "Claims!G2",
    quote: "Closed",
  }),
];

const sheets: Sheet[] = [
  {
    name: "Claims",
    rows: [
      ["Claim Number", "", "", "", "", "", "Status", "", "Paid"],
      ["LAR-23-39389", "", "", "", "", "", "Closed", "", "4600"],
    ],
  },
  { name: "Report Info", rows: [["Insurance company", "Larkmoor Casualty"]] },
];

const ACTIONS: AllowedAction[] = [
  { name: "review_facts", label: "Confirm or correct", needs_person: true, allowed: true, reason: null, role_allows: true },
  { name: "manage_documents", label: "Reclassify", needs_person: true, allowed: true, reason: null, role_allows: true },
]; // prettier-ignore

let facts: Fact[];
let listed: DocumentInfo[];
let actions: AllowedAction[];
/** What a test changes on the submission. */
let on: Partial<SubmissionDetail>;
let posts: { path: string; body: unknown }[];
// The Triage answer the review screen reads for a line's expiring premium to give; none by default.
let triageAnswer: Partial<Triage> | null;
let scoreFails: boolean;
/** What a value is once it is confirmed: one that was corrected stays corrected. */
let settles: Fact["status"];
// The review page records the file opening (the operations record), apart from actions.
let opened: string[];

function factList(): FactList {
  const count = (status: Fact["status"]) => facts.filter((f) => f.status === status).length;
  return {
    facts,
    counts: {
      proposed: count("proposed"),
      confirmed: count("confirmed"),
      overridden: count("overridden"),
    },
    confidence: [
      { slot: "submission_documents", confidence: "0.912", values: 4, low: 1 },
      { slot: "loss_runs", confidence: "0.880", values: 1, low: 0 },
    ],
    needs_attention: facts.filter((f) => f.contradicted || (f.status === "proposed" && f.flags.length > 0)).length,
  };
}

// The shell forgets it when the person leaves the file; these tests have none.
afterEach(() => act(() => lastChange.set(null)));
beforeEach(() => {
  facts = initialFacts.map((f) => ({ ...f }));
  listed = documents;
  actions = ACTIONS;
  on = {};
  posts = [];
  opened = [];
  triageAnswer = null;
  scoreFails = false;
  settles = "confirmed";
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname.replace("/api", "");
      const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
      if (init?.method === "POST" && path.endsWith("/opened")) {
        opened.push(path);
        return new Response(null, { status: 204 });
      }
      if (init?.method === "POST") {
        const body: unknown = init.body ? JSON.parse(String(init.body)) : null;
        posts.push({ path, body });
        if (path === "/submissions/s1/values" && triageAnswer) {
          const sent = body as { path: string; value: string; estimated: boolean };
          facts = [
            ...facts,
            fact({ id: "f-given", subject_type: "submission", subject_label: "Submission", field: "requested_coverage.excess.expiring_premium", label: "Excess: expiring premium", value: sent.value, value_type: "money", source_type: "user", document_id: null, quote: null, estimated: sent.estimated }),
          ]; // prettier-ignore
          triageAnswer = { ...triageAnswer, enterable: [] };
          return json(triageAnswer);
        }
        const confirm = /^\/facts\/(.+)\/confirm$/.exec(path);
        const override = /^\/facts\/(.+)\/override$/.exec(path);
        if (confirm) {
          facts = facts.map((f) =>
            f.id === confirm[1]
              ? { ...f, status: settles, contradicted: false, reviewed_by: "Priya V", reviewed_at: "2026-11-14T11:00:00Z" }
              : f,
          ); // prettier-ignore
        } else if (override) {
          const sent = body as { value: string; reason: string; estimated?: boolean };
          facts = facts.map((f) =>
            f.id === override[1]
              ? { ...f, status: "overridden", original_value: f.value, value: sent.value, override_reason: sent.reason, estimated: sent.estimated ?? false, reviewed_by: "Priya V", reviewed_at: "2026-11-14T11:00:00Z" }
              : f,
          ); // prettier-ignore
        } else if (path === "/submissions/s1/facts/confirm") {
          const ids = (body as { fact_ids: string[] }).fact_ids;
          facts = facts.map((f) => (ids.includes(f.id) ? { ...f, status: "confirmed", reviewed_at: "2026-11-14T11:00:00Z" } : f));
        }
        return json({ ...factList(), score_failed: scoreFails });
      }
      if (path === "/submissions/s1") {
        return json({
          id: "s1",
          reference: "SUB-2026-00051",
          insured: { id: "i1", legal_name: "Acme Print LLC" },
          stage: "extracted",
          stage_label: "Extracted",
          version: 1,
          attention: [
            {
              code: "insured_name_differs",
              severity: "error",
              message: "Across documents: The named insured differs",
              fields: ["insured.legal_name"],
            },
          ],
          allowed_actions: actions,
          ...on,
        } as Partial<SubmissionDetail>);
      }
      if (path === "/submissions/s1/documents") return json(listed);
      if (path === "/submissions/s1/facts") return json(factList());
      if (path === "/submissions/s1/triage" && triageAnswer) return json(triageAnswer);
      if (path === "/submissions/s1/findings" && triageAnswer) return json({ needs_attention: 1 });
      if (path === "/documents/d-loss/sheets") return json(sheets);
      if (path === "/documents/d-app/content") return new Response(new ArrayBuffer(8));
      return new Response("{}", { status: 404 });
    }),
  );
});

function renderReview(address = "/submissions/s1/review", overview = <p>The file's overview</p>) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 15_000 } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[address]}>
        <Routes>
          <Route path="/submissions/:id/review" element={<ReviewPage />} />
          <Route path="/submissions/:id" element={overview} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}

const values = () => screen.getByRole("region", { name: "Extracted values" });
const row = (name: RegExp) => within(values()).getByRole("button", { name });

describe("ReviewPage", () => {
  it("shows the document beside its values, grouped by record", async () => {
    renderReview();
    expect(await screen.findByText("Federal tax ID")).toBeInTheDocument();
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
      "Applicationacme_application.pdf",
      "Loss runacme_loss_runs.xlsx",
    ]);
    expect(within(values()).getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(
      ["Insured", "Claim LAR-23-39389"],
    );
    expect(row(/Annual revenue/)).toHaveTextContent("$1,250,000");
    expect(row(/Federal tax ID/)).toHaveTextContent("Source not found");
    expect(screen.getByLabelText("Review progress")).toHaveTextContent(
      "5 values · 1 flagged · 0 confirmed by a person",
    );
    expect(screen.getByLabelText("Extraction confidence")).toHaveTextContent(
      "Submission documents: 91% confidence · 4 values, 1 value under 70%" +
        "Loss runs: 88% confidence · 1 value, none under 70%",
    );
    expect(screen.getByText("Across documents: The named insured differs")).toBeInTheDocument();
    expect(await screen.findByTestId("pdf")).toHaveTextContent("no highlight");
    expect(screen.getByText(/Read by/)).toHaveTextContent("builtin 1.0.0+claude-opus-5-5 · 3 values");
  });

  it("draws a note settled by a mark as plain words below those that count", async () => {
    const note = (code: string, message: string) => ({ code, severity: "error" as const, message, fields: [] });
    on = { attention: [note("insured_name_differs", "The named insured differs"), { ...note("loss_run_not_by_line", "Marked as received"), settled: true }] };
    renderReview();
    const row = (await screen.findByText("Marked as received")).closest("li")!;
    expect([...row.parentElement!.children].map((li) => [li.textContent, li.getAttribute("data-notice")])).toEqual([
      ["The named insured differs", "waiting"],
      ["Marked as received", null],
    ]);
    expect(row.querySelector("[data-mark]")).toBeNull();
  });

  it("keeps two records apart that read alike", async () => {
    const claim = (id: string, record: string, field: string, value: string) =>
      fact({ id, subject_type: "loss", subject_id: record, subject_label: "Claim 4471-B", field, label: field, value });
    facts = [
      claim("f1", "l1", "Paid", "100"), claim("f2", "l1", "Status", "open"),
      claim("f3", "l2", "Paid", "200"), claim("f4", "l2", "Status", "closed"),
    ];
    renderReview();
    const headings = await screen.findAllByRole("heading", { name: "Claim 4471-B" });
    expect(headings.map((h) => within(h.parentElement!).getAllByRole("listitem").length)).toEqual([2, 2]);
    expect(headings.at(-1)?.parentElement).toHaveTextContent(/200.*closed/i);
  });

  it("highlights a value's source when it is clicked", async () => {
    const user = userEvent.setup();
    renderReview();
    await user.click(await screen.findByRole("button", { name: /Annual revenue/ }));
    // The page and quote go to the viewer, with the record's other quotes as anchors.
    expect(await screen.findByTestId("pdf")).toHaveTextContent(
      "page 1: $1,250,000 [Acme Print LLC|00-0000001]",
    );
    expect(screen.getByText("acme_application.pdf, page 1")).toBeInTheDocument();
    expect(screen.getByText(/confidence 97%/)).toBeInTheDocument();
  });

  it("switches to the spreadsheet and marks the cell a value was read from", async () => {
    const user = userEvent.setup();
    renderReview();
    await user.click(await screen.findByRole("button", { name: /^Paid/ }));
    const cell = await screen.findByTestId("source-highlight");
    expect(cell).toHaveTextContent("4600");
    expect(screen.getByRole("tab", { name: /Loss run/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("acme_loss_runs.xlsx, cell Claims!I2")).toBeInTheDocument();
    // What the checks found for this document is shown above it.
    expect(within(screen.getByLabelText("Check results")).getByRole("listitem")).toHaveTextContent(
      "Claims add up to 4,600.00 paid, but the loss run states 5,000.00",
    );
    await user.click(screen.getByRole("button", { name: /^Status/ }));
    expect(await screen.findByTestId("source-highlight")).toHaveTextContent("Closed");
  });

  it("confirms a value", async () => {
    const user = userEvent.setup();
    renderReview();
    await user.click(await screen.findByRole("button", { name: /Legal name/ }));
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(row(/Legal name/)).toHaveTextContent("Confirmed"));
    expect(posts).toEqual([{ path: "/facts/f-name/confirm", body: null }]);
    expect(opened).toHaveLength(1);
    expect(screen.getByText("Priya V, Nov 14, 11:00 AM")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm" })).not.toBeInTheDocument();
  });

  const remarks = (name: RegExp) => within(row(name).closest("li")!).getAllByRole("listitem")
    .map((li) => [li.textContent, li.getAttribute("data-notice")]);
  const tinted = (name: RegExp) => /--row-|bg-row/.test(row(name).closest("li")!.className);

  it("keeps a remark as plain text once a person has settled the value, and warns again when a later document differs", async () => {
    const user = userEvent.setup();
    const flags = ["The application (revised.xlsx) says 1300000"];
    const warns = "The application (revised.xlsx) says $1,300,000";
    facts = facts.map((f) => f.id === "f-revenue" ? { ...f, flags } : f);
    const client = renderReview();
    await screen.findByText("Annual revenue");
    expect(tinted(/Annual revenue/)).toBe(true);
    await user.click(row(/Annual revenue/));
    expect(remarks(/Annual revenue/)).toEqual([[warns, "waiting"]]);
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(row(/Annual revenue/)).toHaveTextContent("Confirmed by a person"));
    expect(remarks(/Annual revenue/)).toEqual([[warns, null]]);
    await user.click(row(/Annual revenue/));
    expect(tinted(/Annual revenue/)).toBe(false);

    facts = facts.map((f) => f.id === "f-revenue" ? { ...f, contradicted: true } : f);
    await act(() => client.invalidateQueries({ queryKey: ["facts", "s1"] }));
    await waitFor(() => expect(row(/Annual revenue/)).toHaveTextContent("Check"));
    expect(tinted(/Annual revenue/)).toBe(true);
    await user.click(row(/Annual revenue/));
    expect(remarks(/Annual revenue/)).toEqual([[warns, "waiting"]]);
  });

  it("settles the remark and the tint of a value whose source was not found with its correction", async () => {
    facts = facts.map((f) => f.id === "f-tax" ? { ...f, status: "overridden", reviewed_by: "Priya V", reviewed_at: "2026-11-14T11:00:00Z" } : f);
    renderReview("/submissions/s1/review");
    await userEvent.click(await screen.findByRole("button", { name: /Federal tax ID/ }));
    expect(remarks(/Federal tax ID/)).toEqual([["The quoted text was not found at page 1", null]]);
    await userEvent.click(row(/Federal tax ID/));
    expect(tinted(/Federal tax ID/)).toBe(false);
  });

  // What the program stores after "says", and the value the file holds.
  it.each<[Fact["value_type"], Fact["value"], string, string, string]>([
    ["date", "2027-02-10", "2027-03-10", "Feb 10, 2027", "Mar 10, 2027"],
    ["money", "400000", "450000", "$400,000", "$450,000"],
    ["money", "1250.50", "1250.75", "$1,250.50", "$1,250.75"],
    ["number", "0.25", "12.5", "0.25", "12.5"],
    ["integer", 1990, "1991", "1990", "1991"],
    ["boolean", true, "False", "Yes", "No"],
    ["boolean", false, "True", "No", "Yes"],
    ["choice", "frame", "masonry_non_combustible", "Frame", "Masonry non-combustible"],
    ["lines", ["property"], "General liability, Property", "Property", "General liability, Property"],
    ["lines", ["property"], "['general_liability', 'property']", "Property", "General liability, Property"],
    ["text", "Elm Works", "450000", "Elm Works", "450000"],
  ])("writes a %s that another document gives as the line above it", async (value_type, value, said, above, below) => {
    const flags = [`The application (list (2).xlsx) says ${said}`];
    facts = [fact({ id: "f-one", label: "One value", value, value_type, flags })];
    renderReview();
    await userEvent.click(await screen.findByRole("button", { name: /One value/ }));
    expect(row(/One value/)).toHaveTextContent(`One value${above}`);
    expect(remarks(/One value/)).toEqual([[`The application (list (2).xlsx) says ${below}`, "waiting"]]);
  });

  it("writes both dates of a sentence across the documents, and leaves one in a file's name alone", async () => {
    const flags = ["Across documents: The effective date differs: app 2027-01-05.pdf says 2027-02-10; the broker's email says 2027-03-01"];
    facts = [fact({ id: "f-date", label: "Effective date", value: "2027-02-10", value_type: "date", flags })];
    renderReview();
    await userEvent.click(await screen.findByRole("button", { name: /Effective date/ }));
    expect(remarks(/Effective date/)[0]![0]).toBe("Across documents: The effective date differs: app 2027-01-05.pdf says Feb 10, 2027; the broker's email says Mar 1, 2027");
  });

  it("says at the source when a document was received that shares its name", async () => {
    listed = documents.map((d) => ({ ...d, received: "received Jan 1, 2027, 10:02 PM" }));
    facts = facts.map((f) => f.id === "f-tax" ? { ...f, source_type: "delivery" } : f);
    renderReview();
    await userEvent.click(await screen.findByRole("button", { name: /^Paid/ }));
    expect(screen.getByText("acme_loss_runs.xlsx, received Jan 1, 2027, 10:02 PM, cell Claims!I2")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Federal tax ID/ }));
    expect(screen.getByText("Delivered with acme_application.pdf, received Jan 1, 2027, 10:02 PM, page 1")).toBeInTheDocument();
  });

  it("corrects a value only with a reason", async () => {
    const user = userEvent.setup();
    renderReview();
    await user.click(await screen.findByRole("button", { name: /Federal tax ID/ }));
    expect(within(screen.getByLabelText("Flags")).getByRole("listitem")).toHaveTextContent(
      "The quoted text was not found at page 1",
    );
    await user.click(screen.getByRole("button", { name: "Correct" }));
    const save = screen.getByRole("button", { name: "Save correction" });
    await user.clear(screen.getByLabelText("Correct value"));
    await user.type(screen.getByLabelText("Correct value"), "00-5033840");
    expect(save).toBeDisabled();
    await user.type(screen.getByLabelText("Reason for the correction"), "Misread; see page 1");
    await user.click(save);

    await waitFor(() => expect(row(/Federal tax ID/)).toHaveTextContent("Corrected"));
    expect(posts).toEqual([
      { path: "/facts/f-tax/override", body: { value: "00-5033840", reason: "Misread; see page 1" } },
    ]); // prettier-ignore
    expect(row(/Federal tax ID/)).toHaveTextContent("00-5033840");
    expect(screen.getByText(/Misread; see page 1/)).toBeInTheDocument();
  });

  it.each(["", null])("leaves a missing money value without a dollar sign (%s)", async (value) => {
    facts.find((f) => f.id === "f-revenue")!.value = value;
    renderReview();
    const amount = await screen.findByRole("button", { name: /Annual revenue/ });
    expect(amount).toHaveTextContent("-");
    expect(amount).not.toHaveTextContent("$");
  });

  it.each(["Annual revenue", "Excess: expiring premium"])("keeps cents on both sides of a correction to %s", async (label) => {
    facts.push(fact({ id: "money", subject_type: "submission", field: "requested_coverage.excess.expiring_premium",
      label: "Excess: expiring premium", value: "12000.25", value_type: "money", may_be_estimated: true }));
    facts.find((f) => f.id === "f-revenue")!.value = "12000.25";
    renderReview();
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(label) }));
    await userEvent.click(screen.getByRole("button", { name: "Correct" }));
    const input = screen.getByLabelText("Correct value");
    await userEvent.clear(input);
    await userEvent.type(input, "12000.45");
    await userEvent.type(screen.getByLabelText("Reason for the correction"), "Transposed digits");
    await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
    await waitFor(() => expect(changes()[0]).toContain(`${label}: ~~$12,000.25~~ **$12,000.45**.`));
    expect(row(new RegExp(label))).toHaveTextContent("$12,000.45");
    expect(screen.getByText("$12,000.25", { selector: "dd" })).toBeVisible();
  });

  it("ticks a corrected expiring premium as estimated, only where the field allows it", async () => {
    facts.push(
      fact({
        id: "f-premium",
        subject_type: "submission",
        field: "requested_coverage.general_liability.expiring_premium",
        label: "General liability: expiring premium",
        value: "12000",
        value_type: "money",
        quote: "$12,000",
        may_be_estimated: true,
      }),
    );
    const user = userEvent.setup();
    renderReview();
    // A field that does not allow an estimate offers no tick.
    await user.click(await screen.findByRole("button", { name: /Annual revenue/ }));
    await user.click(screen.getByRole("button", { name: "Correct" }));
    expect(screen.queryByRole("checkbox", { name: "Estimated" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    await user.click(row(/General liability: expiring premium/));
    await user.click(screen.getByRole("button", { name: "Correct" }));
    await user.clear(screen.getByLabelText("Correct value"));
    await user.type(screen.getByLabelText("Correct value"), "11000");
    await user.click(screen.getByRole("checkbox", { name: "Estimated" }));
    await user.type(screen.getByLabelText("Reason for the correction"), "My own estimate");
    await user.click(screen.getByRole("button", { name: "Save correction" }));
    await waitFor(() =>
      expect(posts).toEqual([
        { path: "/facts/f-premium/override", body: { value: "11000", reason: "My own estimate", estimated: true } },
      ]),
    );
    await waitFor(() => expect(row(/General liability: expiring premium/)).toHaveTextContent("estimated"));
  });

  it("names each premium's line with the label the API sends, under one heading", async () => {
    const premium = (line: string, label: string, value: string) =>
      fact({ id: `f-${line}`, subject_type: "submission", subject_id: "s1", subject_label: "Submission", field: `requested_coverage.${line}.expiring_premium`, label, value, value_type: "money", quote: value }); // prettier-ignore
    facts.push(
      premium("general_liability", "General liability: expiring premium", "12000"),
      premium("excess", "Excess: expiring premium", "4000"),
    );
    renderReview();
    const list = await screen.findByRole("region", { name: "Extracted values" });
    const heading = within(list).getByRole("heading", { name: "Submission" });
    const group = heading.parentElement!;
    expect(within(group).getByRole("button", { name: /General liability: expiring premium/ })).toBeInTheDocument();
    expect(within(group).getByRole("button", { name: /Excess: expiring premium/ })).toBeInTheDocument();
    expect(within(group).queryByText(/^Expiring premium$/)).not.toBeInTheDocument();
  });

  it("gives a line's expiring premium not yet held, where the Triage answer offers it", async () => {
    triageAnswer = {
      score: null,
      missing: [],
      enterable: [
        { path: "coverage.excess.expiring_premium", label: "Excess: expiring premium", kind: "money", hint: null, choices: [], has_value: false, value: null, may_be_estimated: true },
      ],
    };
    const user = userEvent.setup();
    renderReview();
    const list = await screen.findByRole("region", { name: "Extracted values" });
    const entries = await within(list).findByRole("region", { name: "Expiring premiums not given" });
    const form = within(entries).getByRole("form", { name: "Excess: expiring premium" });
    await user.type(within(form).getByRole("textbox"), "4000");
    await user.click(within(form).getByRole("checkbox", { name: "Estimated" }));
    await user.click(within(form).getByRole("button", { name: "Enter" }));
    await waitFor(() =>
      expect(posts).toEqual([
        { path: "/submissions/s1/values", body: { path: "coverage.excess.expiring_premium", value: "4000", estimated: true } },
      ]),
    );
    await waitFor(() => expect(changes()[0]).toContain("Excess: expiring premium: ~~unknown~~ **$4,000, estimated**."));
    // The value given joins the list; the entry, no longer offered, goes.
    await waitFor(() => expect(row(/Excess: expiring premium/)).toHaveTextContent("estimated"));
    expect(within(values()).queryByRole("region", { name: "Expiring premiums not given" })).not.toBeInTheDocument();
  });

  it("offers no premium entry when the Triage answer offers none", async () => {
    renderReview();
    expect(await screen.findByText("Federal tax ID")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Expiring premiums not given" })).not.toBeInTheDocument();
  });

  it("confirms every verified, unflagged value at once, leaving flagged ones", async () => {
    const user = userEvent.setup();
    renderReview();
    await user.click(await screen.findByRole("button", { name: "Confirm 4 verified, unflagged" }));
    await waitFor(() => expect(row(/Legal name/)).toHaveTextContent("Confirmed"));
    expect(posts[0]).toEqual({
      path: "/submissions/s1/facts/confirm",
      body: { fact_ids: ["f-name", "f-revenue", "f-paid", "f-status"] },
    });
    expect(row(/Federal tax ID/)).toHaveTextContent("Source not found");
  });

  it("says how many it confirmed and what is still the same, at the top of the list, and marks the count", async () => {
    triageAnswer = { score: { id: "sc", value: "50", tier: "considered", state: "scored" }, earlier: [], lines: [], missing: [], enterable: [] } as unknown as Partial<Triage>;
    const client = renderReview();
    await screen.findByText("Federal tax ID");
    client.setQueryData(["findings", "s1"], { needs_attention: 5 });
    await userEvent.click(await screen.findByRole("button", { name: "Confirm 4 verified, unflagged" }));
    await waitFor(() => expect(changes()).toEqual([expect.stringMatching(/^You confirmed 4 values\. Confirmed by a person: ~~0~~ \*\*4\*\*\. Open items: ~~5~~ \*\*1\*\*\. The tier is still Considered and the score is still 50\.$/)]));
    expect(marked(screen.getByLabelText("Review progress"))).toMatch(/~~0~~ \*\*4\*\* confirmed by a person$/);
    // An open value has a row of its own: this one is about all of them and stays at the top, once.
    await userEvent.click(row(/Legal name/));
    expect(changes()).toHaveLength(1);
  });

  it("leaves the last full stop of a legal name alone", async () => {
    facts = facts.map((f) => f.label === "Legal name" ? { ...f, value: "Foxtail Ltd." } : f);
    renderReview();
    await userEvent.click(await screen.findByRole("button", { name: /Legal name/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(changes()).toEqual([expect.stringMatching(/Legal name is still Foxtail Ltd\.(?!\.)/)]));
  });

  it("says that the value is saved when only the score could not be worked out", async () => {
    scoreFails = true;
    renderReview();
    await userEvent.click(await screen.findByRole("button", { name: /Annual revenue/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(changes()).toEqual([
      "~~Unconfirmed~~ **Confirmed by you**. Annual revenue is still $1,250,000. The value is saved, but the score could not be worked out. Refresh",
    ]));
    expect(row(/Annual revenue/)).toHaveTextContent("Confirmed by a person");
  });

  it("says the same after all values were confirmed, and names an estimate as one", async () => {
    scoreFails = true;
    facts = facts.map((f) => (f.label === "Federal tax ID" ? { ...f, estimated: true } : f));
    renderReview();
    await userEvent.click(await screen.findByRole("button", { name: "Confirm 4 verified, unflagged" }));
    await waitFor(() => expect(changes()).toEqual([expect.stringMatching(/^You confirmed 4 values\..* The value is saved, but the score could not be worked out\. Refresh$/)]));
    await userEvent.click(row(/Federal tax ID/));
    await userEvent.click(await screen.findByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(changes()).toEqual([expect.stringMatching(/^~~Unconfirmed~~ .*Federal tax ID is still 00-0000001, estimated\./)]));
  });

  it("keeps the row in sight when the value leaves the list that is shown", async () => {
    renderReview();
    await userEvent.click(await screen.findByRole("button", { name: "Needs attention (1)" }));
    await userEvent.click(row(/Federal tax ID/));
    await userEvent.click(await screen.findByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(within(values()).queryByRole("button", { name: /Federal tax ID/ })).toBeNull());
    expect(changes()).toEqual([expect.stringMatching(/^~~Unconfirmed~~ \*\*Confirmed by you\*\*\. Federal tax ID is still 00-0000001\./)]);
  });

  it.each([
    ["confirmed", "Confirmed by a person"],
    ["overridden", "Corrected by a person"],
  ] as const)("asks for a %s value again when a later paper gives another one", async (status, after) => {
    facts = facts.map((f) => f.id === "f-revenue" ? { ...f, status, reviewed_by: "Priya V", contradicted: true } : f);
    renderReview();
    await userEvent.click(await screen.findByRole("button", { name: "Needs attention (2)" }));
    expect(row(/Annual revenue/)).toHaveTextContent("Check");
    expect(row(/Annual revenue/)).not.toHaveTextContent("by a person");
    await userEvent.click(row(/Annual revenue/));
    expect(screen.getByRole("button", { name: "Correct" })).toBeVisible();
    settles = status;
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(changes()).toEqual([expect.stringMatching(/^~~Needs attention~~ \*\*Confirmed by you\*\*\. Annual revenue is still \$1,250,000\./)]));
    expect(screen.getByRole("button", { name: "Needs attention (1)" })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: /^All/ }));
    expect(row(/Annual revenue/)).toHaveTextContent(after);
  });

  it("tells two papers with one name apart by when they came", async () => {
    listed = documents.map((d) => ({ ...d, filename: "application.pdf", received: d.id === "d-app" ? "received Dec 12, 2026" : "received Dec 14, 2026" }));
    renderReview();
    await screen.findByText("Federal tax ID");
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
      "Applicationapplication.pdfreceived Dec 12, 2026",
      "Loss runapplication.pdfreceived Dec 14, 2026",
    ]);
  });

  it("filters to the values that need attention", async () => {
    const user = userEvent.setup();
    renderReview();
    await user.click(await screen.findByRole("button", { name: "Needs attention (1)" }));
    expect(within(values()).getAllByRole("button", { expanded: false })).toHaveLength(1);
    expect(row(/Federal tax ID/)).toBeInTheDocument();
  });

  it("gives the values the whole width when there are no documents", async () => {
    listed = [];
    renderReview();
    expect(await screen.findByText("Federal tax ID")).toBeInTheDocument();
    expect(
      screen.getByText("This submission has no documents. Its values were not read from files."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Document" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "This document" })).not.toBeInTheDocument();
  });

  it("opens at the records a link came for and marks them", async () => {
    const scrolled = vi.fn();
    Element.prototype.scrollTo = scrolled;
    renderReview("/submissions/s1/review?subjects=l1,unknown");
    expect(await screen.findByText("Federal tax ID")).toBeInTheDocument();
    const headings = within(values()).getAllByRole("heading", { level: 2 });
    expect(headings.map((h) => h.getAttribute("aria-current"))).toEqual([null, "true"]);
    expect(scrolled).toHaveBeenCalledTimes(1);
    // The values list scrolls, not the page.
    expect(scrolled.mock.contexts[0]).toBe(headings[1]?.parentElement?.parentElement);
    // jsdom has no scrollTo on an element of its own.
    delete (Element.prototype as Partial<Element>).scrollTo;
  });

  it("asks for the lists of files again once a document has been read again", async () => {
    const client = renderReview();
    await userEvent.click(await screen.findByRole("button", { name: "Read again" }));
    const again = vi.spyOn(client, "invalidateQueries");
    const read = () => again.mock.calls.filter(([filters]) => filters?.queryKey?.[0] === "submissions");
    await act(() => client.refetchQueries({ queryKey: ["documents", "s1"] }));
    expect(read()).toHaveLength(0);
    listed = documents.map((d) => ({ ...d, latest_run: { ...d.latest_run!, id: "later" } }));
    await act(() => client.refetchQueries({ queryKey: ["documents", "s1"] }));
    await waitFor(() => expect(read()).toHaveLength(1));
  });

  it("offers no review or document actions unless the API allows them", async () => {
    actions = ACTIONS.map((a) => ({ ...a, allowed: false, reason: "Your role does not allow this" }));
    const user = userEvent.setup();
    renderReview();
    await user.click(await screen.findByRole("button", { name: /Legal name/ }));
    expect(screen.getByText("acme_application.pdf, page 1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Correct" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /verified, unflagged/ })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Read this document as")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Read again" })).not.toBeInTheDocument();
  });

  describe("a value a link came for", () => {
    const allowed = (name: string, ok = true) => ({ name, label: name, needs_person: true, allowed: ok, reason: null, role_allows: true }) as unknown as AllowedAction;
    const priya = { id: "u1", name: "Priya Venkataraman", title: "" };
    const halima = { ...priya, id: "u2", name: "Halima Osei" };
    const link = "/submissions/s1/review?field=annual_revenue";

    it("scrolls only the workbook and its pane for a linked cell, then follows a manual selection", async () => {
      const intoView = vi.spyOn(Element.prototype, "scrollIntoView");
      const rect = vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
        return this.tagName === "TD" ? new DOMRect(200, 800, 20, 20) : new DOMRect(0, 0, 100, 100);
      });
      const scrollBy = vi.fn();
      const original = Element.prototype.scrollBy;
      Element.prototype.scrollBy = scrollBy;
      try {
        renderReview("/submissions/s1/review?field=paid");
        const cell = await screen.findByTestId("source-highlight");
        expect(cell).toHaveTextContent("4600");
        expect(intoView.mock.contexts).not.toContain(cell);
        const pane = cell.closest("[data-linked-source]");
        const grid = cell.closest("table")!.parentElement;
        expect(scrollBy.mock.calls[scrollBy.mock.contexts.indexOf(pane)]?.[0]).toMatchObject({ top: 760 });
        expect(scrollBy.mock.calls[scrollBy.mock.contexts.indexOf(grid)]?.[0]).toMatchObject({ left: 160 });
        await userEvent.click(screen.getByRole("button", { name: /^Status/ }));
        const next = await screen.findByTestId("source-highlight");
        expect(next).toHaveTextContent("Closed");
        expect(intoView.mock.contexts).toContain(next);
        expect(intoView).toHaveBeenLastCalledWith({ block: "center", inline: "center", behavior: "smooth" });
      } finally {
        intoView.mockRestore();
        rect.mockRestore();
        Element.prototype.scrollBy = original;
      }
    });

    it("moves again when a correction is cancelled, and for as long as nobody has decided", async () => {
      testClock({ runs: true });
      on = { stage: "in_review", assigned_underwriter: priya };
      actions = [...ACTIONS, allowed("adjust_endorsements")];
      renderReview(link);
      await screen.findByRole("group", { name: "Confirm or correct" });
      await later(500);
      expect(moves()).toEqual(["Confirm, Correct"]);
      await userEvent.click(screen.getByRole("button", { name: "Correct" }));
      expect(nexts()).toEqual([]);
      await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
      expect(nexts()).toEqual(["Confirm, Correct"]);
      await later(500);
      expect(moves()).toEqual(["Confirm, Correct"]);
    });

    it("stands still beside the message that the confirmation of all others was refused", async () => {
      testClock({ runs: true });
      on = { stage: "in_review", assigned_underwriter: priya };
      actions = [...ACTIONS, allowed("adjust_endorsements")];
      renderReview(link);
      await screen.findByRole("group", { name: "Confirm or correct" });
      const usual = vi.mocked(fetch).getMockImplementation()!;
      vi.mocked(fetch).mockImplementation((input, init) => String(input).endsWith("/facts/confirm")
        ? Promise.resolve(Response.json({ detail: "Not now" }, { status: 409 })) : usual(input, init));
      await userEvent.click(screen.getByRole("button", { name: "Confirm 4 verified, unflagged" }));
      expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed. Not now.");
      await later(1000);
      expect(nexts()).toEqual(["Confirm, Correct"]);
      expect(moves()).toEqual([]);
    });

    it("stands open with its source, and can be closed", async () => {
      renderReview(link);
      const revenue = await screen.findByRole("button", { name: /Annual revenue/, expanded: true });
      expect(await screen.findByTestId("pdf")).toHaveTextContent("$1,250,000");
      expect(within(values()).getAllByRole("button", { expanded: true })).toHaveLength(1);
      await userEvent.click(revenue);
      expect(within(values()).queryAllByRole("button", { expanded: true })).toHaveLength(0);
    });

    it("that the file no longer holds opens nothing", async () => {
      renderReview("/submissions/s1/review?field=dba");
      await screen.findByRole("region", { name: "Extracted values" });
      expect(within(values()).queryAllByRole("button", { expanded: true })).toHaveLength(0);
    });

    it.each([
      ["on one's own file in review", { stage: "in_review", assigned_underwriter: priya }, [allowed("adjust_endorsements")], "Back to the review"],
      ["on one's own file before it", { stage: "triaged", assigned_underwriter: priya }, [allowed("decline")], "Back to the file"],
      ["on a file still to take", { stage: "triaged", assigned_underwriter: null }, [allowed("claim"), allowed("decline", false)], "Back to the file"],
      ["for a role that only checks", { stage: "triaged", assigned_underwriter: halima }, [], "Back to the file"],
      ["not on somebody else's file", { stage: "triaged", assigned_underwriter: halima }, [allowed("decline")], null],
    ])("once confirmed says so and leads back, %s", async (_who, file, more, back) => {
      on = file as Partial<SubmissionDetail>;
      actions = [...ACTIONS, ...more];
      renderReview(link + "&files=s1,s2");
      await screen.findByRole("button", { name: "Confirm" });
      expect(nexts()).toEqual(back ? ["Confirm, Correct"] : []);
      await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
      await waitFor(() => expect(screen.queryByRole("button", { name: "Confirm" })).toBeNull());
      expect(nexts()).toEqual(back ? [back] : []);
      expect(changes()).toEqual([expect.stringMatching(/^~~Unconfirmed~~ \*\*Confirmed by you\*\*\. Annual revenue is still \$/)]);
      expect(changes()[0]).not.toContain("could not be worked out");
      // Said once: no longer beside the way back as well.
      expect(screen.queryByText("Confirmed by you.")).toBeNull();
      if (!back) return;
      const way = screen.getByRole("link", { name: back });
      expect(way).toHaveFocus();
      expect(way).toHaveAttribute("href", "/submissions/s1?files=s1%2Cs2");
      await userEvent.click(way);
      expect(screen.getByText("The file's overview")).toBeVisible();
    });

    it.each([
      ["Confirm", "Correct"], ["Confirm 4 verified, unflagged", "Confirm"], ["Confirm", "Confirm 4 verified, unflagged"],
    ])("clears a refused %s after %s is saved", async (first, second) => {
      renderReview(link);
      const button = await screen.findByRole("button", { name: first });
      vi.mocked(fetch).mockResolvedValueOnce(Response.json({ detail: "Not confirmed" }, { status: 409 }));
      await userEvent.click(button);
      expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
      await userEvent.click(screen.getByRole("button", { name: second }));
      if (second === "Correct") {
        await userEvent.clear(screen.getByLabelText("Correct value"));
        await userEvent.type(screen.getByLabelText("Correct value"), "1500000");
        await userEvent.type(screen.getByLabelText("Reason for the correction"), "Corrected by broker");
        await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
      }
      await waitFor(() => expect(changes()).toHaveLength(1));
      expect(screen.queryByRole("alert")).toBeNull();
    });

    it.each(["refused", "lost", "accepted"])("keeps findings until this file’s confirmation succeeds (%s)", async (result) => {
      const client = renderReview(link);
      const confirm = await screen.findByRole("button", { name: "Confirm" });
      client.setQueryData(["findings", "s1"], { needs_attention: 4 });
      client.setQueryData(["findings", "s2"], { needs_attention: 8 });
      if (result === "refused") vi.mocked(fetch).mockResolvedValueOnce(Response.json({ detail: "Not confirmed" }, { status: 409 }));
      if (result === "lost") vi.mocked(fetch).mockRejectedValueOnce(new TypeError("Failed to fetch"));
      await userEvent.click(confirm);
      if (result === "accepted") {
        await waitFor(() => expect(screen.queryByRole("button", { name: "Confirm" })).toBeNull());
        expect(client.getQueryData(["findings", "s1"])).toBeUndefined();
      } else {
        expect(await screen.findByRole("alert")).toBeVisible();
        expect(client.getQueryData(["findings", "s1"])).toEqual({ needs_attention: 4 });
      }
      expect(client.getQueryData(["findings", "s2"])).toEqual({ needs_attention: 8 });
    });

    it.each([["Confirm", "fact.confirmed"], ["Correct", "fact.overridden"], ["Confirm 4 verified, unflagged", "fact.confirmed"]])("%s without an answer is saved only if the value shows it, not another one done before", async (name, action) => {
      renderReview(link);
      if (name === "Correct") await userEvent.click(await screen.findByRole("button", { name }));
      else await screen.findByRole("button", { name });
      const usual = vi.mocked(fetch).getMockImplementation()!;
      let version = 2;
      let saved = false;
      // The preceding confirmation concerns a value outside this batch.
      if (name.startsWith("Confirm 4")) facts.push(fact({ id: "earlier", status: "confirmed" }));
      vi.mocked(fetch).mockImplementation(async (input, init) => {
        const path = String(input);
        if (init?.method === "POST" && path.includes("/facts/")) {
          if (saved) await usual(input, init);
          throw new TypeError("Failed to fetch");
        }
        if (path.endsWith("/s1/activity")) return Response.json([
          ...saved ? [] : [{ action: "submission.document_added", actor_type: "system", actor_name: "Intake" }],
          ...["triage.scored", "rules.evaluated", "rules.evaluated"].map((name) => ({
            action: name, actor_type: "system", actor_name: name === "triage.scored" ? "Triage" : "Rules", details: { trigger: "fact_changed" },
          })),
          { action, actor_type: "user", actor_name: me.name },
        ]);
        if (path.endsWith("/submissions/s1")) return Response.json({ ...(await (await usual(input, init)).json()), version });
        return usual(input, init);
      });
      const send = async () => {
        if (name === "Correct" && !saved) await userEvent.type(screen.getByLabelText("Reason for the correction"), "Typing error");
        await userEvent.click(screen.getByRole("button", { name: name === "Correct" ? "Save correction" : name }));
      };
      await send();
      await waitFor(() => expect(screen.getAllByRole("alert").at(-1)).toHaveTextContent(/^Nothing changed\. This file has changed since you opened it/));
      expect(changes()).toEqual([]);
      if (name === "Correct") expect(screen.getByLabelText("Reason for the correction")).toHaveValue("Typing error");
      saved = true;
      version = 3;
      await send();
      await waitFor(() => expect(changes()).toHaveLength(1));
    });

    it("keeps both the correction and its reason through a refusal and an unanswered read", async () => {
      renderReview(link);
      await userEvent.click(await screen.findByRole("button", { name: "Correct" }));
      const value = screen.getByLabelText("Correct value");
      await userEvent.clear(value);
      await userEvent.type(value, "1400000");
      await userEvent.type(screen.getByLabelText("Reason for the correction"), "Typing error");
      const lost = new TypeError("Failed to fetch");
      vi.mocked(fetch).mockResolvedValueOnce(Response.json({ detail: "Not saved" }, { status: 409 }))
        .mockRejectedValueOnce(lost).mockRejectedValueOnce(lost);
      for (const message of ["Not saved", "Could not confirm"]) {
        await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
        await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(message));
        expect(screen.getByLabelText("Correct value")).toHaveValue("1400000");
        expect(screen.getByLabelText("Reason for the correction")).toHaveValue("Typing error");
        expect(changes()).toEqual([]);
      }
    });

    it("keeps the linked source in its pane while editing and after a refused correction", async () => {
      on = { stage: "in_review", assigned_underwriter: priya };
      renderReview(link);
      const source = await screen.findByTestId("pdf");
      const edit = async () => {
        await userEvent.click(screen.getByRole("button", { name: "Correct" }));
        const value = screen.getByLabelText("Correct value");
        await userEvent.clear(value);
        await userEvent.type(value, "1400000");
        await userEvent.type(screen.getByLabelText("Reason for the correction"), "Typing error");
        vi.mocked(fetch).mockResolvedValueOnce(Response.json({ detail: "Not saved" }, { status: 409 }));
        await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
        expect(await screen.findByRole("alert")).toHaveTextContent("Not saved");
        expect(source.closest("[data-linked-source]")).not.toBeNull();
        await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
      };
      await edit();
      await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
      await screen.findByText("Confirmed by you");
      await edit();
    });

    it("carries the label for the value the way led to, not for another one that is opened", async () => {
      on = { stage: "in_review", assigned_underwriter: priya };
      actions = [...ACTIONS, allowed("adjust_endorsements")];
      renderReview(link);
      await screen.findByRole("button", { name: /Annual revenue/, expanded: true });
      expect(nexts()).toEqual(["Confirm, Correct"]);
      const frame = () => screen.getByRole("group", { name: "Confirm or correct" });
      expect(frame()).toHaveClass("border");
      await userEvent.click(row(/Paid/));
      expect(nexts()).toEqual([]);
      expect(frame()).not.toHaveClass("border");
    });

    it("opens the value of the record it names, and once that is decided the file leads to those left as they were", async () => {
      on = { stage: "in_review", assigned_underwriter: priya };
      actions = [...ACTIONS, allowed("adjust_endorsements")];
      const tax = facts.find((f) => f.id === "f-tax")!;
      facts = [
        { ...tax, id: "f-other", subject_type: "named_insured", subject_id: "n1", subject_label: "Named insured 1" },
        ...facts.map((f) => f === tax ? { ...f, status: "confirmed" as const, contradicted: true } : f),
      ];
      const client = renderReview("/submissions/s1/review?field=tax_id&subjects=i1");
      client.setQueryData(["looked", "s1", "values"], ["effective_date", "tax_id"]);
      await screen.findByRole("button", { name: /Federal tax ID.*Check/, expanded: true });
      expect(nexts()).toEqual(["Confirm, Correct"]);
      await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
      await waitFor(() => expect(nexts()).toEqual(["Back to the review"]));
      expect(facts.map((f) => [f.id, f.status]).slice(0, 2)).not.toContainEqual(["f-other", "confirmed"]);
      expect(client.getQueryData(["looked", "s1", "values"])).toBeUndefined();
    });

    it("points nowhere during confirmation of all verified values or after a failed read", async () => {
      on = { stage: "in_review", assigned_underwriter: priya };
      actions = [...ACTIONS, allowed("adjust_endorsements")];
      const client = renderReview(link);
      await screen.findByRole("button", { name: "Confirm" });
      expect(nexts()).toEqual(["Confirm, Correct"]);
      const usual = vi.mocked(fetch).getMockImplementation()!;
      vi.mocked(fetch).mockImplementation(async (input, init) =>
        String(input).endsWith("/facts") ? new Response("", { status: 503 }) : usual(input, init));
      await act(() => client.refetchQueries({ queryKey: ["facts", "s1"] }));
      await screen.findByRole("alert");
      expect(nexts()).toEqual([]);
      vi.mocked(fetch).mockImplementation(usual);
      await act(() => client.refetchQueries({ queryKey: ["facts", "s1"] }));
      await waitFor(() => expect(nexts()).toEqual(["Confirm, Correct"]));
      vi.mocked(fetch).mockReturnValue(new Promise(() => {}));
      await userEvent.click(screen.getByRole("button", { name: "Confirm 4 verified, unflagged" }));
      expect(nexts()).toEqual([]);
    });

    it("points at nothing while the confirmation is on its way", async () => {
      on = { stage: "in_review", assigned_underwriter: priya };
      actions = [...ACTIONS, allowed("adjust_endorsements")];
      renderReview(link);
      const confirm = await screen.findByRole("button", { name: "Confirm" });
      vi.mocked(fetch).mockReturnValue(new Promise(() => {}));
      await userEvent.click(confirm);
      expect(confirm).toBeDisabled();
      expect(nexts()).toEqual([]);
    });

    it("opened from the header, leads back without the label, before and after the click", async () => {
      on = { stage: "in_review", assigned_underwriter: priya };
      actions = [...ACTIONS, allowed("adjust_endorsements")];
      renderReview();
      await userEvent.click(await screen.findByRole("button", { name: /Annual revenue/ }));
      const confirm = await screen.findByRole("button", { name: "Confirm" });
      expect(nexts()).toEqual([]);
      await userEvent.click(confirm);
      expect(await screen.findByText("Confirmed by you")).toBeVisible();
      expect(screen.getByRole("link", { name: "Back to the review" })).toHaveFocus();
      expect(nexts()).toEqual([]);
    });

    it("brings back the fresh warning about the selection after correcting a value with the old answer in memory", async () => {
      on = { stage: "in_review", assigned_underwriter: priya };
      actions = [...ACTIONS, allowed("adjust_endorsements")];
      const warning = "Annual revenue has changed since the endorsement selection: the decision may no longer hold";
      const before = { version_number: 2, ran_at: "2026-12-29T15:00:00Z", lines: [], stale: [] };
      const usual = vi.mocked(fetch).getMockImplementation()!;
      const read = vi.fn(() => new Response(JSON.stringify({ ...before, stale: [warning] })));
      vi.mocked(fetch).mockImplementation(async (url, options) =>
        String(url).endsWith("/s1/handoff") ? read() : usual(url, options));
      const client = renderReview(link, <ResultsSoFar submission={{ id: "s1" } as SubmissionDetail} />);
      client.setQueryData(["handoff", "s1"], before);
      await userEvent.click(await screen.findByRole("button", { name: "Correct" }));
      await userEvent.clear(screen.getByLabelText("Correct value"));
      await userEvent.type(screen.getByLabelText("Correct value"), "1400000");
      await userEvent.type(screen.getByLabelText("Reason for the correction"), "Typing error");
      await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
      await waitFor(() => expect(read).toHaveBeenCalledTimes(1));
      await userEvent.click(screen.getByRole("link", { name: "Back to the review" }));
      expect(await screen.findByText(warning)).toBeVisible();
      expect(read).toHaveBeenCalledTimes(1);
    });

    describe("on a file that is handed off", () => {
      const correct = async () => {
        await userEvent.click(await screen.findByRole("button", { name: "Correct" }));
        await userEvent.clear(screen.getByLabelText("Correct value"));
        await userEvent.type(screen.getByLabelText("Correct value"), "1400000");
        await userEvent.type(screen.getByLabelText("Reason for the correction"), "Typing error");
        await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
      };
      beforeEach(() => { on = { stage: "ready_for_rating", assigned_underwriter: priya }; });

      it("says that the score stands and leads back, however the value was found", async () => {
        renderReview();
        await userEvent.click(await screen.findByRole("button", { name: /Annual revenue/ }));
        await correct();
        await waitFor(() => expect(changes()).toEqual([expect.stringMatching(
          /\*\*\$1,400,000\*\*\. This file is handed off, so the score is not worked out again\. If the rating uses this value, change it in the rating system too\.$/)]));
        expect(nexts()).toEqual(["Back to the file"]);
      });

      it("opens the value that somebody has changed, and leads back from it at once", async () => {
        facts.find((f) => f.field === "annual_revenue")!.status = "overridden";
        renderReview(link);
        await screen.findByRole("button", { name: /Annual revenue/, expanded: true });
        expect(nexts()).toEqual(["Back to the file"]);
        await userEvent.click(row(/Paid/));
        expect(nexts()).toEqual([]);
      });

      it("says at the lower edge what to do about it while the way back is out of the window", async () => {
        vi.stubGlobal("IntersectionObserver", class {
          constructor(report: IntersectionObserverCallback) {
            queueMicrotask(() => act(() => report([{ intersectionRatio: 0, boundingClientRect: { top: 5000, width: 100, height: 20 } } as IntersectionObserverEntry], this as never)));
          }
          observe() {}
          disconnect() {}
        });
        const bar = document.body.appendChild(document.createElement("div"));
        bar.id = "next-bar";
        onTestFinished(() => { bar.remove(); vi.unstubAllGlobals(); });
        facts.find((f) => f.field === "annual_revenue")!.status = "overridden";
        renderReview(link);
        await waitFor(() => expect(bar).toHaveTextContent(/^If the rating uses this value, change it in the rating system too\./));
      });

      it("opens it for the record the link names, not for another with a value of that name", async () => {
        const first = facts.find((f) => f.field === "annual_revenue")!;
        facts.push({ ...first, id: "f-other", subject_id: "i2", subject_label: "Another insured", value: "77000", status: "overridden" });
        renderReview(link + "&subjects=i2");
        expect(await screen.findByRole("button", { name: /Annual revenue/, expanded: true })).toHaveTextContent("$77,000");
      });

      it("brings that value up once, and leaves whoever goes on from there where they are", async () => {
        const scrolled = vi.fn();
        Element.prototype.scrollTo = scrolled;
        onTestFinished(() => { delete (Element.prototype as Partial<Element>).scrollTo; });
        facts.find((f) => f.field === "annual_revenue")!.status = "overridden";
        const client = renderReview(link + "&subjects=i1");
        const opened = await screen.findByRole("button", { name: /Annual revenue/, expanded: true });
        await waitFor(() => expect(opened).toHaveFocus());
        const elsewhere = screen.getByRole("button", { name: /Needs attention/ });
        for (let n = 0; n < 3; n++) {
          act(() => elsewhere.focus());
          facts.push({ ...facts[0]!, id: `f-more-${n}`, field: `more_${n}`, label: `More ${n}`, subject_id: "elsewhere" });
          await act(() => client.refetchQueries({ queryKey: ["facts", "s1"] }));
          expect(await screen.findByText(`More ${n}`)).toBeInTheDocument();
          expect(elsewhere).toHaveFocus();
        }
        expect(scrolled).not.toHaveBeenCalled();
      });

      it("a confirmation says that the score stands, for one value and for all", async () => {
        renderReview();
        await userEvent.click(await screen.findByRole("button", { name: /Federal tax ID/ }));
        await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
        const stands = expect.stringMatching(/\. This file is handed off, so the score is not worked out again\.$/);
        await waitFor(() => expect(changes()).toEqual([stands]));
        await userEvent.click(screen.getByRole("button", { name: /^Confirm \d verified/ }));
        await waitFor(() => expect(changes()).toEqual([expect.stringMatching(/^You confirmed/)]));
        expect(changes()).toEqual([stands]);
      });

      it("leads nobody else back", async () => {
        on.assigned_underwriter = halima;
        renderReview(link);
        await screen.findByRole("button", { name: /Annual revenue/, expanded: true });
        expect(nexts()).toEqual([]);
      });
    });

    it("once corrected says so too, and only there", async () => {
      on = { stage: "in_review", assigned_underwriter: priya };
      const client = renderReview(link);
      client.setQueryData(["findings", "s1"], { needs_attention: 2 });
      await userEvent.click(await screen.findByRole("button", { name: "Correct" }));
      const field = screen.getByLabelText("Correct value");
      await userEvent.clear(field);
      await userEvent.type(field, "1400000");
      await userEvent.type(screen.getByLabelText("Reason for the correction"), "Typing error");
      await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
      await waitFor(() => expect(changes()).toEqual([expect.stringMatching(/^Annual revenue: ~~\$.*~~ \*\*\$1,400,000\*\*\./)]));
      expect(client.getQueryData(["findings", "s1"])).toBeUndefined();
      await userEvent.click(row(/Paid/));
      // The value is closed: the row stays, at the top of the list.
      expect(changes()).toHaveLength(1);
      expect(screen.queryByRole("link", { name: "Back to the review" })).toBeNull();
    });
  });

  describe("what comes in while the values are open", () => {
    let bar: HTMLElement;
    beforeEach(() => {
      on = { stage: "in_review" };
      bar = document.body.appendChild(document.createElement("div"));
      bar.id = "next-bar";
    });
    afterEach(() => bar.remove());
    const Address = () => <output>{useLocation().pathname + useLocation().search}</output>;

    it.each<[string, Partial<Opened>, string]>([
      ["the broker's answer", { replied: true, documents: 1 }, "The broker replied. 1 document arrived."],
      ["an email", { emails: 1 }, "An email arrived. It has no document for this file."],
      ["a value a colleague changed", { changed: [{ field: "sic_code", subject_id: "i1", label: "SIC code", was: "5812", now: "1711", by: "Constance Achterberg" }] },
        "SIC code: 5812, now 1711, changed by Constance Achterberg after the hand-off."],
    ])("is said at the lower edge, with the way to its row: %s", async (_, what, words) => {
      const usual = vi.mocked(fetch).getMockImplementation()!;
      vi.mocked(fetch).mockImplementation(async (input, init) => String(input).endsWith("/opened")
        ? Response.json({ replied: false, documents: null, emails: 0, email_documents: 0, changed: [], ...what }) : usual(input, init));
      renderReview("/submissions/s1/review?files=s1,s2", <Address />);
      await waitFor(() => expect(bar).toHaveTextContent(words + "See what changedClose"));
      await userEvent.click(within(bar).getByRole("link", { name: "See what changed" }));
      expect(screen.getByRole("status")).toHaveTextContent("/submissions/s1?files=s1%2Cs2&topic=overview");
    });

    it("and how the AI check ended", async () => {
      const client = renderReview();
      await screen.findByRole("region", { name: "Extracted values" });
      client.setQueryData(["ai-check", "s1"], aiCheck({ id: "c1", running: true }));
      expect(await screen.findByText("The AI check is running.")).toBeInTheDocument();
      expect(bar).toBeEmptyDOMElement();
      client.setQueryData(["ai-check", "s1"], doneCheck());
      await waitFor(() => expect(bar).toHaveTextContent("The AI check is done. Score 50, now 35.See what changedClose"));
    });
  });

  it("offers another try and the way back when the values cannot be loaded", async () => {
    const usual = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementationOnce(() => Promise.reject(new TypeError("Failed to fetch"))).mockImplementationOnce(() => Promise.reject(new TypeError("Failed to fetch")))
      .mockImplementationOnce(() => Promise.reject(new TypeError("Failed to fetch"))).mockImplementationOnce(() => Promise.reject(new TypeError("Failed to fetch")));
    renderReview();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the values. The workbench did not answer. Try again");
    expect(screen.getByRole("link", { name: "Back to the file" })).toBeVisible();
    vi.mocked(fetch).mockReset().mockImplementation(usual);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("region", { name: "Extracted values" })).toBeVisible();
  });
});

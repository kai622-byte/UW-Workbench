import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type Me, type RuleApplied, type SubmissionDetail, type Triage } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";

import { reasonAnchor, TriagePanel } from "./triage";

const submission = {
  id: "s1",
  version: 1,
  stage: "triaged",
  lines: ["general_liability", "excess"],
  score_state: "scored",
  allowed_actions: [],
} as unknown as SubmissionDetail;

const rule = (id: string, word: string, outcome: string, message: string): RuleApplied => ({
  rule_id: id,
  name: `Restaurants: ${id}`,
  rule_set: "Appetite grid",
  outcome,
  tier: outcome === "decline" ? "adverse" : outcome === "prefer" ? "attractive" : "note",
  word,
  message,
  wording: `On ${id}, when the industry type is Restaurants: ${word}.`,
  passage: { id: `p-${id}`, locator: "Synthetic Appetite!E7", text: "Synthetic Appetite!E7", context: null },
  subjects: [id],
  facts: [{ field: "sic_code", status: "proposed" as const, fact_id: "f1" }],
  points: outcome === "decline" ? "-15.00" : outcome === "prefer" ? "10.00" : null,
  counted: true,
});

const triage: Triage = {
  score: {
    id: "sc1",
    state: "scored",
    value: "57.50",
    tier: "adverse",
    factors: [
      { key: "appetite", label: "Appetite fit", value: "45.00", weight: "50.00", weight_used: "62.50", left_out_because: null, evidence: {} },
      { key: "profitability", label: "Profitability", value: "65.00", weight: "30.00", weight_used: "37.50", left_out_because: null, evidence: {} },
      { key: "hit_ratio", label: "Hit ratio", value: null, weight: "20.00", weight_used: "0.00", left_out_because: "not enough history: 3 of the 10 quotes needed", evidence: {} },
    ],
    reasons: [
      { text: "Excess: Adverse, suggested: decline this line", helps: false, factor: "appetite", link: "rule:excess" },
    ],
    appetite_version_id: "v1",
    settings_version_id: "v2",
    computed_at: "2026-11-17T09:00:00Z",
  },
  waiting: null,
  lines: [
    {
      line: "general_liability",
      label: "General liability",
      tier: "attractive",
      decline_suggested: false,
      rules: [rule("general_liability", "Attractive", "prefer", "Preferred")],
      governing_state: "GA",
      governing_state_facts: [],
      profitability: { tier: "2", points: "65.00", note: "Synthetic", row: { line: "general_liability", state: "GA", industry_type: "restaurants", tier: "2", note: "Synthetic" }, why_none: null, lowest: true },
    },
    {
      line: "excess",
      label: "Excess",
      tier: "adverse",
      decline_suggested: true,
      rules: [rule("excess", "Adverse", "decline", "Undesirable")],
      governing_state: null,
      governing_state_facts: [],
      profitability: { tier: null, points: null, note: null, row: null, why_none: "governing state missing", lowest: false },
    },
  ],
  submission_rules: [rule("commentary", "Note", "comment", "Synthetic example: limited scope.")],
  unevaluated: [],
  missing: [],
  enterable: [],
  notes: [],
  likelihood: {
    level: null,
    level_words: "Not enough history",
    words: "Aldergate bound 1 of 3 quotes in the last 24 months (33%). Book average 18%.",
    helps: null,
    since: "2024-11-16",
    until: "2026-11-16",
    days_to_effective_date: 45,
    hit_ratio: { broker_id: "b1", binds: 1, quotes: 3, ratio: "0.33", adjusted_ratio: null, book_average: "0.18", level: null, enough_history: false },
    records: [],
    model: null,
  },
  facts_read: { proposed: 4, confirmed: 1 },
  industry: { key: "restaurants", name: "Restaurants", segment: "Hospitality" },
  industry_missing: null,
  appetite_version: 1,
  settings_version: 2,
  appetite_is_current: true,
  settings_is_current: true,
  how_worked_out: ["The score is the weighted average of three factors."],
  profitability_synthetic: true,
  my_feedback: null,
  earlier: [],
  dropped: [],
  assigned_by: null,
  playbook_version: null,
  playbook_flags: [],
};

const me: Me = {
  id: "u1",
  name: "Priya Venkataraman",
  title: "Senior Underwriter",
  email: "priya@example.test",
  roles: [{ key: "underwriter", name: "Underwriter" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Test Carrier" },
  permissions: ["submission:read", "feedback:give"],
};

const sent: { method: string; url: string; body: unknown }[] = [];

beforeEach(() => {
  sent.length = 0;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      sent.push({ method: init?.method ?? "GET", url, body: init?.body ? JSON.parse(String(init.body)) : null });
      if (url.endsWith("/api/me")) return new Response(JSON.stringify(me), { status: 200 });
      if (url.endsWith("/flags")) return new Response(JSON.stringify({ flags: [], last_reading: null, current_version_number: null, can_read_again: false }), { status: 200 }); // prettier-ignore
      const body = url.endsWith("/triage") ? triage : { ...submission, stage: "declined" };
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function renderPanel(allowed: string[], onChanged = vi.fn(), on: SubmissionDetail = submission) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <AuthProvider>
          <TriagePanel submission={on} can={(name) => allowed.includes(name)} onChanged={onChanged} />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return onChanged;
}

describe("the Triage topic", () => {
  it("explains the score in two parts, each line with its tier, rule and table row", async () => {
    renderPanel([]);
    expect((await screen.findAllByText("58")).length).toBe(2); // the score, and after the factors
    expect(screen.getByText(/scored under appetite guide v1 and score settings v2/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Appetite and book fit" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Likelihood to bind" })).toBeInTheDocument();

    const excess = within(screen.getByText("Excess").closest("tr")!);
    expect(excess.getByText("Adverse")).toBeInTheDocument();
    expect(excess.getByText("Suggested: decline this line")).toBeInTheDocument();
    expect(excess.getByText("Governing state missing")).toBeInTheDocument();
    const gl = within(screen.getByText("General liability").closest("tr")!);
    expect(gl.getByText(/Tier 2/)).toBeInTheDocument();
    expect(gl.getByText("lowest: the one used")).toBeInTheDocument();
    expect(gl.getByText(/On general_liability, when the industry type is Restaurants/)).toBeInTheDocument();
    // Where the rule comes from is one line; opened, each value read says proposed or confirmed.
    const source = gl.getByText(/Read: SIC code$/).closest("details")!;
    expect(source).not.toHaveAttribute("open");
    await userEvent.setup().click(within(source).getByText(/Read: SIC code$/));
    expect(source).toHaveAttribute("open");
    expect(within(source).getByText(/Read: SIC code \(proposed\)/)).toBeInTheDocument();

    expect(screen.getByText(/left out: not enough history/)).toBeInTheDocument();
    expect(screen.getByText("Values the rules read: 4 proposed, 1 confirmed")).toBeInTheDocument();
    expect(screen.getByText("45 days from receipt to the effective date")).toBeInTheDocument();
    expect(screen.getByText(/synthetic table/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Thumbs up" })).toBeInTheDocument();
  });

  it("shows only the decisions the API allows, and a decline needs a reason", async () => {
    const user = userEvent.setup();
    const changed = renderPanel(["decline", "move_to_review"]);
    await screen.findAllByText("58");
    expect(screen.queryByRole("button", { name: "Re-score" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Withdraw…" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Decline…" }));
    const confirm = screen.getByRole("button", { name: "Decline" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByPlaceholderText("Why, for the log"), "Outside our appetite");
    await user.click(confirm);
    await vi.waitFor(() => expect(changed).toHaveBeenCalled());
    expect(sent.find((r) => r.method === "POST" && !r.url.endsWith("/me"))).toEqual({
      method: "POST",
      url: "/api/submissions/s1/triage/decline",
      body: { reason: "Outside our appetite" },
    });
  });

  it("says why the decisions are not offered when the file is not the person's", async () => {
    const why = "Not assigned yet: it must be assigned to you first";
    const refused = (name: string) => ({ name, label: name, needs_person: true, allowed: false, reason: why, role_allows: true });
    renderPanel([], vi.fn(), {
      ...submission,
      allowed_actions: [refused("decline"), refused("withdraw")],
    } as SubmissionDetail);
    expect(await screen.findByText(why)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Decline…" })).not.toBeInTheDocument();
  });

  it("says nothing about decisions the role does not take", async () => {
    renderPanel([], vi.fn(), {
      ...submission,
      allowed_actions: [
        { name: "decline", label: "Decline", needs_person: true, allowed: false, reason: "Your role does not allow this", role_allows: false },
      ],
    } as unknown as SubmissionDetail);
    await screen.findAllByText("58");
    expect(screen.queryByText("Your role does not allow this")).not.toBeInTheDocument();
  });

  it("leads each reason to its evidence on the topic", () => {
    expect(reasonAnchor("rule:r1")).toBe("rule-r1");
    expect(reasonAnchor("profitability:excess")).toBe("line-excess");
    expect(reasonAnchor("broker:b1")).toBe("likelihood");
    expect(reasonAnchor("missing")).toBe("missing");
    expect(reasonAnchor(null)).toBeNull();
  });
});

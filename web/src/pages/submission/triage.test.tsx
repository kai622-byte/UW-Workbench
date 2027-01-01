import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, MemoryRouter, RouterProvider } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type AiCheck, type SpottedFlag, type SpottedFlags, type Me, type Reason, type ReasonMark, type RuleApplied, type SubmissionDetail, type Triage } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { aiCheck, doneCheck, part as checked } from "@/test/ai-check";
import { later, testClock } from "@/test/clock";
import { moves, nexts } from "@/test/next";

import { SubmissionPage } from "./index";
import { ReasonLists, reasonAnchor, SCORE_CARD, TRIAGE_TOPIC, TriagePanel } from "./triage";

let installed = false;
vi.mock("@/lib/api", async (load) => ({
  ...await load<typeof import("@/lib/api")>(),
  get installed() { return installed ? "rehearsal" : undefined; },
}));

const submission = {
  id: "s1",
  version: 1,
  stage: "triaged",
  lines: ["general_liability", "excess"],
  score_state: "scored",
  allowed_actions: [],
} as unknown as SubmissionDetail;

const rule = (id: string, word: string, outcome: string, message: string, onSubmission = false): RuleApplied => ({
  rule_id: id,
  name: `Restaurants: ${id}`,
  rule_set: "Appetite grid",
  outcome,
  tier: outcome === "decline" ? "undesirable" : outcome === "prefer" ? "preferred" : outcome === "consider" ? "considered" : "none",
  word,
  on_submission: onSubmission,
  message,
  wording: `On ${id}, when the industry type is Restaurants: ${word}.`,
  passage: { id: `p-${id}`, locator: "Synthetic Appetite!E7", text: "Synthetic Appetite!E7", context: null },
  subjects: [id],
  facts: [{ field: "sic_code", status: "proposed" as const, fact_id: "f1" }],
});

const triage: Triage = {
  score: {
    id: "sc1",
    state: "scored",
    value: "40.00",
    tier: "considered",
    structure: 2,
    components: [
      { key: "flags", label: "Flag score", on: true, available: true, always_on: true, weight: "80", value: "35.00", counts_as: "35.00", counts_as_50_because: null, why_not_worked_out: null },
      { key: "hit_ratio", label: "Hit ratio", on: true, available: true, always_on: false, weight: "20", value: null, counts_as: "50.00", counts_as_50_because: "not enough history: 3 of the 10 quotes needed", why_not_worked_out: "not enough history: 3 of the 10 quotes needed" },
      { key: "likelihood_to_bind", label: "Likelihood to bind", on: false, available: false, always_on: false, weight: "0", value: null, counts_as: null, counts_as_50_because: null, why_not_worked_out: "not available yet" },
      { key: "profitability", label: "Profitability", on: false, available: false, always_on: false, weight: "0", value: null, counts_as: null, counts_as_50_because: null, why_not_worked_out: "not available yet" },
    ],
    reasons: [
      { text: "Red flag: a liquor claim (passage B4), not yet confirmed", helps: false, factor: "flags", link: "playbook:pb4" },
      { text: "Tier Considered: the average of general liability Preferred, excess Undesirable.", helps: null, factor: "tier", link: "tier" },
      { text: "Likelihood to bind not enough history", helps: null, factor: "likelihood_to_bind", link: "broker:b1" },
    ],
    appetite_version_id: "v1",
    settings_version_id: "v2",
    computed_at: "2026-11-17T09:00:00Z",
  },
  waiting: null,
  structure: 2,
  earlier_structure: null,
  tier: {
    tier: "considered",
    word: "Considered",
    value: "2.00",
    weighted: false,
    why_not_weighted: "excess has no expiring premium",
    estimates: 0,
    lines: [
      { line: "general_liability", label: "General liability", tier: "preferred", word: "Preferred", value: "3", weight: "1" },
      { line: "excess", label: "Excess", tier: "undesirable", word: "Undesirable", value: "1", weight: "1" },
    ],
    left_out: [],
    words: "Considered: the average of general liability Preferred, excess Undesirable, each line weighing the same (excess has no expiring premium).",
  },
  flags: {
    start: "50",
    value: "35.00",
    playbook_version: 3,
    read_at: null,
    passages: [
      {
        key: "pb4",
        colour: "red",
        colour_words: "Red flag",
        passage: { id: "pb4", locator: "B4", text: "Liquor claims" },
        passage_words: "passage B4",
        statement: "A liquor claim",
        confirmation: "not yet confirmed",
        counted: true,
        points: "-15.00",
        rules: [],
        spotted: [{ id: "sf1", colour: "red", statement: "A liquor claim", quote: "liquor", page: 2, document_id: "d1", status: "recorded", evidence: "verified", counts: true, confirmed_by: null, reason: null }],
      },
      {
        key: "pb9",
        colour: "green",
        colour_words: "Green flag",
        passage: { id: "pb9", locator: "C2", text: "Long-standing owners" },
        passage_words: "passage C2",
        statement: "Owners for twenty years",
        confirmation: "confirmed by Priya Venkataraman",
        counted: false,
        points: null,
        rules: [{ rule_id: "r9", name: "Tenure", message: "Long tenure", subjects: [null] }],
        spotted: [],
      },
    ],
    words: "Playbook version 3: its rules run on the file's values, its documents not read yet; 1 red passage flagged.",
  },
  lines: [
    {
      line: "general_liability",
      label: "General liability",
      tier: "preferred",
      word: "Preferred",
      decline_suggested: false,
      rules: [rule("general_liability", "Preferred", "prefer", "Preferred class")],
      governing_state: "GA",
      governing_state_facts: [],
      value: "3",
      weight: "1",
      left_out: null,
      premium: { amount: "12500.00", source: "Entered by Priya Venkataraman", estimated: true, fact_id: "f9" },
    },
    {
      line: "excess",
      label: "Excess",
      tier: "undesirable",
      word: "Undesirable",
      decline_suggested: true,
      rules: [rule("excess", "Undesirable", "decline", "Undesirable class")],
      governing_state: null,
      governing_state_facts: [],
      value: "1",
      weight: "1",
      left_out: null,
      premium: null,
    },
  ],
  submission_rules: [rule("commentary", "Note", "comment", "Synthetic example: limited scope.", true)],
  unevaluated: [],
  missing: [],
  enterable: [
    { path: "coverage.excess.expiring_premium", label: "Excess: expiring premium", kind: "money", hint: null, choices: [], has_value: false, value: null, may_be_estimated: true },
  ],
  notes: [],
  likelihood_to_bind: {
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
    in_score: true,
  },
  facts_read: { proposed: 4, confirmed: 1 },
  industry: { key: "restaurants", name: "Restaurants", segment: "Hospitality" },
  industry_missing: null,
  appetite_version: 1,
  settings_version: 2,
  appetite_is_current: true,
  settings_is_current: true,
  how_worked_out: ["The score starts at 50 and is the weighted average of the components ticked."],
  my_feedback: null,
  earlier: [],
  dropped: [],
  assigned_by: null,
  playbook_version: 3,
};

/** A score kept from the earlier structure: only its number, earlier word and reasons. */
const kept: Triage = {
  ...triage,
  score: {
    ...triage.score!,
    value: "57.50",
    tier: "adverse",
    structure: 1,
    components: [],
    reasons: [{ text: "Excess: Adverse, suggested: decline this line", helps: false, factor: "appetite", link: "rule:excess" }],
  },
  structure: 1,
  earlier_structure: "Worked out under the earlier structure, where the worst line set the tier. Kept as it was; it is not worked out again.",
  tier: null,
  flags: null,
  lines: [],
  submission_rules: [],
  likelihood_to_bind: null,
};

let answer: Triage = triage;
let live: SpottedFlags;
let check: AiCheck;
const askedForCheck = () => sent.some(({ url }) => url.endsWith("/ai-check"));
const reading = { version_number: 1, at: "2026-11-18T10:00:00Z", summary: "Read" };

function flag(id: string, status: SpottedFlag["status"]): SpottedFlag {
  return {
    id, status, is_current: true, counts: status !== "dismissed", evidence: "verified",
    statement: "A claim", quote: "Liquor claim", page: 1, document_id: "d", document_filename: "loss.pdf",
    outside_finding_id: null, outside_finding_summary: null, outside_finding_synthetic: null,
    passage: { id: "p", locator: "A1", text: "Liquor claims", context: null, look_for: null },
    version_id: "v1", version_number: 1, model: "test", prompt_version: "1", spotted_at: reading.at,
    decided_by: null, decided_at: null, reason: null,
  };
}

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
  installed = false;
  live = { flags: [], last_reading: null, current_version_number: 1 };
  check = aiCheck();
  answer = triage;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      sent.push({ method: init?.method ?? "GET", url, body: init?.body ? JSON.parse(String(init.body)) : null });
      if (url.endsWith("/api/me")) return new Response(JSON.stringify(me), { status: 200 });
      if (url.endsWith("/flags")) return Response.json(live);
      if (url.endsWith("/ai-check")) return Response.json(check);
      if (url.endsWith("/values")) return new Response(JSON.stringify(answer), { status: 200 });
      const body = url.endsWith("/triage") ? answer : { ...submission, stage: "declined" };
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function renderPanel(allowed: string[], onChanged = vi.fn(), on: SubmissionDetail = submission) {
  const action = (name: string) => ({ name, label: name, needs_person: true, allowed: true, reason: null, role_allows: true });
  const file = { ...on, allowed_actions: on.allowed_actions.length ? on.allowed_actions : allowed.map(action) } as SubmissionDetail;
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <AuthProvider>
          <TriagePanel submission={file} can={(name) => allowed.includes(name)} onChanged={onChanged} />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return onChanged;
}

describe("the Triage topic", () => {
  it("shows a flag whose document was deleted by its words alone, with its points", async () => {
    const flags = triage.flags!;
    const forgotten = { ...flags.passages[0]!, colour_words: "Red flag from a document that was deleted", statement: "", spotted: [] };
    answer = { ...triage, flags: { ...flags, passages: [forgotten] } };
    renderPanel([]);
    await screen.findByRole("heading", { name: "How the score was worked out", level: 4 });
    const row = document.getElementById("playbook-pb4")!;
    expect(row).toHaveTextContent("Red flag from a document that was deleted (−15 points)passage B4 · not yet confirmed", { normalizeWhitespace: true });
  });

  it("shows the three readings apart: the tier as an average, the score from 50, the likelihood to bind", async () => {
    renderPanel([]);
    const tier = await screen.findByRole("heading", { name: "How the tier was worked out", level: 4 });
    expect(screen.getByRole("heading", { name: "How the score was worked out", level: 4 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "How the likelihood to bind was worked out", level: 4 })).toBeInTheDocument();
    expect(screen.getByText(/scored under appetite guide v1 and score settings v2, playbook v3/)).toBeInTheDocument();

    // The tier: the average in words, why it is not weighted, each line's tier with its rule.
    expect(tier).toBeInTheDocument();
    expect(within(document.getElementById("tier")!).getByText(/Considered: the average of general liability Preferred/)).toBeInTheDocument();
    // The submission's tier keeps its fill, the word in the tier's ink.
    const submissionTier = screen.getByText("Considered", { selector: "[data-tier]" });
    expect(submissionTier).toHaveAttribute("data-tier", "considered");
    expect(submissionTier).toHaveClass("bg-tier-considered", "text-tier-ink");
    expect(screen.getByText("The lines have equal weight because excess has no expiring premium.")).toBeInTheDocument();
    // Each line is its code in its tier's colour, as in the queue, the governing state under it;
    // the Tier column beside it writes the word, and the full name is the mark's hover and name.
    const xsMark = screen.getByRole("img", { name: "Excess: Undesirable" });
    expect(xsMark).toHaveTextContent(/^XS$/);
    expect(xsMark).toHaveClass("text-tier-undesirable");
    expect(xsMark.className).not.toMatch(/\bbg-tier-/);
    expect(xsMark).toHaveAttribute("data-tier", "undesirable");
    expect(xsMark).toHaveAttribute("title", "Excess: Undesirable");
    expect(xsMark.nextElementSibling).toHaveTextContent("Governing state unknown");
    const xsRow = xsMark.closest("tr")!;
    const xsTier = within(xsRow.cells[1]!).getByText("Undesirable");
    expect(xsTier).toHaveAttribute("data-tier", "undesirable");
    expect(xsTier).toHaveClass("text-tier-undesirable");
    expect(xsTier.className).not.toMatch(/\bbg-tier-/);
    const excess = within(xsRow);
    expect(excess.queryByText("Excess")).not.toBeInTheDocument();
    // A rule giving the same tier as its line leaves the word to the tier column.
    const undesirable = excess.getAllByText("Undesirable");
    expect(undesirable).toHaveLength(1);
    for (const mark of undesirable) {
      expect(mark).toHaveAttribute("data-tier", "undesirable");
      expect(mark).toHaveClass("text-tier-undesirable");
      expect(mark.className).not.toMatch(/\bbg-tier-/);
    }
    expect(excess.getByText("Suggested: decline this line")).toBeInTheDocument();
    expect(excess.getByText("Suggested: decline this line").closest("li")!.querySelector("[data-mark]")).toBeNull();
    expect(excess.getByText("Governing state unknown")).toBeInTheDocument();
    expect(excess.getByText("unknown")).toBeInTheDocument();
    const glMark = screen.getByRole("img", { name: "General liability: Preferred" });
    expect(glMark).toHaveTextContent(/^GL$/);
    expect(glMark).toHaveClass("text-tier-preferred");
    expect(glMark.className).not.toMatch(/\bbg-tier-/);
    expect(glMark).toHaveAttribute("data-tier", "preferred");
    expect(glMark).toHaveAttribute("title", "General liability: Preferred");
    expect(glMark.nextElementSibling).toHaveTextContent("Governing state GA");
    const glRow = glMark.closest("tr")!;
    expect(within(glRow.cells[1]!).getByText("Preferred")).toHaveAttribute("data-tier", "preferred");
    const gl = within(glRow);
    expect(gl.queryByText("General liability")).not.toBeInTheDocument();
    expect(gl.getAllByText("Preferred", { selector: "[data-tier]" })).toHaveLength(1);
    expect(gl.getByText("$12,500.00")).toBeInTheDocument();
    expect(gl.getByText("estimated")).toBeInTheDocument();
    expect(gl.getByText(/On general_liability, when the industry type is Restaurants/)).toBeInTheDocument();
    // Where the rule comes from is one line; opened, each value read says proposed or confirmed.
    const source = gl.getByText(/Based on SIC code$/).closest("details")!;
    expect(source).not.toHaveAttribute("open");
    await userEvent.setup().click(within(source).getByText(/Based on SIC code$/));
    expect(source).toHaveAttribute("open");
    expect(within(source).getByText(/Read: SIC code \(proposed\)/)).toBeInTheDocument();

    // The score: its components, one counting as 50 with why, two not available yet.
    const score = within(document.getElementById("score")!);
    expect(screen.getByText("40")).toBeInTheDocument();
    expect(await screen.findByText("Preliminary")).toBeInTheDocument();
    expect(screen.getByText("The AI check has not run yet.")).toBeInTheDocument();
    const hit = within(score.getByText("Hit ratio").closest("tr")!);
    expect(hit.getByText(/not enough history: 3 of the 10 quotes needed/)).toBeInTheDocument();
    expect(within(score.getByText("Likelihood to bind").closest("tr")!).getByText("Not available yet")).toBeInTheDocument();
    // The flag score: a red passage with its points, a green one that moves nothing.
    expect(score.getByRole("heading", { name: /Flag score 35, from 50/ })).toBeInTheDocument();
    expect(score.getByText(/Red flag: A liquor claim/)).toBeInTheDocument();
    expect(score.getByText(/−15 points/)).toBeInTheDocument();
    expect(score.getByText(/Green flag: Owners for twenty years/)).toBeInTheDocument();
    expect(score.getByText(/confirmed by Priya Venkataraman/)).toBeInTheDocument();
    expect(score.getByText("Values the rules read: 4 proposed, 1 confirmed")).toBeInTheDocument();

    // The likelihood to bind, with the broker's record; ticked into the score here.
    const likelihood = within(document.getElementById("likelihood_to_bind")!);
    expect(screen.getByText("Not enough history")).toBeInTheDocument();
    expect(likelihood.getByText(/The score includes a hit ratio component/)).toBeInTheDocument();
    expect(likelihood.getByText("45 days from receipt to the effective date")).toBeInTheDocument();

    expect(screen.queryByText(/Profitability tier|Tier 2|synthetic table/)).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Thumbs up" })).toBeInTheDocument();
  });

  it("holds a decline on the submission itself, from the API's on_submission, not its word", async () => {
    answer = {
      ...triage,
      submission_rules: [rule("whole", "Decline suggested", "decline", "Outside the appetite", true)],
    };
    renderPanel([]);
    const item = (await screen.findByText("Outside the appetite")).closest("li")!;
    expect(within(item).getByText("Decline suggested").closest("[data-tier]")).toBeNull();
    expect(item.querySelector('[data-mark="held"]')).not.toBeNull();
  });

  it("lists earlier scores with each tier's own word", async () => {
    answer = {
      ...triage,
      earlier: [
        { id: "e1", state: "scored", value: "50.00", tier: "na", structure: 2, computed_at: "2026-11-16T09:00:00Z", trigger: "triage", appetite_version: 1, settings_version: 2 },
      ],
    };
    renderPanel([]);
    expect(await screen.findByText(/, N\/A/)).toBeInTheDocument();
    expect(screen.queryByText(/n\/a/)).not.toBeInTheDocument();
  });

  it("gives a line's expiring premium with the estimated tick, when the API offers it", async () => {
    const user = userEvent.setup();
    renderPanel(["enter_value"]);
    const form = await screen.findByRole("form", { name: "Excess: expiring premium" });
    await user.type(within(form).getByRole("textbox"), "8000");
    await user.click(within(form).getByRole("checkbox", { name: "Estimated" }));
    await user.click(within(form).getByRole("button", { name: "Enter" }));
    await vi.waitFor(() =>
      expect(sent.find((r) => r.method === "POST" && r.url.endsWith("/values"))).toEqual({
        method: "POST",
        url: "/api/submissions/s1/values",
        body: { path: "coverage.excess.expiring_premium", value: "8000", estimated: true },
      }),
    );
  });

  it("takes a line's expiring premium before a score, where the API offers it to this person", async () => {
    const user = userEvent.setup();
    answer = {
      ...triage,
      score: null,
      waiting: null,
      structure: null,
      tier: null,
      flags: null,
      lines: [],
      submission_rules: [],
      likelihood_to_bind: null,
      enterable: [
        { path: "coverage.general_liability.expiring_premium", label: "General liability: expiring premium", kind: "money", hint: null, choices: [], has_value: false, value: null, may_be_estimated: true },
        { path: "coverage.excess.expiring_premium", label: "Excess: expiring premium", kind: "money", hint: null, choices: [], has_value: false, value: null, may_be_estimated: true },
      ],
    };
    // The entry is the API's offer: no triage action is allowed before a score.
    renderPanel([], vi.fn(), { ...submission, stage: "extracted", score_state: null } as SubmissionDetail);
    expect(await screen.findByText("Triage has not run on this submission yet.")).toBeInTheDocument();
    const entries = screen.getByRole("region", { name: "Expiring premiums not given" });
    expect(within(entries).getAllByRole("form").map((f) => f.getAttribute("aria-label"))).toEqual([
      "General liability: expiring premium",
      "Excess: expiring premium",
    ]);
    const form = within(entries).getByRole("form", { name: "General liability: expiring premium" });
    await user.type(within(form).getByRole("textbox"), "12500");
    await user.click(within(form).getByRole("checkbox", { name: "Estimated" }));
    await user.click(within(form).getByRole("button", { name: "Enter" }));
    await vi.waitFor(() =>
      expect(sent.find((r) => r.method === "POST" && r.url.endsWith("/values"))).toEqual({
        method: "POST",
        url: "/api/submissions/s1/values",
        body: { path: "coverage.general_liability.expiring_premium", value: "12500", estimated: true },
      }),
    );
  });

  it("draws a line whose tier is unknown as its code in plain words, the Tier column saying Unknown", async () => {
    const [gl, excess] = triage.lines;
    answer = { ...triage, lines: [gl!, { ...excess!, tier: "none", word: "Unknown", decline_suggested: false, rules: [] }] };
    renderPanel([]);
    const mark = await screen.findByRole("img", { name: "Excess: tier unknown" });
    expect(mark).toHaveTextContent(/^XS$/);
    expect(mark).toHaveAttribute("data-tier", "none");
    expect(mark.className).not.toMatch(/bg-tier/);
    expect(within(mark.closest("tr")!.cells[1]!).getByText("Unknown")).toHaveAttribute("data-tier", "none");
  });

  it("offers no premium entry before a score when the API offers none", async () => {
    answer = { ...triage, score: null, structure: null, tier: null, flags: null, lines: [], enterable: [] };
    renderPanel(["enter_value"], vi.fn(), { ...submission, stage: "cleared", score_state: null } as SubmissionDetail);
    expect(await screen.findByText("Triage has not run on this submission yet.")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Expiring premiums not given" })).not.toBeInTheDocument();
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
  });

  it("is in the submission file from extracted on, before a score, where a premium may be given", () => {
    const at = (stage: string, score_state: string | null = null) =>
      TRIAGE_TOPIC.hasData!({ ...submission, stage, score_state } as unknown as SubmissionDetail);
    expect(at("received")).toBe(false);
    expect(at("extracted")).toBe(true);
    expect(at("cleared")).toBe(true);
    expect(at("triaged", "scored")).toBe(true);
  });

  it("only names missing values that block the decline check in the ranking message", async () => {
    answer = {
      ...triage,
      score: { ...triage.score!, state: "needs_information" },
      missing: [
        { field: "annual_revenue", label: "Annual revenue", rules: 1, blocks_decline: false },
        { field: "years_in_business", label: "Years in business", rules: 1, blocks_decline: true },
      ],
    };
    renderPanel([]);
    const message = await screen.findByText(/Ranking is on hold/);
    // No score, so nothing to call preliminary, once the check is there.
    await vi.waitFor(() => expect(askedForCheck()).toBe(true));
    await act(async () => undefined);
    expect(screen.queryByText(/^Preliminary$|The AI check has not run yet/)).toBeNull();
    expect(message).toHaveTextContent("Ranking is on hold: years in business is missing.");
    expect(message).not.toHaveTextContent("annual revenue");
  });

  it("names what is missing in the message, and why it is missing only with the list", async () => {
    answer = {
      ...triage,
      score: { ...triage.score!, state: "needs_information" },
      missing: [{ field: "industry_type", label: "Industry type (sIC code not in the appetite guide's mapping)", rules: 1, blocks_decline: true }],
    };
    renderPanel([]);
    expect(await screen.findByText(/Ranking is on hold/)).toHaveTextContent("Ranking is on hold: industry type is missing.");
    expect(screen.getByText(/^Industry type \(sIC code not in the appetite guide's mapping\): 1 rule/)).toBeInTheDocument();
  });

  it("offers no estimated tick on a value that may not be an estimate", async () => {
    answer = {
      ...triage,
      missing: [{ field: "annual_revenue", label: "Annual revenue", rules: 1, blocks_decline: false }],
      enterable: [{ path: "insured.annual_revenue", label: "Annual revenue", kind: "money", hint: null, choices: [], has_value: false, value: null }],
    };
    renderPanel(["enter_value"]);
    const form = await screen.findByRole("form", { name: "Annual revenue" });
    expect(within(form).queryByRole("checkbox", { name: "Estimated" })).not.toBeInTheDocument();
  });

  it("shows a score kept from the earlier structure as kept: its number, its earlier word and its reasons", async () => {
    answer = kept;
    renderPanel([]);
    expect(await screen.findByText("58")).toBeInTheDocument();
    expect(screen.getByText("Adverse")).toBeInTheDocument();
    // A routine state in plain words, not a notice that waits.
    expect(screen.getByText(/Worked out under the earlier structure/)).toHaveClass("text-muted-foreground");
    expect(screen.getByText(/Worked out under the earlier structure/).closest("[data-notice]")).toBeNull();
    expect(screen.getByText("Excess: Adverse, suggested: decline this line")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Appetite tier" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Likelihood to bind" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Details" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /How the .* was worked out/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/Appetite fit/)).not.toBeInTheDocument();
  });

  it("shows only the decisions the API allows, and a decline needs a reason", async () => {
    const user = userEvent.setup();
    const changed = renderPanel(["decline", "move_to_review"]);
    await screen.findByRole("heading", { name: "Details" });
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

  describe("above the buttons, for the person looking", () => {
    const action = (name: string, allowed = true, role_allows = true, reason: string | null = null) =>
      ({ name, label: name, needs_person: true, allowed, reason, role_allows });
    const halima = { id: "halima", name: "Halima Osei" };
    const decides = [action("move_to_review"), action("decline"), action("withdraw")];
    const other = "Assigned to someone else: only they, or a manager, may do this";
    it.each([
      ["its underwriter", me, [action("adjust_endorsements")]],
      ["a second underwriter", halima, [action("adjust_endorsements", false, true, other)]],
      ["a person who can assign", halima, [action("adjust_endorsements"), action("assign")]],
      ["a role that does not decide", halima, [action("adjust_endorsements", false, false)]],
    ] as const)("in review, for %s: the start and the wait take the place of the decision", async (_who, owner, actions) => {
      const usual = vi.mocked(fetch).getMockImplementation()!;
      vi.mocked(fetch).mockImplementation((input, init) => String(input).endsWith("/waiting-on")
        ? Promise.resolve(Response.json({ current: { party: "broker", party_words: "the broker", overdue: false } }))
        : usual(input, init));
      renderPanel(actions.filter((a) => a.allowed).map((a) => a.name), vi.fn(), {
        ...submission, stage: "in_review", stage_entered_at: "2026-11-17T09:00:00Z",
        assigned_underwriter: owner, allowed_actions: actions,
      } as unknown as SubmissionDetail);
      expect(await screen.findByText(/^In review since Nov 17, 9:00 AM/)).toBeVisible();
      expect(screen.queryByText(/decide on this file|Your decision|Assigned to someone else|You can decide/)).toBeNull();
      expect(await screen.findByText("This file waits on the broker.")).toBeVisible();
    });

    it.each([
      ["a manager, on somebody else's file", halima, decides,
        "Next step for Halima Osei: decide on this file. You can decide too, because you can assign files.", ["Start risk review", "Decline…", "Withdraw…"]],
      ["somebody else, who may only look", halima, [action("decline", false, true, other), action("rescore")], other, ["Re-score"]],
      ["a role that does not decide", halima, [action("decline", false, false)], "Next step for Halima Osei: decide on this file.", []],
      ["the person who may take it", null, [action("claim"), action("decline", false, true, "Not assigned yet")],
        "Assign this file to yourself to decide on it.", []],
      ["a person who only assigns", null, [action("assign"), action("decline", false, false)],
        "Assign this file to an underwriter, at the top of this page.", []],
      ["anybody else, while nobody has it", null, [action("decline", false, false)],
        "Somebody who can assign files gives this one to an underwriter.", []],
    ])("%s", async (_who, assigned_underwriter, allowed_actions, words, names) => {
      const allowed = allowed_actions.filter((a) => a.allowed).map((a) => a.name);
      renderPanel(allowed, vi.fn(), { ...submission, assigned_underwriter, allowed_actions } as unknown as SubmissionDetail);
      expect(await screen.findByText(words)).toBeInTheDocument();
      expect(screen.queryByText(/Your decision/)).toBeNull();
      const box = screen.getByText(words).closest("section, div")!.parentElement!;
      const shown = within(box).queryAllByRole("button").map((b) => b.textContent);
      expect(shown.filter((name) => /^(Start|Decline|Withdraw|Re-score|Assign)/.test(name ?? ""))).toEqual(names);
      // The file waits for somebody else: a manager's buttons work, and nothing points at them.
      expect(nexts()).toEqual([]);
    });
  });

  it("says nothing about decisions the role does not take", async () => {
    renderPanel([], vi.fn(), {
      ...submission,
      allowed_actions: [
        { name: "decline", label: "Decline", needs_person: true, allowed: false, reason: "Your role does not allow this", role_allows: false },
      ],
    } as unknown as SubmissionDetail);
    await screen.findByRole("heading", { name: "Details" });
    expect(screen.queryByText("Your role does not allow this")).not.toBeInTheDocument();
  });

  it("leads each reason to its evidence on the topic", () => {
    expect(reasonAnchor("rule:r1")).toBe("rule-r1");
    expect(reasonAnchor("profitability:excess")).toBe("line-excess");
    expect(reasonAnchor("broker:b1")).toBe("likelihood_to_bind");
    expect(reasonAnchor("playbook:pb4")).toBe("playbook-pb4");
    expect(reasonAnchor("component:hit_ratio")).toBe("component-hit_ratio");
    expect(reasonAnchor("tier")).toBe("tier");
    expect(reasonAnchor("missing")).toBe("missing");
    expect(reasonAnchor(null)).toBeNull();
  });
});

describe("Triage in two parts", () => {
  function part(id: string) {
    const detail = document.querySelector<HTMLDetailsElement>(`details[data-detail][id="${id}"]`);
    expect(detail, id).not.toBeNull();
    return detail!;
  }

  const title = (id: string) => part(id).querySelector("summary")!;
  const ready = () => screen.findByRole("heading", { name: "Details" });

  it("folds the explanation away, and says behind each title what waits there", async () => {
    renderPanel(["drop_line"]);
    await ready();
    expect(screen.getByText("The explanation behind the summary. Open what you want to check.")).toBeInTheDocument();
    const parts = Array.from(document.querySelectorAll("details[data-detail]"));
    expect(parts.map((item) => item.id)).toEqual(["tier", "score", "likelihood_to_bind", "playbook-flags", "versions"]);
    for (const item of parts) expect(item).not.toHaveAttribute("open");
    expect(title("tier")).toHaveTextContent("2 lines · 1 expiring premium missing");
    expect(title("score")).toHaveTextContent("1 red flag counted");
    expect(title("likelihood_to_bind")).toHaveTextContent("not enough history");
    expect(await within(title("playbook-flags")).findByText("documents not checked yet")).toBeVisible();
    expect(title("versions")).toHaveTextContent("Versions and assignment");
    expect(part("versions")).toHaveTextContent(/Scored Nov 17/);
    expect(part("score")).toHaveTextContent(triage.how_worked_out[0]!);
    const byLine = screen.getByText("By line").parentElement!;
    expect(byLine).toHaveTextContent(/GL Preferred.*XS Undesirable/);
    expect(byLine.querySelector('[data-tier="undesirable"]')).toHaveClass("text-tier-undesirable");
    expect(screen.getByText("The guide suggests declining XS.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See why, or drop the line" })).toHaveAttribute("href", expect.stringMatching(/#line-excess$/));
    expect(screen.getByText("XS has no expiring premium. It only affects the weight of the line.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Enter it" })).toHaveAttribute("href", expect.stringMatching(/#premium-excess$/));
  });

  it("separates a rule name only from words that precede it", async () => {
    const gl = triage.lines[0]!;
    answer = { ...triage, lines: [
      { ...gl, rules: [rule("general_liability", "Preferred", "prefer", "Preferred")] },
      triage.lines[1]!,
    ] };
    renderPanel([]);
    await ready();
    const why = (id: string) => document.querySelector(`#rule-${id} > p`);
    expect(why("general_liability")).toHaveTextContent(/^Restaurants: general_liability$/);
    expect(why("excess")).toHaveTextContent(/Suggested: decline this line\s*· Restaurants: excess/);
    expect(why("commentary")).toHaveTextContent(/”\s*· Restaurants: commentary/);
  });

  it.each([
    [2, true, "GL and XS", "Enter: GL · XS"],
    [3, true, "GL, XS and Prop", "Enter: GL · XS · Prop"],
    [3, false, "GL, XS and Prop", ""],
  ] as const)("groups %i missing premiums with entry allowed %s", async (count, allowed, names, links) => {
    const lines = [
      { ...triage.lines[0]!, premium: null },
      triage.lines[1]!,
      { ...triage.lines[0]!, line: "property" as const, label: "Property", rules: [], premium: null },
    ].slice(0, count);
    answer = {
      ...triage, lines,
      enterable: allowed ? lines.map(({ line, label }) => ({
        ...triage.enterable[0]!, path: `coverage.${line}.expiring_premium`, label: `${label}: expiring premium`,
      })) : [],
    };
    renderPanel(allowed ? ["enter_value"] : []);
    await ready();
    const text = screen.getByText(/have no expiring premium/);
    expect(text.textContent?.trim()).toBe(`${names} have no expiring premium. It only affects the weight of the lines. ${links}`.trim());
    expect(within(text).queryAllByRole("link")).toHaveLength(allowed ? count : 0);
    if (allowed) {
      for (const [index, { line }] of lines.entries()) {
        const code = ["GL", "XS", "Prop"][index];
        const link = within(text).getByRole("link", { name: `Enter the expiring premium for ${code}` });
        expect(link).toHaveAttribute("href", expect.stringMatching(new RegExp(`#premium-${line}$`)));
      }
    }
  });

  it.each([
    [1, 3, "1 of 3 quotes bound, 17 quotes needed"],
    [0, 0, "no quotes yet, 17 needed"],
    [0, 1, "0 of 1 quote bound, 17 quotes needed"],
  ] as const)("explains a short history of %i binds from %i quotes using the saved minimum", async (binds, quotes, words) => {
    const likelihood = triage.likelihood_to_bind!;
    answer = { ...triage, likelihood_to_bind: {
      ...likelihood, min_quotes: 17, hit_ratio: { ...likelihood.hit_ratio, binds, quotes },
    } };
    renderPanel([]);
    await ready();
    expect(title("likelihood_to_bind")).toHaveTextContent(words);
  });

  it.each([false, true])("names the model that gave the likelihood, enough quotes or not (%s)", async (enough) => {
    const likelihood = triage.likelihood_to_bind!;
    answer = { ...triage, likelihood_to_bind: {
      ...likelihood, level_words: "Above average", min_quotes: 10,
      hit_ratio: { ...likelihood.hit_ratio, quotes: enough ? 12 : 3, enough_history: enough },
      model: {
        version_id: "m3", number: 3, name: "Model", description: "", synthetic: true,
        evaluated: true, probability: "0.3", book_average: "0.2", factor: "1.5", inputs: [],
        fitted_on: { synthetic: true, outcomes: 100, bound: 20, from: likelihood.since, to: likelihood.until, source: "Test" },
      },
    } };
    renderPanel([]);
    await ready();
    expect(title("likelihood_to_bind")).toHaveTextContent("from likelihood model version 3");
  });

  it("counts dropped lines separately before missing premiums", async () => {
    answer = { ...triage, dropped: [{ line: "property", label: "Property", reason: "Not requested", user: null, at: null }] };
    renderPanel([]);
    await ready();
    expect(title("tier")).toHaveTextContent("2 lines · 1 dropped · 1 expiring premium missing");
  });

  it("says no more than there is: one line, no approved playbook, a likelihood with its quotes", async () => {
    const likelihood = triage.likelihood_to_bind!;
    live.current_version_number = null;
    answer = {
      ...triage,
      lines: [{ ...triage.lines[0]!, premium: null }],
      flags: { ...triage.flags!, playbook_version: null, passages: [] },
      playbook_version: null,
      likelihood_to_bind: {
        ...likelihood, level: "average", level_words: "Average",
        hit_ratio: { ...likelihood.hit_ratio, binds: 8, quotes: 20, enough_history: true, level: "average" },
      },
    };
    renderPanel([]);
    await ready();
    expect(title("tier")).toHaveTextContent("1 line");
    expect(title("tier")).not.toHaveTextContent("missing");
    expect(title("score")).toHaveTextContent("from 50");
    expect(title("score")).not.toHaveTextContent("no flag counted");
    expect(title("likelihood_to_bind")).toHaveTextContent("8 of 20 quotes bound");
    expect(await within(title("playbook-flags")).findByText("no approved playbook yet")).toBeVisible();
    expect(screen.queryByText("By line")).not.toBeInTheDocument();
    expect(screen.queryByText(/has no expiring premium\. It only/)).not.toBeInTheDocument();
  });

  it.each([
    ["never checked", null, 1, "documents not checked yet", "from 50"],
    ["read, no flags", reading, 1, "no flag in the documents", "from 50, no flag counted"],
    ["a new playbook", reading, 2, "not checked for playbook v2 yet", "from 50"],
  ] as const)("the score and flags headings share the current reading: %s", async (_state, last, version, hint, words) => {
    answer = { ...triage, flags: { ...triage.flags!, passages: [], read_at: last ? null : reading.at } };
    live.last_reading = last;
    live.current_version_number = version;
    check = last ? doneCheck({ red: 0, undecided: 0 }) : aiCheck();
    renderPanel([]);
    await ready();
    expect(await within(title("playbook-flags")).findByText(hint)).toBeVisible();
    expect(await within(title("score")).findByText(words)).toBeVisible();
    if (words === "from 50") expect(title("score")).not.toHaveTextContent("no flag counted");
  });

  it("leaves a line outside the average out of the missing premium count", async () => {
    answer = { ...triage, lines: [{ ...triage.lines[0]!, left_out: "N/A", premium: null }, triage.lines[1]!] };
    renderPanel([]);
    await ready();
    expect(title("tier")).not.toHaveTextContent("missing");
    expect(screen.queryByRole("link", { name: "Enter it" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See why" })).toHaveAttribute("href", expect.stringMatching(/#line-excess$/));
  });

  it.each([
    [0, 0, "no flag in the documents"],
    [1, 1, "1 flag, not yet confirmed"],
    [1, 0, "1 flag, confirmed"],
    [3, 0, "3 flags, all confirmed"],
    [3, 2, "3 flags, 2 not yet confirmed"],
  ] as const)("once the documents are read, says how many of the flags (%i) wait for a person (%i)", async (count, waiting, words) => {
    check = doneCheck();
    live.last_reading = reading;
    live.flags = [
      ...Array.from({ length: count }, (_, i) => flag(String(i), i < waiting ? "recorded" : "confirmed")),
      { ...flag("earlier", "recorded"), is_current: false },
      flag("dismissed", "dismissed"),
    ];
    renderPanel([]);
    await ready();
    expect(await within(title("playbook-flags")).findByText(words)).toBeVisible();
    expect(title("score")).toHaveTextContent("1 red flag counted");
    expect(sent.filter(({ url }) => url.endsWith("/flags"))).toHaveLength(1);
  });

  it.each([
    [null, null, "no approved playbook yet"],
    [1, null, "documents not checked yet"],
    [2, reading, "not checked for playbook v2 yet"],
  ] as const)("uses the live playbook to say %s, %s, %s", async (version, last, words) => {
    answer = { ...triage, flags: { ...triage.flags!, read_at: reading.at } };
    live.current_version_number = version;
    live.last_reading = last;
    renderPanel([]);
    await ready();
    expect(await within(title("playbook-flags")).findByText(words)).toBeVisible();
  });

  it("leaves the flags hint empty until the reading arrives", async () => {
    const respond = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) =>
      String(input).endsWith("/flags") ? new Promise<Response>(() => {}) : respond(input, init),
    );
    renderPanel([]);
    await screen.findByText("Loading the flags from the playbook…");
    expect(title("playbook-flags")).toHaveTextContent(/^Flags from the playbook$/);
  });

  it("does not say that no flag was counted when a document came after the check", async () => {
    check = doneCheck({ gap: "documents", parts: [checked("casualty"), checked("playbook"), checked("summary", "done")] });
    live.last_reading = reading;
    renderPanel([]);
    await ready();
    expect(await within(title("playbook-flags")).findByText("not checked since the file changed")).toBeVisible();
  });

  it.each([["Decline", "Declining"], ["Withdraw", "Withdrawing"]])("says in the form that %s stops a running AI check, and only there", async (name, what) => {
    check = aiCheck({ id: "c1", running: true });
    renderPanel(["send_on_to_review", "decline", "withdraw"]);
    await ready();
    expect(await screen.findByText("The AI check is running.")).toBeVisible();
    expect(screen.queryByText(/still running/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Send on to review…" }));
    expect(screen.queryByText(/still running/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await userEvent.click(screen.getByRole("button", { name: `${name}…` }));
    expect(screen.getByText(`The AI check is still running. ${what} stops it, and what it has cost so far is still charged.`)).toBeVisible();
  });

  it("says nothing of an AI check in the form while none runs", async () => {
    renderPanel(["decline"]);
    await ready();
    await screen.findByText("The AI check has not run yet.");
    await userEvent.click(screen.getByRole("button", { name: "Decline…" }));
    expect(screen.queryByText(/still running/)).toBeNull();
  });

  it("explains the reason to someone who can send on but cannot decline", async () => {
    renderPanel(["send_on_to_review", "rescore"]);
    await ready();
    expect(screen.getByText("Send on asks for a reason first.")).toBeInTheDocument();
  });

  it("leaves no empty explanation after Re-score alone", async () => {
    renderPanel(["rescore"]);
    await ready();
    expect(screen.queryByRole("group", { name: "Triage decisions" })).toBeNull();
    expect(screen.getByRole("button", { name: "Re-score" }).parentElement!.nextElementSibling).toBeNull();
  });

  it("says above and below the buttons what they do, and only to who has them", async () => {
    renderPanel(["move_to_review", "decline", "withdraw"]);
    await ready();
    expect(screen.getByText("Your decision: review this file, decline it or withdraw it.")).toBeInTheDocument();
    expect(screen.getByText("Start risk review records your decision to continue and lets the endorsement rules run. No AI runs and nothing is charged. Open items stay open. Cannot be undone.")).toBeInTheDocument();
    expect(screen.getByText("Decline and Withdraw ask for a reason first.")).toBeInTheDocument();
    expect(screen.queryByText(/Sending on/)).not.toBeInTheDocument();
  });

  it("points at the three decisions together, then in the form at the box and at its button", async () => {
    testClock({ runs: true });
    renderPanel(["move_to_review", "decline", "withdraw", "rescore"]);
    await ready();
    const frame = screen.getByRole("group", { name: "Triage decisions" });
    expect(nexts()).toEqual(["Start risk review, Decline…, Withdraw…"]);
    expect(frame).not.toHaveTextContent("Re-score");
    expect(screen.getByRole("button", { name: "Re-score" })).toBeInTheDocument();
    const room = document.querySelectorAll("[data-next-tag]").length;
    await userEvent.click(within(frame).getByRole("button", { name: "Decline…" }));
    expect(nexts()).toEqual(["(box)"]);
    expect(screen.getByRole("button", { name: "Decline" })).toBeDisabled();
    await later(500);
    expect(moves()).toEqual(["(box)"]);
    // The room beside the three stays theirs.
    expect(document.querySelectorAll("[data-next-tag]")).toHaveLength(room + 2);
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside our appetite");
    expect(nexts()).toEqual(["Decline"]);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(nexts()).toEqual(["Start risk review, Decline…, Withdraw…"]);
  });

  it("never points into the form for dropping a line", async () => {
    renderPanel(["move_to_review", "decline", "withdraw", "drop_line"]);
    await ready();
    const frame = ["Start risk review, Decline…, Withdraw…"];
    await userEvent.click(title("tier"));
    await userEvent.click(screen.getByRole("button", { name: "Drop a line…" }));
    await userEvent.selectOptions(screen.getByLabelText("Line to drop"), triage.lines[0]!.line);
    expect(nexts()).toEqual(frame);
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Placed elsewhere");
    expect(nexts()).toEqual(frame);
  });

  it.each(["Start risk review", "Re-score", "Decline"])("points at nothing while it is on its way: %s", async (name) => {
    renderPanel(["move_to_review", "decline", "withdraw", "rescore"]);
    await ready();
    expect(screen.getByRole("group", { name: "Triage decisions" })).toHaveClass("border");
    if (name === "Decline") {
      await userEvent.click(screen.getByRole("button", { name: "Decline…" }));
      await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside our appetite");
    }
    vi.mocked(fetch).mockReturnValue(new Promise(() => {}));
    await userEvent.click(screen.getByRole("button", { name }));
    expect(screen.getByRole("button", { name })).toBeDisabled();
    expect(nexts()).toEqual([]);
  });

  it.each([true, false])("with information missing, explains sending on only when allowed (%s)", async (send) => {
    answer = {
      ...triage,
      score: { ...triage.score!, state: "needs_information", value: null },
      missing: [{ field: "years_in_business", label: "Years in business", rules: 1, blocks_decline: true }],
    };
    renderPanel(send ? ["send_on_to_review", "decline", "withdraw"] : ["decline", "withdraw"]);
    await ready();
    expect(document.querySelector("details[data-detail]")).toBe(part("missing"));
    expect(part("missing")).toHaveAttribute("open");
    expect(title("missing")).toHaveTextContent(/What is missing\s*1/);
    expect(title("score")).toHaveTextContent("no score yet");
    expect(screen.queryByText(/Your decision|Start risk review/)).not.toBeInTheDocument();
    expect(screen.getByText(send ? "All three ask for a reason first." : "Decline and Withdraw ask for a reason first.")).toBeInTheDocument();
    const starts = "Sending on lets the endorsement rules run. No AI runs and nothing is charged. Cannot be undone.";
    expect(screen.queryByText(starts)).not.toBeInTheDocument();
    // Who may not send it on asks the broker; the two buttons that are left are not the way.
    expect(nexts()).toEqual([send ? "Send on to review…, Decline…, Withdraw…" : "Review broker requests"]);
    if (!send) {
      expect(screen.getByRole("link", { name: "Review broker requests" })).toBeVisible();
      expect(screen.queryByRole("button", { name: "Send on to review…" })).not.toBeInTheDocument();
      return;
    }
    await userEvent.click(screen.getByRole("button", { name: "Send on to review…" }));
    expect(screen.getByText(starts)).toBeInTheDocument();
  });

  it("leads from a suggested decline of the whole file to its reasons", async () => {
    answer = { ...triage, score: { ...triage.score!, state: "decline_suggested", value: null } };
    renderPanel([]);
    await ready();
    expect(title("score")).toHaveTextContent("decline suggested");
    const link = screen.getByRole("link", { name: "How the tier was worked out" });
    expect(link).toHaveAttribute("href", expect.stringMatching(/#tier$/));
    expect(link.parentElement).toHaveTextContent("The appetite guide suggests declining this submission. The reasons are under How the tier was worked out.");
    expect(screen.queryByText(/The guide suggests declining XS/)).not.toBeInTheDocument();
  });

  it("replaces the broker link in a form, hides the label during re-scoring and stays still after a refusal", async () => {
    testClock({ runs: true });
    renderPanel(["decline", "withdraw", "rescore"]);
    await ready();
    await later(500);
    expect(moves()).toEqual(["Review broker requests"]);
    await userEvent.click(screen.getByRole("button", { name: "Decline…" }));
    expect(nexts()).toEqual(["(box)"]);
    let refuse!: () => void;
    vi.mocked(fetch).mockImplementationOnce(() => new Promise((resolve) => {
      refuse = () => resolve(Response.json({ detail: "Already running" }, { status: 409 }));
    }));
    await userEvent.click(screen.getByRole("button", { name: "Re-score" }));
    expect(nexts()).toEqual([]);
    refuse();
    await screen.findByRole("alert");
    // The message comes first: as long as it is there nothing moves, in the form and after it.
    await later(1000);
    expect(nexts()).toEqual(["(box)"]);
    expect(moves()).toEqual([]);
    fireEvent.input(screen.getByPlaceholderText("Why, for the log"), { target: { value: "Outside our appetite" } });
    await later(4000);
    expect(nexts()).toEqual(["Decline"]);
    expect(moves()).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await later(1000);
    expect(nexts()).toEqual(["Review broker requests"]);
    expect(moves()).toEqual([]);
  });

  it("stays still after a refused re-score though no form was opened", async () => {
    testClock({ runs: true });
    renderPanel(["decline", "withdraw", "rescore"]);
    await ready();
    await later(500);
    expect(moves()).toEqual(["Review broker requests"]);
    let refuse!: () => void;
    vi.mocked(fetch).mockImplementationOnce(() => new Promise((resolve) => {
      refuse = () => resolve(Response.json({ detail: "Already running" }, { status: 409 }));
    }));
    await userEvent.click(screen.getByRole("button", { name: "Re-score" }));
    expect(nexts()).toEqual([]);
    refuse();
    await screen.findByRole("alert");
    await later(1000);
    expect(nexts()).toEqual(["Review broker requests"]);
    expect(moves()).toEqual([]);
  });

  it.each<[string, string, () => Promise<unknown>]>([
    ["a line dropped", "drop_line", async () => {
      await userEvent.click(screen.getByRole("button", { name: "Drop a line…", hidden: true }));
      await userEvent.selectOptions(screen.getByRole("combobox", { name: "Line to drop", hidden: true }), "excess");
      await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Elsewhere");
      await userEvent.click(screen.getByRole("button", { name: "Drop the line", hidden: true }));
    }],
    ["a missing value entered", "enter_value", async () => {
      await userEvent.type(screen.getByRole("textbox", { name: /Number of employees/ }), "12");
      await userEvent.click(screen.getByRole("button", { name: "Enter" }));
    }],
  ])("stands still beside the message that this was refused, and moves once it is folded away: %s", async (_what, may, act) => {
    testClock({ runs: true });
    answer = { ...triage, missing: [{ field: "insured.employee_count", label: "Number of employees", rules: 1, blocks_decline: false }],
      enterable: [{ path: "insured.employee_count", label: "Number of employees", kind: "integer", hint: null, choices: [], has_value: false, value: null, may_be_estimated: false }] } as unknown as Triage;
    renderPanel(["move_to_review", "decline", "withdraw", may]);
    await ready();
    const decisions = ["Start risk review, Decline…, Withdraw…"];
    await later(500);
    expect(moves()).toEqual(decisions);
    vi.mocked(fetch).mockResolvedValueOnce(Response.json({ detail: "Not now" }, { status: 409 }));
    await act();
    const message = await screen.findByRole("alert");
    expect(message).toHaveTextContent("Nothing changed. Not now.");
    await later(4000);
    expect(nexts()).toEqual(decisions);
    expect(moves()).toEqual([]);
    message.closest("details")!.open = false;
    await later(1000);
    expect(moves()).toEqual(decisions);
  });

  it("tells a manager to ask the broker for somebody else's file, and points at nothing", async () => {
    answer = { ...triage, missing: [{ field: "years_in_business", label: "Years in business", rules: 1, blocks_decline: true }] };
    renderPanel(["decline", "withdraw"], vi.fn(), { ...submission, assigned_underwriter: { id: "u2", name: "Halima Osei" } } as SubmissionDetail);
    await ready();
    expect(screen.getByRole("link", { name: "Review broker requests" })).toBeVisible();
    expect(nexts()).toEqual([]);
    expect(screen.getByRole("group", { name: "Triage decisions" })).not.toHaveClass("border");
    await userEvent.click(screen.getByRole("button", { name: "Decline…" }));
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside our appetite");
    expect(nexts()).toEqual([]);
  });

  it("says in review since when, to everybody, once the file is in review", async () => {
    renderPanel([], vi.fn(), { ...submission, stage: "in_review", stage_entered_at: "2026-11-17T09:00:00Z" });
    await ready();
    expect(screen.getByText(/^In review since Nov 17, 9:00 AM/)).toBeInTheDocument();
    expect(screen.queryByText(/Your decision|ask for a reason first/)).not.toBeInTheDocument();
  });

  it.each([
    [1, "1 note in the appetite guide needs a look.", "Read it"],
    [2, "2 notes in the appetite guide need a look.", "Read them"],
  ] as const)("leads to the %i notes no rule can express", async (count, words, action) => {
    answer = { ...triage, notes: Array.from({ length: count }, (_, i) => ({ text: `Note ${i}`, passage: null })) };
    renderPanel([]);
    await ready();
    expect(screen.getByText(words)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: action });
    expect(link).toHaveAttribute("href", expect.stringMatching(/#guide-notes$/));
    await userEvent.click(link);
    expect(part("tier")).toHaveAttribute("open");
    expect(document.getElementById("guide-notes")).toHaveFocus();
  });

  it("opens a part from its link once, with the cursor in the box, and keeps what was typed", async () => {
    const user = userEvent.setup();
    const query = new QueryClient();
    render(
      <QueryClientProvider client={query}>
        <MemoryRouter>
          <AuthProvider>
            <TriagePanel submission={submission} can={() => true} onChanged={vi.fn()} />
          </AuthProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const link = await screen.findByRole("link", { name: "Enter it" });
    await user.click(link);
    const box = within(part("tier")).getByRole("textbox");
    expect(part("tier")).toHaveAttribute("open");
    expect(box).toHaveFocus();
    await user.type(box, "8200");
    await user.click(title("tier"));
    expect(part("tier")).not.toHaveAttribute("open");
    answer = { ...triage, settings_is_current: false };
    await query.invalidateQueries({ queryKey: ["triage", submission.id] });
    await screen.findByText(/Newer versions are available/);
    expect(part("tier")).not.toHaveAttribute("open");
    expect(box).not.toHaveFocus();
    await user.click(link);
    expect(box).toHaveFocus();
    expect(box).toHaveValue("8200");
  });

  async function openWithTabs() {
    const query = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
    query.setQueryData(["submission", "s1"], {
      ...submission, reference: "SUB-2026-00001", insured: { legal_name: "Larkmoor" }, broker: { name: "Brook" },
      stage_entered_at: reading.at, stage_label: "Triaged", effective_date: "2027-01-01", attention: [],
      losses: [], loss_periods: [], locations: [], vehicle_groups: [], exposures: [], exposure_periods: [],
      requested_coverage: {}, named_insureds: [], dropped_lines: [], custom_values: {}, underlying_policies: [],
      allowed_actions: [{ name: "enter_value", allowed: true }, { name: "decline", allowed: true }],
    });
    query.setQueryData(["submission", "s2"], { insured: { legal_name: "Westmere" } });
    const router = createMemoryRouter([{ path: "/submissions/:id", element: <SubmissionPage /> }], {
      initialEntries: ["/submissions/s1?topic=triage&files=s1,s2&loss_runs.page=2"],
    });
    render(
      <QueryClientProvider client={query}>
        <AuthProvider><RouterProvider router={router} /></AuthProvider>
      </QueryClientProvider>,
    );
    return { router, link: await screen.findByRole("link", { name: "Enter it" }) };
  }

  it("keeps open files and topic parameters on an installed workbench", async () => {
    installed = true;
    const { link, router } = await openWithTabs();
    await userEvent.click(link);
    expect(screen.getByRole("button", { name: "Close Westmere" })).toBeInTheDocument();
    const search = new URLSearchParams(router.state.location.search);
    expect(search.get("files")).toBe("s1,s2");
    expect(search.get("loss_runs.page")).toBe("2");
    expect(within(part("tier")).getByRole("textbox")).toHaveFocus();
  });

  it("rewriting the address with the same history state does not repeat the click", async () => {
    const { link, router } = await openWithTabs();
    await userEvent.click(link);
    await userEvent.click(title("tier"));
    const { search, hash, state } = router.state.location;
    await act(async () => router.navigate({ search: search + "&loss_runs.sort=date", hash }, { state, replace: true }));
    expect(part("tier")).not.toHaveAttribute("open");
  });

  it("closing a sibling tab does not follow a premium link again", async () => {
    const user = userEvent.setup();
    const { link } = await openWithTabs();
    await user.click(link);
    const box = within(part("tier")).getByRole("textbox");
    expect(box).toHaveFocus();
    await user.click(title("tier"));
    await user.click(screen.getByRole("button", { name: "Decline…" }));
    const reason = screen.getByPlaceholderText("Why, for the log");
    await user.type(reason, "Wrong");
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    try {
      scroll.mockClear();
      await user.click(screen.getByRole("button", { name: "Close Westmere" }));
      expect(part("tier")).not.toHaveAttribute("open");
      expect(box).not.toHaveFocus();
      expect(scroll).not.toHaveBeenCalled();
      expect(reason).toHaveValue("Wrong");
      await user.type(reason, " class");
      expect(reason).toHaveValue("Wrong class");
      await user.click(link);
      expect(box).toHaveFocus();
    } finally {
      scroll.mockRestore();
    }
  });

  it("opens the flags when reading them fails", async () => {
    const fetchAnswer = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) =>
      String(input).endsWith("/flags")
        ? Promise.resolve(new Response(JSON.stringify({ detail: "Could not load flags" }), { status: 500 }))
        : fetchAnswer(input, init),
    );
    renderPanel([]);
    expect(await screen.findByText("Could not load flags")).toBeVisible();
    expect(part("playbook-flags")).toHaveAttribute("open");
    expect(title("playbook-flags")).toHaveTextContent(/^Flags from the playbook$/);
  });

  it("opens the part an error stands in", async () => {
    const user = userEvent.setup();
    renderPanel(["enter_value"]);
    await ready();
    await user.click(title("tier"));
    const form = within(part("tier")).getByRole("form", { name: "Excess: expiring premium" });
    await user.type(within(form).getByRole("textbox"), "400");
    let reply!: (response: Response) => void;
    vi.mocked(fetch).mockReturnValueOnce(new Promise<Response>((resolve) => { reply = resolve; }));
    await user.click(within(form).getByRole("button", { name: "Enter" }));
    await user.click(title("tier"));
    expect(part("tier")).not.toHaveAttribute("open");
    reply(new Response(JSON.stringify({ detail: "Check the amount" }), { status: 422 }));
    expect(await screen.findByText("Nothing changed. Check the amount.")).toBeVisible();
    expect(part("tier")).toHaveAttribute("open");
  });
});

describe("the Score card's reasons (plan section 14, point 72)", () => {
  const DECLINE =
    "General liability: Undesirable, suggested: decline this line (Hospitality (Non-Hotel/Restaurant): general liability)";
  const TIER =
    "Tier Considered: the average of general liability Undesirable, commercial auto Preferred, workers compensation Preferred, each line weighing the same (no line has an expiring premium).";
  const FLAG = "Red flag: Three or more general liability claims in five years (playbook passage D5), from a rule on the record";

  /** Where `words` stand in `text`, as the API gives them. */
  const at = (text: string, words: string, tier: string, line: string | null = null): ReasonMark => {
    const start = text.indexOf(words);
    return { start, end: start + words.length, tier, line };
  };
  const tierMarks = [
    at(TIER, "Considered", "considered"),
    at(TIER, "general liability Undesirable", "undesirable", "general_liability"),
    at(TIER, "commercial auto Preferred", "preferred", "commercial_auto"),
    at(TIER, "workers compensation Preferred", "preferred", "workers_compensation"),
  ];
  const reasons = (marks: ReasonMark[] = tierMarks): Reason[] => [
    { text: DECLINE, helps: false, factor: "tier", link: "rule:r1", decline: true, marks: [at(DECLINE, "General liability: Undesirable", "undesirable", "general_liability")] },
    { text: TIER, helps: null, factor: "tier", link: "tier", marks },
    { text: FLAG, helps: false, factor: "flags", link: "playbook:pb4" },
  ];
  const withReasons = (given: Reason[]): Triage => ({ ...triage, score: { ...triage.score!, reasons: given } });

  function renderScoreCard(of = submission) {
    const ScoreCard = SCORE_CARD.card;
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <AuthProvider>
            <ScoreCard submission={of} can={() => false} onChanged={vi.fn()} />
          </AuthProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
  }
  const marksIn = (element: HTMLElement) =>
    within(element)
      .queryAllByRole("img")
      .map((mark) => [mark.getAttribute("aria-label"), mark.dataset.tier, mark.getAttribute("title"), mark.textContent]);

  it("draws each tier the API marked: a line's as its short name and word in the tier's colour, the submission's as its filled mark", async () => {
    answer = withReasons(reasons());
    renderScoreCard();
    // The whole reason is the link to its evidence, and reads to a screen reader as written.
    const decline = await screen.findByRole("link", { name: DECLINE });
    expect(screen.queryByRole("link", { name: "Triage" })).not.toBeInTheDocument();
    expect(decline).toHaveAttribute("href", "/submissions/s1?topic=triage#rule-r1");
    expect(marksIn(decline)).toEqual([["General liability: Undesirable", "undesirable", "General liability: Undesirable", "GL Undesirable"]]);
    const lineMark = within(decline).getByRole("img");
    expect(lineMark).toHaveClass("text-tier-undesirable");
    expect(lineMark.className).not.toMatch(/\bbg-tier-|\brounded-chip\b|-my-px/);
    expect(decline).toHaveTextContent(/^GL Undesirable, suggested: decline this line \(Hospitality \(Non-Hotel\/Restaurant\): general liability\)$/);

    const details = screen.getByText("Why this tier and score?");
    expect(details.closest("details")).not.toHaveAttribute("open");
    await userEvent.click(details);
    const tier = screen.getByRole("link", { name: TIER });
    expect(tier).toHaveAttribute("href", "/submissions/s1?topic=triage#tier");
    expect(marksIn(tier)).toEqual([
      ["Considered", "considered", "Considered", "Considered"],
      ["general liability Undesirable", "undesirable", "general liability Undesirable", "GL Undesirable"],
      ["commercial auto Preferred", "preferred", "commercial auto Preferred", "CA Preferred"],
      ["workers compensation Preferred", "preferred", "workers compensation Preferred", "WC Preferred"],
    ]);
    const [submissionMark, ...lineMarks] = within(tier).getAllByRole("img");
    expect(submissionMark).toHaveClass("bg-tier-considered", "text-tier-ink");
    expect(submissionMark).not.toHaveClass("text-tier-considered");
    expect(lineMarks.map((mark) => [mark.className.match(/\btext-tier-\w+/)?.[0], /\bbg-tier-/.test(mark.className)])).toEqual([
      ["text-tier-undesirable", false],
      ["text-tier-preferred", false],
      ["text-tier-preferred", false],
    ]);
    expect(tier).toHaveTextContent(
      /^Tier Considered: the average of GL Undesirable, CA Preferred, WC Preferred, each line weighing the same \(no line has an expiring premium\)\.$/,
    );
    // A reason with no marks is its plain sentence, a tier's word in it or not.
    const flag = screen.getByRole("link", { name: FLAG });
    expect(marksIn(flag)).toEqual([]);
    expect(flag.textContent).toBe(FLAG);
  });

  it.each([
    ["one of the rules of now", {}, "40"],
    ["none", { score: { ...triage.score!, state: "needs_information" as const, value: null } }, /^needs information$/i],
    ["one of the earlier rules", { structure: 1 as const }, /uses earlier scoring rules/],
  ])("says whether the score is preliminary: %s", async (_which, over, words) => {
    const labelled = words === "40";
    answer = { ...withReasons(reasons()), ...over };
    renderScoreCard();
    await screen.findByText(words);
    expect(askedForCheck()).toBe(labelled);
    if (!labelled) return;
    expect(await screen.findByText("Preliminary")).toBeVisible();
    expect(screen.getByText("The AI check has not run yet.")).toBeVisible();
  });

  it.each([
    ["in_review", aiCheck(), "Preliminary", ""],
    ["in_review", doneCheck({ after: "40.00" }), "Recalculated", "50 before the AI check."],
    ["ready_for_rating", aiCheck(), "Preliminary", "The AI check was not run."],
  ] as const)("on the Overview says below the score only the numbers while the row beside it says the rest: %s", async (stage, given, label, words) => {
    answer = withReasons(reasons());
    check = given;
    renderScoreCard({ ...submission, stage } as SubmissionDetail);
    expect(await screen.findByText(label)).toBeVisible();
    expect(screen.queryAllByText(/AI check/).map((p) => p.textContent)).toEqual(words ? [words] : []);
  });

  it("draws a reason with no marks as its plain sentence", async () => {
    renderScoreCard();
    const text = triage.score!.reasons[1]!.text;
    await userEvent.click(await screen.findByText("Why this tier and score?"));
    const tier = await screen.findByRole("link", { name: text });
    expect(marksIn(tier)).toEqual([]);
    expect(tier.textContent).toBe(text);
  });

  const [considered, gl] = [tierMarks[0]!, tierMarks[1]!];
  it.each<[string, ReasonMark[]]>([
    ["a tier with no fill", [{ ...considered, tier: "none" }, gl]],
    ["a tier of the earlier structure", [{ ...considered, tier: "adverse" }]],
    ["out of the text", [considered, { ...gl, end: TIER.length + 3 }]],
    ["out of order", [gl, considered]],
    ["overlapping", [considered, { ...gl, start: considered.end - 2 }]],
    ["empty", [{ ...considered, end: considered.start }]],
    ["not a whole place", [{ ...considered, start: 4.5 }]],
  ])("draws the whole reason as its plain sentence when a mark is unusable: %s", async (_, marks) => {
    answer = withReasons(reasons(marks));
    renderScoreCard();
    await userEvent.click(await screen.findByText("Why this tier and score?"));
    const tier = await screen.findByRole("link", { name: TIER });
    expect(marksIn(tier)).toEqual([]);
    expect(tier.textContent).toBe(TIER);
    // The other reasons keep their marks.
    expect(marksIn(screen.getByRole("link", { name: DECLINE }))).toHaveLength(1);
  });

  it("leaves a reason plain wherever the marks are not asked for, as in the queue's hover", () => {
    const { container } = render(
      <MemoryRouter>
        <ReasonLists reasons={reasons()} />
      </MemoryRouter>,
    );
    expect(screen.getByText(DECLINE)).toBeInTheDocument();
    expect(screen.getByText(TIER)).toBeInTheDocument();
    expect(container.querySelector("[data-tier]")).toBeNull();
  });
});

it("frames a start even when the only decision shown is the start", async () => {
  const file = { ...submission, allowed_actions: [{ name: "decline", allowed: true, role_allows: true, label: "Decline", needs_person: true, reason: null }] } as unknown as SubmissionDetail;
  renderPanel(["move_to_review"], vi.fn(), file);
  expect(await screen.findByRole("group", { name: "Triage decisions" })).toHaveClass("border");
  expect(nexts()).toEqual(["Start risk review"]);
});

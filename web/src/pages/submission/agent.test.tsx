import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type AgentFinding, type AgentRun, type AgentView, type SubmissionDetail } from "@/lib/api";

import { AGENT_TOPIC, AgentPanel } from "./agent";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { permissions: ["feedback:give"] } }) }));

const submission = {
  id: "s1",
  version: 1,
  stage: "triaged",
  allowed_actions: [{ name: "run_agent", label: "Run", needs_person: true, allowed: true, reason: null, role_allows: true }],
} as unknown as SubmissionDetail;

const STEPS = {
  "1": { title: "Where the submission stands", state: "done" },
  "2": { title: "Investigate and reconcile", state: "done", counts: { findings: 2, web: 1, source_not_found: 1 } },
  "3": { title: "Fill gaps from outside data", state: "not_available" },
  "4": { title: "Flags against the playbook", state: "done", counts: { flags_spotted: 1 } },
  "5": { title: "Recommend the next step", state: "not_available" },
  "6": { title: "Schedule modification criteria", state: "not_available" },
} as AgentRun["steps"];

const finding = (id: string, over: Partial<AgentFinding> = {}): AgentFinding => ({
  id,
  kind: "disagreement",
  line: "commercial_auto",
  field: "vehicles.count",
  sides: [
    {
      label: "Application",
      value: 14,
      source: { kind: "page", document: "D1", page: 1, link: { document_id: "d1", page: 1 } },
      source_words: "application.pdf, page 1",
      evidence: "verified",
      why: null,
    },
    {
      label: "Vehicle schedule",
      value: 19,
      source: { kind: "page", document: "D2", page: 1, link: { document_id: "d2", page: 1 } },
      source_words: "vehicle-schedule.pdf, page 1",
      evidence: "verified",
      why: null,
    },
  ],
  worded: "Application: 14 (application.pdf, page 1); Vehicle schedule: 19 (vehicle-schedule.pdf, page 1)",
  statement: "The application states 14 power units; the vehicle schedule lists 19.",
  evidence: "verified",
  as_reported: false,
  hidden: false,
  hidden_reason: null,
  hidden_by: null,
  is_current: true,
  stale_since: null,
  my_feedback: null,
  created_at: "2026-11-23T15:00:00Z",
  ...over,
});

const run = (over: Partial<AgentRun> = {}): AgentRun => ({
  id: "r1",
  agent: "casualty",
  status: "finished",
  steps: STEPS,
  requested_by: { name: "Priya Venkataraman" },
  requested_at: "2026-11-23T15:00:00Z",
  finished_at: "2026-11-23T15:02:00Z",
  seconds: 120,
  run_cap: "3.00",
  list_cost: "0.14",
  failure: null,
  skill_files_version: 1,
  definition: { version: "agent-definition-1", model: "claude-opus-5-5", effort: "high", web: true, platform_version: 1 },
  is_current: true,
  findings: [
    finding("f1"),
    finding("f2", {
      evidence: "not_found",
      statement: "The schedule lists 21.",
      sides: [{ ...finding("x").sides[1]!, value: 21, evidence: "not_found", why: "The words are not on page 1 of D2" }],
    }),
    finding("f3", { kind: "other", as_reported: true, statement: "The premiums disagree." }),
  ],
  web_findings: [
    {
      id: "w1",
      url: "https://carrier-registry.example/carriers/harbor-line-freight",
      title: "Harbor Line Freight LLC - Carrier registry",
      quote: "Power units: 19",
      statement: "The registry lists 19 power units.",
      matched_name: "Harbor Line Freight LLC",
      matched_is_insured: true,
      evidence: "verified",
      why: null,
      hidden: false,
      hidden_reason: null,
    },
  ],
  web_answers: [
    { outcome: "nothing_found", question: "Inspections?", words: "Nothing found for this insured (Inspections?); searched “Harbor Line Freight”", statement: null },
  ],
  searches: 1,
  ...over,
});

let answer: AgentView;
let refuse: string | null;

beforeEach(() => {
  session.set("test-token");
  refuse = null;
  answer = { submission_version: 1, agents: [{ agent: "casualty", label: "The casualty agent", lines: ["commercial_auto"], runs: [] }], has_runs: false, not_available_steps: [3, 5, 6], not_started: [] };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).endsWith("/agent/runs") && init?.method === "POST" && refuse) {
        return new Response(JSON.stringify({ detail: refuse }), { status: 409 });
      }
      return new Response(JSON.stringify(answer), { status: 200 });
    }),
  );
});

function renderPanel(allowed: string[] = ["run_agent", "hide_agent_finding"]) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <AgentPanel submission={submission} can={(name) => allowed.includes(name)} onChanged={() => undefined} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("the Underwriter agent topic", () => {
  it("waits for the file to catch up with a completed review before accepting", async () => {
    answer.submission_version = 2;
    answer.agents[0]!.runs = [run({ needs_review: true })];
    renderPanel();
    expect(await screen.findByRole("button", { name: "Accept reviewed evidence" })).toBeDisabled();
    expect(vi.mocked(fetch).mock.calls.some(([path]) => String(path).endsWith("/review"))).toBe(false);
  });

  it("with no run offers the run, and a refusal is said in words", async () => {
    refuse = "No model is configured for the agents (set ANTHROPIC_API_KEY)";
    renderPanel();
    expect(await screen.findByText("Not run yet.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Run the casualty agent" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No model is configured for the agents");
  });

  it("offers no run where the API does not allow it", async () => {
    renderPanel([]);
    await screen.findByText("Not run yet.");
    expect(screen.queryByRole("button", { name: /Run/ })).not.toBeInTheDocument();
  });

  it("while working shows Working at the step it is at", async () => {
    answer = {
      ...answer,
      has_runs: true,
      agents: [{ ...answer.agents[0]!, runs: [run({ status: "working", finished_at: null, seconds: null, list_cost: null, findings: [], web_findings: [], web_answers: [], steps: { ...STEPS, "2": { title: "Investigate and reconcile", state: "working", counts: { findings: 0, web: 0, source_not_found: 0 } }, "4": { title: "Flags against the playbook", state: "not_started", counts: { flags_spotted: 0 } } } })] }],
    };
    renderPanel();
    const steps = await screen.findByRole("list", { name: "The six steps" });
    const second = within(steps).getByText("Investigate and reconcile").closest("li")!;
    expect(second).toHaveTextContent("Working");
    expect(screen.getByRole("button", { name: "Run the casualty agent" })).toBeDisabled();
    expect(screen.getByText(/cost/)).toHaveTextContent("unknown");
  });

  it("when finished shows the steps, the findings worded by code and the agent's sentence apart", async () => {
    answer = { ...answer, has_runs: true, agents: [{ ...answer.agents[0]!, runs: [run()] }] };
    renderPanel();
    const steps = await screen.findByRole("list", { name: "The six steps" });
    expect(within(steps).getAllByText("Not available yet")).toHaveLength(3);
    expect(within(steps).getByRole("switch", { name: "Schedule modification criteria" })).toBeDisabled();
    expect(within(steps).getByText(/2 findings · 1 from the web · 1 source not found/)).toBeInTheDocument();
    expect(screen.getByText(/took 120 seconds · cost \$0\.14 of a \$3\.00 cap/)).toBeInTheDocument();
    const findings = screen.getByRole("region", { name: "Additional findings outside the playbook" });
    expect(within(findings).getAllByRole("region", { name: "Written by AI" }).length).toBeGreaterThan(0);
    expect(within(findings).getByText("The application states 14 power units; the vehicle schedule lists 19.")).toBeInTheDocument();
    expect(within(findings).getByText("Source not found (1)")).toBeInTheDocument();
    expect(within(findings).getByText("Premium, as the submission reports it")).toBeInTheDocument();
    expect(within(findings).getByText(/Nothing found for this insured/)).toBeInTheDocument();
    expect(within(findings).getByRole("link", { name: "Harbor Line Freight LLC - Carrier registry" })).toBeInTheDocument();
  });

  it.each([
    ["failed", "The session stopped (retries_exhausted): The model is overloaded"],
    ["stopped_at_cap", "The run reached its cap"],
  ] as const)("a run %s is a failed notice with its reason, and what it wrote is kept", async (status, failure) => {
    answer = { ...answer, has_runs: true, agents: [{ ...answer.agents[0]!, runs: [run({ status, failure })] }] };
    renderPanel();
    const notice = await screen.findByRole("alert");
    expect(notice).toHaveTextContent(failure);
    expect(notice.textContent!.match(/kept/g)).toHaveLength(1);
    expect(screen.getByRole("region", { name: "Additional findings outside the playbook" })).toBeInTheDocument();
  });

  it("says so on a finished run whose record of events could not be stored, with one full stop", async () => {
    const failure = "Its record of events could not be stored.";
    answer = { ...answer, has_runs: true, agents: [{ ...answer.agents[0]!, runs: [run({ status: "finished", failure })] }] };
    renderPanel();
    const notice = await screen.findByRole("alert");
    expect(notice.textContent).toBe(failure);
  });
});

describe("the topic in the list", () => {
  it("is greyed before triage, when no run can exist, and open after it", () => {
    expect(AGENT_TOPIC.hasData!(submission)).toBe(true);
    expect(AGENT_TOPIC.hasData!({ ...submission, id: "s2", stage: "cleared", allowed_actions: [] } as SubmissionDetail)).toBe(false);
    // Past review a run is no longer offered, but its runs are still read.
    expect(AGENT_TOPIC.hasData!({ ...submission, id: "s3", stage: "ready_for_rating", allowed_actions: [] } as SubmissionDetail)).toBe(true);
  });
});

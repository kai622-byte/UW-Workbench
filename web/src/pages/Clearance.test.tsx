import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  session,
  type ClearanceItem,
  type ClearanceRow,
  type ClearanceTab,
  type SubmissionBrief,
} from "@/lib/api";
import { ClearancePage } from "@/pages/Clearance";

const brief = (n: number): SubmissionBrief => ({
  id: `s${n}`,
  version: 8,
  reference: `SUB-${n}`,
  insured_name: `Company ${n}`,
  broker_name: "Birchline",
  lines: ["general_liability"],
  effective_date: "2027-01-01",
  expiration_date: null,
  stage: "extracted",
  stage_label: "Extracted",
  received_at: "2026-11-10T09:00:00Z",
});

const flag = (n: number): ClearanceItem => ({
  finding: {
    id: `f${n}`,
    kind: "competing_broker",
    other_submission_id: `s${n + 90}`,
    other_insured_id: null,
    basis: {},
    status: "open",
    resolution: null,
    reason: null,
    resolved_by: null,
    resolved_at: null,
  },
  raised_at: "2026-11-10T09:00:00Z",
  why: `Competing broker ${n}`,
  submission: brief(n),
  other: brief(n + 90),
  other_insured: null,
  choices: [{ resolution: "carry_on", label: "Carry on", ends: null, allowed: true, waits_for: null }],
  resolution_label: null,
  can_resolve: true,
});

const listed = (n: number, key: string, part: Partial<ClearanceRow>): ClearanceRow => ({
  key,
  submission: brief(n),
  item: null,
  cleared_at: null,
  cleared_by: null,
  how: null,
  missing: [],
  can_clear: false,
  status: null,
  can_revoke: false,
  match: null,
  can_decide: false,
  ...part,
});

/** A row of each tab, keyed as the API keys it: by the flag, the submission, the match or the log entry. */
const ROWS: Record<ClearanceTab, (n: number) => ClearanceRow> = {
  waiting: (n) => listed(n, `f${n}`, { item: flag(n) }),
  not_qualifying: (n) => listed(n, `s${n}`, { how: "Loss runs are missing", missing: ["loss_runs"], can_clear: true }),
  too_early: (n) =>
    listed(n, `f${n}`, {
      item: { ...flag(n), why: `Too early ${n}`, choices: [], can_resolve: false },
    }),
  escalated: (n) =>
    listed(n, `s${n}`, {
      how: "Two brokers claim it",
      can_revoke: true,
      status: {
        cleared_until: null,
        status: "cleared",
        lapsed: false,
        revoked: false,
        manager_role: "Underwriting manager",
        opens_on: null,
        escalated_at: "2026-11-11T09:00:00Z",
        escalated_by: "Priya Venkataraman",
        escalation_reason: "Two brokers claim it",
        revoked_at: null,
        revoked_by: null,
        revocation_reason: null,
      },
    }),
  sanctions: (n) =>
    listed(n, `m${n}`, {
      how: "Possible match",
      can_decide: true,
      match: {
        id: `m${n}`,
        screened_name: `Company ${n}`,
        matched_name: `Listed Company ${n}`,
        alternate_name: null,
        alternate_type: null,
        kind: null,
        programmes: [],
        list_name: null,
        number: null,
        published: null,
        country: "Elbonia",
        program: "Invented programme",
        listed_on: null,
        closeness: 0.9,
        summary: "Possible match",
        synthetic: true,
        screened_at: "2026-11-11T09:00:00Z",
        last_screened_at: "2026-11-11T09:00:00Z",
        resolution: null,
        resolution_label: null,
        reason: null,
        resolved_by: null,
        resolved_at: null,
      },
    }),
  resolved: (n) =>
    listed(n, `f${n}`, {
      item: { ...flag(n), why: `Resolved flag ${n}`, choices: [], can_resolve: false, resolution_label: "Carried on" },
    }),
  cleared_today: (n) =>
    listed(n, `e${n}`, { cleared_at: "2026-11-12T09:00:00Z", cleared_by: "Clearance", how: "Cleared by the system" }),
};

const TAB_LABELS: Record<ClearanceTab, string> = {
  waiting: "Waiting on a person",
  not_qualifying: "Not qualifying",
  too_early: "Too early",
  escalated: "Escalated",
  sanctions: "OFAC",
  resolved: "Resolved",
  cleared_today: "Cleared today",
};

/** The four forms on the page that take a reason. */
const FORMS = [
  { form: "Waiting on a person", tab: "waiting", button: "Carry on" },
  { form: "Not qualifying", tab: "not_qualifying", button: "Clear without the minimum" },
  { form: "Revoke the clearance", tab: "escalated", button: "Revoke the clearance" },
  { form: "OFAC decision", tab: "sanctions", button: "Not a match" },
] as const;

let lists: Partial<Record<ClearanceTab, ClearanceRow[]>> = {};
let waitingHeld: Promise<void> | undefined;
let listRequests = 0;
const sent: string[] = [];

beforeEach(() => {
  lists = {};
  waitingHeld = undefined;
  listRequests = 0;
  sent.length = 0;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://workbench.test");
      if (init?.method === "POST") {
        // Whatever was decided was the first company listed: it leaves every list.
        sent.push(url.pathname);
        for (const tab of Object.keys(lists) as ClearanceTab[]) lists[tab] = lists[tab]?.slice(1);
        return new Response(JSON.stringify({ id: "s1" }), { status: 200 });
      }
      if (url.pathname !== "/api/clearance") return new Response("[]", { status: 200 });
      listRequests += 1;
      const tab = url.searchParams.get("tab") as ClearanceTab;
      if (tab === "waiting") await waitingHeld;
      const items = lists[tab] ?? [];
      const tabs = Object.entries(TAB_LABELS).map(([key, label]) => ({ key, label, count: 1 }));
      return new Response(JSON.stringify({ items, total: items.length, page: 1, page_size: 25, tabs }), { status: 200 });
    }),
  );
});

function show(tab: ClearanceTab) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/clearance?tab=${tab}`]}>
        <ClearancePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}

const company = (n: number) => screen.queryByRole("link", { name: `Company ${n}` });
const rowOf = (n: number) => within(company(n)!.closest("tr")!);
const reasonOf = (n: number) => rowOf(n).getByRole("textbox", { name: "Reason (required)" });

describe("the reason typed for a company", () => {
  it.each(FORMS)("$form: the company that moves up starts with an empty reason", async ({ tab, button }) => {
    lists = { [tab]: [ROWS[tab](1), ROWS[tab](2), ROWS[tab](3)] };
    const user = userEvent.setup();
    show(tab);
    await waitFor(() => expect(company(1)).toBeInTheDocument());

    await user.type(reasonOf(1), "Company 1 has two offices");
    await user.click(rowOf(1).getByRole("button", { name: button }));
    await waitFor(() => expect(company(1)).not.toBeInTheDocument());

    expect(reasonOf(2)).toHaveValue("");
    expect(rowOf(2).getByRole("button", { name: button })).toBeDisabled();
    expect(sent).toHaveLength(1);
    expect(sent[0]).toContain("/submissions/s1/clearance");
  });

  it.each(FORMS.slice(0, 3))("$form: a half-typed reason stays with its company", async ({ tab }) => {
    lists = { [tab]: [ROWS[tab](1), ROWS[tab](2), ROWS[tab](3)] };
    const user = userEvent.setup();
    const client = show(tab);
    await waitFor(() => expect(company(1)).toBeInTheDocument());
    await user.type(reasonOf(2), "Still typing");
    const refresh = () => act(() => client.invalidateQueries({ queryKey: ["clearance"] }));

    await refresh();
    expect(listRequests).toBe(2);
    expect(reasonOf(2)).toHaveValue("Still typing");
    expect(reasonOf(3)).toHaveValue("");

    lists[tab] = lists[tab]?.slice(1);
    await refresh();
    await waitFor(() => expect(company(1)).not.toBeInTheDocument());
    expect(reasonOf(2)).toHaveValue("Still typing");
    expect(reasonOf(3)).toHaveValue("");
  });
});

describe("opening Waiting on a person", () => {
  it.each(["not_qualifying", "too_early", "escalated", "sanctions", "resolved", "cleared_today"] as const)(
    "from %s, keeps the page up while its list is on the way",
    async (tab) => {
      lists = { [tab]: [ROWS[tab](50)], waiting: [ROWS.waiting(1)] };
      let arrive = () => {};
      waitingHeld = new Promise<void>((resolve) => (arrive = resolve));
      const user = userEvent.setup();
      show(tab);
      await waitFor(() => expect(company(50)).toBeInTheDocument());

      await user.click(screen.getByRole("button", { name: /^Waiting on a person/ }));
      expect(screen.getByRole("heading", { name: "Clearance" })).toBeInTheDocument();
      expect(company(50)).toBeInTheDocument();

      await act(async () => arrive());
      expect(await screen.findByText("Competing broker 1")).toBeInTheDocument();
    },
  );
});

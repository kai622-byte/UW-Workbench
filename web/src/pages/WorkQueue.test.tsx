import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type {
  Me,
  QueueFilters,
  QueueTabCount,
  SubmissionListItem,
  SubmissionPage,
} from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { session } from "@/lib/api";
import { WorkQueuePage } from "@/pages/WorkQueue";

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
    stage_entered_at: new Date(Date.now() - 3 * 3_600_000).toISOString(),
    received_at: "2026-11-10T09:00:00Z",
    assigned_underwriter: null,
    waiting_on_broker_since: null,
    waiting_reason: null,
    is_renewal: false,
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
  underwriters: [{ id: "u1", name: "Priya Venkataraman", title: null }],
};

const rows = [
  row(1, { assigned_underwriter: { id: "u1", name: "Priya Venkataraman", title: null } }),
  row(2, { lines: ["property", "general_liability"] }),
  row(3, { stage: "received", stage_label: "Received" }),
  row(4, {
    stage: "in_review",
    stage_label: "In review",
    waiting_on_broker_since: "2026-11-12T09:00:00Z",
    waiting_reason: "Asked for loss runs",
  }),
];

// Which rows each tab holds, as the API decides it.
const TAB_ROWS: Record<string, (r: SubmissionListItem) => boolean> = {
  arriving: (r) => r.stage === "received",
  to_work: (r) => r.stage === "triaged",
  waiting: (r) => r.waiting_on_broker_since !== null,
};
let tabs: QueueTabCount[] = [
  { key: "arriving", label: "Arriving", count: 1 },
  { key: "to_work", label: "To work", count: 2 },
  { key: "in_review", label: "In review", count: 0 },
  { key: "waiting", label: "Waiting on broker", count: 1 },
];

let requests: URL[];

beforeEach(() => {
  requests = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      requests.push(url);
      let body: unknown;
      if (url.pathname === "/api/me") body = me;
      else if (url.pathname === "/api/submissions/filters") body = filters;
      else if (url.pathname === "/api/submissions/tabs") body = tabs;
      else if (url.pathname === "/api/views") body = [];
      else {
        const inTab = TAB_ROWS[url.searchParams.get("tab") ?? ""] ?? (() => false);
        const broker = url.searchParams.get("broker_id");
        const items = rows.filter((r) => inTab(r) && (!broker || r.broker.id === broker));
        body = { items, total: items.length, page: 1, page_size: 50 } satisfies SubmissionPage;
      }
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function renderQueue() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/queue"]}>
        <AuthProvider>
          <WorkQueuePage />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const lastQueueRequest = () =>
  requests.filter((url) => url.pathname === "/api/submissions").at(-1)!.searchParams;

describe("WorkQueuePage", () => {
  it("opens on the To work tab and lists its submissions with every column", async () => {
    renderQueue();
    expect(await screen.findByText("Insured 1 LLC")).toBeInTheDocument();
    expect(screen.getByText("2 submissions")).toBeInTheDocument();
    expect(lastQueueRequest().get("tab")).toBe("to_work");
    expect(screen.getByRole("button", { name: "To work 2" })).toHaveAttribute("aria-current", "page");

    const headers = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual([
      "Insured", "Broker", "Lines", "Effective", "Stage", "Assigned to", "Time in stage",
    ]); // prettier-ignore

    const first = within(screen.getAllByRole("row")[1]!);
    expect(first.getByRole("link", { name: "Insured 1 LLC" })).toHaveAttribute(
      "href",
      "/submissions/s1",
    );
    expect(first.getByText("Aldergate Risk Partners")).toBeInTheDocument();
    expect(first.getByText("Dec 1, 2026")).toBeInTheDocument();
    expect(first.getByText("Triaged")).toBeInTheDocument();
    expect(first.getByText("Priya Venkataraman")).toBeInTheDocument();
    expect(first.getByText("3h")).toBeInTheDocument();
    expect(screen.getAllByText("Unassigned").length).toBeGreaterThan(0);
  });

  it("asks the API for longest in stage first by default", async () => {
    renderQueue();
    await screen.findByText("Insured 1 LLC");
    expect(lastQueueRequest().get("sort")).toBe("time_in_stage");
    expect(lastQueueRequest().get("order")).toBe("desc");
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
      expect(lastQueueRequest().get("tab")).toBe("arriving");
      expect(screen.getByRole("button", { name: "Arriving 1" })).toHaveAttribute(
        "aria-current",
        "page",
      );
    } finally {
      tabs = before;
    }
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

  it("filters through the API and can clear the filters", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");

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

  it("offers an underwriter their own work and the unassigned pile", async () => {
    const user = userEvent.setup();
    renderQueue();
    await screen.findByText("Insured 1 LLC");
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
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { session, type Brief, type Clock } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { BriefPage } from "@/pages/Brief";

const clock: Clock = {
  today: "2026-11-20",
  real_today: "2026-11-19",
  timezone: "America/New_York",
  can_set: false,
};
let brief: Brief;
let openedCalls: string[];

const me = {
  id: "u1",
  name: "Priya Raman",
  title: null,
  email: "priya@quillfeather.example",
  roles: [{ key: "underwriter", name: "Underwriter" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Quillfeather Insurance Company" },
  permissions: ["submission:read"],
};

beforeEach(() => {
  openedCalls = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (path === "/api/me") return new Response(JSON.stringify(me));
      if (path === "/api/clock") return new Response(JSON.stringify(clock));
      if (path === "/api/brief") return new Response(JSON.stringify(brief));
      if (path.endsWith("/opened") && init?.method === "POST") {
        openedCalls.push(path);
        return new Response(JSON.stringify({ ...brief, opened_at: "2026-11-20T12:00:00Z" }));
      }
      return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderBrief() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/brief"]}>
        <AuthProvider>
          <Routes>
            <Route path="/brief" element={<BriefPage />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const base: Brief = {
  for_date: "2026-11-20",
  written: true,
  working_day: true,
  items: [],
  written_at: "2026-11-20T11:00:00Z",
  opened_at: null,
  earlier: [],
};

describe("the brief", () => {
  it("lists today's items, each naming its submission, and marks the brief opened", async () => {
    brief = {
      ...base,
      items: [
        {
          kind: "attention",
          text: "SUB-2026-00007 has 2 items needing attention",
          source: "attention",
          submission_id: "s7",
          reference: "SUB-2026-00007",
          insured: "Larchmere Kitchen LLC",
          version_id: null,
          at: null,
        },
        {
          kind: "approval",
          text: "Version 4 of the appetite rules waits for your approval",
          source: "approval",
          submission_id: null,
          reference: null,
          insured: null,
          version_id: "v4",
          at: null,
        },
      ],
    };
    renderBrief();
    expect(await screen.findByText("SUB-2026-00007 has 2 items needing attention")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "SUB-2026-00007" })).toHaveAttribute("href", "/submissions/s7");
    expect(screen.getByText(/Larchmere Kitchen LLC/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Approvals" })).toHaveAttribute("href", "/approvals");
    expect(await screen.findByText(/Today is/)).toHaveTextContent("Quillfeather Insurance Company");
    await waitFor(() => expect(openedCalls).toEqual(["/api/brief/2026-11-20/opened"]));
    // Not a control for this person.
    expect(screen.queryByRole("button", { name: "Move today forward" })).not.toBeInTheDocument();
  });

  it("says so when a written brief has nothing in it", async () => {
    brief = { ...base };
    renderBrief();
    expect(await screen.findByText("Nothing new today.")).toBeInTheDocument();
  });

  it("says so when today's brief has not been written", async () => {
    brief = { ...base, written: false, written_at: null };
    renderBrief();
    expect(await screen.findByText("Today's brief has not been written yet.")).toBeInTheDocument();
  });

  it("says no brief is written on a weekend", async () => {
    brief = { ...base, written: false, written_at: null, working_day: false };
    renderBrief();
    expect(await screen.findByText(/No brief is written on a weekend/)).toBeInTheDocument();
    expect(openedCalls).toEqual([]);
  });

  it("offers to move today forward where the API allows it", async () => {
    brief = { ...base };
    Object.assign(clock, { can_set: true });
    renderBrief();
    expect(await screen.findByRole("button", { name: "Move today forward" })).toBeInTheDocument();
    expect(screen.getByLabelText("New today")).toHaveValue("2026-11-21");
    expect(screen.getByText(/A review-link control/)).toBeInTheDocument();
    Object.assign(clock, { can_set: false });
  });
});

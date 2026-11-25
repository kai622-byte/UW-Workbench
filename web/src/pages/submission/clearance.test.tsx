import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type ClearanceItem, type SubmissionBrief } from "@/lib/api";

import { ResolveForm } from "./clearance";

const brief = (id: string, reference: string, broker: string): SubmissionBrief => ({
  id,
  version: 8,
  reference,
  insured_name: "Zephyr Ridge Links LLC",
  broker_name: broker,
  lines: ["general_liability"],
  effective_date: "2027-01-01",
  expiration_date: null,
  stage: "extracted",
  stage_label: "Extracted",
  received_at: "2026-11-10T09:00:00Z",
});

const item: ClearanceItem = {
  finding: {
    id: "f1",
    kind: "competing_broker",
    other_submission_id: "s2",
    other_insured_id: null,
    basis: {},
    status: "open",
    resolution: null,
    reason: null,
    resolved_by: null,
    resolved_at: null,
  },
  raised_at: "2026-11-10T09:00:00Z",
  why: "Competing broker: same insured",
  submission: brief("s1", "SUB-1", "Birchline"),
  other: brief("s2", "SUB-2", "Fathom & Lyle"),
  other_insured: null,
  choices: [
    { resolution: "this_one_proceeds", label: "This one proceeds", ends: "other", allowed: true, waits_for: null },
    { resolution: "the_other_proceeds", label: "The other proceeds", ends: "this", allowed: true, waits_for: null },
    { resolution: "carry_on", label: "Carry on", ends: null, allowed: true, waits_for: null },
  ],
  resolution_label: null,
  can_resolve: true,
};

const fetched: { url: string; version: string | null; body: unknown }[] = [];

beforeEach(() => {
  fetched.length = 0;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      fetched.push({ url: String(input), version: new Headers(init?.headers).get("X-Submission-Version"), body: init?.body ? JSON.parse(String(init.body)) : null });
      return new Response(JSON.stringify({ id: "s1", stage: "cleared" }), { status: 200 });
    }),
  );
});

describe("resolving a clearance flag", () => {
  it("needs a reason, then sends the choice with it and says what it ends", async () => {
    const user = userEvent.setup();
    const resolved = vi.fn();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <ResolveForm item={item} onResolved={resolved} />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const proceeds = screen.getByRole("button", { name: "This one proceeds" });
    expect(proceeds).toBeDisabled();
    expect(screen.getByText(/This one proceeds: ends SUB-2 as blocked/)).toBeInTheDocument();
    await user.type(screen.getByPlaceholderText("Why, for the log"), "Broker of record letter");
    await user.click(proceeds);
    await vi.waitFor(() => expect(resolved).toHaveBeenCalled());
    expect(fetched).toEqual([
      {
        url: "/api/submissions/s1/clearance/f1/resolve",
        version: "8",
        body: { resolution: "this_one_proceeds", reason: "Broker of record letter" },
      },
    ]);
  });

  it("leaves a choice that waits for a broker of record letter disabled, saying why", async () => {
    const user = userEvent.setup();
    const waiting: ClearanceItem = {
      ...item,
      choices: item.choices.map((c) =>
        c.resolution === "this_one_proceeds"
          ? {
              ...c,
              label: "The new broker proceeds",
              allowed: false,
              waits_for: "A broker of record letter for Birchline is pending: it takes effect on Nov 26, 2026",
            }
          : c,
      ),
    };
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <ResolveForm item={waiting} onResolved={vi.fn()} />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await user.type(screen.getByPlaceholderText("Why, for the log"), "The insured asked");
    expect(screen.getByRole("button", { name: "The new broker proceeds" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Carry on" })).toBeEnabled();
    expect(screen.getByText(/takes effect on Nov 26, 2026/)).toBeInTheDocument();
  });
});

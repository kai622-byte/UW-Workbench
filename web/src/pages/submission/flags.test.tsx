import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type SpottedFlag, type SpottedFlags as Flags, type SubmissionDetail } from "@/lib/api";

import { SpottedFlags } from "./flags";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { id: "priya", name: "Priya Venkataraman" } }) }));

const submission = { id: "s1", version: 1, stage: "in_review" } as unknown as SubmissionDetail;

const flag = (id: string, over: Partial<SpottedFlag> = {}): SpottedFlag => ({
  id,
  status: "recorded",
  evidence: "verified",
  counts: true,
  statement: "A claim tells of an assault on the premises and a gate reported broken.",
  quote: "Visitor assaulted in parking lot; gate broken",
  page: 1,
  document_id: "d1",
  document_filename: "harrowgate_loss_runs.pdf",
  outside_finding_id: null,
  outside_finding_summary: null,
  outside_finding_synthetic: null,
  passage: {
    id: "p1",
    locator: "Synthetic Playbook!D21",
    text: "Look for an earlier assault on the premises.",
    context: "Real Estate › Habitational › General Liability",
    look_for: "An earlier assault on the premises, or broken gates or locks.",
  },
  version_id: "v1",
  version_number: 1,
  is_current: true,
  model: "claude-opus-5-5",
  prompt_version: "playbook-spot-1",
  spotted_at: "2026-11-20T09:00:00Z",
  decided_by: null,
  decided_at: null,
  reason: null,
  ...over,
});

let answer: Flags;
const sent: { method: string; url: string; body: unknown }[] = [];

beforeEach(() => {
  sent.length = 0;
  session.set("test-token");
  answer = {
    flags: [flag("f1"), flag("f2", { evidence: "not_found", counts: false, quote: "Armed robbery" })],
    last_reading: { at: "2026-11-20T09:00:00Z", summary: "Read", version_number: 1 },
    current_version_number: 1,
    can_read_again: true,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const body = init?.body ? JSON.parse(String(init.body)) : null;
      sent.push({ method: init?.method ?? "GET", url, body });
      if (url.endsWith("/f1/dismiss")) {
        answer = { ...answer, flags: [flag("f1", { status: "dismissed", counts: false, reason: body.reason }), answer.flags[1]!] };
      }
      return new Response(JSON.stringify(answer), { status: 200 });
    }),
  );
});

function renderFlags(allowed: string[]) {
  const onChanged = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <SpottedFlags submission={submission} can={(name) => allowed.includes(name)} onChanged={onChanged} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return onChanged;
}

describe("flags from the playbook", () => {
  it("shows each flag as written by AI with its page and words, and says it is not yet confirmed", async () => {
    renderFlags([]);
    const [first] = await screen.findAllByRole("listitem", { name: /Flag: A claim tells/ });
    const item = within(first!);
    expect(item.getAllByRole("region", { name: "Written by AI" }).length).toBeGreaterThan(0);
    expect(item.getByText(/Page 1 of harrowgate_loss_runs.pdf/)).toBeInTheDocument();
    expect(item.getByText("Not yet confirmed")).toBeInTheDocument();
    expect(screen.getByText("Source not found: it counts for nothing")).toBeInTheDocument();
    // Without the actions, nothing can be decided.
    expect(screen.queryByRole("button", { name: "Confirm" })).toBeNull();
  });

  it("confirms a flag, and dismisses one only with a reason", async () => {
    const onChanged = renderFlags(["confirm_flag", "dismiss_flag"]);
    const first = within((await screen.findAllByRole("listitem", { name: /Flag: A claim tells/ }))[0]!);
    await userEvent.click(first.getAllByRole("button", { name: "Confirm" })[0]!);
    expect(sent.some((r) => r.method === "POST" && r.url.endsWith("/flags/f1/confirm"))).toBe(true);

    await userEvent.click(first.getByRole("button", { name: "Dismiss…" }));
    const dismiss = first.getByRole("button", { name: "Dismiss" });
    expect(dismiss).toBeDisabled();
    await userEvent.type(first.getByRole("textbox", { name: "Why it is dismissed" }), "The gate was repaired");
    await userEvent.click(dismiss);
    expect(sent.find((r) => r.url.endsWith("/flags/f1/dismiss"))).toMatchObject({
      method: "POST",
      body: { reason: "The gate was repaired" },
    });
    expect(await screen.findByText(/Dismissed: The gate was repaired. It moves nothing./)).toBeInTheDocument();
    expect(onChanged).toHaveBeenCalled();
  });
});

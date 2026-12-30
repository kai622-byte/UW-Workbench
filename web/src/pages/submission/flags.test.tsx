import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type AiCheck, type SpottedFlag, type SpottedFlags as Flags, type SubmissionDetail } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import { aiCheck, doneCheck, part } from "@/test/ai-check";

import { FlagsHint, SpottedFlags } from "./flags";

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
let check: AiCheck;
const sent: { method: string; url: string; body: unknown }[] = [];

beforeEach(() => {
  sent.length = 0;
  session.set("test-token");
  check = doneCheck();
  answer = {
    flags: [flag("f1"), flag("f2", { evidence: "not_found", counts: false, quote: "Armed robbery" })],
    last_reading: { at: "2026-11-20T09:00:00Z", summary: "Read", version_number: 1 },
    current_version_number: 1,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const body = init?.body ? JSON.parse(String(init.body)) : null;
      sent.push({ method: init?.method ?? "GET", url, body });
      if (url.endsWith("/ai-check")) return Response.json(check);
      if (url.endsWith("/f1/dismiss")) {
        answer = { ...answer, flags: [flag("f1", { status: "dismissed", counts: false, reason: body.reason }), answer.flags[1]!] };
      }
      return new Response(JSON.stringify(answer), { status: 200 });
    }),
  );
});

function renderFlags(allowed: string[], stage = submission.stage) {
  const onChanged = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <SpottedFlags submission={{ ...submission, stage }} can={(name) => allowed.includes(name)} onChanged={onChanged} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return onChanged;
}

describe("flags from the playbook", () => {
  it("says that nobody has looked, never that nothing was found, and offers no button of its own", async () => {
    answer = { ...answer, flags: [], last_reading: null };
    check = aiCheck();
    renderFlags(["run_agent"]);
    expect(await screen.findByText(/^The documents have not been checked against the playbook\. That is part of the AI check/)).toBeVisible();
    expect(screen.getByRole("link", { name: "See what it does and costs" })).toHaveAttribute("href", "/?topic=agent");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("before the review says when it can be run, and leads nowhere yet", async () => {
    answer = { ...answer, flags: [], last_reading: null };
    renderFlags(["run_agent"], "triaged");
    expect(await screen.findByText(/That is part of the AI check, which can run after the review has started\.$/)).toBeVisible();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it.each([
    ["no playbook is approved", { current_version_number: null, last_reading: null }, "in_review", "There is no approved playbook yet."],
    ["the review has ended", { last_reading: null }, "ready_for_rating", "The documents have not been checked against the playbook."],
    ["one flag counts", {}, "in_review", /^Read for the playbook v1 .*: 1 flag with its words on the page, not dismissed\.$/],
    ["none counts, read under a version since gone", { flags: [], last_reading: { at: "2026-11-20T09:00:00Z", summary: "Read", version_number: null } }, "in_review", /^Read for the playbook [^v].*: 0 flags with their words on the page, not dismissed\.$/],
  ])("says no more than that when %s", async (_when, over, stage, words) => {
    answer = { ...answer, ...over } as Flags;
    // Nothing is missing where nothing can be checked.
    if (stage === "in_review") check = doneCheck();
    renderFlags(["run_agent"], stage as SubmissionDetail["stage"]);
    const line = (await screen.findByRole("region", { name: "Flags from the playbook" })).querySelector("p")!;
    if (typeof words === "string") expect(line.textContent!.trim()).toBe(words);
    else expect(line.textContent!.trim()).toMatch(words);
  });

  it("says that the check no longer covers the file when a document came after it", async () => {
    check = doneCheck({ gap: "documents", parts: [part("casualty", "done"), part("playbook"), part("summary", "done")] });
    renderFlags([]);
    expect(await screen.findByText(/That does not cover the file as it is now\. That is part of the AI check/)).toBeVisible();
    // Who may not start it is not sent there.
    expect(screen.queryByRole("link", { name: "See what it does and costs" })).toBeNull();
  });

  const checked = (over: Parameters<typeof aiCheck>[0], playbook: AiCheck["parts"][number]) => aiCheck({ ...over, parts: [part("casualty"), playbook, part("summary")] });
  const RUNS = { id: "c1", running: true };
  const READ = `Read for the playbook v1 ${formatDateTime("2026-11-20T09:00:00Z")}: 0 flags with their words on the page, not dismissed.`;
  it.each([
    ["it waits", checked(RUNS, part("playbook", "waiting")), false, "The documents have not been checked against the playbook yet. The AI check is running."],
    ["it reads", checked(RUNS, part("playbook", "working")), false, "The documents have not been checked against the playbook yet. The AI check is running."],
    ["it runs after a change", checked({ ...RUNS, gap: "documents" }, part("playbook", "waiting")), true, `${READ} That does not cover the file as it is now. The AI check is running.`],
    ["only the summary runs after a change", checked({ ...RUNS, gap: "documents" }, part("playbook")), true, `${READ} That does not cover the file as it is now. The AI check is running.`],
    ["it reads once more without a change", checked({ ...RUNS, gap: null }, part("playbook", "working")), true, `${READ} The AI check is running.`],
    ["it reads once more after another part failed", checked({ ...RUNS, gap: "incomplete" }, part("playbook", "working")), true, `${READ} The AI check is running.`],
    ["the summary alone is written again", checked({ ...RUNS, gap: null }, part("playbook", "done")), true, READ],
    ["nothing can run here", checked({}, part("playbook", "unavailable", { reason: "not available here" })), false, "The documents have not been checked against the playbook. Not available here."],
    ["there is nothing to look at", checked({ unchecked: "no_documents" }, part("playbook", "empty", { reason: "this file has no documents" })), false, "The documents have not been checked against the playbook. This file has no documents."],
    ["the playbook looks for nothing", checked({}, part("playbook", "unavailable", { reason: "the playbook looks for nothing in a file like this" })), false, "The documents have not been checked against the playbook. The playbook looks for nothing in a file like this."],
    ["it was read before and cannot run now", checked({}, part("playbook", "unavailable", { reason: "not available here" })), true, READ],
  ])("says that the check is running, and why it cannot run, without a way to start it: %s", async (_when, now, read, words) => {
    answer = { ...answer, flags: [], ...(!read && { last_reading: null }) };
    check = now;
    renderFlags(["run_agent"]);
    const line = (await screen.findByRole("region", { name: "Flags from the playbook" })).querySelector("p")!;
    await waitFor(() => expect(line.textContent!.trim()).toBe(words));
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("speaks of what was found outside where the file has no document", async () => {
    answer = { ...answer, flags: [], last_reading: null };
    check = aiCheck({ unchecked: "no_documents" });
    renderFlags(["run_agent"]);
    expect(await screen.findByText(/^What outside sources found has not been checked against the playbook\. That is part of the AI check/)).toBeVisible();
    expect(screen.getByRole("link", { name: "See what it does and costs" })).toBeVisible();
  });

  it.each([["waiting", "documents", "not checked since the file changed"], ["waiting", null, "no flag in the documents"], ["done", null, "no flag in what outside sources found"], ["missing", "insured", "not checked since the file changed"]] as const)(
    "names it beside the closed part: %s, %s", async (state, gap, words) => {
      answer = { ...answer, flags: [] };
      check = checked({ id: "c1", gap, running: state === "waiting", unchecked: state === "done" ? "no_documents" : null }, part("playbook", state));
      const client = new QueryClient();
      client.setQueryData(["playbook-flags", "s1"], answer);
      render(<QueryClientProvider client={client}><MemoryRouter><FlagsHint id="s1" /></MemoryRouter></QueryClientProvider>);
      expect(await screen.findByText(words)).toBeVisible();
    });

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

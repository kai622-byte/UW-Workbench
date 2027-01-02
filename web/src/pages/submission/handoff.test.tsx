import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";

import { api, type Findings, type Handoff, type SubmissionDetail, type Triage } from "@/lib/api";

import { formatDateTime } from "@/lib/format";
import { aiCheck, doneCheck } from "@/test/ai-check";
import { marked } from "@/test/changed";
import { later, testClock } from "@/test/clock";
import { moves, nexts } from "@/test/next";

import { HANDOFF_TOPICS } from "./handoff";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { id: "priya", name: "Priya Venkataraman", organisation: { id: "o1" } } }) }));

const Endorsements = HANDOFF_TOPICS[0]!.content;
const AT = "2026-12-31T14:02:00Z";
const file = (stage: string, version = 7) =>
  ({
    id: "s1", stage, version, lines: [], assigned_underwriter: { id: "priya", name: "Priya Venkataraman" },
    allowed_actions: ["hand_off", "adjust_endorsements"].map((name) => ({ name, allowed: true, role_allows: true, reason: null })),
  }) as unknown as SubmissionDetail;
const recommended = { lines: [], waiting: null, version_number: 3, current_version_number: 3, version_is_current: true, ran_at: "2026-12-29T15:00:00Z", stale: [], handed_off: null, warnings: [] } as unknown as Handoff;

let client: QueryClient;
function show(more = {}, may = ["hand_off", "adjust_endorsements"]) {
  const onChanged = vi.fn();
  const onDecided = vi.fn();
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/submissions/s1?topic=endorsements"]}>
        <Endorsements submission={{ ...file("in_review"), ...more }} can={(name) => may.includes(name)} onChanged={onChanged} onDecided={onDecided} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { onChanged, onDecided };
}
const open = (needs_attention: number) => vi.spyOn(api, "findings").mockResolvedValue({ needs_attention, proposed_total: 31, missing: [], documents: [] } as unknown as Findings);

beforeEach(() => {
  open(2);
  vi.spyOn(api, "aiCheck").mockResolvedValue(doneCheck());
  vi.spyOn(api, "triage").mockResolvedValue({ structure: 2, score: { state: "scored", value: "50.00" }, missing: [] } as unknown as Triage);
  vi.spyOn(api, "handoff").mockResolvedValue(recommended);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("the hand-off", () => {
  it.each([
    [4, "4 items are still open. You can hand off anyway."],
    [1, "1 item is still open. You can hand off anyway."],
    [0, null],
  ])("with %i findings open says so above the button", async (count, words) => {
    open(count);
    show();
    await screen.findByRole("button", { name: "Hand off ready for rating" });
    if (words) expect(await screen.findByText(words)).toBeVisible();
    else {
      expect(api.findings).toHaveBeenCalled();
      expect(screen.queryByText(/still open/)).toBeNull();
    }
  });

  it.each([
    ["not run", aiCheck(), 4, "4 items are still open and the score of 50 is preliminary. You can hand off anyway."],
    ["not run, nothing open", aiCheck(), 0, "The score of 50 is preliminary. You can hand off anyway."],
    ["running", aiCheck({ id: "c1", running: true }), 1, "The AI check is still running. Handing off stops it, and what it has cost so far is still charged."],
  ])("says that the score is preliminary and what the click stops, and holds nothing up: %s", async (_state, check, count, words) => {
    open(count);
    vi.mocked(api.aiCheck).mockResolvedValue(check);
    show();
    expect(await screen.findByText(words)).toBeVisible();
    expect(screen.getByRole("button", { name: "Hand off ready for rating" })).toBeEnabled();
    if (!check.running) expect(screen.queryByText(/still running/)).toBeNull();
  });

  const contradicted = (n: number) => Array.from({ length: n }, () => ({ kind: "contradicted_value", field: "tax_id", subject_id: "i1", line: null, label: "Federal tax ID differs in a later document" }));
  const warning = { code: "paper_differs", fields: [], text: "revised_application.xlsx differs from the file in 45 values: building value (45)", label: null, was: null, now: null, stays: null };
  it.each([
    ["some of them", 3, 2, 1, true, "3 items are still open, 2 of them in the warning above, and the score of 50 is preliminary. You can hand off anyway."],
    ["one of them, and the score holds", 3, 1, 1, false, "3 items are still open, 1 of them in the warning above. You can hand off anyway."],
    ["both", 2, 2, 1, true, "2 items are still open, both in the warning above, and the score of 50 is preliminary. You can hand off anyway."],
    ["all of three", 3, 3, 1, true, "3 items are still open, all in the warning above, and the score of 50 is preliminary. You can hand off anyway."],
    ["the only one", 1, 1, 1, true, "1 item is still open, the one in the warning above, and the score of 50 is preliminary. You can hand off anyway."],
    ["some of them, in several warnings", 4, 2, 2, true, "4 items are still open, 2 of them in the warnings above, and the score of 50 is preliminary. You can hand off anyway."],
    ["none of them", 3, 0, 1, true, "3 items are still open and the score of 50 is preliminary. You can hand off anyway."],
    ["some of them, whose warning is gone already", 3, 2, 0, true, "3 items are still open and the score of 50 is preliminary. You can hand off anyway."],
  ])("says which of the open items the warnings above name: %s", async (_which, count, named, warnings, preliminary, words) => {
    vi.spyOn(api, "findings").mockResolvedValue({ needs_attention: count, missing: [...contradicted(named), { kind: "proposed_value", field: "sic_code", line: null, label: "SIC code is unconfirmed" }], documents: [] } as unknown as Findings);
    vi.mocked(api.handoff).mockResolvedValue({ ...recommended, warnings: Array.from({ length: warnings }, () => warning) } as Handoff);
    if (preliminary) vi.mocked(api.aiCheck).mockResolvedValue(aiCheck());
    show();
    expect(await screen.findByText(words)).toBeVisible();
  });

  const other = { assigned_underwriter: { id: "halima", name: "Halima Osei" } };
  const never = { version_number: null, ran_at: null, current_version_number: 3 };
  it.each([
    ["one's own, with the recommendations there", {}, {}, ["Hand off ready for rating"]],
    ["one's own, before they have come", {}, never, []],
    ["one's own, with no endorsement rules approved", {}, { ...never, current_version_number: null, waiting: "No endorsement rules are approved" }, ["Hand off ready for rating"]],
    ["somebody else's, for a manager, whose button works", other, {}, []],
  ])("carries the label where the way goes on: %s", async (_state, more, h, expected) => {
    vi.mocked(api.handoff).mockResolvedValue({ ...recommended, ...h } as Handoff);
    show(more);
    expect(await screen.findByRole("button", { name: "Hand off ready for rating" })).toBeEnabled();
    expect(nexts()).toEqual(expected);
  });

  it("gives no instruction to rerun when the hand-off is held", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.mocked(api.handoff).mockResolvedValue({ ...recommended, ...never } as Handoff);
      const s = file("in_review");
      const can = (name: string) => name === "adjust_endorsements";
      render(
        <QueryClientProvider client={new QueryClient()}>
          <MemoryRouter>
            <Endorsements submission={s} can={can} onChanged={vi.fn()} />
          </MemoryRouter>
        </QueryClientProvider>,
      );
      await screen.findByRole("button", { name: "Run the recommendations" });
      await act(() => vi.advanceTimersByTimeAsync(21_000));
      expect(nexts()).toEqual([]);
    } finally {
      vi.useRealTimers();
    }
  });

  it("points at running the recommendations when they never ran, and not at two things", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.mocked(api.handoff).mockResolvedValue({ ...recommended, ...never } as Handoff);
      show();
      await screen.findByRole("button", { name: "Run the recommendations" });
      await act(() => vi.advanceTimersByTimeAsync(21_000));
      expect(nexts()).toEqual(["Run the recommendations"]);
      expect(screen.getByText("No recommendations have run on this submission yet.")).toBeVisible();
      const read = () => act(async () => { await client.refetchQueries({ queryKey: ["handoff", "s1"] }); await vi.advanceTimersByTimeAsync(10); });
      // Nowhere while they cannot be read, or while they are being run; and at the hand-off once they are there.
      vi.mocked(api.handoff).mockRejectedValueOnce(new TypeError("Failed to fetch"));
      await read();
      expect(nexts()).toEqual([]);
      await read();
      expect(nexts()).toEqual(["Run the recommendations"]);
      vi.spyOn(api, "runEndorsementsAgain").mockReturnValue(new Promise(() => {}));
      act(() => screen.getByRole("button", { name: "Run the recommendations" }).click());
      await act(() => vi.advanceTimersByTimeAsync(10));
      expect(nexts()).toEqual([]);
    } finally {
      vi.useRealTimers();
    }
  });

  it.each([
    ["at the hand-off, when the recommendations come after all", {}, recommended, ["Hand off ready for rating"]],
    ["at the run on my file when nothing has arrived", {}, { ...recommended, ...never }, ["Run the recommendations"]],
    ["nowhere on somebody else's file", other, { ...recommended, ...never }, []],
  ])("twenty seconds later it stands %s", async (_where, more, then, expected) => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.mocked(api.handoff).mockResolvedValue({ ...recommended, ...never } as Handoff);
      show(more);
      await screen.findByRole("button", { name: "Run the recommendations" });
      const none = "No recommendations have run on this submission yet.";
      expect(screen.getByText("Recommending endorsements")).toBeVisible();
      expect(screen.queryByText(none)).toBeNull();
      await act(() => vi.advanceTimersByTimeAsync(21_000));
      vi.mocked(api.handoff).mockResolvedValue(then as Handoff);
      await act(async () => { await client.refetchQueries({ queryKey: ["handoff", "s1"] }); await vi.advanceTimersByTimeAsync(10); });
      expect(nexts()).toEqual(expected);
      const ran = then === recommended;
      expect(screen.getByRole("button", { name: ran ? "Run the recommendations again" : "Run the recommendations" })).toBeVisible();
      expect(screen.queryAllByText(none)).toHaveLength(ran ? 0 : 1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("expects no recommendations on a file that is not in review", async () => {
    vi.mocked(api.handoff).mockResolvedValue({ ...recommended, ...never } as Handoff);
    show({ stage: "triaged" });
    expect(await screen.findByRole("button", { name: "Run the recommendations" })).toBeVisible();
    expect(screen.queryByText("Recommending endorsements")).toBeNull();
  });

  it("points at nothing while the hand-off is on its way", async () => {
    vi.stubGlobal("fetch", () => new Promise(() => {}));
    show();
    const button = await screen.findByRole("button", { name: "Hand off ready for rating" });
    await userEvent.click(button);
    expect(button).toBeDisabled();
    expect(nexts()).toEqual([]);
    expect(button.previousElementSibling).toHaveClass("invisible");
  });

  const value = { code: "decision_may_not_hold", label: "SIC code", was: "4767", now: "5812", text: "Changed after triage.", stays: null };
  const paper = (n: number) => ({ code: "loss_run_not_by_line", label: null, was: null, now: null, text: `Paper ${n}`, stays: null });
  const flag = { ...paper(0), text: "Clearance flag.", stays: "clearance" };
  const lines = () => screen.queryAllByRole("listitem").map(marked);
  const HEAD = /Handing off settles/;

  it("names above the button what the click settles, and first what stays open", async () => {
    vi.mocked(api.handoff).mockResolvedValue({ ...recommended, stale: ["Sic code has changed"], warnings: [flag, { ...flag, text: "A follow-up.", stays: "drafts" }, value, ...[1, 2, 3, 4, 5].map(paper)] } as Handoff);
    show();
    expect((await screen.findByText(HEAD)).parentElement).toHaveTextContent(
      "6 warnings. Handing off settles them: they stay in Activity and no longer bring this file back to you.");
    expect(lines()).toEqual(["Clearance flag. Clearance", "A follow-up. Review broker requests",
      "SIC code: ~~4767~~ **5812**. Changed after triage.", "Paper 1", "Paper 2", "Paper 3", "Paper 4"]);
    expect(screen.getByRole("link", { name: "Clearance" })).toHaveAttribute("href", "/submissions/s1?topic=clearance");
    await userEvent.click(screen.getByRole("button", { name: "Show 1 more" }));
    expect(lines()).toHaveLength(8);
    const button = screen.getByRole("button", { name: "Hand off ready for rating" });
    expect(screen.getByText("Paper 5").compareDocumentPosition(button)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it("puts one full stop after a name that ends with one", async () => {
    vi.mocked(api.handoff).mockResolvedValue({ ...recommended, warnings: [{ ...value, label: "Legal name", was: "Vesperhill Group", now: "Vesperhill Group Inc." }] } as Handoff);
    show();
    await screen.findByText(HEAD);
    expect(lines()).toEqual(["Legal name: ~~Vesperhill Group~~ **Vesperhill Group Inc.** Changed after triage."]);
  });

  it("speaks of one, and of none where only what stays is open or there is nothing", async () => {
    vi.mocked(api.handoff).mockResolvedValue({ ...recommended, warnings: [value] } as Handoff);
    show();
    expect((await screen.findByText(HEAD)).parentElement).toHaveTextContent(
      "1 warning. Handing off settles it: it stays in Activity and no longer brings this file back to you.");
    for (const warnings of [[flag], []]) {
      cleanup();
      vi.mocked(api.handoff).mockResolvedValue({ ...recommended, warnings } as Handoff);
      show();
      await screen.findByRole("button", { name: "Hand off ready for rating" });
      expect(screen.queryByText(HEAD)).toBeNull();
      expect(lines()).toHaveLength(warnings.length);
    }
  });

  it("promises nothing to who may only read, and shows them the same warnings", async () => {
    vi.mocked(api.handoff).mockResolvedValue({ ...recommended, warnings: [flag, value] } as Handoff);
    show({}, []);
    expect(await screen.findByRole("list", { name: "Warnings before the hand-off" })).toBeVisible();
    expect(lines()).toHaveLength(2);
    expect(screen.queryByText(HEAD)).toBeNull();
  });

  it("says afterwards what was settled and what has changed since, and nothing at the top", async () => {
    const complaint = vi.spyOn(console, "error");
    onTestFinished(() => complaint.mockRestore());
    vi.mocked(api.handoff).mockResolvedValue({ ...recommended, stale: ["Sic code has changed since the hand-off"], handed_off: {
      by: { id: "priya", name: "Priya Venkataraman" }, at: AT, note: null, endorsements: {}, settled: ["SIC code changed after triage", "A loss run came in", "A loss run came in"],
      changed_since: [{ field: "sic_code", subject_id: "i1", label: "SIC code", was: "5812", now: "1711", by: "Constance Achterberg", at: AT }],
    } } as unknown as Handoff);
    show({ stage: "ready_for_rating" });
    expect(await screen.findByText("Settled with it:")).toBeVisible();
    expect(lines()).toEqual(["SIC code changed after triage", "A loss run came in", "A loss run came in"]);
    expect(complaint).not.toHaveBeenCalled();
    expect(marked(screen.getByText(/^Changed since/))).toBe(`Changed since: SIC code ~~5812~~ **1711**, by Constance Achterberg on ${formatDateTime(AT)}`);
    expect(screen.queryByText(/Sic code has changed/)).toBeNull();
  });

  it("leads on once handed off, with the note as typed", async () => {
    const send = vi.fn<typeof fetch>(async () => new Response(JSON.stringify(file("ready_for_rating", 8))));
    vi.stubGlobal("fetch", send);
    const { onDecided } = show();
    await userEvent.type(await screen.findByLabelText("Note for the log (optional)"), " Ready ");
    await userEvent.click(screen.getByRole("button", { name: "Hand off ready for rating" }));
    await waitFor(() => expect(onDecided).toHaveBeenCalledExactlyOnceWith({ started: false, already: false }));
    expect(send).toHaveBeenCalledExactlyOnceWith("/api/submissions/s1/hand-off", expect.objectContaining({ method: "POST", body: '{"note":"Ready"}' }));
  });

  it("refused says it once, keeps the note, and leads to what changed", async () => {
    testClock({ runs: true });
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ detail: "This file has changed", code: "file_changed" }), { status: 409 }));
    vi.spyOn(api, "submission").mockResolvedValue(file("in_review", 8));
    const { onDecided } = show();
    await userEvent.type(await screen.findByLabelText("Note for the log (optional)"), "Ready");
    expect(await screen.findByText("2 items are still open. You can hand off anyway.")).toBeVisible();
    open(9);
    await userEvent.click(screen.getByRole("button", { name: "Hand off ready for rating" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Not handed off. This file has changed since you opened it. It has been reloaded: check it and try again. Activity",
    );
    await later(4000);
    expect(nexts()).toEqual(["Hand off ready for rating"]);
    expect(moves()).toEqual([]);
    expect(screen.getAllByText(/has changed since you opened it/)).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Activity" })).toHaveAttribute("href", "/submissions/s1?topic=activity");
    expect(screen.getByLabelText("Note for the log (optional)")).toHaveValue("Ready");
    expect(await screen.findByText("9 items are still open. You can hand off anyway.")).toBeVisible();
    expect(onDecided).not.toHaveBeenCalled();
  });

  it.each<[string, () => Promise<unknown>]>([
    ["the recommendations once more", () => userEvent.click(screen.getByRole("button", { name: "Run the recommendations again" }))],
    ["an endorsement on one line", async () => {
      await userEvent.click(screen.getByRole("button", { name: "Add an endorsement…" }));
      await userEvent.selectOptions(screen.getByRole("combobox", { name: "Endorsement" }), "CG-1");
      await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "The broker asked");
      await userEvent.click(screen.getByRole("button", { name: "Add" }));
    }],
  ])("stands still beside the message that this was refused: %s", async (_what, act) => {
    testClock({ runs: true });
    vi.stubGlobal("fetch", async () => Response.json({ detail: "Not now" }, { status: 409 }));
    vi.mocked(api.handoff).mockResolvedValue({ ...recommended, lines: [{
      line: "general_liability", label: "General liability", selections: [], could_not_evaluate: [], could_not_evaluate_labels: [],
    }], catalogue: [{ id: "e1", code: "CG-1" }] } as unknown as Handoff);
    show();
    await screen.findByRole("button", { name: "Hand off ready for rating" });
    await later(500);
    expect(moves()).toEqual(["Hand off ready for rating"]);
    await act();
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed. Not now.");
    await later(4000);
    expect(nexts()).toEqual(["Hand off ready for rating"]);
    expect(moves()).toEqual([]);
  });

  it("keeps the page and the note when a later read of the endorsements fails, and offers another try when the first does", async () => {
    vi.mocked(api.handoff).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const button = () => screen.queryByRole("button", { name: "Hand off ready for rating" });
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the endorsements. The workbench did not answer. Try again");
    expect(button()).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await userEvent.type(await screen.findByLabelText("Note for the log (optional)"), "Ready");
    expect(button()).toBeVisible();
    vi.mocked(api.handoff).mockRejectedValue(new TypeError("Failed to fetch"));
    await act(async () => {
      await client.refetchQueries({ queryKey: ["handoff", "s1"] });
      // The page hears of it one turn later.
      await new Promise((done) => setTimeout(done));
    });
    expect(client.getQueryState(["handoff", "s1"])!.status).toBe("error");
    expect(button()).toBeNull();
    expect(screen.getByLabelText("Note for the log (optional)")).toHaveValue("Ready");
  });
});

it("waits until a reading exactly twenty seconds after opening to mark the run", async () => {
  vi.useFakeTimers();
  try {
    const now = Date.now();
    const empty = { ...recommended, version_number: null, ran_at: null };
    vi.mocked(api.handoff).mockResolvedValue(empty);
    show();
    const read = async (ms: number) => {
      await act(async () => {
        vi.setSystemTime(now + ms);
        client.setQueryData(["handoff", "s1"], empty);
        await vi.advanceTimersByTimeAsync(0);
      });
    };
    await read(0);
    await read(19_999);
    expect(screen.getByText("Recommending endorsements")).toBeVisible();
    expect(nexts()).toEqual([]);
    await read(20_000);
    expect(nexts()).toEqual(["Run the recommendations"]);
  } finally {
    vi.useRealTimers();
  }
});

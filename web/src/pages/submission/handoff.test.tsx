import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, type Findings, type Handoff, type SubmissionDetail, type Triage } from "@/lib/api";

import { aiCheck, doneCheck } from "@/test/ai-check";
import { nexts } from "@/test/next";

import { HANDOFF_TOPICS } from "./handoff";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { id: "priya", name: "Priya Venkataraman", organisation: { id: "o1" } } }) }));

const Endorsements = HANDOFF_TOPICS[0]!.content;
const file = (stage: string, version = 7) =>
  ({
    id: "s1", stage, version, lines: [], assigned_underwriter: { id: "priya", name: "Priya Venkataraman" },
    allowed_actions: ["hand_off", "adjust_endorsements"].map((name) => ({ name, allowed: true, role_allows: true, reason: null })),
  }) as unknown as SubmissionDetail;
const recommended = { lines: [], waiting: null, version_number: 3, current_version_number: 3, version_is_current: true, ran_at: "2026-12-29T15:00:00Z", stale: [], handed_off: null } as unknown as Handoff;

let client: QueryClient;
function show(more = {}) {
  const onChanged = vi.fn();
  const onDecided = vi.fn();
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/submissions/s1?topic=endorsements"]}>
        <Endorsements submission={{ ...file("in_review"), ...more }} can={(name) => ["hand_off", "adjust_endorsements"].includes(name)} onChanged={onChanged} onDecided={onDecided} />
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
    expect(nexts()).toEqual(["Hand off ready for rating"]);
    expect(document.querySelectorAll("[data-moving]")).toHaveLength(0);
    expect(screen.getAllByText(/has changed since you opened it/)).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Activity" })).toHaveAttribute("href", "/submissions/s1?topic=activity");
    expect(screen.getByLabelText("Note for the log (optional)")).toHaveValue("Ready");
    expect(await screen.findByText("9 items are still open. You can hand off anyway.")).toBeVisible();
    expect(onDecided).not.toHaveBeenCalled();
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

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { NextScope } from "@/components/next";
import { WhatChanged } from "@/components/what-changed";
import { api, ApiError, type AiCheck, type SubmissionDetail, type Triage } from "@/lib/api";
import { lastChange } from "@/lib/what-changed";
import { aiCheck, doneCheck, part } from "@/test/ai-check";
import { changes } from "@/test/changed";

import { AiCheckCard, AiCheckRow, AiCheckWatch, BelowScore, ScoreLabel } from "./ai-check";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { id: "priya", organisation: { id: "o1" } } }) }));

const file = (stage = "in_review", version = 1) => ({ id: "s1", stage, version, allowed_actions: [] }) as unknown as SubmissionDetail;
const RUNNING = aiCheck({ id: "c1", running: true, parts: [part("casualty", "working"), part("playbook", "waiting"), part("summary", "waiting")] });
const PAID = { name: "Run the AI check (paid)" };

let client: QueryClient;
function show(children: React.ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 15_000 } } });
  const wrap = (what: React.ReactNode) => (
    <QueryClientProvider client={client}><MemoryRouter initialEntries={["/submissions/s1?topic=agent"]}>{what}<div id="next-bar" /></MemoryRouter></QueryClientProvider>
  );
  const { rerender } = render(wrap(children));
  return (next: React.ReactNode) => rerender(wrap(next));
}
const page = (s = file(), may = true) => (
  <AiCheckCard submission={s} can={(name) => may && name === "run_agent"} onChanged={vi.fn()} />
);
/** A click as a mouse makes it: `detail` counts the clicks in quick succession, 0 is the keyboard. */
const click = (button: HTMLElement, detail = 1) => fireEvent.click(button, { detail });
const settled = () => act(() => vi.advanceTimersByTimeAsync(700));

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.spyOn(api, "aiCheck").mockResolvedValue(aiCheck());
  vi.spyOn(api, "startAiCheck").mockResolvedValue(RUNNING);
  vi.spyOn(api, "triage").mockResolvedValue({ structure: 2, score: { state: "scored", value: "50.00" }, missing: [] } as unknown as Triage);
});
afterEach(() => { act(() => lastChange.set(null)); vi.useRealTimers(); vi.restoreAllMocks(); });

describe("the one button that costs money", () => {
  it("stands below what it starts and above what is known of the cost, and sends exactly the parts it listed", async () => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    expect(screen.getAllByRole("button")).toEqual([button]);
    expect(button).toHaveAccessibleDescription(/What it costs.*a limit of \$3\.00.*They have no limit/);
    expect(screen.queryByText(/^Running|^Your access|^Starting|^Run a part again/)).toBeNull();
    const steps = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(steps).toHaveLength(5);
    expect(button.compareDocumentPosition(screen.getByText(/^A summary of the file/)) & Node.DOCUMENT_POSITION_PRECEDING).toBeTruthy();
    expect(button.compareDocumentPosition(screen.getByText(/^The agent: a limit/)) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await settled();
    click(button);
    expect(await screen.findByText("Running. You can go on working here or leave this file. The check goes on.")).toBeVisible();
    expect(api.startAiCheck).toHaveBeenCalledExactlyOnceWith("s1", ["casualty", "playbook", "summary"], null, false);
    expect(screen.queryByRole("button")).toBeNull();
    // The keyboard goes on from the top of the card, not from a button that costs money.
    expect(screen.getByRole("heading", { name: "AI check" })).toHaveFocus();
  });

  it("ignores a mouse click in the first moment, also when the page is shown again, and the second of a double click", async () => {
    const again = show(<NextScope visible>{page()}</NextScope>);
    const button = await screen.findByRole("button", PAID);
    click(button);
    await settled();
    again(<NextScope visible={false}>{page()}</NextScope>);
    again(<NextScope visible>{page()}</NextScope>);
    click(button);
    await settled();
    click(button, 2);
    await settled();
    expect(api.startAiCheck).not.toHaveBeenCalled();
    click(button);
    await waitFor(() => expect(api.startAiCheck).toHaveBeenCalledTimes(1));
  });

  it("does only what is missing after a part has failed", async () => {
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck({ gap: null, parts: [part("casualty", "done"), part("playbook", "done"), part("summary", "failed")] }));
    show(page(file("in_review", 2)));
    click(await screen.findByRole("button", { name: "Run the AI check again (paid)" }), 0);
    await waitFor(() => expect(api.startAiCheck).toHaveBeenCalledExactlyOnceWith("s1", ["summary"], "c1", false));
  });

  it("starts once for two presses of a key before the answer", async () => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    act(() => { button.click(); button.click(); });
    await screen.findByText("Running. You can go on working here or leave this file. The check goes on.");
    expect(api.startAiCheck).toHaveBeenCalledTimes(1);
  });

  it("says why nothing was started, and is there again", async () => {
    vi.mocked(api.startAiCheck).mockRejectedValue(new ApiError(409, "What this file needs has changed since you opened it", { detail: "What this file needs has changed since you opened it" } as never));
    show(page());
    click(await screen.findByRole("button", PAID), 0);
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing was started. What this file needs has changed since you opened it.");
    expect(screen.getByRole("alert")).toHaveFocus();
    expect(screen.getByRole("button", PAID)).toBeEnabled();
    expect(api.aiCheck).toHaveBeenCalledTimes(2);
  });

  it("says that a refused click started nothing, also when somebody else's check has ended meanwhile", async () => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    vi.mocked(api.startAiCheck).mockRejectedValue(new ApiError(409, "What this file needs has changed since you opened it"));
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck());
    click(button, 0);
    expect(await screen.findByRole("alert")).toHaveTextContent(/^Nothing was started\. What this file needs/);
    expect(changes()).toEqual([expect.stringMatching(/^The AI check is done\./)]);
  });

  const LOST = [["no answer", new TypeError("Failed to fetch")], ["the server failed", new ApiError(500, "The workbench failed.")]] as const;
  it.each(LOST)("shows what runs, not a failure, when only the answer was lost or a colleague was faster: %s", async (_how, failure) => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    vi.mocked(api.startAiCheck).mockRejectedValue(failure);
    vi.mocked(api.aiCheck).mockResolvedValue(RUNNING);
    click(button, 0);
    expect(await screen.findByText("Running. You can go on working here or leave this file. The check goes on.")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("does not take a check for unstarted that had already ended when its answer was missed", async () => {
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck());
    show(page(file("in_review", 2)));
    const again = await screen.findByRole("button", { name: "Check the documents again (paid)", hidden: true });
    vi.mocked(api.startAiCheck).mockRejectedValue(new TypeError("Failed to fetch"));
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck({ id: "c2", before: "35.00", after: "20.00", red: 2 }));
    click(again, 0);
    await waitFor(() => expect(changes()).toEqual([expect.stringMatching(/^The AI check is done\. Score: ~~35~~ \*\*20\*\*, because 1 red flag counted\./)]));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(api.startAiCheck).toHaveBeenCalledTimes(1);
    // The next click is another one, and says that it has seen this one.
    vi.mocked(api.startAiCheck).mockResolvedValue(RUNNING);
    click(screen.getByRole("button", { name: "Check the documents again (paid)", hidden: true }), 0);
    await waitFor(() => expect(vi.mocked(api.startAiCheck).mock.calls.map(([, , seen]) => seen)).toEqual(["c1", "c2"]));
  });

  it.each(LOST)("looks once more for a start still on its way before it says that nothing was started: %s", async (_how, failure) => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    vi.mocked(api.startAiCheck).mockRejectedValue(failure);
    click(button, 0);
    await waitFor(() => expect(api.aiCheck).toHaveBeenCalledTimes(2));
    await act(() => vi.advanceTimersByTimeAsync(2_900));
    expect(screen.getByText("Starting")).toBeVisible();
    expect(button).toBeDisabled();
    expect(screen.queryByRole("alert")).toBeNull();
    vi.mocked(api.aiCheck).mockResolvedValue(RUNNING);
    await act(() => vi.advanceTimersByTimeAsync(200));
    expect(await screen.findByText("Running. You can go on working here or leave this file. The check goes on.")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says that nothing was started so far, and the next click cannot start a second one", async () => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    vi.mocked(api.startAiCheck).mockRejectedValue(new TypeError("Failed to fetch"));
    click(button, 0);
    await act(() => vi.advanceTimersByTimeAsync(3_100));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing was started so far. The workbench did not answer. You can try again: it starts only once.");
    // It arrived after all: the server knows it by the check the page had seen.
    vi.mocked(api.startAiCheck).mockRejectedValue(new ApiError(409, "The AI check is already running on this file"));
    vi.mocked(api.aiCheck).mockResolvedValue(RUNNING);
    click(button, 0);
    expect(await screen.findByText("Running. You can go on working here or leave this file. The check goes on.")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(vi.mocked(api.startAiCheck).mock.calls.map(([, , seen]) => seen)).toEqual([null, null]);
  });

  it("is not brought back by an answer from before the click", async () => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    let late!: (check: AiCheck) => void;
    vi.mocked(api.aiCheck).mockReturnValue(new Promise((resolve) => { late = resolve; }));
    act(() => { void client.refetchQueries({ queryKey: ["ai-check", "s1"] }); });
    click(button, 0);
    await screen.findByText("Running. You can go on working here or leave this file. The check goes on.");
    await act(async () => late(aiCheck()));
    await settled();
    expect(screen.queryByRole("button", PAID)).toBeNull();
  });

  it.each([["kept", false], ["lost, as browsers do", true]])("goes on from the heading for the keyboard, whether the button that is off has %s it", async (_how, lost) => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    let answer!: (check: AiCheck) => void;
    vi.mocked(api.startAiCheck).mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    act(() => button.focus());
    click(button, 0);
    if (lost) act(() => button.blur());
    await act(async () => answer(RUNNING));
    await screen.findByText("Running. You can go on working here or leave this file. The check goes on.");
    expect(screen.getByRole("heading", { name: "AI check" })).toHaveFocus();
  });

  it("leaves the keyboard where the person has gone meanwhile", async () => {
    show(<>{page()}<input aria-label="A note" /></>);
    let answer!: (check: AiCheck) => void;
    vi.mocked(api.startAiCheck).mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    click(await screen.findByRole("button", PAID), 0);
    act(() => screen.getByLabelText("A note").focus());
    await act(async () => answer(RUNNING));
    await screen.findByText("Running. You can go on working here or leave this file. The check goes on.");
    expect(screen.getByLabelText("A note")).toHaveFocus();
  });

  it("looks once more also when the first look was lost with the answer, and then says what became of the click", async () => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    vi.mocked(api.startAiCheck).mockRejectedValue(new TypeError("Failed to fetch"));
    vi.mocked(api.aiCheck).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    click(button, 0);
    expect(await screen.findByRole("alert")).toHaveTextContent(/^Could not load the AI check/);
    await act(() => vi.advanceTimersByTimeAsync(3_100));
    expect(await screen.findByText(/^Nothing was started so far\./)).toBeVisible();
    expect(screen.getByRole("button", PAID)).toBeEnabled();
  });

  it("claims nothing about a start of which nothing could be read, until it can", async () => {
    show(page());
    const button = await screen.findByRole("button", PAID);
    vi.mocked(api.startAiCheck).mockRejectedValue(new TypeError("Failed to fetch"));
    vi.mocked(api.aiCheck).mockRejectedValue(new TypeError("Failed to fetch"));
    click(button, 0);
    expect(await screen.findByRole("alert")).toHaveTextContent(/^Could not load the AI check/);
    // The second look fails too, and what the page had read before the click proves nothing.
    await act(() => vi.advanceTimersByTimeAsync(3_100));
    vi.mocked(api.aiCheck).mockResolvedValue(RUNNING);
    click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByText("Running. You can go on working here or leave this file. The check goes on.");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("is not there while nobody can say what is there already", async () => {
    vi.mocked(api.aiCheck).mockRejectedValue(new TypeError("Failed to fetch"));
    show(page());
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the AI check. The workbench did not answer. Try again");
    expect(screen.queryByRole("button", { name: /paid/ })).toBeNull();
    vi.mocked(api.aiCheck).mockResolvedValue(aiCheck());
    click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", PAID)).toBeVisible();
  });

  it.each([
    ["before the review", file("triaged"), aiCheck(), true, "The AI check can run once the review has started."],
    ["after it", file("ready_for_rating"), aiCheck(), false, "The AI check was not run on this file."],
    ["with AI off", file(), aiCheck({ ai_on: false, parts: [part("casualty", "unavailable", { reason: "not available here" })] }), true, "Not available here: AI is off. The review and the hand-off work without it."],
    ["for who may not start it", file(), aiCheck(), false, "Your access does not include starting the AI check."],
  ])("is not there %s, and the page says why", async (_when, s, check, may, words) => {
    vi.mocked(api.aiCheck).mockResolvedValue(check);
    show(page(s, may));
    expect(await screen.findByText(words)).toBeVisible();
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByText("What it costs")).toBeNull();
    expect(screen.queryByRole("list")).toBeNull();
    expect(screen.queryAllByRole("link").map((a) => a.textContent)).toEqual(s.stage === "in_review" ? ["Back to the review"] : []);
  });

  it("shows how far each part is while it runs, and offers nothing that costs money", async () => {
    vi.mocked(api.aiCheck).mockResolvedValue({ ...RUNNING, red: 1, parts: [part("casualty", "done", { findings: 2 }), part("playbook", "working"), part("summary", "waiting")] });
    show(page());
    await screen.findByText("Running. You can go on working here or leave this file. The check goes on.");
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Casualty agent: 2 findings. They change nothing by themselves.", "Check against the playbook: Working", "Summary: Waiting",
    ]);
    expect(screen.queryByRole("button", { hidden: true })).toBeNull();
    expect(screen.queryByRole("link", { name: /Triage/ })).toBeNull();
  });

  it.each([
    ["every part has failed", doneCheck({ gap: "incomplete", parts: [part("casualty", "failed", { reason: "The model did not answer" }), part("playbook", "failed", { reason: "The model did not answer" })] }),
      ["Casualty agent: Failed. The model did not answer.", "Check against the playbook: Failed. The model did not answer."]],
    ["the summary is from before there was a check", aiCheck({ parts: [part("casualty"), part("summary", "done")] }),
      ["Casualty agent: Not done yet.", "Summary: Written. Read it on the Overview"]],
  ])("says what became of each part, also where %s", async (_when, check, lines) => {
    vi.mocked(api.aiCheck).mockResolvedValue(check);
    show(page(file("in_review", 2)));
    const [first] = await screen.findAllByRole("list");
    expect(within(first!).getAllByRole("listitem").map((li) => li.textContent)).toEqual(lines);
  });

  it("before the first check names only the part that cannot run here", async () => {
    vi.mocked(api.aiCheck).mockResolvedValue(aiCheck({ parts: [part("casualty", "unavailable", { reason: "not available here" }), part("playbook"), part("summary")] }));
    show(page());
    await screen.findByRole("button", PAID);
    expect(screen.getAllByRole("list")[0]).toHaveTextContent(/^Casualty agent: Not available here\.$/);
    expect(within(screen.getAllByRole("list")[0]!).getAllByRole("listitem")).toHaveLength(1);
  });

  it.each([
    ["with AI off", file("in_review", 2), doneCheck({ ai_on: false })],
    ["after the review", file("ready_for_rating", 2), doneCheck()],
  ])("keeps what was found readable %s, without a button", async (_when, s, check) => {
    vi.mocked(api.aiCheck).mockResolvedValue(check);
    show(page(s));
    expect(await screen.findByText("2 findings. They change nothing by themselves.")).toBeVisible();
    expect(screen.queryByText("The AI check was not run on this file.")).toBeNull();
    expect(screen.queryByRole("button", { hidden: true })).toBeNull();
  });

  it.each([
    ["a document came", doneCheck({ gap: "documents", gap_words: "The documents changed after the AI check.", red: 2, parts: [part("casualty"), part("playbook"), part("summary", "done")] }), true, []],
    ["the same, and it runs again", doneCheck({ running: true, gap: "documents", gap_words: "The documents changed after the AI check.", parts: [part("casualty", "working")] }), false, []],
    ["a part failed", doneCheck({ gap: "incomplete", gap_words: "The AI check is not complete.", red: 2, parts: [part("casualty", "failed"), part("playbook", "done")] }), false, ["See them in Triage"]],
    ["no flag counted", doneCheck({ red: 0, undecided: 0, parts: [part("playbook", "done")] }), false, []],
  ])("says once, above the parts, why the score is preliminary, and leads to flags only where there are some: %s", async (_when, check, again, links) => {
    vi.mocked(api.aiCheck).mockResolvedValue(check);
    show(page(file("in_review", 2)));
    await screen.findByRole("heading", { name: "AI check" });
    const why = screen.queryAllByText("The documents changed after the AI check. The score is preliminary.");
    expect(why).toHaveLength(again ? 1 : 0);
    if (again) expect(why[0]!.compareDocumentPosition(screen.getAllByRole("list")[0]!)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(screen.queryAllByRole("link", { name: /Triage/ }).map((a) => a.textContent)).toEqual(links);
  });

  it("on a file without a document says first that the score stays preliminary, and names only what can run", async () => {
    vi.mocked(api.aiCheck).mockResolvedValue(aiCheck({ unchecked: "no_documents", parts: [part("casualty"), part("playbook", "empty", { reason: "this file has no documents" }), part("summary")] }));
    const again = show(page());
    const stays = "The score of 50 stays preliminary: this file has no documents to check.";
    const why = await screen.findByText(stays);
    const button = screen.getByRole("button", PAID);
    expect(why.compareDocumentPosition(button)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(screen.getByText("This file has no documents.", { exact: false, selector: "li" })).toHaveTextContent(/^Check against the playbook: This file has no documents\.$/);
    expect(screen.queryByText(/changes the score/)).toBeNull();
    expect(screen.getAllByRole("listitem").map((li) => li.textContent).slice(-3)).toEqual([
      "The agent: a limit of $3.00. The last step of the run can go over it.", "The summary: extra, usually less than $1. It has no limit.",
      "If the agent finds something new, the playbook check can run too: usually less than $1, without a limit."]);
    // Where nobody can pay yet, or any more, nobody has to be warned.
    again(page(file("triaged")));
    expect(screen.queryByText(stays)).toBeNull();
  });

  it.each(["done", "review"] as const)("keeps an unavailable agent’s result (%s) outside the paid controls", async state => {
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck({ parts: [
      part("casualty", state, { unavailable: "the instructions for the agents are not approved", findings: 2 }),
      part("playbook", "done"), part("summary", "done"),
    ] }));
    show(page(file("in_review", 2)));
    const again = (await screen.findByText("Run a part again")).closest("details")!;
    expect(screen.getByText(state === "done" ? /2 findings/ : /waits below/)).toBeVisible();
    expect(again).not.toHaveTextContent(/agent/i);
    expect(within(again).getAllByRole("button", { hidden: true })).toHaveLength(2);
  });

  it.each([true, false])("keeps old reading and summary links when only agents can run (%s)", async agents => {
    const unavailable = "not available here";
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck({ ai_on: agents, parts: [
      part("casualty", "done", { unavailable: agents ? null : unavailable }), part("playbook", "done", { unavailable }), part("summary", "done", { unavailable }),
    ] }));
    show(page(file("in_review", 2)));
    expect(await screen.findByRole("link", { name: "Read it on the Overview" })).toBeVisible();
    expect(screen.getByRole("link", { name: "See it in Triage" })).toBeVisible();
    expect(screen.queryAllByRole("button", { name: /paid/, hidden: true })).toHaveLength(agents ? 1 : 0);
    if (agents) expect(screen.getByText("Run a part again").closest("details")).not.toHaveTextContent(/playbook|summary/i);
    else expect(screen.queryByText("Run a part again")).toBeNull();
  });

  it("names the second reading after what it reads", async () => {
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck({ gap: "incomplete", unchecked: "no_documents" }));
    show(page(file("in_review", 2)));
    await screen.findByText("Run a part again");
    expect(screen.getByRole("button", { name: "Check what was found outside again (paid)", hidden: true })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Check the documents/, hidden: true })).toBeNull();
  });

  it("once all is done stands in the closed part, one part at a time", async () => {
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck());
    show(page(file("in_review", 2)));
    expect(await screen.findByText("2 findings. They change nothing by themselves.")).toBeVisible();
    expect(screen.getAllByRole("link", { name: /Triage|Overview/ }).map((a) => a.textContent)).toEqual(["See it in Triage", "Read it on the Overview"]);
    const part = screen.getByText("Run a part again").closest("details")!;
    expect(part).not.toHaveAttribute("open");
    const buttons = within(part).getAllByRole("button", { hidden: true });
    expect(buttons.map((b) => b.textContent!.trim())).toEqual(["Run the casualty agent again (paid)", "Check the documents again (paid)", "Write the summary again (paid)"]);
    expect(screen.queryByText(/^Optional/)).toBeNull();
    fireEvent.click(within(part).getByText("Run a part again"));
    for (const button of buttons) expect(button).toHaveAccessibleDescription(/An agent: a limit of \$3\.00.*summary/);
    click(buttons[1]!, 0);
    await waitFor(() => expect(api.startAiCheck).toHaveBeenCalledExactlyOnceWith("s1", ["playbook"], "c1", true));
  });
});

describe("below the score", () => {
  it.each([["triaged", "The AI check has not run yet."], ["in_review", "The AI check has not run yet."], ["declined", "The AI check was not run."]])(
    "says of a file that is %s and was never checked: %s", async (stage, words) => {
      show(<BelowScore submission={file(stage)} score="50" />);
      expect(await screen.findByText(words)).toBeVisible();
    });
});

describe("what cannot be read", () => {
  it("is left to the row on the Overview of a file in review", async () => {
    vi.mocked(api.aiCheck).mockRejectedValue(new ApiError(500, "The workbench failed."));
    show(<><BelowScore submission={file()} score="50" overview /><AiCheckRow submission={file()} can={() => true} onChanged={vi.fn()} /></>);
    expect(await screen.findAllByText(/Could not load the AI check/)).toHaveLength(1);
  });

  it("is said below the score only once it has failed", async () => {
    vi.mocked(api.aiCheck).mockRejectedValue(new ApiError(500, "The workbench failed."));
    show(<><ScoreLabel file="s1" /><BelowScore submission={file()} score="50" /></>);
    expect(screen.queryByText(/Could not/)).toBeNull();
    expect(await screen.findByText("Could not load the AI check.")).toBeVisible();
    // Which of the two the score is, nobody knows then.
    expect(screen.queryByText(/Preliminary|Recalculated/)).toBeNull();
  });
});

describe("a check that ends while the file is open", () => {
  const watched = (shown: string, version = 1) => (
    <>
      <AiCheckWatch submission={file("in_review", version)} shown={shown} />
      <ScoreLabel file="s1" /> <BelowScore submission={file()} score="50" />
      <WhatChanged file="s1" page={shown} />
    </>
  );
  async function end(shown: string, now: AiCheck = doneCheck()) {
    vi.mocked(api.aiCheck).mockResolvedValueOnce(RUNNING).mockResolvedValue(now);
    const again = show(watched(shown));
    expect(await screen.findByRole("status")).toHaveTextContent("The AI check is running.");
    await act(() => vi.advanceTimersByTimeAsync(3_100));
    return again;
  }

  const previous = { file: "s1", at: "agent/check", check: "c1", time: 5, did: ["The earlier check ended."], followed: [], seen: {}, marks: {}, version: 2 };
  const first = doneCheck({ gap: "incomplete", parts: [part("casualty", "failed"), part("playbook", "done"), part("summary", "done")] });
  const second = { ...RUNNING, id: "c2", version: 3 };
  it.each([
    ["only what failed", first, "Run the AI check again (paid)"],
    ["one part again", doneCheck(), "Run the casualty agent again (paid)"],
  ] as const)("clears the previous check on both pages once the click starts %s", async (_what, before, name) => {
    lastChange.set(previous);
    vi.mocked(api.aiCheck).mockResolvedValue(before);
    const s = file("in_review", 2);
    const view = (topic: string) => <>
      <AiCheckWatch submission={s} shown={topic} />
      {topic === "agent" ? page(s) : <WhatChanged file="s1" page={topic} />}
    </>;
    const again = show(view("agent"));
    const button = await screen.findByRole("button", { name, hidden: true });
    if (!before.gap) fireEvent.click(screen.getByText("Run a part again"));
    let answer!: (c: AiCheck) => void;
    vi.mocked(api.startAiCheck).mockReturnValue(new Promise(resolve => { answer = resolve; }));
    await settled();
    button.focus();
    click(button);
    expect(changes()).toEqual(previous.did);
    // Meanwhile its row has come into the window.
    act(() => lastChange.add(lastChange.get()!, { line: "read" }));
    await act(async () => answer(second));
    await screen.findByText("Running. You can go on working here or leave this file. The check goes on.");
    expect(screen.getByRole("heading", { name: "AI check" })).toHaveFocus();
    expect(changes()).toEqual([]);
    again(view("overview"));
    expect(changes()).toEqual([]);
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck({ id: "c2", version: 4 }));
    await act(() => vi.advanceTimersByTimeAsync(3_100));
    expect(changes()).toEqual([expect.stringContaining("The AI check is done.")]);
  });

  it.each([
    ["a refusal", new ApiError(409, "The review ended")],
    ["a lost answer with no new check", new TypeError("Failed to fetch")],
  ] as const)("keeps the previous check after %s", async (_what, failure) => {
    lastChange.set(previous);
    vi.mocked(api.aiCheck).mockResolvedValue(first);
    vi.mocked(api.startAiCheck).mockRejectedValue(failure);
    show(page(file("in_review", 2)));
    click(await screen.findByRole("button", { name: "Run the AI check again (paid)" }), 0);
    await act(() => vi.advanceTimersByTimeAsync(3_100));
    await screen.findByRole("alert");
    expect(changes()).toEqual(previous.did);
  });

  it("leaves a row in place when another window starts the next check", async () => {
    lastChange.set(previous);
    vi.mocked(api.aiCheck).mockResolvedValue(first);
    show(watched("overview", 2));
    await screen.findByText("Preliminary");
    act(() => client.setQueryData(["ai-check", "s1"], second));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("The AI check is running."));
    expect(changes()).toEqual(previous.did);
  });

  it.each([
    ["the refusal names a colleague’s start", new ApiError(409, "The check is running"), true],
    ["the answer was lost but the new check is running", new TypeError("Failed to fetch"), false],
  ] as const)("when %s", async (_what, answer, keep) => {
    lastChange.set(previous);
    vi.mocked(api.aiCheck).mockResolvedValueOnce(first).mockResolvedValue(second);
    vi.mocked(api.startAiCheck).mockRejectedValue(answer);
    show(page(file("in_review", 2)));
    click(await screen.findByRole("button", { name: "Run the AI check again (paid)" }), 0);
    await screen.findByText("Running. You can go on working here or leave this file. The check goes on.");
    await waitFor(() => expect(screen.queryByText("Starting")).toBeNull());
    expect(changes()).toEqual(keep ? previous.did : []);
  });

  it("leaves the result of an unrelated click in place while a new check runs", async () => {
    const other = { ...previous, at: "findings/wait", check: undefined, did: ["The wait has ended."] };
    lastChange.set(other);
    vi.mocked(api.aiCheck).mockResolvedValue(first);
    vi.mocked(api.startAiCheck).mockResolvedValue(second);
    show(page(file("in_review", 2)));
    click(await screen.findByRole("button", { name: "Run the AI check again (paid)" }), 0);
    await screen.findByText("Running. You can go on working here or leave this file. The check goes on.");
    expect(lastChange.get()).toBe(other);
  });


  it.each(["ready_for_rating", "declined", "withdrawn"])("leaves the decision in place when the check ends after the file was %s", async stage => {
    vi.mocked(api.aiCheck).mockResolvedValueOnce(RUNNING).mockResolvedValue(doneCheck({ gap: "incomplete", parts: [part("casualty", "failed")] }));
    show(watched("triage"));
    expect(await screen.findByRole("status")).toHaveTextContent("The AI check is running.");
    const decision = { file: "s1", at: "handoff", time: 7, did: ["The review ended."], followed: [], seen: {}, marks: {}, version: 2 };
    act(() => lastChange.set(decision));
    await client.fetchQuery({ queryKey: ["submission", "s1"], queryFn: async () => file(stage, 2) });
    await act(() => vi.advanceTimersByTimeAsync(3_100));
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    expect(lastChange.get()).toEqual(decision);
    expect(document.getElementById("next-bar")).toBeEmptyDOMElement();
  });

  it("says on the Overview what it changed, and asks no more", async () => {
    await end("overview");
    expect(changes()).toEqual(["The AI check is done. Score: ~~50~~ **35**, ~~Preliminary~~ **Recalculated**, because 1 red flag counted. New: **a summary and 2 findings.**"]);
    expect(screen.queryByRole("link", { name: "See what changed" })).toBeNull();
    const asked = vi.mocked(api.aiCheck).mock.calls.length;
    await act(() => vi.advanceTimersByTimeAsync(30_000));
    expect(api.aiCheck).toHaveBeenCalledTimes(asked);
  });

  it("moves nothing on another page: the bar says it once, until it is closed or the Overview was open", async () => {
    const again = await end("triage");
    expect(changes()).toEqual([]);
    const bar = within(document.getElementById("next-bar")!);
    expect(bar.getByText("The AI check is done. Score 50, now 35.")).toBeVisible();
    expect(bar.getByRole("link", { name: "See what changed" })).toHaveAttribute("href", "/submissions/s1?topic=overview");
    again(watched("overview", 2));
    again(watched("triage", 2));
    expect(bar.queryByText(/The AI check is done/)).toBeNull();
    // What the click before it changed does not come back either.
    expect(changes()).toEqual([]);
  });

  it("says it on its own page too, in its own place, and does not cover what another click changed", async () => {
    await end("agent", doneCheck());
    cleanup();
    show(<><AiCheckWatch submission={file("in_review", 2)} shown="agent" />{page(file("in_review", 2))}</>);
    await screen.findByRole("heading", { name: "AI check" });
    expect(changes()).toEqual([expect.stringMatching(/^The AI check is done\. Score: ~~50~~ \*\*35\*\*/)]);
    cleanup();
    act(() => lastChange.set({ file: "s1", at: "findings/wait", time: 5, did: ["The wait has ended."], followed: [], seen: {}, marks: {}, version: 2 }));
    show(watched("triage", 2));
    expect(changes()).toEqual(["The wait has ended."]);
  });

  it("closes", async () => {
    await end("triage");
    click(screen.getByRole("button", { name: "Close" }));
    expect(document.getElementById("next-bar")).toBeEmptyDOMElement();
  });

  it("claims nothing for a check that had ended before the file was opened, however often it is read", async () => {
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck());
    show(watched("overview", 2));
    expect(await screen.findByText("Recalculated")).toBeVisible();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    expect(api.aiCheck).toHaveBeenCalledTimes(1);
    await act(() => client.refetchQueries({ queryKey: ["ai-check", "s1"] }));
    expect(api.aiCheck).toHaveBeenCalledTimes(2);
    expect(changes()).toEqual([]);
  });

  it("claims nothing while it still runs, and says of another one that ended unseen what that brought", async () => {
    const further = { ...RUNNING, parts: [part("casualty", "done"), part("playbook", "working"), part("summary", "waiting")] };
    vi.mocked(api.aiCheck).mockResolvedValueOnce(RUNNING).mockResolvedValueOnce(further).mockResolvedValue(doneCheck({ id: "c2" }));
    show(watched("triage"));
    expect(await screen.findByRole("status")).toHaveTextContent("The AI check is running.");
    await act(() => vi.advanceTimersByTimeAsync(3_100));
    expect(api.aiCheck).toHaveBeenCalledTimes(2);
    expect(document.getElementById("next-bar")).toBeEmptyDOMElement();
    await act(() => vi.advanceTimersByTimeAsync(3_100));
    expect(document.getElementById("next-bar")).toHaveTextContent("The AI check is done. Score 50, now 35.");
  });

  it.each(["overview", "agent"])("puts no bar on the page %s, which says it itself", async (shown) => {
    await end(shown);
    expect(document.getElementById("next-bar")).toBeEmptyDOMElement();
  });

  it("reads the file again when the check has raised its version, and the check when the file has", async () => {
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck());
    const again = show(watched("overview", 1));
    client.setQueryData(["triage", "s1"], {});
    client.setQueryData(["triage", "s2"], {});
    const old = (key: string, id: string) => client.getQueryState([key, id])?.isInvalidated;
    await waitFor(() => expect(old("triage", "s1")).toBe(true));
    expect([old("triage", "s2"), old("ai-check", "s1")]).toEqual([false, false]);
    expect(api.aiCheck).toHaveBeenCalledTimes(1);
    again(watched("overview", 3));
    await waitFor(() => expect(api.aiCheck).toHaveBeenCalledTimes(2));
  });
});

describe("the row in “Continue review”", () => {
  const row = (may = true) => <AiCheckRow submission={file()} can={() => may} onChanged={vi.fn()} />;
  it.each([
    ["only rules on the record", [{ counted: true, spotted: [] }, { counted: false, spotted: [{ counts: true }] }], "score"],
    ["both sources", [{ counted: true, spotted: [] }, { counted: true, spotted: [{ counts: true }] }], "playbook-flags"],
  ] as const)("both links go to the counted flags for %s", async (_what, passages, target) => {
    vi.mocked(api.triage).mockResolvedValue({ structure: 2, flags: { passages }, score: { state: "scored", value: "35.00" } } as unknown as Triage);
    vi.mocked(api.aiCheck).mockResolvedValue(doneCheck());
    show(<>{row()}{page()}</>);
    for (const name of ["The flag in Triage", "See it in Triage"]) {
      await waitFor(() => expect(screen.getByRole("link", { name })).toHaveAttribute("href", "/submissions/s1?topic=triage#" + target));
    }
  });

  it.each([
    ["not run", aiCheck(), true, ["See what it does and costs"]],
    ["not run, for who may not", aiCheck(), false, []],
    ["AI off", aiCheck({ ai_on: false }), true, []],
    ["not run, a flag from before there was one check", aiCheck({ red: 1, parts: [part("casualty"), part("playbook", "done")] }), true, ["See what it does and costs", "The flag in Triage"]],
    ["running", RUNNING, true, ["See the progress"]],
    ["running a second time", doneCheck({ running: true }), true, ["See the progress"]],
    ["done", doneCheck(), true, ["What the agents found", "The flag in Triage"]],
    ["done, two flags, for who may not", doneCheck({ green: 1 }), false, ["What the agents found", "The flags in Triage"]],
    ["left behind", doneCheck({ gap: "documents", red: 0, parts: [part("casualty"), part("playbook")] }), true, ["See what it does and costs"]],
    ["not run, and nothing of it can be", aiCheck({ parts: [part("casualty", "unavailable", { reason: "x" }), part("playbook", "done")] }), true, []],
    ["done but for an agent that never ran", doneCheck({ gap: "incomplete", red: 0, parts: [part("casualty", "unavailable", { reason: "x" }), part("playbook", "done")] }), true, []],
    ["done but for one agent of two", doneCheck({ gap: "incomplete", red: 0, parts: [part("casualty", "unavailable", { reason: "x" }), part("property", "done")] }), true, ["What the agents found"]],
    ["left behind, and the agent cannot run now", doneCheck({ gap: "documents", red: 0, parts: [part("casualty", "unavailable", { reason: "x" })] }), true, ["What the agents found"]],
  ])("%s: leads on, and never with a button", async (_state, check, may, links) => {
    vi.mocked(api.aiCheck).mockResolvedValue(check);
    show(row(may));
    await waitFor(() => expect(screen.queryByText(/^Loading/)).toBeNull());
    expect(screen.queryAllByRole("link").map((l) => l.textContent)).toEqual(links);
    expect(screen.queryByRole("button")).toBeNull();
  });

  it.each([
    ["a score", { structure: 2, score: { state: "scored", value: "50.00" } }, "Not available here: AI is off. The score of 50 stays preliminary. That does not hold up the review."],
    ["a score of the earlier rules", { structure: 1, score: { state: "scored", value: "70.00" } }, "Not available here: AI is off. That does not hold up the review."],
    ["no score at all", { structure: 2, score: null }, "Not available here: AI is off. That does not hold up the review."],
  ])("with AI off says what that leaves: %s", async (_state, triage, words) => {
    vi.mocked(api.aiCheck).mockResolvedValue(aiCheck({ ai_on: false }));
    vi.mocked(api.triage).mockResolvedValue({ missing: [], ...triage } as unknown as Triage);
    show(row());
    expect(await screen.findByText(words)).toBeVisible();
  });

  it.each([
    ["needs_information", "Optional, costs money. Not run yet. More information is missing, so there is no score. The AI check can look for evidence, but it enters no value."],
    ["decline_suggested", "Optional, costs money. Not run yet. It can look for evidence, but it does not change the guide’s suggestion to decline."],
  ])("says what a file without a score needs: %s", async (state, words) => {
    vi.mocked(api.triage).mockResolvedValue({ structure: 2, score: { state, value: null }, missing: [] } as unknown as Triage);
    show(row());
    expect(await screen.findByText(words)).toBeVisible();
  });

  it("says that it could not be read, and reads it again", async () => {
    vi.mocked(api.aiCheck).mockRejectedValueOnce(new ApiError(500, "The workbench failed."));
    show(row());
    expect(await screen.findByText(/Could not load the AI check/)).toBeVisible();
    click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/^Optional, costs money/)).toBeVisible();
  });

  it("names what is missing where there is no score", async () => {
    vi.mocked(api.triage).mockResolvedValue({ structure: 2, score: { state: "needs_information", value: null }, missing: [{ field: "industry_type", label: "Industry type", rules: 1, blocks_decline: true }] } as unknown as Triage);
    show(row());
    expect(await screen.findByText(/Industry type is missing, so there is no score/)).toBeVisible();
  });
});

it("reports a refused start without taking the keyboard from the next field", async () => {
  show(<>{page()}<input aria-label="A note" /></>);
  let refuse!: (error: unknown) => void;
  vi.mocked(api.startAiCheck).mockReturnValue(new Promise((_, reject) => { refuse = reject; }));
  click(await screen.findByRole("button", PAID), 0);
  const note = screen.getByLabelText("A note");
  act(() => note.focus());
  await act(async () => refuse(new ApiError(409, "The review has ended")));
  expect(await screen.findByRole("alert")).toHaveTextContent("Nothing was started.");
  expect(note).toHaveFocus();
});

it("announces a check that ended before the answer came back once across the file", async () => {
  const changed = vi.spyOn(lastChange, "set");
  vi.mocked(api.startAiCheck).mockRejectedValue(new TypeError("No answer"));
  show(<><AiCheckWatch submission={file()} shown="agent" />{page()}</>);
  const button = await screen.findByRole("button", PAID);
  vi.mocked(api.aiCheck).mockResolvedValue(doneCheck());
  click(button, 0);
  await waitFor(() => expect(changes()).toHaveLength(1));
  await settled();
  expect(changed.mock.calls.filter(([change]) => change?.at === "agent/check")).toHaveLength(1);
});

it.each(["casualty", "property"] as const)("offers the waiting %s result only as a paid repeat", async (agent) => {
  const off = { reason: "not available here" };
  vi.mocked(api.aiCheck).mockResolvedValue(doneCheck({
    gap: "incomplete", red: 0, parts: [part(agent, "review"), part("playbook", "unavailable", off), part("summary", "unavailable", off)],
  }));
  show(page(file("in_review", 2)));
  const fold = (await screen.findByText("Run a part again")).closest("details")!;
  expect(fold).not.toHaveAttribute("open");
  expect(screen.getByText("Done. What it found waits below for somebody to accept it.")).toBeVisible();
  expect(screen.queryByRole("button", { name: /Run the AI check/, hidden: true })).toBeNull();
  expect(within(fold).getAllByRole("listitem", { hidden: true }).map(li => li.textContent)).toEqual([
    "An agent: a limit of $3.00. The last step of the run can go over it.",
  ]);
  click(within(fold).getByRole("button", { name: `Run the ${agent} agent again (paid)`, hidden: true }), 0);
  await waitFor(() => expect(api.startAiCheck).toHaveBeenCalledExactlyOnceWith("s1", [agent], "c1", true));
});

it("names what may follow a waiting result run again", async () => {
  vi.mocked(api.aiCheck).mockResolvedValue(doneCheck({
    gap: "incomplete", parts: [part("casualty", "review"), part("playbook", "done"), part("summary", "done")],
  }));
  show(page(file("in_review", 2)));
  const fold = (await screen.findByText("Run a part again")).closest("details")!;
  expect(within(fold).getAllByRole("listitem", { hidden: true })[0]).toHaveTextContent(
    "An agent: a limit of $3.00. The last step of the run can go over it. The playbook check can run again too if the agent finds something new, and the summary is written again if what it is based on has changed by then: usually less than $1 together, without a limit.",
  );
});

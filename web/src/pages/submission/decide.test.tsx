import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { openFile, session, type SubmissionDetail } from "@/lib/api";
import { lastChange } from "@/lib/what-changed";

import { useDecision } from "./decide";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { id: "priya", name: "Priya Venkataraman", organisation: { id: "o1" } } }) }));

const NO_ANSWER = new TypeError("Failed to fetch");
const file = (stage: string, version = 7) => ({ id: "s1", stage, version, ...(stage === "triaged" && { stage_label: "Triaged" }) }) as SubmissionDetail;
const json = (body: unknown, status = 200) => () => Promise.resolve(new Response(JSON.stringify(body), { status }));
const lost = () => Promise.reject(NO_ANSWER);
const refused = json({ detail: "The score is being worked out again" }, 409);
const startedBy = (name: string, to_stage = "in_review") => json([
  { action: "submission.stage_changed", actor_name: name, actor_type: "user", occurred_at: "2026-12-29T15:00:00Z", details: { to_stage } },
]);

/** What the API answers, by the end of the path; and every request sent. */
let answers: Record<string, () => Promise<Response>>;
let sent: { method: string; path: string; version: string | null }[];
const posts = () => sent.filter((r) => r.method === "POST");

beforeEach(() => {
  sent = [];
  answers = {};
  lastChange.set(null);
  session.forgetFiles();
  session.set("test-token");
  window.history.pushState({}, "", "/submissions/s1?topic=triage");
  vi.stubGlobal("fetch", (input: string, init?: RequestInit) => {
    const path = input.replace("/api/submissions/", "");
    sent.push({ method: init?.method ?? "GET", path, version: new Headers(init?.headers).get("X-Submission-Version") });
    return answers[path]!();
  });
});
afterEach(() => vi.unstubAllGlobals());

function mount() {
  const onChanged = vi.fn();
  const onDecided = vi.fn();
  const client = new QueryClient();
  client.setQueryData(["submission", "s1"], file("triaged"));
  openFile.open("s1");
  openFile.saw("s1", 7);
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  const { result, rerender } = renderHook(
    ({ version }) => useDecision({ submission: file("triaged", version), can: () => true, onChanged, onDecided }),
    { wrapper, initialProps: { version: 7 } },
  );
  /** The page is drawn again from a newer version it read by itself. */
  const drawn = (version: number) => {
    openFile.saw("s1", version);
    rerender({ version });
  };
  const run = async (what: Parameters<typeof result.current.mutate>[0]["what"]) => {
    act(() => result.current.mutate({ what, words: "Outside appetite" }));
    await waitFor(() => expect(result.current.isPending).toBe(false));
    return result.current;
  };
  /** Two clicks before the page is drawn again. */
  const twice = async (what: Parameters<typeof run>[0]) => {
    act(() => {
      result.current.mutate({ what });
      result.current.mutate({ what });
    });
    await waitFor(() => expect(result.current.isError).toBe(true));
  };
  return { run, twice, drawn, onChanged, onDecided, client };
}

const PATH = { start: "s1/triage/move-to-review", send_on: "s1/triage/send-on", decline: "s1/triage/decline", withdraw: "s1/withdraw", hand_off: "s1/hand-off" };

it.each([
  ["start", "in_review"], ["send_on", "in_review"], ["decline", "declined"],
  ["withdraw", "withdrawn"], ["hand_off", "ready_for_rating"],
] as const)("recovers %s from the stage entry ahead of any hand-off entry", async (what, stage) => {
  const person = { actor_type: "user", actor_name: "Priya Venkataraman" };
  const events = [{ ...person, action: "submission.stage_changed", details: { to_stage: stage } }];
  answers = {
    [PATH[what]]: lost,
    s1: json({ ...file(stage, 8), stage_label: stage }),
    "s1/activity": json(what === "hand_off" ? [...events, { ...person, action: "handoff.handed_off" }] : events),
  };
  const { run } = mount();
  await run(what);
  expect(lastChange.get()?.did[0]).toMatch(/^You /);
});

describe("the start of the review", () => {
  it("leads on after the answer", async () => {
    answers = { [PATH.start]: json(file("in_review", 8)) };
    const { run, onChanged, onDecided } = mount();
    expect((await run("start")).error).toBeNull();
    expect(onChanged).toHaveBeenCalledWith(file("in_review", 8));
    expect(onDecided).toHaveBeenCalledExactlyOnceWith({ started: true, already: false });
  });

  it.each([
    ["still to work, refused", refused, json(file("triaged")), "Review was not started. The score is being worked out again."],
    ["still to work, no answer", lost, json(file("triaged")), "Review was not started. The workbench did not answer."],
    ["still to work, an answer without words", () => Promise.resolve(new Response("<html>", { status: 502, statusText: "Bad Gateway" })), json(file("triaged")),
      "Review was not started. The workbench did not answer."],
    ["still to work, changed by a colleague", lost, json(file("triaged", 9)),
      "Review was not started. This file has changed since you opened it. It has been reloaded: check it and try again."],
    ["declined meanwhile", refused, json(file("declined", 8)), "Review was not started. This file was declined meanwhile."],
    ["withdrawn meanwhile", refused, json(file("withdrawn", 8)), "Review was not started. This file was withdrawn meanwhile."],
    ["not to be read either", lost, lost,
      "Could not confirm that the review started. The workbench did not answer. You can try again: a review starts only once."],
  ])("says it once, and stays: %s", async (_state, answer, again, words) => {
    answers = { [PATH.start]: answer, s1: again };
    const { run, onDecided } = mount();
    expect((await run("start")).error?.message).toBe(words);
    expect(onDecided).not.toHaveBeenCalled();
    expect(posts()).toHaveLength(1);
    expect(lastChange.get()).toBeNull();
  });

  it.each([
    ["started by this person, the answer lost", "in_review", "Priya Venkataraman", false],
    ["started by somebody else", "in_review", "Halima Osei", true],
    ["started, and nobody can say by whom", "in_review", "", false],
    ["handed off already", "ready_for_rating", "Halima Osei", false],
    ["bound already", "bound", "Halima Osei", false],
  ])("goes on where the file is: %s", async (_state, stage, by, already) => {
    answers = { [PATH.start]: lost, s1: json(file(stage, 8)), "s1/activity": by ? startedBy(by) : lost };
    const { run, onDecided } = mount();
    expect((await run("start")).error).toBeNull();
    expect(onDecided).toHaveBeenCalledExactlyOnceWith({ started: true, already });
    expect(posts()).toHaveLength(1);
    // Only a decision of this person's is said as theirs.
    expect(!!lastChange.get()).toBe(by === "Priya Venkataraman");
  });

  it("goes out once for a double click, and again only for a click after the answer", async () => {
    answers = { [PATH.start]: refused, s1: json(file("triaged")) };
    const { run, twice } = mount();
    await twice("start");
    expect(posts()).toHaveLength(1);
    await run("start");
    expect(posts()).toHaveLength(2);
  });

  it("moves nobody who has gone elsewhere, and still takes the answer", async () => {
    let answer!: () => void;
    answers = { [PATH.start]: () => new Promise((resolve) => { answer = () => resolve(new Response(JSON.stringify(file("in_review", 8)))); }) };
    const { run, onChanged, onDecided } = mount();
    const running = run("start");
    await waitFor(() => expect(posts()).toHaveLength(1));
    window.history.pushState({}, "", "/submissions/s1?topic=coverages");
    await act(async () => answer());
    await running;
    expect(onChanged).toHaveBeenCalledWith(file("in_review", 8));
    expect(onDecided).not.toHaveBeenCalled();
  });
});

describe("every other decision", () => {
  it.each([
    ["send_on", "Not sent on.", "sent on", "in_review"],
    ["decline", "Not declined.", "declined", "declined"],
    ["withdraw", "Not withdrawn.", "withdrawn", "withdrawn"],
    ["hand_off", "Not handed off.", "handed off", "ready_for_rating"],
  ] as const)("%s: refused, unsure, and never taken twice", async (what, not, done, stage) => {
    answers = { [PATH[what]]: refused, s1: json(file("triaged")), "s1/activity": startedBy("Priya Venkataraman") };
    const { run, onChanged } = mount();
    expect((await run(what)).error?.message).toBe(`${not} The score is being worked out again.`);

    // It went through, the answer was lost and the file cannot be read: nobody knows yet.
    answers[PATH[what]] = lost;
    answers.s1 = lost;
    expect((await run(what)).error?.message).toBe(
      `Could not confirm that the file was ${done}. The workbench did not answer. You can try again.`,
    );
    // The second try goes out on the version the person decided on, so the API refuses it, and
    // the file read again says it is done.
    answers[PATH[what]] = json({ detail: "changed", code: "file_changed", submission_id: "s1" }, 409);
    answers.s1 = json(file(stage, 8));
    expect((await run(what)).error).toBeNull();
    expect(onChanged).toHaveBeenLastCalledWith(file(stage, 8));
    expect(posts().map((r) => r.version)).toEqual(["7", "7", "7"]);
  });

  it.each([
    ["this person", startedBy("Priya Venkataraman", "declined"), true],
    ["a colleague", startedBy("Halima Osei", "declined"), false],
    ["nobody knows whom", lost, false],
  ])("a file declined by %s when the answer was lost is said only as one's own", async (_who, activity, own) => {
    answers = { [PATH.decline]: lost, s1: json(file("declined", 8)), "s1/activity": activity };
    const { run } = mount();
    expect((await run("decline")).error).toBeNull();
    expect(!!lastChange.get()).toBe(own);
  });

  it.each([[2, " Warnings: ~~2~~ **0**, kept in Activity."], [0, ""]])("a hand-off says that it settled %i warnings", async (n, words) => {
    answers = { [PATH.hand_off]: json({ ...file("ready_for_rating", 8), stage_label: "Ready for rating" }) };
    const { run, client } = mount();
    const open = { stays: "clearance" };
    client.setQueryData(["handoff", "s1"], { ran_at: null, warnings: [open, ...Array.from({ length: n }, () => ({ stays: null }))] });
    await run("hand_off");
    expect(lastChange.get()!.did.map((w) => (typeof w === "string" ? w : `~~${w.was}~~ **${w.now}**`)).join(""))
      .toBe(`You handed the file off. Stage: ~~Triaged~~ **Ready for rating**.${words} In the work queue it is now under Ready for rating.`);
  });

  it.each([
    [1, " The open item stays listed in Findings."],
    [0, ""],
  ])("a hand-off leaves out the values of a later paper, which it settles: %i other open", async (others, words) => {
    answers = { [PATH.hand_off]: json({ ...file("ready_for_rating", 8), stage_label: "Ready for rating" }) };
    const { run, client } = mount();
    const missing = ["contradicted_value", "contradicted_value", ...Array.from({ length: others }, () => "proposed_value")].map((kind) => ({ kind }));
    client.setQueryData(["findings", "s1"], { needs_attention: missing.length, missing });
    await run("hand_off");
    expect(lastChange.get()!.did.map((w) => (typeof w === "string" ? w : `~~${w.was}~~ **${w.now}**`)).join(""))
      .toBe(`You handed the file off. Stage: ~~Triaged~~ **Ready for rating**.${words} In the work queue it is now under Ready for rating.`);
  });

  it.each([
    ["send_on", "in_review", "In review", "overview", "You sent the file on to review without payroll. Stage: ~~Triaged~~ **In review**. In the work queue it is now under In review."],
    ["withdraw", "withdrawn", "Withdrawn", "triage/decisions", "You withdrew this file. Stage: ~~Triaged~~ **Withdrawn**. In the work queue it is now under Closed, in “History and all files”."],
    ["hand_off", "ready_for_rating", "Ready for rating", "overview", "You handed the file off. Stage: ~~Triaged~~ **Ready for rating**. The 3 open items stay listed in Findings. In the work queue it is now under Ready for rating."],
  ] as const)("%s says what it changed, where the person is after it", async (what, stage, label, at, words) => {
    answers = { [PATH[what]]: json({ ...file(stage, 8), stage_label: label }) };
    const { run, client } = mount();
    client.setQueryData(["triage", "s1"], { missing: [{ label: "Payroll", blocks_decline: true }], lines: [] });
    client.setQueryData(["findings", "s1"], { needs_attention: 3 });
    await run(what);
    const { did, at: place, marks } = lastChange.get()!;
    expect(did.map((w) => (typeof w === "string" ? w : `~~${w.was}~~ **${w.now}**`)).join("")).toBe(words);
    expect(place).toBe(at);
    expect(marks.stage).toEqual({ was: "Triaged", now: label });
  });

  it.each([
    ["start", "in_review", 3, "You started the review. Stage: ", ["stage", "topic:endorsements"]],
    ["send_on", "in_review", 3, "You sent the file on to review. Stage: ", ["stage", "topic:endorsements"]],
    ["decline", "declined", 3, "You declined this file. Stage: ", ["stage"]],
    ["hand_off", "ready_for_rating", 1, "You handed the file off. Stage: ~~Triaged~~ **Ready**. The open item stays listed in Findings.", ["stage", "topic:outcomes"]],
    ["hand_off", "ready_for_rating", 0, "You handed the file off. Stage: ~~Triaged~~ **Ready**. In the work queue", ["stage", "topic:outcomes"]],
  ] as const)("%s to %s with %i open marks the topic it opens, and names open items only at the hand-off", async (what, stage, open, words, marked) => {
    answers = { [PATH[what]]: json({ ...file(stage, 8), stage_label: "Ready" }) };
    const { run, client } = mount();
    client.setQueryData(["findings", "s1"], { needs_attention: open });
    await run(what);
    const { did, marks, at, started } = lastChange.get()!;
    const said = did.map((w) => (typeof w === "string" ? w : `~~${w.was}~~ **${w.now}**`)).join("");
    expect(said.startsWith(words)).toBe(true);
    expect(said.includes("listed in Findings")).toBe(what === "hand_off" && open > 0);
    expect(Object.keys(marks)).toEqual(marked);
    expect(at).toBe(what === "decline" ? "triage/decisions" : "overview");
    expect(!!started).toBe(stage === "in_review");
  });

  it.each([
    ["refused", refused, json(file("triaged"))],
    ["found done by a colleague", lost, json(file("declined", 8))],
    ["met by a colleague's hand-off", refused, json(file("ready_for_rating", 8))],
  ])("%s, claims no change of this person's", async (_case, answer, now) => {
    answers = { [PATH.decline]: answer, s1: now, "s1/activity": startedBy("Halima Osei", "declined") };
    const { run } = mount();
    await run("decline");
    expect(lastChange.get()).toBeNull();
  });

  it("after a lost answer never decides on a colleague's version unseen", async () => {
    answers = { [PATH.decline]: lost, s1: lost };
    const { run } = mount();
    await run("decline");
    answers = { [PATH.decline]: json({ detail: "changed", code: "file_changed", submission_id: "s1" }, 409), s1: json(file("triaged", 9)) };
    const { error } = await run("decline");
    expect(error).toMatchObject({ message: `Not declined. ${"This file has changed since you opened it. It has been reloaded: check it and try again."}`, changed: true });
    expect(posts().map((r) => r.version)).toEqual(["7", "7"]);
  });

  it("after a lost answer says that a newer version has come by itself before deciding on it", async () => {
    answers = { [PATH.withdraw]: lost, s1: lost };
    const { run, drawn, onChanged } = mount();
    await run("withdraw");
    drawn(9);
    answers = { [PATH.withdraw]: json(file("withdrawn", 10)), s1: json(file("triaged", 9)) };
    expect((await run("withdraw")).error?.message).toMatch(/^Not withdrawn\. This file has changed since you opened it\./);
    expect(posts()).toHaveLength(1);
    expect(onChanged).toHaveBeenCalledExactlyOnceWith(file("triaged", 9));
    // Told, the person decides on what is on the screen now.
    expect((await run("withdraw")).error).toBeNull();
    expect(posts().map((r) => r.version)).toEqual(["7", "9"]);
  });
});

it("asks for the refusal to be said here, not by the shell too", async () => {
  const heard = vi.fn();
  const stop = openFile.onChanged(heard);
  answers = { [PATH.hand_off]: json({ detail: "changed", code: "file_changed", submission_id: "s1" }, 409), s1: json(file("in_review", 9)) };
  const { run } = mount();
  await run("hand_off");
  expect(posts().map((p) => p.path)).toEqual([PATH.hand_off]);
  expect(heard).toHaveBeenCalledExactlyOnceWith("s1", true);
  stop();
});

it("sends the version on the page even if a newer answer has arrived in the client", async () => {
  answers = { [PATH.start]: refused, s1: json(file("triaged", 9)) };
  const { run } = mount();
  openFile.saw("s1", 9);
  await run("start");
  expect(posts().map((r) => r.version)).toEqual(["7"]);
});

it.each([
  ["start", "in_review"], ["send_on", "in_review"], ["decline", "declined"], ["withdraw", "withdrawn"], ["hand_off", "ready_for_rating"],
] as const)("keeps nothing of a successful %s in the browser, and asks for no activity", async (what, stage) => {
  answers = { [PATH[what]]: json(file(stage)) };
  const before = { ...localStorage };
  await mount().run(what);
  expect(sent.map((r) => r.method)).toEqual(["POST"]);
  expect({ ...localStorage }).toEqual(before);
});

it("ignores a successful response showing a different stage", async () => {
  answers = { [PATH.hand_off]: json(file("bound", 9)) };
  await mount().run("hand_off");
  expect(lastChange.get()).toBeNull();
});

it("does not claim a change by the system even when the name matches", async () => {
  answers = { [PATH.hand_off]: lost, s1: json(file("ready_for_rating")), "s1/activity": json([
    { action: "submission.stage_changed", actor_type: "system", actor_name: "Priya Venkataraman", details: { to_stage: "ready_for_rating" } },
  ]) };
  await mount().run("hand_off");
  expect(lastChange.get()).toBeNull();
});

it("a start drops even a reading still under way before the save", async () => {
  answers = { [PATH.start]: json(file("in_review", 8)) };
  const { run, client } = mount();
  const keys = ["triage", "summary", "findings", "handoff"];
  for (const key of keys) {
    client.setQueryData([key, "s1"], { lines: [], missing: [] });
    void client.fetchQuery({ queryKey: [key, "s1"], queryFn: () => new Promise(() => {}), staleTime: 0 }).catch(() => {});
  }
  client.setQueryData(["findings", "s2"], { needs_attention: 3 });
  await run("start");
  expect(client.getQueryState(["findings", "s2"])?.isInvalidated).toBe(false);
  expect(client.getQueryState(["submission", "s1"])?.isInvalidated).toBe(false);
  for (const key of keys) {
    expect(client.getQueryState([key, "s1"])?.fetchStatus).toBe("idle");
    expect(client.getQueryState([key, "s1"])?.isInvalidated).toBe(true);
  }
});

it("a decline leaves the review readings alone", async () => {
  answers = { [PATH.decline]: json(file("declined", 8)) };
  const { run, client } = mount();
  client.setQueryData(["findings", "s1"], { needs_attention: 4 });
  await run("decline");
  expect(client.getQueryState(["findings", "s1"])?.isInvalidated).toBe(false);
});

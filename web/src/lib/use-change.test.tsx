import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, openFile, type ActivityEvent } from "@/lib/api";

import { follow, showChange, useChange } from "./use-change";
import { lastChange } from "./what-changed";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { id: "priya", name: "Priya Venkataraman" } }) }));

const score = (id: string, value: string) => ({ id, value, tier: "considered", state: "scored" });
const before = { score: score("a", "50"), earlier: [], lines: [] };
const after = { score: score("b", "35"), earlier: [score("a", "50")], lines: [] };
const entry = (action: string, actor_name = "Priya Venkataraman", actor_type = "user") => ({ action, actor_name, actor_type }) as ActivityEvent;

let client: QueryClient;
let close: () => void;
const send = vi.fn<() => Promise<string>>();
const read = vi.fn<() => Promise<string>>();
const done = vi.fn();
let shows: ((now: string) => boolean) | undefined;

function change(follows: boolean | "unscored" = false) {
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  return renderHook(() => useChange<void, string>("s1", {
    send, read, done, shows: shows ?? (() => true), entry: /^fact\.confirmed$/,
    saved: (answer) => ({ at: "triage/lines", did: [answer], follows }),
  }), { wrapper }).result;
}

beforeEach(() => {
  // As the app has it: what was read a moment ago counts as fresh.
  client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 15_000 } } });
  client.setQueryData(["triage", "s1"], before);
  client.setQueryData(["findings", "s1"], { needs_attention: 5 });
  close = openFile.open("s1");
  openFile.saw("s1", 7);
  send.mockResolvedValue("Saved.");
  read.mockResolvedValue("Saved.");
  vi.spyOn(api, "submission").mockResolvedValue({ version: 7 } as never);
  vi.spyOn(api, "activity").mockResolvedValue([]);
  vi.spyOn(api, "triage").mockResolvedValue(after as never);
  vi.spyOn(api, "findings").mockResolvedValue({ needs_attention: 4 } as never);
});
afterEach(() => { shows = undefined; close(); lastChange.set(null); vi.restoreAllMocks(); vi.clearAllMocks(); });

const lost = () => new TypeError("Failed to fetch");

describe("an action that shows what it changed", () => {
  it("shows nothing until the API has answered, then what the person did, then what followed", async () => {
    let answer!: (words: string) => void;
    send.mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    let triage!: (now: never) => void;
    vi.mocked(api.triage).mockReturnValue(new Promise((resolve) => { triage = resolve; }));
    const it = change(true);
    act(() => it.current.mutate());
    await waitFor(() => expect(it.current.isPending).toBe(true));
    expect(lastChange.get()).toBeNull();
    await act(async () => answer("Saved."));
    await waitFor(() => expect(lastChange.get()).toMatchObject({ file: "s1", at: "triage/lines", did: ["Saved."], followed: "waiting" }));
    expect(api.activity).not.toHaveBeenCalled();
    expect(lastChange.get()?.trigger).toBeUndefined();
    await act(async () => triage(after as never));
    await waitFor(() => expect(lastChange.get()?.marks).toEqual({ score: { was: "50", now: "35" }, open: { was: "5", now: "4" } }));
  });

  it("names an open item that came in with the click: a value or a document that is missing, not what was there", async () => {
    const item = (label: string) => ({ label });
    client.setQueryData(["findings", "s1"], { needs_attention: 3, missing: [item("SIC code"), item("Effective date")], documents: [item("Loss runs")] });
    vi.mocked(api.findings).mockResolvedValue({
      needs_attention: 4, missing: [item("SIC code"), item("No loss run for 2026")], documents: [item("Loss runs"), item("Schedule of vehicles")],
    } as never);
    const it = change(true);
    act(() => it.current.mutate());
    const fresh = ", two of them new: No loss run for 2026 and Schedule of vehicles";
    await waitFor(() => expect(lastChange.get()?.marks.open).toEqual({ was: "3", now: "4", fresh }));
    expect(lastChange.get()?.followed).toContain(`${fresh}.`);
  });

  it("remembers the button that started the save when focus moves", async () => {
    const button = document.body.appendChild(document.createElement("button"));
    const action = change();
    try {
      button.focus();
      act(() => action.current.mutate());
      button.blur();
      await waitFor(() => expect(lastChange.get()?.trigger?.deref()).toBe(button));
    } finally {
      button.remove();
    }
  });

  it("does not take a reading that was under way when it was saved for what followed", async () => {
    let old!: (then: never) => void;
    vi.mocked(api.triage).mockReturnValueOnce(new Promise((resolve) => { old = resolve; }));
    void client.fetchQuery({ queryKey: ["triage", "s1"], queryFn: () => api.triage("s1"), staleTime: 0 }).catch(() => undefined);
    const it = change(true);
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()).not.toBeNull());
    await act(async () => old(before as never));
    await waitFor(() => expect(lastChange.get()?.marks.score).toEqual({ was: "50", now: "35" }));
    expect(client.getQueryData(["triage", "s1"])).toEqual(after);
  });

  it.each([
    ["triage", "that the score does not follow", false],
    ["handoff", "of endorsements that were not read before", true],
  ] as const)("leaves a reading under way alone: %s, after an action %s", async (key, _why, follows) => {
    let answer!: (then: never) => void;
    vi.spyOn(api, key).mockReturnValueOnce(new Promise<never>((resolve) => { answer = resolve; }));
    void client.fetchQuery({ queryKey: [key, "s1"], queryFn: () => api[key]("s1") as Promise<unknown>, staleTime: 0 }).catch(() => undefined);
    const it = change(follows);
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()).not.toBeNull());
    await act(async () => answer(after as never));
    await waitFor(() => expect(client.getQueryData([key, "s1"])).toEqual(after));
  });

  it("claims nothing of what was known to be outdated at the click", async () => {
    // As after "It has been reloaded": the page shown is read again, the others when they are opened.
    await client.invalidateQueries({ queryKey: ["findings", "s1"] });
    const it = change(true);
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()?.marks).toEqual({ score: { was: "50", now: "35" } }));
    expect(lastChange.get()?.followed).not.toEqual(expect.arrayContaining([expect.stringContaining("Open items")]));
  });

  it.each([
    [[after.score], true],
    [[score("c", "20"), after.score], false],
  ])("a line the guide now suggests declining is this click's only if no other scoring lies between", async (scores, claimed) => {
    const line = (decline_suggested: boolean) => [{ line: "excess", decline_suggested }];
    client.setQueryData(["triage", "s1"], { ...before, lines: line(false) });
    vi.mocked(api.triage).mockResolvedValue({ score: scores[0], earlier: [...scores.slice(1), before.score], lines: line(true) } as never);
    const it = change(true);
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()?.marks.score).toBeDefined());
    expect(JSON.stringify(lastChange.get()?.followed).includes("suggests declining")).toBe(claimed);
  });

  it.each([
    ["this person's own entry is still the newest", [entry("triage.scored", "Triage", "system"), entry("fact.confirmed")], { score: { was: "50", now: "35" }, open: { was: "5", now: "4" } }],
    ["a colleague has changed the file since", [entry("fact.overridden", "Halima Osei"), entry("fact.confirmed")], {}],
  ])("read on demand, what followed is claimed only while %s", async (_when, events, marks) => {
    vi.mocked(api.triage).mockRejectedValueOnce(lost());
    vi.mocked(api.activity).mockResolvedValue(events);
    const it = change(true);
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()?.followed).toBe("failed"));
    await act(() => follow(client, lastChange.get()!, true));
    expect(lastChange.get()?.marks).toEqual(marks);
    if (!("score" in marks)) expect(lastChange.get()?.followed).toEqual([" The file has been changed again since."]);
  });

  it.each([[null, "done"], ["done", null]])("leaves out endorsements until both runs are known (%s, %s)", async (oldRun, newRun) => {
    const selected = { selection: { selected: true } };
    client.setQueryData(["handoff", "s1"], { ran_at: oldRun, lines: [{ selections: oldRun ? [selected] : [] }] });
    vi.spyOn(api, "handoff").mockResolvedValue({ ran_at: newRun, lines: [{ selections: newRun ? [selected] : [] }] } as never);
    const it = change(true);
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()?.followed).toContain(" Score: "));
    expect(api.handoff).toHaveBeenCalledTimes(1);
    expect(lastChange.get()?.marks.endorsements).toBeUndefined();
    expect(lastChange.get()?.followed).not.toContain(" Endorsements: ");
  });

  it("names the endorsements when their number moved, if they were read before", async () => {
    const chosen = (n: number) => ({ ran_at: "2026-12-29T15:00:00Z", lines: [{ selections: Array.from({ length: n }, () => ({ selection: { selected: true } })) }] }) as never;
    const handoff = vi.spyOn(api, "handoff").mockResolvedValue(chosen(7));
    const it = change(true);
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()?.followed).toContain(" Score: "));
    expect(handoff).not.toHaveBeenCalled();
    client.setQueryData(["handoff", "s1"], chosen(9));
    // One more reading of them was under way when this was saved.
    let old!: (then: never) => void;
    handoff.mockReturnValueOnce(new Promise((resolve) => { old = resolve; }));
    void client.fetchQuery({ queryKey: ["handoff", "s1"], queryFn: () => api.handoff("s1"), staleTime: 0 }).catch(() => undefined);
    act(() => it.current.mutate());
    await waitFor(() => expect(handoff).toHaveBeenCalledTimes(2));
    await act(async () => old(chosen(9)));
    await waitFor(() => expect(lastChange.get()?.followed).toEqual(expect.arrayContaining([" Endorsements: ", { was: "9", now: "7" }])));
  });

  it("marks nothing that is the same after it", () => {
    showChange(client, "s1", {}, { at: "review/all", did: ["Saved."], marks: { confirmed: { was: "1", now: "1" }, stage: { was: "Triaged", now: "In review" }, "topic:outcomes": { now: "" } } });
    expect(Object.keys(lastChange.get()!.marks)).toEqual(["stage", "topic:outcomes"]);
  });

  it("says that the score could not be worked out, and reads nothing for it", async () => {
    const it = change("unscored");
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()?.followed).toBe("unscored"));
    expect(api.triage).not.toHaveBeenCalled();
  });

  it.each(["same score", "no score", "no earlier reading", "failed read"])("keeps the warning and Refresh until a new score arrives: %s", async (reason) => {
    const noBefore = reason === "no earlier reading";
    if (noBefore) client.removeQueries({ queryKey: ["triage"] });
    const event = { ...entry("fact.confirmed"), occurred_at: "2026-12-29T15:00:00Z" };
    vi.mocked(api.activity).mockResolvedValue([entry("submission.follow_up_failed", "Listener", "system"), event]);
    if (reason === "failed read") vi.mocked(api.triage).mockRejectedValueOnce(lost());
    else vi.mocked(api.triage).mockResolvedValueOnce({ ...before, score: reason === "no score" ? null
      : { ...before.score, computed_at: "2026-12-29T14:59:00Z" } } as never);
    const it = change("unscored");
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()?.followed).toBe("unscored"));
    await act(() => follow(client, lastChange.get()!, true));
    expect(lastChange.get()?.followed).toBe("unscored");
    expect(lastChange.get()?.marks).toEqual({});
    vi.mocked(api.activity).mockResolvedValue([entry("triage.scored", "Triage", "system"), event]);
    vi.mocked(api.triage).mockResolvedValue({ ...after, score: { ...after.score, computed_at: noBefore ? "2026-12-29T15:00:02Z" : event.occurred_at } } as never);
    await act(() => follow(client, lastChange.get()!, true));
    expect(Array.isArray(lastChange.get()?.followed)).toBe(true);
    expect(lastChange.get()?.marks.score).toEqual(noBefore ? undefined : { was: "50", now: "35" });
  });

  it.each(["saved", "refused", "no reply"])("sends once for two clicks, then accepts a later click after %s", async (ending) => {
    if (ending === "refused") send.mockRejectedValueOnce(new ApiError(409, "Not now"));
    if (ending === "no reply") send.mockRejectedValueOnce(lost());
    const action = change();
    act(() => { action.current.mutate(); action.current.mutate(); });
    await waitFor(() => expect(action.current.isSuccess || action.current.isError).toBe(true));
    expect(send).toHaveBeenCalledTimes(1);
    expect(action.current.isSuccess).toBe(ending === "saved");
    act(() => action.current.mutate());
    await waitFor(() => expect(send).toHaveBeenCalledTimes(2));
    expect(lastChange.get()?.did).toEqual(["Saved."]);
  });

  it("locks only the page sending a change, even when the file is opened again", async () => {
    send.mockReturnValueOnce(new Promise(() => {}));
    const action = change();
    act(() => action.current.mutate());
    await waitFor(() => expect(action.current.isPending).toBe(true));
    close();
    close = openFile.open("s1");
    const next = change();
    act(() => { next.current.mutate(); next.current.mutate(); });
    await waitFor(() => expect(next.current.isSuccess).toBe(true));
    expect(send).toHaveBeenCalledTimes(2);
  });

  it("says when what followed could not be read; the change itself stands", async () => {
    vi.mocked(api.triage).mockRejectedValue(lost());
    const it = change(true);
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()).toMatchObject({ did: ["Saved."], followed: "failed", marks: {} }));
  });

  it("does not add what followed to a later change", async () => {
    let triage!: (now: never) => void;
    vi.mocked(api.triage).mockReturnValueOnce(new Promise((resolve) => { triage = resolve; }));
    const it = change(true);
    act(() => it.current.mutate());
    await waitFor(() => expect(lastChange.get()?.followed).toBe("waiting"));
    const later = { ...lastChange.get()!, time: 1, did: ["Another."], followed: [], marks: {} };
    act(() => lastChange.set(later));
    await act(async () => triage(after as never));
    expect(lastChange.get()).toEqual(later);
  });

  it("refused, changes nothing on the screen but the reason, and keeps the marks of the action before", async () => {
    const earlier = { file: "s1", at: "header", time: 1, did: ["Before."], followed: [], marks: {}, seen: {} };
    act(() => lastChange.set(earlier));
    send.mockRejectedValue(new ApiError(409, "The guide is being changed"));
    const it = change();
    act(() => it.current.mutate());
    await waitFor(() => expect(it.current.error?.message).toBe("Nothing changed. The guide is being changed."));
    expect(lastChange.get()).toBe(earlier);
    expect(done).not.toHaveBeenCalled();
    expect(api.submission).not.toHaveBeenCalled();
  });

  it("reads everything again when somebody else changed the file", async () => {
    const reload = vi.spyOn(client, "invalidateQueries");
    send.mockRejectedValue(new ApiError(409, "This file has changed since you opened it.", "file_changed"));
    const it = change();
    act(() => it.current.mutate());
    await waitFor(() => expect(it.current.error?.message).toBe("Nothing changed. This file has changed since you opened it."));
    expect(reload).toHaveBeenCalledWith();
  });

  describe("without an answer", () => {
    beforeEach(() => { send.mockRejectedValue(lost()); });

    it("but saved: the normal result, and it is not sent again", async () => {
      vi.mocked(api.submission).mockResolvedValue({ version: 8 } as never);
      // The scoring it led to is an entry of its own, above it.
      vi.mocked(api.activity).mockResolvedValue([entry("triage.scored", "Triage", "system"), entry("handoff.recommended", "Endorsements", "system"), entry("fact.confirmed")]);
      const it = change();
      act(() => it.current.mutate());
      await waitFor(() => expect(lastChange.get()?.did).toEqual(["Saved."]));
      expect(it.current.error).toBeNull();
      expect(done).toHaveBeenCalledTimes(1);
      expect(send).toHaveBeenCalledTimes(1);
    });

    it("and only this person's last action of the kind is in the list: what was read must show it too", async () => {
      vi.mocked(api.submission).mockResolvedValue({ version: 8 } as never);
      vi.mocked(api.activity).mockResolvedValue([entry("submission.document_added", "Mailbox", "system"), entry("fact.confirmed")]);
      shows = (now) => now === "Saved now.";
      const it = change();
      act(() => it.current.mutate());
      await waitFor(() => expect(it.current.error?.message).toMatch(/^Nothing changed\. This file has changed since you opened it/));
      expect(lastChange.get()).toBeNull();
      read.mockResolvedValue("Saved now.");
      act(() => it.current.mutate());
      await waitFor(() => expect(lastChange.get()?.did).toEqual(["Saved now."]));
    });

    it("and the scoring was the action itself: it is this person's newest", async () => {
      vi.mocked(api.submission).mockResolvedValue({ version: 8 } as never);
      vi.mocked(api.activity).mockResolvedValue([{ ...entry("triage.scored"), details: { trigger: "rescore" } }, entry("fact.confirmed", "Halima Osei")]);
      const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
      const it = renderHook(() => useChange<void, string>("s1", {
        send, read, shows: () => true, entry: /^triage\.scored$/, saved: () => ({ at: "triage/decisions", did: ["The file was scored again."] }),
      }), { wrapper }).result;
      act(() => it.current.mutate());
      await waitFor(() => expect(lastChange.get()?.did).toEqual(["The file was scored again."]));
    });

    it("accepts a refusal right up to the last client error", async () => {
      send.mockRejectedValue(new ApiError(499, "The request was cancelled"));
      const it = change();
      act(() => it.current.mutate());
      await waitFor(() => expect(it.current.error?.message).toBe("Nothing changed. The request was cancelled."));
      expect(api.submission).not.toHaveBeenCalled();
    });

    it("an error of the server is no refusal: whether it was saved is looked up", async () => {
      send.mockRejectedValue(new ApiError(500, "Internal Server Error"));
      const it = change();
      act(() => it.current.mutate());
      await waitFor(() => expect(it.current.error?.message).toBe("Nothing changed. The workbench did not answer."));
      expect(api.submission).toHaveBeenCalledTimes(1);
    });

    it("and the file moved on without a person: says so, and reads everything again", async () => {
      const reload = vi.spyOn(client, "invalidateQueries");
      vi.mocked(api.submission).mockResolvedValue({ version: 8 } as never);
      const it = change();
      act(() => it.current.mutate());
      await waitFor(() => expect(it.current.error?.message).toMatch(/^Nothing changed\. This file has changed since you opened it/));
      expect(reload).toHaveBeenCalledWith();
    });

    it("and not saved: says so, whatever this person did before", async () => {
      vi.mocked(api.activity).mockResolvedValue([entry("fact.confirmed")]);
      const it = change();
      act(() => it.current.mutate());
      await waitFor(() => expect(it.current.error?.message).toBe("Nothing changed. The workbench did not answer."));
      expect(lastChange.get()).toBeNull();
    });

    it.each([
      ["a colleague's same action", [entry("fact.confirmed", "Halima Osei"), entry("fact.confirmed")]],
      ["another action", [entry("submission.assigned"), entry("fact.confirmed")]],
    ])("claims nothing for %s", async (_what, events) => {
      vi.mocked(api.submission).mockResolvedValue({ version: 8 } as never);
      vi.mocked(api.activity).mockResolvedValue(events);
      const it = change();
      act(() => it.current.mutate());
      await waitFor(() => expect(it.current.error?.message).toMatch(/^Nothing changed\. This file has changed since you opened it/));
      expect(lastChange.get()).toBeNull();
    });

    it("nor of the file: says that it is not known, and trying again only reads", async () => {
      vi.mocked(api.submission).mockRejectedValueOnce(lost()).mockResolvedValue({ version: 8 } as never);
      vi.mocked(api.activity).mockResolvedValue([entry("fact.confirmed")]);
      const it = change();
      act(() => it.current.mutate());
      await waitFor(() => expect(it.current.error?.message).toBe("Could not confirm whether this was saved. The workbench did not answer."));
      openFile.saw("s1", 8);
      const retry = it.current.error!.again!;
      act(() => { retry(); retry(); });
      await waitFor(() => expect(lastChange.get()?.did).toEqual(["Saved."]));
      expect(send).toHaveBeenCalledTimes(1);
      expect(it.current.error).toBeNull();
      expect(api.submission).toHaveBeenCalledTimes(2);
      expect(read).toHaveBeenCalledTimes(1);
      act(() => it.current.mutate());
      await waitFor(() => expect(send).toHaveBeenCalledTimes(2));
    });
  });
});

it("does not put a change back after this window has left the file while the action was being saved", async () => {
  let finish!: (s: string) => void;
  send.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
  const action = change();
  act(() => action.current.mutate());
  await waitFor(() => expect(action.current.isPending).toBe(true));
  close();
  await act(async () => finish("Saved."));
  await waitFor(() => expect(action.current.isPending).toBe(false));
  expect(lastChange.get()).toBeNull();
});

it("an item can arrive after the click and before the answer without becoming the old number", async () => {
  let finish!: (s: string) => void;
  send.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
  const action = change(true);
  act(() => action.current.mutate());
  await waitFor(() => expect(action.current.isPending).toBe(true));
  client.setQueryData(["findings", "s1"], { needs_attention: 9 });
  await act(async () => finish("Saved."));
  await waitFor(() => expect(lastChange.get()?.marks.open).toEqual({ was: "5", now: "4" }));
});

it("waits for the new list before marking the saved version", async () => {
  let finish!: () => void;
  done.mockImplementationOnce(() => new Promise<void>((resolve) => { finish = resolve; }));
  const action = change();
  act(() => action.current.mutate());
  await waitFor(() => expect(done).toHaveBeenCalled());
  expect(lastChange.get()).toBeNull();
  openFile.saw("s1", 8);
  await act(async () => finish());
  await waitFor(() => expect(lastChange.get()?.version).toBe(8));
  expect(lastChange.get()?.followed).toEqual([]);
});

it("an ordinary refusal leaves the readings alone", async () => {
  send.mockRejectedValueOnce(new ApiError(409, "Not now"));
  const reload = vi.spyOn(client, "invalidateQueries");
  const action = change();
  act(() => action.current.mutate());
  await waitFor(() => expect(action.current.error?.message).toBe("Nothing changed. Not now."));
  expect(reload).not.toHaveBeenCalled();
});

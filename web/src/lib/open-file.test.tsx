import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useNavigate } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WhatChanged } from "@/components/what-changed";
import { Arrived } from "@/pages/submission/first-card";
import { changes } from "@/test/changed";

import { api, type NeedsYou, type Opened, type SubmissionDetail } from "./api";
import { NEEDS_YOU } from "./needs-you";
import { useForgetChange, useOpenFile } from "./open-file";
import { lastChange, type Change } from "./what-changed";

const PRIYA = { id: "priya", permissions: ["submission:claim"] };
let user = PRIYA;
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user }) }));

const nothing: Opened = { replied: false, documents: null, emails: 0, email_documents: 0, changed: [] };
/** The list as it says of `s1` that something came back at `at`, or that nothing did. */
const listed = (at: string | null) => ({ files: [{ id: "s1", new: !!at, at }] }) as NeedsYou;
const list = (at: string | null) => act(async () => {
  client.setQueryData([...NEEDS_YOU, "priya"], listed(at));
  await new Promise((told) => setTimeout(told)); // the query client tells its readers a moment later
});
let client: QueryClient;
const wrapper = ({ children }: { children: ReactNode }) =>
  <QueryClientProvider client={client}><MemoryRouter>{children}</MemoryRouter></QueryClientProvider>;

const change: Change = { file: "s1", at: "overview", time: 1, did: ["Saved."], followed: [], marks: {}, seen: {} };
function Shell({ to }: { to: string }) {
  useForgetChange();
  const go = useNavigate();
  return <button onClick={() => void go(to)}>Go</button>;
}
const shell = (to = "/queue") => <MemoryRouter initialEntries={["/submissions/s1"]}><Shell to={to} /></MemoryRouter>;

beforeEach(() => {
  user = PRIYA;
  client = new QueryClient();
  vi.spyOn(api, "needsYou").mockResolvedValue(listed(null));
});
afterEach(() => {
  act(() => lastChange.set(null));
  vi.restoreAllMocks();
});

it.each([
  ["another topic", "/submissions/s1?topic=triage", true],
  ["the values", "/submissions/s1/review", true],
  ["another file", "/submissions/s2", false],
  ["the work queue", "/queue", false],
])("a change on the way to %s", (_where, path, kept) => {
  render(shell(path));
  act(() => lastChange.set(change));
  act(() => screen.getByRole("button").click());
  expect(lastChange.get() !== null).toBe(kept);
});

it("a change is not there for the next person at this window", () => {
  const { rerender } = render(shell());
  act(() => lastChange.set(change));
  rerender(shell());
  expect(lastChange.get()).not.toBeNull();
  user = { ...PRIYA, id: "constance" };
  rerender(shell());
  expect(lastChange.get()).toBeNull();
});

const saved = { id: "s1", version: 2, stage_label: "In review", assigned_underwriter: { id: "priya", name: "Priya" } } as SubmissionDetail;
it.each([
  ["the same file read again", {}, true],
  ["a reading from before the click", { version: 1, stage_label: "Triaged" }, true],
  ["a colleague's change that leaves both", { version: 3 }, true],
  ["a colleague's hand-off", { version: 3, stage_label: "Ready for rating" }, false],
  ["a colleague who takes the file", { version: 3, assigned_underwriter: { id: "halima", name: "Halima" } }, false],
])("a change of the stage or the underwriter, and then %s", (_what, more, kept) => {
  vi.spyOn(api, "fileOpened").mockResolvedValue(nothing);
  act(() => lastChange.set({ ...change, version: 2, marks: { stage: { was: "Triaged", now: "In review" }, assigned: { was: "nobody", now: "Priya" } } }));
  const { rerender } = renderHook((file: SubmissionDetail) => useOpenFile("s1", { data: file, dataUpdatedAt: file.version }), { initialProps: saved, wrapper });
  expect(lastChange.get()).not.toBeNull();
  rerender({ ...saved, ...more } as SubmissionDetail);
  expect(lastChange.get() !== null).toBe(kept);
});

it.each([
  ["neither", { confirmed: { was: "0", now: "1" } }, true],
  ["only the stage, as after a start", { stage: { was: "Triaged", now: "In review" } }, true],
  ["only the underwriter, whom a colleague has replaced", { assigned: { was: "nobody", now: "Priya" } }, false],
  ["nobody as underwriter, and somebody has the file now", { assigned: { was: "Priya", now: "Unassigned" } }, false],
])("a change that names %s, when a colleague has given the file to somebody", (_what, marks, kept) => {
  act(() => lastChange.set({ ...change, version: 2, marks }));
  act(() => lastChange.check({ ...saved, version: 3, assigned_underwriter: { id: "halima", name: "Halima", title: null } }));
  expect(lastChange.get() !== null).toBe(kept);
});

it("a change to nobody stands while nobody has the file", () => {
  act(() => lastChange.set({ ...change, version: 2, marks: { assigned: { was: "Priya", now: "Unassigned" } } }));
  act(() => lastChange.check({ ...saved, version: 3, assigned_underwriter: null }));
  expect(lastChange.get()).not.toBeNull();
});

it("another submission cannot undo this one's change even at a later version", () => {
  const mine = { ...change, marks: { stage: { was: "Triaged", now: "In review" } } };
  lastChange.set(mine);
  lastChange.check({ id: "s2", version: 8, stage_label: "Triaged" } as SubmissionDetail);
  expect(lastChange.get()).toBe(mine);
  lastChange.check({ id: "s1", version: 8, stage_label: "Triaged" } as SubmissionDetail);
  expect(lastChange.get()).toBeNull();
});

describe("opening a file", () => {
  function File({ id }: { id: string }) {
    useOpenFile(id, { dataUpdatedAt: 0 });
    return <WhatChanged file={id} page="overview"><Arrived submission={{ id } as SubmissionDetail} /></WhatChanged>;
  }
  /** `s1` in front of its underwriter; `answer` is what the server says of the opening. */
  async function open(answer: Partial<Opened> | Promise<Opened> = {}, at: string | null = null) {
    const post = vi.spyOn(api, "fileOpened").mockImplementation(async () => ({ ...nothing, ...await answer }));
    await list(at);
    return { post, ...render(<File id="s1" />, { wrapper }) };
  }
  const window = (state: DocumentVisibilityState) => {
    vi.spyOn(document, "visibilityState", "get").mockReturnValue(state);
    act(() => void document.dispatchEvent(new Event("visibilitychange", { bubbles: true })));
  };

  it("counts once, and once more for each time something comes back while it is in front", async () => {
    const { post } = await open({}, "09:00");
    expect(post).toHaveBeenCalledTimes(1);
    // An answer of the list that was on its way during the opening says the same once more.
    for (const [at, times] of [["09:00", 1], [null, 1], ["10:00", 2], ["10:00", 2], [null, 2], ["11:00", 3]] as const) {
      await list(at);
      expect(post, String(at)).toHaveBeenCalledTimes(times);
    }
    expect(post).toHaveBeenLastCalledWith("s1");
  });

  it("does not count in a window behind the one in front, until somebody looks", async () => {
    window("hidden");
    const { post } = await open();
    await list("09:00");
    expect(post).not.toHaveBeenCalled();
    window("visible");
    expect(post).toHaveBeenCalledTimes(1);
    window("hidden");
    window("visible");
    expect(post).toHaveBeenCalledTimes(1);
  });

  const CHANGED = [
    { field: "sic_code", subject_id: "i1", label: "SIC code", was: "5812", now: "1711", by: "Constance Achterberg" },
    { field: "requested_coverage.general_liability.governing_state", subject_id: "s1", label: "Governing state", was: "TX", now: "VT", by: null },
  ];
  const VALUES = "SIC code: ~~5812~~ **1711**, changed by Constance Achterberg after the hand-off. "
    + "Governing state: ~~TX~~ **VT**, changed by a document after the hand-off.";
  it.each<[string, Partial<Opened>, string]>([
    ["documents from the broker", { replied: true, documents: 4 }, "The broker replied. 4 documents arrived. Open the documents"],
    ["an answer without one", { replied: true, documents: 0 }, "The broker replied without a document."],
    ["an answer that was deleted since", { replied: true }, "The broker replied."],
    ["an email with documents", { emails: 1, email_documents: 2 }, "An email arrived with 2 documents. Open the documents"],
    ["an email without one for this file", { emails: 1 }, "An email arrived. It has no document for this file."],
    ["emails", { emails: 2, email_documents: 1 }, "2 emails arrived with 1 document. Open the documents"],
    ["emails without a document", { emails: 2 }, "2 emails arrived. They have no document for this file."],
    ["what others changed after the hand-off", { changed: CHANGED }, VALUES],
    ["all of these", { changed: CHANGED, replied: true, documents: 0, emails: 1, email_documents: 1 },
      `${VALUES} The broker replied without a document. An email arrived with 1 document. Open the documents`],
  ])("says at the top what came: %s", async (_, answer, words) => {
    await open(answer);
    await waitFor(() => expect(changes()).toEqual([words]));
    // The way to the first value, of the one it belongs to.
    expect(lastChange.get()?.value).toBe(answer.changed && "/submissions/s1/review?field=sic_code&subjects=i1");
    expect(!!lastChange.get()?.several).toBe(!!answer.changed);
  });

  it.each([
    ["to the next one that is there", CHANGED, "/submissions/s1/review?field=requested_coverage.general_liability.governing_state&subjects=s1"],
    ["nowhere when it was the only one", CHANGED.slice(0, 1), undefined],
  ])("of a value that was taken off the file leads %s", async (_, [first, ...more], way) => {
    await open({ changed: [{ ...first!, now: "unknown" }, ...more] });
    await waitFor(() => expect(changes()[0]).toContain("SIC code: ~~5812~~ **unknown**"));
    expect(lastChange.get()?.value).toBe(way);
    // Only what is still on the file is there to check.
    expect(lastChange.get()?.several).toBe(false);
  });

  it("says nothing on the file that somebody has gone on to meanwhile", async () => {
    let says!: (answer: Opened) => void;
    const { post, rerender } = await open(new Promise<Opened>((resolve) => { says = resolve; }));
    post.mockResolvedValue(nothing);
    rerender(<File id="s2" />);
    expect(post).toHaveBeenLastCalledWith("s2");
    await act(async () => says({ ...nothing, replied: true }));
    expect(lastChange.get()).toBeNull();
  });

  it.each<[string, Partial<Opened>, string | null, boolean]>([
    ["nothing is new", {}, null, false],
    ["the list says that something came back", {}, "09:00", true],
    ["the broker's answer is newer than the list", { replied: true, documents: 1 }, null, true],
    ["an email is newer than the list", { emails: 1 }, null, true],
    ["a changed value is newer than the list", { changed: CHANGED }, null, true],
  ])("asks for the list again, and for what was kept of the file from before if %s", async (_, answer, at, again) => {
    const kept = (key: string[], updatedAt = Date.now() - 1) => client.setQueryData(key, "kept", { updatedAt });
    kept(["submission", "s1"]);
    kept(["documents", "s1"]);
    kept(["submission", "s2"]);
    // Read since the opening: it knows already.
    kept(["waiting", "s1"], Date.now() + 60_000);
    await open(answer, at);
    // Once: the page follows the list that the shell reads, and asks for none of its own.
    await act(() => new Promise((later) => setTimeout(later, 30)));
    expect(api.needsYou).toHaveBeenCalledTimes(1);
    const stale = (...key: string[]) => client.getQueryState(key)?.isInvalidated;
    expect([stale("submission", "s1"), stale("documents", "s1")]).toEqual([again, again]);
    expect([stale("submission", "s2"), stale("waiting", "s1")]).toEqual([false, false]);
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WhatChanged } from "@/components/what-changed";
import { api, type ActivityEvent, type Handoff, type SubmissionDetail, type Triage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { lastChange, type Change } from "@/lib/what-changed";
import { changes, marked } from "@/test/changed";

import { Arrived, EarlierWork, ResultsSoFar } from "./results";

const PRIYA = { id: "priya", name: "Priya Venkataraman" };
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: PRIYA }) }));

const file = { id: "s1", stage: "in_review", stage_entered_at: "2026-12-29T14:00:00Z", document_count: 2 } as unknown as SubmissionDetail;
const handoff = (recommended: number | null, more: object = {}) => ({
  version_number: recommended === null ? null : 1, waiting: null,
  lines: [{ line: "excess", label: "Excess", selections: Array.from({ length: (recommended ?? 0) + 1 }, (_, i) => ({ selection: { recommended: i < (recommended ?? 0) } })), could_not_evaluate: [], could_not_evaluate_labels: [] },
    // A line with nothing but what a person added.
    { line: "property", label: "Property", selections: [{ selection: { recommended: false } }], could_not_evaluate: [], could_not_evaluate_labels: [] }], ...more,
}) as unknown as Handoff;
const score = (id: string, value: string) => ({ id, value, tier: "considered", state: "scored" });
const flag = (colour: string, counted = true) => ({ colour, counted });
const triage = (read_at: string | null, passages: object[] = [], now = score("a", "50"), earlier: object[] = []) =>
  ({ score: now, earlier, lines: [], flags: { playbook_version: 1, read_at, passages } }) as unknown as Triage;
const START: Change = {
  file: "s1", at: "overview", time: 0, did: ["You started the review."], followed: [], marks: {}, started: true,
  seen: { triage: triage(null) },
};

let client: QueryClient;
function show(children: React.ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter>{children}</MemoryRouter></QueryClientProvider>).container;
}
const started = () => {
  act(() => lastChange.set({ ...START, time: Date.now() }));
  return show(<WhatChanged file="s1" page="overview"><Arrived submission={file} /></WhatChanged>);
};
const row = (words: string) => waitFor(() => expect(changes()).toEqual([`You started the review.${words}`]));

beforeEach(() => {
  vi.spyOn(api, "handoff").mockResolvedValue(handoff(9));
  vi.spyOn(api, "summary").mockResolvedValue({ model_configured: true, summary: { id: "w1" } } as never);
  vi.spyOn(api, "triage").mockResolvedValue(triage("2026-12-29T15:00:05Z", [flag("red"), flag("red", false)], score("b", "35"), [score("a", "50")]));
  vi.spyOn(api, "activity").mockResolvedValue([]);
  vi.spyOn(api, "findings").mockReturnValue(new Promise(() => {}));
});
afterEach(() => { act(() => lastChange.set(null)); vi.restoreAllMocks(); });

describe("what the start of the review has brought", () => {
  it("never announces an earlier reading as a result while the new one is on its way", async () => {
    const pending = new Promise<never>(() => {});
    vi.mocked(api.handoff).mockReturnValue(pending);
    vi.mocked(api.summary).mockReturnValue(pending);
    vi.mocked(api.triage).mockReturnValue(pending);
    started();
    const old = { updatedAt: Date.now() - 1_000 };
    act(() => {
      client.setQueryData(["handoff", "s1"], handoff(7), old);
      client.setQueryData(["summary", "s1"], { model_configured: true, summary: { id: "old" } }, old);
      client.setQueryData(["triage", "s1"], triage("2026-12-29T14:00:01Z", [flag("green")]), old);
      client.setQueryData(["findings", "s1"], { needs_attention: 1 });
    });
    await row(" 1 item is still open.");
  });

  it("does not name a score that is missing after document checks", async () => {
    vi.mocked(api.triage).mockResolvedValue({ ...triage("2026-12-29T15:00:05Z", [flag("green"), flag("green")], score("b", "60"), [score("a", "50")]), score: null });
    started();
    await row(" New: **9 endorsements recommended.** New: **a summary.** Documents checked against the playbook: 2 green flags counted.");
  });

  it("names each result, the score the flags moved, and what is still open", async () => {
    vi.mocked(api.findings).mockResolvedValue({ needs_attention: 4 } as never);
    started();
    await row(" New: **9 endorsements recommended.** New: **a summary.** Documents checked against the playbook: 1 red flag counted. Score: ~~50~~ **35**. 4 items are still open.");
    expect(lastChange.get()?.marks).toEqual({ score: { was: "50", now: "35" } });
  });

  it("says what is still coming, and each result as soon as it is there", async () => {
    vi.mocked(api.handoff).mockResolvedValue(handoff(null));
    vi.mocked(api.summary).mockResolvedValue({ model_configured: true, summary: null } as never);
    vi.mocked(api.triage).mockResolvedValue(triage(null));
    started();
    await row(" Document checks, a summary and endorsement recommendations have been started.");
    act(() => client.setQueryData(["handoff", "s1"], handoff(1)));
    await row(" New: **1 endorsement recommended.** Document checks and a summary have been started.");
    act(() => client.setQueryData(["triage", "s1"], triage("2026-12-29T15:00:05Z")));
    await row(" New: **1 endorsement recommended.** Documents checked against the playbook: no flag counted. A summary has been started.");
  });

  it("after twenty seconds says what is missing, and reads it again on demand", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.mocked(api.summary).mockResolvedValueOnce({ model_configured: true, summary: null } as never);
      started();
      await row(" New: **9 endorsements recommended.** Documents checked against the playbook: 1 red flag counted. Score: ~~50~~ **35**. A summary has been started.");
      const deadline = lastChange.get()!.time + 20_000;
      act(() => vi.advanceTimersByTime(deadline - Date.now() - 1));
      expect(changes()[0]).toContain("A summary has been started.");
      act(() => vi.advanceTimersByTime(1));
      expect(changes()[0]).toContain("Not there yet: a summary. Refresh");
      await row(" New: **9 endorsements recommended.** Documents checked against the playbook: 1 red flag counted. Score: ~~50~~ **35**. Not there yet: a summary. Refresh");
    } finally {
      vi.useRealTimers();
    }
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await row(" New: **9 endorsements recommended.** New: **a summary.** Documents checked against the playbook: 1 red flag counted. Score: ~~50~~ **35**.");
  });

  it("with AI off names only the endorsements", async () => {
    vi.mocked(api.summary).mockResolvedValue({ model_configured: false, summary: null } as never);
    vi.mocked(api.triage).mockResolvedValue(triage(null));
    vi.mocked(api.handoff).mockResolvedValue(handoff(0));
    started();
    await row(" No endorsement is recommended.");
  });

  it("does not wait for recommendations that cannot run", async () => {
    vi.mocked(api.handoff).mockResolvedValue(handoff(null, { waiting: "No endorsement rules are approved" }));
    vi.mocked(api.summary).mockResolvedValue({ model_configured: false, summary: null } as never);
    vi.mocked(api.triage).mockResolvedValue(triage(null));
    started();
    await waitFor(() => expect(api.handoff).toHaveBeenCalled());
    await waitFor(() => expect(client.getQueryData(["handoff", "s1"])).toBeDefined());
    await waitFor(() => expect(lastChange.get()?.results).toEqual({}));
    await row("");
  });

  it.each([
    ["a second scoring came after the checks", [flag("red")], [score("b", "35"), score("a", "50")], "1 red flag"],
    ["the checks counted no flag", [flag("red", false)], [score("a", "50")], "no flag"],
    ["the checks have not come", null, [score("a", "50")], ""],
  ])("does not take a colleague's score for its own: %s", async (_when, passages, earlier, found) => {
    vi.mocked(api.triage).mockResolvedValue(triage(passages && "2026-12-29T15:00:05Z", passages ?? [], score("c", "20"), earlier));
    vi.mocked(api.summary).mockResolvedValue({ model_configured: false, summary: null } as never);
    started();
    await row(` New: **9 endorsements recommended.**${found && ` Documents checked against the playbook: ${found} counted.`}`);
    expect(lastChange.get()?.marks).toEqual({});
  });

  it.each([5, 4])("says what is open, from the list read after the start, and claims no change of it: %i before", async (open) => {
    vi.mocked(api.triage).mockResolvedValue(triage(null));
    vi.mocked(api.summary).mockResolvedValue({ model_configured: false, summary: null } as never);
    let release!: () => void;
    vi.mocked(api.findings).mockReturnValue(new Promise((resolve) => { release = () => resolve({ needs_attention: 4 } as never); }));
    act(() => lastChange.set({ ...START, time: Date.now(), seen: { triage: triage(null), open } }));
    show(<WhatChanged file="s1" page="overview"><Arrived submission={file} /></WhatChanged>);
    // What the list said before the start is not said again as if it had been looked up since.
    act(() => { client.setQueryData(["findings", "s1"], { needs_attention: open }, { updatedAt: Date.now() - 60_000 }); });
    await row(" New: **9 endorsements recommended.**");
    act(() => release());
    await row(" New: **9 endorsements recommended.** 4 items are still open.");
    expect(lastChange.get()?.marks).toEqual({});
  });

  it.each([
    ["without a document", { ...file, document_count: 0 }, 1],
    ["without a playbook", file, null],
  ])("does not wait for document checks that will not come: %s", async (_why, submission, playbook_version) => {
    vi.mocked(api.triage).mockResolvedValue({ ...triage(null), flags: { playbook_version, read_at: null, passages: [] } } as unknown as Triage);
    vi.mocked(api.summary).mockResolvedValue({ model_configured: true, summary: null } as never);
    act(() => lastChange.set({ ...START, time: Date.now() }));
    show(<WhatChanged file="s1" page="overview"><Arrived submission={submission as SubmissionDetail} /></WhatChanged>);
    await row(" New: **9 endorsements recommended.** A summary has been started.");
  });

  it("says nothing of it after another click", async () => {
    act(() => lastChange.set({ ...START, started: false, time: Date.now(), did: ["You handed the file off."] }));
    show(<WhatChanged file="s1" page="overview"><Arrived submission={file} /></WhatChanged>);
    await act(() => new Promise((resolve) => setTimeout(resolve, 20)));
    expect(changes()).toEqual(["You handed the file off."]);
  });

  it("claims nothing that was there before the start", async () => {
    const before = triage("2026-12-28T09:00:00Z", [flag("red")]);
    vi.mocked(api.triage).mockResolvedValue(before);
    act(() => lastChange.set({ ...START, time: Date.now(), seen: { triage: before, summary: "w1" } }));
    show(<WhatChanged file="s1" page="overview"><Arrived submission={file} /></WhatChanged>);
    await row(" New: **9 endorsements recommended.**");
  });
});

describe("results so far", () => {
  it.each([
    [handoff(9), "9 endorsements recommended on 1 line."],
    [handoff(0), "No endorsement recommended."],
    [handoff(null), "Endorsements: not run yet."],
    [handoff(null, { waiting: "No endorsement rules are approved" }), "No endorsement rules are approved."],
    [handoff(2, { lines: [{ ...handoff(2).lines[0], could_not_evaluate: ["industry_type"], could_not_evaluate_labels: ["Industry type"] }] }),
      "2 endorsements recommended on 1 line; incomplete for Excess: industry type missing."],
  ])("%#", async (answer, words) => {
    vi.mocked(api.handoff).mockResolvedValue(answer);
    show(<ResultsSoFar submission={file} />);
    expect((await screen.findByRole("heading", { name: "Results so far" })).parentElement).toHaveTextContent(`Results so far${words} Refresh`);
  });

  it.each([
    [handoff(3), "3 endorsements recommended on 1 line."],
    [handoff(null), "Endorsements: not run yet."],
    [handoff(1, { lines: [{ ...handoff(1).lines[0], could_not_evaluate: ["sic_code"], could_not_evaluate_labels: ["SIC code"] }] }),
      "1 endorsement recommended on 1 line; incomplete for Excess: SIC code missing."],
  ])("keeps every warning after the results, even when incomplete: %#", async (answer, words) => {
    const stale = ["Sic code has changed since the endorsement selection: the decision may no longer hold", "Another value changed"];
    vi.mocked(api.handoff).mockResolvedValue({ ...answer, stale });
    show(<ResultsSoFar submission={file} />);
    const warnings = await screen.findByRole("list", { name: "Decisions that may no longer hold" });
    expect(warnings.previousElementSibling).toHaveTextContent(words);
    expect(warnings).toHaveClass("mt-2");
    expect(Array.from(warnings.querySelectorAll('[data-notice="waiting"]'), (item) => item.textContent)).toEqual(stale);
  });

  it("adds nothing to the results for a current selection", async () => {
    vi.mocked(api.handoff).mockResolvedValue(handoff(3, { stale: [] }));
    show(<ResultsSoFar submission={file} />);
    await screen.findByText(/^3 endorsements recommended/);
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("says why when they cannot be loaded, and reads them again", async () => {
    vi.mocked(api.handoff).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    show(<ResultsSoFar submission={file} />);
    expect(await screen.findByText(/^Could not load endorsements\. The workbench did not answer\./)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    expect(await screen.findByText(/^9 endorsements recommended/)).toBeVisible();
  });
});

describe("earlier work", () => {
  const event = (minute: number, action: string, summary: string, more: object = {}) =>
    ({ id: `${minute}`, occurred_at: `2026-12-29T15:0${minute}:00Z`, action, summary, actor_type: "user", actor_name: PRIYA.name, details: {}, ...more }) as ActivityEvent;
  const START_EVENT = event(1, "submission.stage_changed", "Moved to in review", { details: { to_stage: "in_review" } });

  it("lists what people did since the start, newest first, three and then the rest", async () => {
    vi.mocked(api.activity).mockResolvedValue([
      event(9, "triage.scored", "Scored 50"), event(8, "fact.confirmed", "Confirmed SIC code"), event(7, "handoff.recommended", "Recommended 9", { actor_type: "system" }),
      event(6, "submission.note_added", "Added a note", { actor_name: "Halima Osei" }), event(5, "feedback.given", "Gave a thumbs up"), event(4, "fact.overridden", "Corrected Stories (building)"),
      event(3, "draft.copied", "Copied the draft"), START_EVENT, event(0, "fact.confirmed", "Confirmed Legal name"),
    ]);
    show(<EarlierWork submission={file} since={START_EVENT} />);
    expect(await screen.findByRole("heading", { name: "Earlier work (4)" })).toBeVisible();
    const items = () => screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(items()).toEqual([
      `Confirmed SIC code Priya Venkataraman, ${formatDateTime("2026-12-29T15:08:00Z")}`,
      `Added a note Halima Osei, ${formatDateTime("2026-12-29T15:06:00Z")}`,
      `Corrected Stories (building) Priya Venkataraman, ${formatDateTime("2026-12-29T15:04:00Z")}`,
    ]);
    expect(screen.queryByText(/^Nothing recorded yet/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Show 1 more" }));
    expect(items()).toHaveLength(4);
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("begins with the stage where the start itself is not in the list, and offers no more when there is none", async () => {
    vi.mocked(api.activity).mockResolvedValue([
      event(8, "fact.confirmed", "Confirmed Revenue"), event(7, "submission.note_added", "Added a note"), event(6, "fact.confirmed", "Confirmed SIC code"),
      event(0, "fact.confirmed", "Confirmed Legal name"),
    ]);
    show(<EarlierWork submission={{ ...file, stage_entered_at: "2026-12-29T15:01:00Z" }} />);
    expect(await screen.findByRole("heading", { name: "Earlier work (3)" })).toBeVisible();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("says what it is for while there is nothing", async () => {
    vi.mocked(api.activity).mockResolvedValue([START_EVENT]);
    show(<EarlierWork submission={file} since={START_EVENT} />);
    expect(await screen.findByText("Nothing recorded yet. What you confirm, request or decide is kept here.")).toBeVisible();
  });

  it("marks the entry of this person's last click, once the list has been read again after it", async () => {
    vi.mocked(api.activity).mockResolvedValue([event(9, "submission.note_added", "Added a note"), event(8, "fact.confirmed", "Confirmed Revenue", { actor_name: "Halima Osei" }), event(7, "fact.confirmed", "Confirmed SIC code"), event(6, "fact.confirmed", "Confirmed Legal name")]);
    act(() => lastChange.set({ ...START, started: false, entry: /^fact\.confirmed$/, time: Date.now() + 60_000 }));
    show(<EarlierWork submission={file} since={START_EVENT} />);
    const first = () => screen.getAllByRole("listitem").map((li) => marked(li).split(" Priya")[0]);
    await screen.findByText("Confirmed SIC code");
    // Read before the click: its entry is not among these.
    expect(document.querySelectorAll("ins")).toHaveLength(0);
    act(() => lastChange.set({ ...START, started: false, entry: /^fact\.confirmed$/, time: Date.now() - 60_000 }));
    await userEvent.click(screen.getByRole("button", { name: "Show 1 more" }));
    expect(first()[2]).toBe("New: **Confirmed SIC code**");
    expect(document.querySelectorAll("ins")).toHaveLength(1);
  });
});

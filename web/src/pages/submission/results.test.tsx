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
const triage = (now = score("a", "50"), earlier: object[] = []) => ({ score: now, earlier, lines: [] }) as unknown as Triage;
const NO_AI = " No AI was started and nothing was charged.";
const SAME = " Tier, score and open items are unchanged.";
const START: Change = {
  file: "s1", at: "overview", time: 0, did: ["You started the review."], followed: [], marks: {}, started: true,
  seen: { triage: triage(), open: 4 },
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
  vi.spyOn(api, "triage").mockResolvedValue(triage());
  vi.spyOn(api, "activity").mockResolvedValue([]);
  vi.spyOn(api, "findings").mockResolvedValue({ needs_attention: 4 } as never);
});
afterEach(() => { act(() => lastChange.set(null)); vi.restoreAllMocks(); });

it("leads from the broker's reply to the documents it brought", () => {
  act(() => lastChange.set({ ...START, started: undefined, did: ["The broker replied. 2 documents arrived."], documents: true }));
  show(<WhatChanged file="s1" page="overview"><Arrived submission={file} /></WhatChanged>);
  expect(changes()).toEqual(["The broker replied. 2 documents arrived. Open the documents"]);
  expect(screen.getByRole("link", { name: "Open the documents" })).toHaveAttribute("href", "/?topic=files");
});

describe("what the start of the review has brought", () => {
  it.each([[["findings", "triage"]], [["triage", "findings"]]])("never announces an earlier reading, or half of the new one, while it is on its way: first %s", async ([first, second]) => {
    const pending = new Promise<never>(() => {});
    vi.mocked(api.handoff).mockReturnValue(pending);
    vi.mocked(api.triage).mockReturnValue(pending);
    vi.mocked(api.findings).mockReturnValue(pending);
    started();
    const old = { updatedAt: Date.now() - 1_000 };
    act(() => {
      client.setQueryData(["handoff", "s1"], handoff(7), old);
      client.setQueryData(["triage", "s1"], triage(), old);
      client.setQueryData(["findings", "s1"], { needs_attention: 4 }, old);
    });
    await row(NO_AI);
    const now: Record<string, object> = { findings: { needs_attention: 4 }, triage: triage() };
    await act(async () => {
      client.setQueryData([first, "s1"], now[first!]);
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    expect(changes()).toEqual([`You started the review.${NO_AI}`]);
    act(() => { client.setQueryData([second, "s1"], now[second!]); });
    await row(`${NO_AI}${SAME}`);
  });

  it("compares nothing with a number that was not known at the click", async () => {
    act(() => lastChange.set({ ...START, seen: { triage: triage() }, time: Date.now() }));
    show(<WhatChanged file="s1" page="overview"><Arrived submission={file} /></WhatChanged>);
    await row(` New: **9 endorsements recommended.**${NO_AI} 4 items are still open.`);
  });

  it("says that no AI was started, and what stands as it was", async () => {
    started();
    await row(` New: **9 endorsements recommended.**${NO_AI}${SAME}`);
    expect(lastChange.get()?.marks).toEqual({});
  });

  it.each([
    ["a score", triage(score("b", "35"), [score("a", "50")]), 4],
    ["an open item", triage(), 3],
  ])("does not take somebody else's work for a result of the start: %s", async (_what, now, open) => {
    vi.mocked(api.triage).mockResolvedValue(now);
    vi.mocked(api.findings).mockResolvedValue({ needs_attention: open } as never);
    started();
    await row(` New: **9 endorsements recommended.**${NO_AI} ${open} items are still open.`);
    expect(lastChange.get()?.marks).toEqual({});
  });

  it("says what is still coming, and that there is none", async () => {
    vi.mocked(api.handoff).mockResolvedValue(handoff(null));
    started();
    await row(`${NO_AI}${SAME} Endorsement recommendations have been started.`);
    act(() => { client.setQueryData(["handoff", "s1"], handoff(0)); });
    await row(` No endorsement is recommended.${NO_AI}${SAME}`);
  });

  it("after twenty seconds says what is missing, with one “Refresh” on the page, which brings it into the row", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.mocked(api.handoff).mockResolvedValue(handoff(null));
      act(() => lastChange.set({ ...START, time: Date.now() }));
      show(<><WhatChanged file="s1" page="overview"><Arrived submission={file} /></WhatChanged><ResultsSoFar submission={file} /></>);
      await row(`${NO_AI}${SAME} Endorsement recommendations have been started.`);
      const deadline = lastChange.get()!.time + 20_000;
      act(() => vi.advanceTimersByTime(deadline - Date.now() - 1));
      expect(changes()[0]).toContain("have been started.");
      act(() => vi.advanceTimersByTime(1));
      expect(changes()[0]).toContain("Not there yet: endorsement recommendations.");
      vi.mocked(api.handoff).mockResolvedValue(handoff(9));
      await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(screen.getByRole("button", { name: "Refresh" }));
      await row(` New: **9 endorsements recommended.**${NO_AI}${SAME}`);
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not wait for recommendations that cannot run", async () => {
    vi.mocked(api.handoff).mockResolvedValue(handoff(null, { waiting: "No endorsement rules are approved" }));
    started();
    await waitFor(() => expect(client.getQueryData(["handoff", "s1"])).toBeDefined());
    await row(`${NO_AI}${SAME}`);
  });

  it("says nothing of it after another click", async () => {
    act(() => lastChange.set({ ...START, started: false, time: Date.now(), did: ["You handed the file off."] }));
    show(<WhatChanged file="s1" page="overview"><Arrived submission={file} /></WhatChanged>);
    await act(() => new Promise((resolve) => setTimeout(resolve, 20)));
    expect(changes()).toEqual(["You handed the file off."]);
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

  // test_review_scores.py checks this list against the writers of submission activity.
  const personal = [
    "agent.accepted", "agent.cancelled", "agent.finding_hidden", "agent.finding_shown", "ai_check.started",
    "ask.item_asked_again", "ask.item_received", "claim.excluded", "claim.included", "clearance.cleared_without_minimum",
    "clearance.escalated", "clearance.flag_resolved", "clearance.letter_recorded", "clearance.letter_rejected",
    "clearance.letter_rescinded", "clearance.revoked", "clearance.same_insured_confirmed", "document.classified",
    "draft.copied", "draft.written", "email.deleted", "email.resolved", "fact.confirmed", "fact.entered",
    "fact.overridden", "flag.decided", "handoff.endorsement_added", "handoff.endorsement_removed",
    "handoff.handed_off", "outcome.recorded",
    "outcome_import.row_settled", "outside_data.asked", "outside_data.requested", "outside_finding.hidden",
    "outside_finding.shown", "record.added", "record.removed", "record.restored",
    "sanctions.not_screened", "sanctions.resolved", "sanctions.screened", "submission.assigned", "submission.broker_replied",
    "submission.line_dropped", "submission.line_restored", "submission.note_added", "submission.renewal_cleared",
    "submission.renewal_marked", "submission.stage_changed", "submission.unassigned", "submission.waiting_ended",
    "submission.waiting_on", "submission.waiting_on_broker",
  ];
  const runs = ["triage.scored", "handoff.recommended"];
  // Each agent of an AI check, which its one start names.
  const omitted = ["agent.run_started", "feedback.given", "rules.evaluated"];
  const automatic = [
    "agent.finding_recorded", "agent.run_failed", "agent.run_finished", "agent.run_stopped_at_cap", "ai_check.finished",
    "ask.item_not_needed", "clearance.extended", "clearance.flag_raised", "clearance.flag_withdrawn",
    "clearance.lapsed", "clearance.letter_effective", "clearance.reply_after_lapse", "clearance.same_insured_matched",
    "delivery.processed", "document.extracted", "document.extraction_failed", "flag.retired", "flag.spotted",
    "handoff.waiting", "outcome.line_premium_reported", "outcome.line_premium_replaced", "playbook.read", "playbook.read_failed", "premises.position_cleared", "submission.document_added",
    "submission.follow_up_failed", "submission.imported", "submission.received",
    "summary.stale", "summary.written", "triage.waiting",
  ];

  it("includes each person's work once, including requested runs but not their rule evaluations", async () => {
    const actions = [...runs, ...personal];
    const items = [
      ...actions.map((name) => event(8, name, name, { details: { trigger: "rescore" } })),
      ...omitted.map((name) => event(7, name, name, { details: { trigger: "rescore" } })),
      ...[...runs, "rules.evaluated"].map((name) => event(6, name, name, { details: { trigger: "fact_changed" } })),
      ...[...actions, ...automatic].map((name) => event(5, name, name, { actor_type: "system" })),
    ];
    vi.mocked(api.activity).mockResolvedValue(items.map((e, i) => ({ ...e, id: String(i) })));
    show(<EarlierWork submission={file} since={START_EVENT} />);
    await userEvent.click(await screen.findByRole("button", { name: /^Show/ }));
    expect(screen.getAllByRole("listitem").map((li) => li.textContent!.split(" ")[0])).toEqual(actions);
  });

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

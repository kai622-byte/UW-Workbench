/**
 * An open clearance flag holds the hand-off (docs/screens.md, sections 2, 3 and 7): what the
 * overview, the hand-off and Clearance say, and where "Next" stands until somebody has decided.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, FILE_CHANGED, type ClearanceItem, type Findings, type Handoff, type SubmissionClearance, type SubmissionDetail, type Triage } from "@/lib/api";
import { menuLabel } from "@/lib/next-step";
import { lastChange } from "@/lib/what-changed";
import { aiCheck } from "@/test/ai-check";
import { later, testClock } from "@/test/clock";
import { moves, nexts } from "@/test/next";

import { CLEARANCE_TOPICS } from "./clearance";
import { FirstCard } from "./first-card";
import { HANDOFF_TOPICS } from "./handoff";
import type { PanelProps } from "./shared";

const PRIYA = { id: "priya", name: "Priya Venkataraman" };
const HALIMA = { id: "halima", name: "Halima Osei" };
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { ...PRIYA, organisation: { id: "o1" }, permissions: ["submission:claim"] } }) }));

const ABOUT = "possibly the same insured as Fennimoor Investments Co.";
const OWN = { what: "flag", reason: `Decide the clearance flag first: ${ABOUT}`, count: 1 } as const;
const TWO = { what: "flag", reason: "Decide the 2 clearance flags first", count: 2 } as const;
const HIDDEN = { what: "flag", reason: "An underwriting manager decides a clearance flag first, because it is about a file you cannot open", count: 0 } as const;
const MATCH = { what: "match", reason: "A possible sanctions match waits on a person: decide it at clearance first", count: 1 } as const;
type Hold = NonNullable<SubmissionDetail["hold"]>;

function file(hold: Hold | null, { owner = PRIYA as { id: string; name: string } | null, decides = true, handsOff = true, ...more } = {}) {
  const refusal = owner?.id === PRIYA.id ? null : `Assigned to ${owner?.name}`;
  const action = (name: string, role: boolean, reason: string | null = refusal) => ({ name, label: name, needs_person: true, role_allows: role, allowed: role && !reason, reason });
  return {
    id: "s1", version: 7, stage: "in_review", stage_label: "In review", stage_entered_at: "2027-01-01T11:30:00Z", lines: [], attention: [],
    assigned_underwriter: owner, hold,
    allowed_actions: [action("review_facts", decides), action("adjust_endorsements", decides), action("hand_off", handsOff, hold?.reason ?? refusal)], ...more,
  } as unknown as SubmissionDetail;
}
const flag = (id: string, can: boolean, more: object = {}) => ({
  finding: { id, kind: "same_insured", status: "open" }, raised_at: "2027-01-01T11:00:00Z", why: `Flag ${id}`, other: null, other_insured: null,
  submission: { id: "s1", version: 7, stage: "in_review", stage_label: "In review", reference: "SUB-1", lines: [] }, can_resolve: can, resolution_label: null,
  elsewhere: can ? null : "An underwriting manager decides this, because it is about a file you cannot open. They find it in Clearance.",
  choices: can ? [["same_insured", "Same insured"], ["not_the_same", "Not the same insured"]].map(([resolution, label]) => ({ resolution, label, ends: null, allowed: true, waits_for: null })) : [], ...more,
}) as unknown as ClearanceItem;
const match = (id: string, resolution: string | null = null) => ({ id, screened_name: `Name ${id}`, closeness: 0.9, resolution, screened_at: "2027-01-01T11:00:00Z", last_screened_at: "2027-01-01T11:00:00Z" });

const clearanceOf = (findings: ClearanceItem[], sanctions: object[] = []) =>
  ({ findings, sanctions, earlier: [], letters: [], letter_documents: [], file_documents: [], cleared_at: null, cleared_by: null, screening: null, letter_brokers: [],
    status: { status: "cleared", cleared_until: "2027-03-01", lapsed: false, revoked: false, manager_role: "Underwriting manager" } }) as unknown as SubmissionClearance;
const handoffOf = (warnings: object[] = []) =>
  ({ lines: [], waiting: null, version_number: 3, current_version_number: 3, version_is_current: true, ran_at: "2026-12-29T15:00:00Z", stale: [], handed_off: null, warnings }) as unknown as Handoff;

const TOPICS = { overview: FirstCard, endorsements: HANDOFF_TOPICS[0]!.content, clearance: CLEARANCE_TOPICS[0]!.content };
function show(topic: keyof typeof TOPICS, s: SubmissionDetail, onChanged = vi.fn()) {
  const Topic = TOPICS[topic];
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const panel = (now: SubmissionDetail) => {
    const can: PanelProps["can"] = (name) => name === "resolve_sanctions_match" || now.allowed_actions.some((a) => a.name === name && a.allowed);
    return <QueryClientProvider client={client}><MemoryRouter><Topic submission={now} can={can} onChanged={onChanged} claim={() => <button>Assign to me</button>} /></MemoryRouter></QueryClientProvider>;
  };
  const { rerender } = render(panel(s));
  return (now: SubmissionDetail) => rerender(panel(now));
}

beforeEach(() => {
  vi.spyOn(api, "activity").mockResolvedValue([]);
  vi.spyOn(api, "findings").mockResolvedValue({ missing: [], unevaluated: [], notes: [], documents: [], needs_attention: 2 } as unknown as Findings);
  vi.spyOn(api, "waitingOn").mockResolvedValue({ current: null, parties: [] });
  vi.spyOn(api, "handoff").mockResolvedValue(handoffOf());
  vi.spyOn(api, "aiCheck").mockResolvedValue(aiCheck());
  vi.spyOn(api, "triage").mockResolvedValue({ lines: [], missing: [], flags: null } as unknown as Triage);
  vi.spyOn(api, "needsYou").mockResolvedValue({ on: true, today: "2027-01-01", files: [] } as never);
});
afterEach(() => { vi.restoreAllMocks(); act(() => lastChange.set(null)); });

describe("the overview", () => {
  it.each([
    ["a flag", OWN, `This file cannot be handed off yet. ${OWN.reason}`, "Decide the flag"],
    ["two flags", TWO, `This file cannot be handed off yet. ${TWO.reason}.`, "Decide the flags"],
    ["a match", MATCH, `This file cannot be handed off yet. ${MATCH.reason}.`, "Decide the match"],
    ["a flag about a file they cannot open", HIDDEN, `This file cannot be handed off yet. ${HIDDEN.reason}. They find it in Clearance. When it is decided, this file comes up in your Work queue. If they block it, you find it under Closed, in History and all files.`, "Back to the work queue"],
  ])("leads on from %s", async (_what, hold, sentence, link) => {
    show("overview", file(hold));
    expect(await screen.findByRole("heading", { name: "On hold" })).toBeVisible();
    expect(screen.getByText(sentence)).toBeVisible();
    await waitFor(() => expect(nexts()).toEqual([link]));
    expect(!!screen.queryByText("You do not have to send anything. If it is urgent, talk to them.")).toBe(!hold.count);
    expect(screen.queryByText("Open items do not stop the hand-off.")).toBeNull();
  });

  it("gives who may decide the link on somebody else's file, without the label", async () => {
    show("overview", file(OWN, { owner: HALIMA, handsOff: false }));
    expect(await screen.findByRole("link", { name: "Decide the flag" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "On hold" })).toBeVisible();
    expect(nexts()).toEqual([]);
  });

  it("tells who decides no flags what holds the file, without a link", async () => {
    show("overview", file({ ...OWN, count: 0 }, { owner: HALIMA, decides: false, handsOff: false }));
    expect(await screen.findByRole("heading", { name: "Next step for Halima Osei" })).toBeVisible();
    expect(screen.getByText(`This file cannot be handed off yet. ${OWN.reason}`)).toBeVisible();
    expect(screen.queryByRole("link", { name: /flag|work queue/ })).toBeNull();
  });

  it.each<[string, string, () => unknown]>([
    ["documents that came in", "Open the documents", () =>
      lastChange.set({ file: "s1", time: 0, at: "overview", did: ["An email arrived."], seen: {}, marks: {}, followed: [], documents: true })],
    ["a value to check", "Check the value and its source", () => vi.mocked(api.findings).mockResolvedValue({
      missing: [{ kind: "proposed_value", label: "Check SIC code", line: null, field: "insured.sic_code" }], unevaluated: [], notes: [], documents: [], needs_attention: 1 } as unknown as Findings)],
    ["a wait on somebody else", "Back to the work queue", () => vi.mocked(api.waitingOn).mockResolvedValue({
      current: { party: "broker", party_words: "the broker", thing: "loss runs", since: "2026-12-29", due_on: "2027-01-20", overdue: false }, parties: [] } as never)],
  ])("puts %s before the hold", async (_what, link, comes) => {
    comes();
    show("overview", file(OWN));
    await waitFor(() => expect(nexts()).toEqual([link]));
    expect(screen.queryByText(/cannot be handed off|clearance flag/)).toBeNull();
  });

  it("lets somebody take nobody's file first", async () => {
    const claim = { name: "claim" as const, label: "Assign to me", needs_person: true, role_allows: true, allowed: true, reason: null };
    const s = file(OWN, { owner: null });
    show("overview", { ...s, allowed_actions: [claim, ...s.allowed_actions] });
    expect(await screen.findByText("This file is assigned to nobody. Assign it to yourself, then go on with the review.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Assign to me" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Decide the flag" })).toBeNull();
  });

  it.each([
    "A clearance flag is still open: possibly the same insured as Fennimoor Investments Co. Look at it before the file is rated.",
    "A clearance flag is still open: a possible conflict with a file you cannot open. Talk to an underwriting manager before the file is rated.",
  ])("says after the hand-off, without the label: %s", async (flag_open) => {
    vi.mocked(api.activity).mockResolvedValue([{ id: "e", occurred_at: "2027-01-01T12:00:00Z", actor_type: "user", actor_name: PRIYA.name, action: "submission.stage_changed", summary: "", details: { to_stage: "ready_for_rating" } }]);
    show("overview", file(null, { stage: "ready_for_rating", stage_label: "Ready for rating", flag_open } as object));
    const line = await screen.findByText(/^A clearance flag is still open/);
    expect(line).toHaveTextContent(new RegExp(`^${flag_open} Clearance$`));
    expect(within(line).getByRole("link", { name: "Clearance" })).toBeVisible();
    expect(nexts()).not.toContain("Clearance");
  });
});

describe("the hand-off", () => {
  it.each([["their own", OWN, "Decide the flag"], ["hidden", HIDDEN, "Back to the work queue"]])("stands on hold in place of the button, above the warnings: %s", async (_what, hold, link) => {
    testClock({ runs: true });
    vi.mocked(api.handoff).mockResolvedValue(handoffOf([{ code: "x", text: "Changed after clearance.", label: null, stays: null }]));
    show("endorsements", file(hold));
    const line = await screen.findByText(`On hold. ${hold.reason}${hold === OWN ? "" : "."}`);
    expect(screen.queryByRole("button", { name: "Hand off ready for rating" })).toBeNull();
    expect(screen.queryByText(/You can hand off anyway|Handing off settles/)).toBeNull();
    expect(line.compareDocumentPosition(screen.getByText("Changed after clearance."))).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(line.closest("[role=alert]")).toBeNull();
    expect(nexts()).toEqual([link]);
    await later(1000);
    expect(moves()).toEqual([link]);
  });

  it.each([
    ["what holds the file", new ApiError(409, OWN.reason)],
    ["that the file has changed", new ApiError(409, "This file has changed since you opened it. It has been reloaded: check it and try again.", FILE_CHANGED)],
  ])("keeps its answer in place when a flag came meanwhile, and gives the button back: the answer says %s", async (_what, answer) => {
    testClock({ runs: true });
    vi.spyOn(api, "handOff").mockRejectedValue(answer);
    vi.spyOn(api, "submission").mockResolvedValue(file(OWN, { version: 9 } as object));
    let now: (s: SubmissionDetail) => void = () => {};
    now = show("endorsements", file(null), vi.fn((s) => now(s)));
    await userEvent.type(await screen.findByRole("textbox"), "As agreed");
    await userEvent.click(screen.getByRole("button", { name: "Hand off ready for rating" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(`Not handed off. ${OWN.reason}`);
    await later(4000);
    expect(nexts()).toEqual(["Decide the flag"]);
    expect(moves()).toEqual([]);
    now(file(null, { version: 10 } as object));
    expect(await screen.findByRole("button", { name: "Hand off ready for rating" })).toBeEnabled();
    expect(screen.getByRole("textbox")).toHaveValue("As agreed");
    expect(screen.queryByRole("alert")).toBeNull();
    await later(1000);
    expect(moves()).toEqual(["Hand off ready for rating"]);
  });
});

describe("Clearance", () => {
  it("frames the first flag they may decide, reason and choices together", async () => {
    vi.spyOn(api, "clearance").mockResolvedValue(clearanceOf([flag("hidden", false), flag("a", true), flag("b", true)]));
    show("clearance", file(TWO));
    await waitFor(() => expect(nexts()).toEqual(["(box), Same insured, Not the same insured"]));
    expect(screen.getByRole("group", { name: "Resolve: Flag a" })).toHaveAttribute("aria-describedby", "next-step");
    expect(within(screen.getByRole("list", { name: "Open flags" })).getByText(/^An underwriting manager decides this/)).toBeVisible();
  });

  it("frames a match before a flag, and never one already decided", async () => {
    vi.spyOn(api, "clearance").mockResolvedValue(clearanceOf([flag("a", true)], [match("old", "not_a_match"), match("new")]));
    show("clearance", file(MATCH));
    await waitFor(() => expect(nexts()).toEqual(["(box), Not a match, Confirmed match"]));
    expect(screen.getByRole("group", { name: "Decide: Name new" })).toHaveAttribute("aria-describedby", "next-step");
  });

  it.each([
    ["a flag", OWN, "resolveClearance", "Not the same insured"], ["a match", MATCH, "resolveSanctions", "Not a match"],
  ] as const)("stands still at %s beside the answer that it was refused, with the reason as typed", async (_what, hold, sends, choice) => {
    testClock({ runs: true });
    let refuse: (error: Error) => void = () => {};
    vi.spyOn(api, sends).mockReturnValue(new Promise((_, reject) => { refuse = reject; }));
    vi.spyOn(api, "clearance").mockResolvedValue(clearanceOf([flag("a", true)], hold === MATCH ? [match("new")] : []));
    show("clearance", file(hold));
    await screen.findByText("Flag a");
    const [frame] = nexts();
    await later(1000);
    expect(moves()).toEqual([frame]);
    const box = () => within(screen.getByRole("group", { name: hold === MATCH ? "Decide: Name new" : "Resolve: Flag a" })).getByRole("textbox");
    await userEvent.type(box(), "Another owner");
    await userEvent.click(screen.getByRole("button", { name: choice }));
    expect(nexts()).toEqual([]);
    await act(async () => refuse(new ApiError(409, "Somebody else was faster")));
    expect(await screen.findByRole("alert")).toHaveTextContent("Somebody else was faster");
    await later(4000);
    expect(box()).toHaveValue("Another owner");
    expect(nexts()).toEqual([frame]);
    expect(moves()).toEqual([]);
  });

  it.each([["about a file they cannot open", HIDDEN, PRIYA], ["on somebody else's file", OWN, HALIMA]])("frames nothing %s", async (_what, hold, owner) => {
    vi.spyOn(api, "clearance").mockResolvedValue(clearanceOf([flag("a", hold.count > 0)]));
    show("clearance", file(hold, { owner }));
    await screen.findByText("Flag a");
    expect(nexts()).toEqual([]);
  });

  it("says of a decision about a file they cannot open only that it was taken, and when", async () => {
    const decided = { id: "a", kind: null, status: "resolved", resolution: null, reason: null, resolved_by: null, resolved_at: "2027-01-01T17:05:00Z" };
    vi.spyOn(api, "clearance").mockResolvedValue(clearanceOf([flag("a", false, { finding: decided, elsewhere: null })]));
    show("clearance", file(null));
    const row = within(await screen.findByRole("list", { name: "Resolved flags" }));
    expect(row.getByText(/Decided/)).toHaveTextContent(/^Decided, Jan 1, \d+:05 [AP]M$/);
    expect(row.queryByText(/the system/)).toBeNull();
  });

  it("leaves the label in the topic list unless it stands at the decision", () => {
    expect(menuLabel(file(OWN), PRIYA.id, "clearance")).toBeNull();
    expect(menuLabel(file(HIDDEN), PRIYA.id, "clearance")).toBe("overview");
    expect(menuLabel(file(null), PRIYA.id, "clearance")).toBe("overview");
    expect(menuLabel(file(OWN), PRIYA.id, "findings")).toBe("overview");
  });
});

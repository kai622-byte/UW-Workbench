/** What each action on a file says it changed, in the row at the control that was used. */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentType } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, type Handoff, type SpottedFlags as Flags, type SubmissionDetail, type Triage } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { UrlScope } from "@/lib/url-state";
import { lastChange } from "@/lib/what-changed";
import { changes } from "@/test/changed";

import { SpottedFlags } from "./flags";
import { HANDOFF_TOPICS } from "./handoff";
import { WaitingControl } from "./risk/waiting";
import type { PanelProps } from "./shared";
import { TriagePanel } from "./triage";

const PRIYA = { id: "priya", name: "Priya Venkataraman" };
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { ...PRIYA, organisation: { id: "o1" }, permissions: [] } }) }));

const [ENDORSEMENTS, OUTCOMES] = HANDOFF_TOPICS.map((topic) => topic.content);
const file = (more: object = {}) =>
  ({ id: "s1", stage: "triaged", stage_label: "Triaged", version: 7, lines: ["general_liability", "excess"], assigned_underwriter: PRIYA,
    allowed_actions: [{ name: "decline", allowed: true, role_allows: true, reason: null }], ...more }) as unknown as SubmissionDetail;

const score = (id: string, value: string | null, tier = "considered", state = "scored") => ({ id, value, tier, state, computed_at: "2026-12-29T15:00:00Z", appetite_version_id: "v1", settings_version_id: "v2", components: [], factors: { lines: [] }, reasons: [], structure: 2 });
const line = (name: string, label: string) => ({ line: name, label, tier: "considered", word: "Considered", rules: [], decline_suggested: false, governing_state: null, governing_state_facts: [], value: "2", weight: "1", left_out: null, premium: null });
const GL = line("general_liability", "General liability");
const XS = line("excess", "Excess");
const premium = { path: "coverage.excess.expiring_premium", label: "Excess: expiring premium", kind: "money", hint: null, choices: [], has_value: false, value: null, may_be_estimated: true };
const sic = { path: "insured.sic_code", label: "Industry type", kind: "text", hint: null, choices: [], has_value: false, value: null, may_be_estimated: false };
const triage = (now: object | null, more: object = {}) => ({
  score: now, tier: null, earlier: [], lines: [GL, XS], dropped: [], missing: [], enterable: [], submission_rules: [], reasons: [], waiting: null,
  flags: null, likelihood_to_bind: null, appetite_version: 3, appetite_is_current: true, settings_version: 1, settings_is_current: true, my_feedback: null,
  structure: 2, earlier_structure: null, unevaluated: [], notes: [], facts_read: {}, industry: null, industry_missing: null, how_worked_out: [], assigned_by: null, playbook_version: 1, ...more,
}) as unknown as Triage;

let client: QueryClient;
let before: Triage;
function show(Panel: ComponentType<PanelProps>, s = file(), may: string[] = [], scope = "triage") {
  client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 60_000 } } });
  client.setQueryData(["triage", "s1"], before);
  client.setQueryData(["findings", "s1"], { needs_attention: 5, missing: [], documents: [] });
  render(
    <QueryClientProvider client={client}><MemoryRouter><UrlScope value={scope}>
      <Panel submission={s} can={(name) => may.includes(name)} onChanged={vi.fn()} />
    </UrlScope></MemoryRouter></QueryClientProvider>,
  );
}
/** What the pages read after the click. */
function then(now: Triage, open = 5) {
  vi.mocked(api.triage).mockResolvedValue(now);
  vi.mocked(api.findings).mockResolvedValue({ needs_attention: open, missing: [], documents: [] } as never);
}
const row = (words: string) => waitFor(() => expect(changes()).toEqual([words]));
type Sent = "dropLine" | "restoreLine" | "enterValue" | "confirmFlag" | "dismissFlag" | "adjustEndorsement";
const logged = (action: string, details: object = {}, actor_name = PRIYA.name) =>
  ({ action, actor_type: "user", actor_name, details }) as never;
const system = { action: "submission.document_added", actor_type: "system", actor_name: "Intake", details: {} } as never;
const scoring = (trigger: string) => ["triage.scored", "rules.evaluated", "rules.evaluated"].map((name) => logged(name, { trigger }));
const lost = (send: Sent) => vi.mocked(api[send]).mockRejectedValueOnce(new TypeError("Failed to fetch"));
async function keepInput(send: Sent | "recordOutcome" | "setWaitingOn", save: HTMLElement, typed: string) {
  act(() => lastChange.set(null));
  vi.mocked(api[send]).mockRejectedValueOnce(new ApiError(409, "Cannot save")).mockRejectedValueOnce(new TypeError("Failed to fetch"));
  vi.spyOn(api, "submission").mockRejectedValueOnce(new TypeError("Failed to fetch"));
  await userEvent.click(save);
  expect(await screen.findByText("Nothing changed. Cannot save.")).toBeVisible();
  expect(screen.getByDisplayValue(typed)).toBeVisible();
  expect(changes()).toEqual([]);
  await userEvent.click(save);
  expect(await screen.findByRole("button", { name: "Try again" })).toBeVisible();
  expect(screen.getByDisplayValue(typed)).toBeVisible();
  expect(changes()).toEqual([]);
}
/** The answer is lost, and the newest entry of the kind is from the time before: nothing is claimed. */
async function lostFirst(send: Sent, action: string, button: () => HTMLElement) {
  lost(send);
  vi.spyOn(api, "submission").mockResolvedValue({ version: 8 } as never);
  const above = send === "adjustEndorsement" ? [] : scoring("fact_changed");
  vi.mocked(api.activity).mockResolvedValue([system, ...above, logged(action)]);
  act(() => lastChange.set(null));
  const known = ["triage", "findings"].map((key) => [[key, "s1"], client.getQueryData([key, "s1"])] as const);
  await userEvent.click(button());
  const refused = expect.stringMatching(/^Nothing changed\. This file has changed since you opened it/);
  await waitFor(() => expect(screen.getAllByRole("alert").map((alert) => alert.textContent)).toContainEqual(refused));
  expect(changes()).toEqual([]);
  // The rest of the page reads them again.
  act(() => { for (const [key, data] of known) client.setQueryData(key, data); });
}
const open = (title: string) => userEvent.click(screen.getByRole("heading", { name: new RegExp(title) }));

beforeEach(() => {
  before = triage(score("a", "50"));
  vi.spyOn(api, "waitingOn").mockResolvedValue({ current: null, parties: [] });
  vi.spyOn(api, "triage").mockResolvedValue(before);
  vi.spyOn(api, "findings").mockResolvedValue({ needs_attention: 5 } as never);
  vi.spyOn(api, "spottedFlags").mockResolvedValue({ flags: [], last_reading: null, current_version_number: 1, can_read_again: false } as Flags);
  vi.spyOn(api, "activity").mockResolvedValue([]);
});
afterEach(() => { act(() => lastChange.set(null)); vi.restoreAllMocks(); });

describe("Triage", () => {
  it.each([true, false])("shows the calculated tier when present, otherwise the score’s tier (%s)", async (hasTier) => {
    const tier = hasTier ? { tier: "preferred", word: "Preferred", left_out: [], weighted: false } : null;
    before = triage(score("a", "50", "considered"), { tier });
    then(before);
    show(TriagePanel);
    const box = (await screen.findByText("Appetite tier")).nextElementSibling! as HTMLElement;
    expect(within(box).getByText(hasTier ? "Preferred" : "Considered", { selector: "[data-tier]" })).toBeVisible();
  });

  it.each(["rescore", "fact_changed"])("recovers a lost Re-score only for that trigger, given %s", async (trigger) => {
    vi.spyOn(api, "rescore").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "submission").mockResolvedValue(file({ version: 8 }));
    vi.mocked(api.activity).mockResolvedValue([...scoring(trigger), logged("fact.entered")]);
    then(triage(score("b", "50"), { earlier: [before.score] }));
    show(TriagePanel, file(), ["rescore"]);
    await userEvent.click(await screen.findByRole("button", { name: "Re-score" }));
    if (trigger === "rescore") await row("The file was scored again. Tier, score and open items are unchanged.");
    else expect((await screen.findByText(/^Nothing changed\. This file has changed/)).closest("[role=alert]")).not.toBeNull();
  });

  it.each(["absent", "out of date"])("Re-score recovers a first score only after seeing none (%s)", async (previous) => {
    if (previous === "absent") before = triage(null);
    vi.spyOn(api, "rescore").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "submission").mockResolvedValue(file({ version: 8 }));
    vi.mocked(api.activity).mockResolvedValue(scoring("rescore"));
    then(triage(score("b", "50")));
    show(TriagePanel, file(), ["rescore"]);
    const button = await screen.findByRole("button", { name: "Re-score" });
    if (previous === "out of date") await client.invalidateQueries({ queryKey: ["triage"], refetchType: "none" });
    await userEvent.click(button);
    if (previous === "absent") await waitFor(() => expect(changes()[0]).toContain("The file was scored again."));
    else expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
  });

  it.each(["unchanged", "missing", "older"])("a previous Re-score is not this click when the score is %s", async (state) => {
    vi.spyOn(api, "rescore").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "submission").mockResolvedValue(file({ version: 8 }));
    vi.mocked(api.activity).mockResolvedValue([system, ...scoring("rescore")]);
    if (state === "missing") vi.mocked(api.triage).mockResolvedValueOnce(triage(null));
    if (state === "older") then(triage(score("old", "75")));
    show(TriagePanel, file(), ["rescore"]);
    await userEvent.click(await screen.findByRole("button", { name: "Re-score" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
    expect(changes()).toEqual([]);
  });

  it.each(["Re-score", "Decline"])("clears a refused %s when the other decision succeeds", async (first) => {
    const declined = file({ version: 8, stage: "declined", stage_label: "Declined" });
    vi.spyOn(api, "submission").mockResolvedValue(file());
    vi.spyOn(api, "decline").mockResolvedValue(declined);
    vi.spyOn(api, "rescore").mockResolvedValue(before);
    const refusal = new ApiError(409, "Cannot save");
    if (first === "Re-score") vi.mocked(api.rescore).mockRejectedValueOnce(refusal);
    else vi.mocked(api.decline).mockRejectedValueOnce(refusal);
    show(TriagePanel, file(), ["rescore", "decline"]);
    const click = async (name: string) => {
      if (name === "Decline") {
        await userEvent.click(await screen.findByRole("button", { name: "Decline…" }));
        await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Outside appetite");
      }
      await userEvent.click(await screen.findByRole("button", { name }));
    };
    await click(first);
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot save");
    if (first === "Decline") {
      expect(screen.getByPlaceholderText("Why, for the log")).toHaveValue("Outside appetite");
      await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    }
    await click(first === "Re-score" ? "Decline" : "Re-score");
    await waitFor(() => expect(changes()).toHaveLength(1));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("scored again: what moved, the guide's version, and nothing twice", async () => {
    const now = triage(score("b", "45"), { earlier: [score("a", "50")], appetite_version: 4 });
    vi.spyOn(api, "rescore").mockResolvedValue(now);
    then(now);
    show(TriagePanel, file(), ["rescore"]);
    await userEvent.click(await screen.findByRole("button", { name: "Re-score" }));
    await row("The file was scored again. Appetite guide: ~~v3~~ **v4**. Score: ~~50~~ **45**. The tier is still Considered and 5 items are still open.");
    // The number in the box carries the same mark.
    expect(screen.getAllByText("50", { selector: "del" })).toHaveLength(2);
  });

  it.each([[3, null], [null, 4]])("names no change of guide without both versions: %s, %s", async (old, current) => {
    before = triage(score("a", "50"), { appetite_version: old });
    const answer = triage(score("a", "50"), { appetite_version: current });
    vi.spyOn(api, "rescore").mockResolvedValue(answer);
    then(answer);
    show(TriagePanel, file(), ["rescore"]);
    await userEvent.click(await screen.findByRole("button", { name: "Re-score" }));
    await row("The file was scored again. Tier, score and open items are unchanged.");
  });

  it("scored again with nothing different says so once", async () => {
    vi.spyOn(api, "rescore").mockResolvedValue(before);
    show(TriagePanel, file(), ["rescore"]);
    await userEvent.click(await screen.findByRole("button", { name: "Re-score" }));
    await row("The file was scored again. Tier, score and open items are unchanged.");
    expect(document.querySelectorAll("del")).toHaveLength(0);
  });

  it("keeps the reason open while dropping a line", async () => {
    vi.spyOn(api, "dropLine").mockReturnValue(new Promise(() => {}));
    show(TriagePanel, file(), ["drop_line"]);
    await open("How the tier was worked out");
    await userEvent.click(await screen.findByRole("button", { name: "Drop a line…" }));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Line to drop" }), "excess");
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Elsewhere");
    await userEvent.click(screen.getByRole("button", { name: "Drop the line" }));
    expect(await screen.findByText("Saving")).toBeVisible();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
  });

  it("does not look past a later Re-score by the same person to an older drop", async () => {
    const less = triage(score("b", "40"), { lines: [GL], dropped: [{ line: "excess", label: "Excess" }] });
    vi.spyOn(api, "dropLine").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "submission").mockResolvedValue(file({ version: 8 }));
    vi.mocked(api.activity).mockResolvedValue([...scoring("rescore"), ...scoring("fact_changed"), logged("submission.line_dropped")]);
    show(TriagePanel, file(), ["drop_line"]);
    await open("How the tier was worked out");
    await userEvent.click(await screen.findByRole("button", { name: "Drop a line…" }));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Line to drop" }), "excess");
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Elsewhere");
    then(less);
    await userEvent.click(screen.getByRole("button", { name: "Drop the line" }));
    expect(await screen.findByText(/^Nothing changed\. This file has changed/)).toBeInTheDocument();
    expect(changes()).toEqual([]);
  });

  it("a dropped line, and the line back again", async () => {
    const less = triage(score("b", null, "undesirable", "decline_suggested"), { earlier: [score("a", "50")], lines: [GL], dropped: [{ line: "excess", label: "Excess", reason: "Elsewhere", user: PRIYA.name, at: null }] });
    vi.spyOn(api, "dropLine").mockResolvedValue(less);
    show(TriagePanel, file(), ["drop_line", "restore_line"]);
    await open("How the tier was worked out");
    await userEvent.click(await screen.findByRole("button", { name: "Drop a line…" }));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Line to drop" }), "excess");
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Elsewhere");
    const confirm = () => screen.getByRole("button", { name: "Drop the line" });
    await keepInput("dropLine", confirm(), "Elsewhere");
    await lostFirst("dropLine", "submission.line_dropped", confirm);
    expect(screen.getByPlaceholderText("Why, for the log")).toHaveValue("Elsewhere");
    then(less, 4);
    // Lost once more, but this time it was saved: the same row.
    lost("dropLine");
    await userEvent.click(confirm());
    await row("You dropped excess. Lines: ~~2~~ **1**. Tier: ~~Considered~~ **Undesirable**. Score: ~~50~~ **decline suggested**. Open items: ~~5~~ **4**.");
    expect(api.dropLine).toHaveBeenLastCalledWith("s1", "excess", "Elsewhere");
    expect(api.triage).toHaveBeenCalled();

    const back = triage(score("c", "50"), { earlier: [score("b", null, "undesirable", "decline_suggested")] });
    vi.spyOn(api, "restoreLine").mockResolvedValue(back);
    act(() => client.setQueryData(["triage", "s1"], less));
    const restore = await screen.findByRole("button", { name: "Restore excess" });
    await lostFirst("restoreLine", "submission.line_restored", () => restore);
    then(back, 5);
    lost("restoreLine");
    await userEvent.click(restore);
    await row("You restored excess. Lines: ~~1~~ **2**. Tier: ~~Undesirable~~ **Considered**. Score: ~~decline suggested~~ **50**. Open items: ~~4~~ **5**.");
    expect(api.restoreLine).toHaveBeenLastCalledWith("s1", "excess");
  });

  it.each([["12000", ""], ["12000", ", estimated"], ["$12,000", ", estimated"]])("an expiring premium in dollars, %s%s", async (amount, estimate) => {
    before = triage(score("a", "50"), { enterable: [premium] });
    vi.spyOn(api, "enterValue").mockResolvedValue(triage(score("a", "50")));
    show(TriagePanel, file(), ["enter_value"]);
    await open("How the tier was worked out");
    const form = screen.getByRole("form", { name: "Excess: expiring premium" });
    await userEvent.type(within(form).getByRole("textbox"), amount);
    if (estimate) await userEvent.click(within(form).getByRole("checkbox"));
    await keepInput("enterValue", within(form).getByRole("button", { name: "Enter" }), amount);
    await userEvent.click(within(form).getByRole("button", { name: "Enter" }));
    await waitFor(() => expect(lastChange.get()?.at).toBe("triage/premium"));
    await row(`Excess: expiring premium: ~~unknown~~ **$12,000${estimate}**. Tier, score and open items are unchanged.`);
  });

  const halima = { id: "halima", name: "Halima Osei" };
  it.each([
    [[], " You can start the review now.", {}],
    [[], "", { assigned_underwriter: halima }],
    [[], "", { stage: "in_review", stage_entered_at: "2026-12-29T14:00:00Z", allowed_actions: [{ name: "adjust_endorsements", allowed: true, role_allows: true, reason: null }] }],
    // The score still lacks something that is not asked for by name.
    [[{ field: "insured.employee_count", label: "Number of employees", blocks_decline: false }], "", {}],
    [[{ field: "insured.employee_count", label: "Number of employees", blocks_decline: true }], " Still missing: number of employees.", {}],
  ])("the value that was missing, and what that opens, for whom", async (missing, end, more) => {
    const needs = score("a", null, "none", "needs_information");
    before = triage(needs, { enterable: [sic], missing: [{ field: "insured.sic_code", label: "Industry type", blocks_decline: true }] });
    // The entered field no longer stands in the form after the fresh read.
    const enterable = [premium];
    const now = missing.length ? triage(needs, { missing, enterable }) : triage(score("b", "50"), { earlier: [needs], enterable });
    vi.spyOn(api, "enterValue").mockResolvedValue(now);
    show(TriagePanel, file(more), ["enter_value"]);
    await open("What is missing");
    await userEvent.type(screen.getByRole("textbox"), "Bars, small");
    const enter = screen.getByRole("button", { name: "Enter" });
    vi.mocked(api.triage).mockResolvedValue(before);
    await keepInput("enterValue", enter, "Bars, small");
    await lostFirst("enterValue", "fact.entered", () => enter);
    expect(screen.getByRole("textbox")).toHaveValue("Bars, small");
    then(now, 4);
    lost("enterValue");
    await userEvent.click(enter);
    await waitFor(() => expect(lastChange.get()?.at).toBe("triage/missing"));
    expect(enter).not.toBeInTheDocument();
    expect(document.querySelector("#missing [data-changed]")).toBeVisible();
    await row(`Industry type: ~~unknown~~ **Bars, small**.${end}` + (missing.length ? " Open items: ~~5~~ **4**. The tier is still unknown and the score is still “needs information”."
      : " Tier: ~~unknown~~ **Considered**. Score: ~~needs information~~ **50**. Open items: ~~5~~ **4**."));
  });

  it("a flag confirmed, and one dismissed", async () => {
    const flag = (status: string) => ({ flags: [{ id: "f1", status, is_current: true, counts: status !== "dismissed", evidence: "verified", statement: "A gate is broken", quote: "gate broken", page: 1, document_id: null, passage: { id: "p", locator: "D1", text: "Gates" }, version_number: 1, model: "test", spotted_at: "2026-12-20T09:00:00Z" }], last_reading: null, current_version_number: 1, can_read_again: false }) as unknown as Flags;
    vi.mocked(api.spottedFlags).mockResolvedValue(flag("recorded"));
    vi.spyOn(api, "confirmFlag").mockResolvedValue(flag("confirmed"));
    vi.spyOn(api, "dismissFlag").mockResolvedValue(flag("dismissed"));
    show(({ submission, can, onChanged }) => <SpottedFlags submission={submission} can={can} onChanged={onChanged} />, file(), ["confirm_flag", "dismiss_flag"]);
    const confirm = await screen.findByRole("button", { name: /^Confirm/ });
    await lostFirst("confirmFlag", "flag.decided", () => confirm);
    await userEvent.click(confirm);
    await row("You confirmed the flag. Tier, score and open items are unchanged.");
    const now = triage(score("b", "65"), { earlier: [score("a", "50")] });
    then(now);
    await userEvent.click(await screen.findByRole("button", { name: /^Dismiss/ }));
    await userEvent.type(screen.getByRole("textbox"), "Repaired since");
    await userEvent.click(screen.getAllByRole("button", { name: /^Dismiss/ }).at(-1)!);
    await row("You dismissed the flag; it no longer counts. Score: ~~50~~ **65**. The tier is still Considered and 5 items are still open.");
    expect(api.confirmFlag).toHaveBeenCalledTimes(2);
  });

  it("recovers a lost answer for each flag by its own identity and decision", async () => {
    const flag = (status: string) => ({ flags: [{ id: "f1", status, is_current: true, counts: status !== "dismissed", evidence: "verified", statement: "A gate is broken", quote: "gate broken", page: 1, document_id: null, passage: { id: "p", locator: "D1", text: "Gates" }, version_number: 1, model: "test", spotted_at: "2026-12-20T09:00:00Z" }], last_reading: null, current_version_number: 1, can_read_again: false }) as unknown as Flags;
    vi.mocked(api.spottedFlags).mockResolvedValue(flag("recorded"));
    vi.spyOn(api, "confirmFlag").mockResolvedValue(flag("confirmed"));
    vi.spyOn(api, "dismissFlag").mockResolvedValue(flag("dismissed"));
    show(({ submission, can, onChanged }) => <SpottedFlags submission={submission} can={can} onChanged={onChanged} />, file(), ["confirm_flag", "dismiss_flag"]);
    const confirm = await screen.findByRole("button", { name: /^Confirm/ });
    const other = { ...flag("confirmed").flags[0]!, id: "f2" };
    vi.mocked(api.spottedFlags).mockResolvedValueOnce({ ...flag("recorded"), flags: [...flag("recorded").flags, other] });
    await lostFirst("confirmFlag", "flag.decided", () => confirm);
    lost("confirmFlag");
    vi.mocked(api.spottedFlags).mockResolvedValue(flag("confirmed"));
    await userEvent.click(confirm);
    await row("You confirmed the flag. Tier, score and open items are unchanged.");
    const now = triage(score("b", "65"), { earlier: [score("a", "50")] });
    then(now);
    await userEvent.click(await screen.findByRole("button", { name: /^Dismiss/ }));
    await userEvent.type(screen.getByRole("textbox"), "Repaired since");
    await keepInput("dismissFlag", screen.getAllByRole("button", { name: /^Dismiss/ }).at(-1)!, "Repaired since");
    await lostFirst("dismissFlag", "flag.decided", () => screen.getAllByRole("button", { name: /^Dismiss/ }).at(-1)!);
    expect(screen.getByLabelText("Why it is dismissed")).toHaveValue("Repaired since");
    vi.mocked(api.dismissFlag).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    vi.mocked(api.spottedFlags).mockResolvedValue(flag("dismissed"));
    await userEvent.click(screen.getAllByRole("button", { name: /^Dismiss/ }).at(-1)!);
    await row("You dismissed the flag; it no longer counts. Score: ~~50~~ **65**. The tier is still Considered and 5 items are still open.");
    expect(api.confirmFlag).toHaveBeenCalledTimes(2);
  });
});

describe("the endorsements and the outcome", () => {
  const pick = (code: string, selected: boolean, recommended = true) => ({ selection: { id: code, endorsement: { id: code, code }, selected, recommended, reason: null, line: "excess" }, name: `Endorsement ${code}`, rule: null, changed_by: null });
  const handoff = (...selections: object[]) => ({
    version_number: 3, current_version_number: 3, version_is_current: true, ran_at: "2026-12-29T15:00:00Z", waiting: null, stale: [], handed_off: null, outcomes: [], quote_snapshot: null,
    lines: [{ line: "excess", label: "Excess", selections, could_not_evaluate: [], could_not_evaluate_labels: [] }], catalogue: [{ id: "9", code: "9" }],
  }) as unknown as Handoff;
  const review = file({ stage: "in_review", stage_label: "In review" });

  it.each([
    ["sendOnToReview", "send_on_to_review", "Send on to review", "in_review"],
    ["decline", "decline", "Decline", "declined"],
    ["withdraw", "withdraw", "Withdraw", "withdrawn"],
    ["handOff", "hand_off", "Hand off ready for rating", "ready_for_rating"],
  ] as const)("keeps the words for %s until the decision is known", async (method, permission, name, stage) => {
    const handingOff = method === "handOff";
    const current = handingOff ? review : file();
    const lost = new TypeError("Failed to fetch");
    vi.spyOn(api, "handoff").mockResolvedValue(handoff(pick("1", true)));
    vi.spyOn(api, method).mockRejectedValueOnce(new ApiError(409, "Cannot save")).mockRejectedValue(lost);
    vi.spyOn(api, "submission").mockResolvedValueOnce(current).mockRejectedValueOnce(lost)
      .mockResolvedValue(file({ version: 8, stage, stage_label: stage }));
    vi.mocked(api.activity).mockResolvedValue([logged("submission.stage_changed", { to_stage: stage })]);
    show(handingOff ? ENDORSEMENTS! : TriagePanel, current, [permission], handingOff ? "endorsements" : "triage");
    if (!handingOff) await userEvent.click(await screen.findByRole("button", { name: name + "…" }));
    const box = handingOff ? await screen.findByLabelText("Note for the log (optional)") : screen.getByPlaceholderText("Why, for the log");
    await userEvent.type(box, "Reviewed today");
    for (const message of ["Cannot save", "Could not confirm"]) {
      await userEvent.click(screen.getByRole("button", { name }));
      await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(message));
      expect(box).toHaveValue("Reviewed today");
      expect(changes()).toEqual([]);
    }
    await userEvent.click(screen.getByRole("button", { name }));
    await waitFor(() => expect(lastChange.get()?.marks.stage?.now).toBe(stage));
    expect(api[method]).toHaveBeenLastCalledWith("s1", "Reviewed today", 7);
  });

  it.each(["Remove", "Add back", "Add"])("keeps the reason until %s is saved, including a refusal and no reply", async (verb) => {
    const remove = verb === "Remove";
    const add = verb === "Add";
    const previous = handoff(pick("1", true), pick("4", remove));
    vi.spyOn(api, "handoff").mockResolvedValue(previous);
    let refuse!: () => void;
    vi.spyOn(api, "adjustEndorsement").mockReturnValueOnce(new Promise((_, reject) => {
      refuse = () => reject(new ApiError(409, "Cannot adjust"));
    })).mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "submission").mockRejectedValueOnce(new TypeError("Failed to fetch")).mockResolvedValue(file({ version: 8 }));
    vi.mocked(api.activity).mockResolvedValue([logged(remove ? "handoff.endorsement_removed" : "handoff.endorsement_added")]);
    show(ENDORSEMENTS!, review, ["adjust_endorsements"], "endorsements");
    await userEvent.click((await screen.findAllByRole("button", { name: add ? "Add an endorsement…" : verb + "…" })).at(-1)!);
    const reason = screen.getByPlaceholderText("Why, for the log");
    await userEvent.type(reason, "New terms");
    const save = screen.getByRole("button", { name: verb });
    if (add) {
      await userEvent.click(save);
      expect(api.adjustEndorsement).not.toHaveBeenCalled();
      await userEvent.selectOptions(screen.getByRole("combobox"), "9");
    }
    await userEvent.click(save);
    expect(await screen.findByText("Saving")).toBeVisible();
    expect(save).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Remove…" })).toBeDisabled();
    expect(reason).toHaveValue("New terms");
    act(() => refuse());
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed. Cannot adjust.");
    expect(reason).toHaveValue("New terms");
    await userEvent.click(save);
    const retry = await screen.findByRole("button", { name: "Try again" });
    expect(reason).toHaveValue("New terms");
    expect(changes()).toEqual([]);
    vi.mocked(api.activity).mockResolvedValue([system, logged(remove ? "handoff.endorsement_removed" : "handoff.endorsement_added")]);
    await userEvent.click(retry);
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
    expect(changes()).toEqual([]);
    expect(reason).toHaveValue("New terms");
    if (add) expect(screen.getByRole("combobox")).toHaveValue("9");
    vi.mocked(api.handoff).mockResolvedValue(handoff(pick("1", true), pick(add ? "9" : "4", !remove, !add)));
    await userEvent.click(save);
    await waitFor(() => expect(changes()[0]).toContain(remove ? "You removed" : "You added"));
    expect(reason).not.toBeInTheDocument();
    expect(api.adjustEndorsement).toHaveBeenCalledTimes(3);
  });

  it("one endorsement less, and the number on its line", async () => {
    vi.spyOn(api, "handoff").mockResolvedValue(handoff(pick("1", true), pick("4", true)));
    vi.spyOn(api, "adjustEndorsement").mockResolvedValue(handoff(pick("1", true), pick("4", false)));
    show(ENDORSEMENTS!, review, ["adjust_endorsements"], "endorsements");
    await userEvent.click((await screen.findAllByRole("button", { name: "Remove…" }))[1]!);
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Not needed");
    await lostFirst("adjustEndorsement", "handoff.endorsement_removed", () => screen.getByRole("button", { name: "Remove" }));
    expect(screen.getByPlaceholderText("Why, for the log")).toHaveValue("Not needed");
    lost("adjustEndorsement");
    vi.mocked(api.handoff).mockResolvedValue(handoff(pick("1", true), pick("4", false)));
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    await row("You removed “Endorsement 4”. Excess: ~~2~~ **1** endorsement.");
    expect(screen.getByRole("heading", { name: "What changed" }).parentElement).toHaveClass("mt-2");
    vi.mocked(api.adjustEndorsement).mockResolvedValue(handoff(pick("1", true), pick("4", true)));
    await userEvent.click(await screen.findByRole("button", { name: "Add back…" }));
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "After all");
    await userEvent.click(screen.getByRole("button", { name: "Add back" }));
    await row("You added back “Endorsement 4”. Excess: ~~1~~ **2** endorsements.");
    vi.mocked(api.adjustEndorsement).mockResolvedValue(handoff(pick("1", true), pick("4", true), pick("9", true, false)));
    await userEvent.click(screen.getByRole("button", { name: "Add an endorsement…" }));
    await userEvent.selectOptions(screen.getByRole("combobox"), "9");
    await userEvent.type(screen.getByPlaceholderText("Why, for the log"), "Asked for");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    await row("You added “Endorsement 9”. Excess: ~~2~~ **3** endorsements.");
  });

  it.each([
    [{ newly_recommended: [{ words: "Endorsement 7 on excess" }], no_longer_recommended: [{ words: "Endorsement 1 on excess" }] },
      "Newly recommended: Endorsement 7 on excess. No longer recommended: Endorsement 1 on excess."],
    [{ newly_recommended: [{ words: "Endorsement 7 on excess" }], no_longer_recommended: [] }, "Newly recommended: Endorsement 7 on excess."],
    [{ newly_recommended: [], no_longer_recommended: [{ words: "Endorsement 1 on excess" }] }, "No longer recommended: Endorsement 1 on excess."],
    [{ newly_recommended: [], no_longer_recommended: [] }, "Nothing changed: the same endorsements are recommended."],
  ])("run again: what came and went, and what was kept", async (differs, words) => {
    vi.spyOn(api, "handoff").mockResolvedValue(handoff(pick("1", true)));
    vi.spyOn(api, "runEndorsementsAgain").mockResolvedValue({ version_number: 4, kept: [{ words: "Endorsement 4 on excess" }], ...differs, handoff: handoff(pick("1", true)) } as never);
    show(ENDORSEMENTS!, review, ["adjust_endorsements"], "endorsements");
    await userEvent.click(await screen.findByRole("button", { name: "Run the recommendations again" }));
    await row(`Ran again under endorsement rules v4. ${words} Your changes, kept: Endorsement 4 on excess.`);
  });

  it.each([
    ["rescore", "2026-12-29T15:00:00Z"], ["rescore", "2026-12-29T14:59:00Z"], ["rescore", null],
    ["review_started", "2026-12-29T15:01:00Z"],
  ])("a previous run is not this click (trigger %s at %s)", async (trigger, ran_at) => {
    const previous = handoff(pick("1", true));
    vi.spyOn(api, "handoff").mockResolvedValueOnce(previous).mockResolvedValue({ ...previous, ran_at });
    vi.spyOn(api, "runEndorsementsAgain").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "submission").mockResolvedValue(file({ version: 8 }));
    vi.mocked(api.activity).mockResolvedValue([system, logged("handoff.recommended", { trigger }), logged("rules.evaluated", { trigger })]);
    show(ENDORSEMENTS!, review, ["adjust_endorsements"], "endorsements");
    await userEvent.click(await screen.findByRole("button", { name: "Run the recommendations again" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
    expect(changes()).toEqual([]);
  });

  it.each([true, false])("a first recommendation run needs a date after a lost reply (saved %s)", async (saved) => {
    const result = handoff(pick("1", true));
    const empty = { ...result, ran_at: null, version_number: null, lines: [] };
    vi.spyOn(api, "handoff").mockResolvedValueOnce(empty).mockResolvedValue(saved ? result : empty);
    vi.spyOn(api, "runEndorsementsAgain").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "submission").mockResolvedValue(file({ version: 8 }));
    vi.mocked(api.activity).mockResolvedValue([system, logged("handoff.recommended", { trigger: "rescore" })]);
    show(ENDORSEMENTS!, review, ["adjust_endorsements"], "endorsements");
    await userEvent.click(await screen.findByRole("button", { name: "Run the recommendations" }));
    if (saved) await row("The recommendations were run again.");
    else expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
  });

  it("run again: refused says why, and without an answer, but saved, says only that", async () => {
    vi.spyOn(api, "handoff").mockResolvedValue(handoff(pick("1", true)));
    vi.spyOn(api, "runEndorsementsAgain").mockRejectedValueOnce(new ApiError(409, "The rules are being replaced"))
      .mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "submission").mockResolvedValue({ version: 8 } as never);
    vi.mocked(api.activity).mockResolvedValue([logged("handoff.recommended", { trigger: "rescore" }), logged("rules.evaluated", { trigger: "rescore" })]);
    show(ENDORSEMENTS!, review, ["adjust_endorsements"], "endorsements");
    await userEvent.click(await screen.findByRole("button", { name: "Run the recommendations again" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed. The rules are being replaced.");
    expect(changes()).toEqual([]);
    const later = { ...handoff(pick("9", true)), ran_at: "2026-12-29T15:01:00Z" };
    vi.mocked(api.handoff).mockResolvedValue(later);
    await userEvent.click(screen.getByRole("button", { name: "Run the recommendations again" }));
    await row("The recommendations were run again.");
    expect(client.getQueryData(["handoff", "s1"])).toEqual(later);
  });

  it.each([
    ["ready_for_rating", "bound", "bound", true, "same"],
    ["triaged", "in_review", "bound", false, "same"],
    ["triaged", "declined", "bound", false, "same"],
    ["in_review", "bound", "bound", false, "same"],
    ["ready_for_rating", "lost", "bound", false, "same"],
    ["ready_for_rating", "bound", "quoted", false, "same"],
    ["ready_for_rating", "bound", "bound", false, "other actor"],
    ["ready_for_rating", "bound", "bound", false, "other date"],
  ] as const)("recovers only the outcome behind this move from %s to %s over %s (%s, %s)", async (from, to, kind, own, different) => {
    const ready = file({ stage: "ready_for_rating", stage_label: "Ready for rating" });
    vi.spyOn(api, "handoff").mockResolvedValue(handoff(pick("1", true)));
    vi.spyOn(api, "recordOutcome").mockImplementation(async (_, input) => {
      if (own) vi.mocked(api.handoff).mockResolvedValue({ ...handoff(pick("1", true)), outcomes: [
        { id: "bound", kind: "bound", occurred_on: input.occurred_on, premium: null, line_premiums: [],
          occurred_at: null, source: "person", recorded_by: { ...PRIYA, title: "" }, note: null, import_id: null, lines_unknown: 2 },
      ] });
      vi.mocked(api.activity).mockResolvedValue([
        logged("submission.stage_changed", { from_stage: from, to_stage: to }, different === "other actor" ? "Halima Osei" : PRIYA.name),
        logged("outcome.recorded", { kind, occurred_on: different === "other date" ? "2026-11-01" : input.occurred_on }),
        logged("outcome.recorded", { kind: "quoted", occurred_on: input.occurred_on }),
      ]);
      throw new TypeError("Failed to fetch");
    });
    vi.spyOn(api, "submission").mockResolvedValue(file({ stage: to, stage_label: "Bound", version: 8 }));
    show(OUTCOMES!, ready, ["record_outcome"], "outcomes");
    const form = await screen.findByRole("form", { name: "Record an outcome" });
    await userEvent.selectOptions(within(form).getAllByRole("combobox")[0]!, "bound");
    await userEvent.click(within(form).getByRole("button", { name: "Record bound" }));
    if (own) await waitFor(() => expect(changes()).toEqual([expect.stringContaining("**bound on ")]));
    else {
      expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
      expect(changes()).toEqual([]);
    }
    expect(api.recordOutcome).toHaveBeenCalledTimes(1);
  });

  it("shows the outcomes alone without permission to record one", async () => {
    vi.spyOn(api, "handoff").mockResolvedValue(handoff(pick("1", true)));
    show(OUTCOMES!, file({ stage: "ready_for_rating" }), [], "outcomes");
    expect(await screen.findByText("No outcome recorded yet.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Record quoted" })).toBeNull();
  });

  it.each(["missing", "kind", "date", "stage", "saved"])("claims a quoted outcome only with a matching new record (%s)", async (state) => {
    const ready = file({ stage: "ready_for_rating", stage_label: "Ready for rating" });
    const prior: Handoff["outcomes"] = state === "saved" ? [{
      id: "i1", kind: "indicated", occurred_on: "2026-01-05", premium: "12400.25", line_premiums: [],
      occurred_at: null, source: "person", recorded_by: { ...PRIYA, title: "" }, note: null, import_id: null, lines_unknown: 2,
    }] : [];
    vi.spyOn(api, "handoff").mockResolvedValue({ ...handoff(pick("1", true)), outcomes: prior });
    vi.spyOn(api, "submission").mockResolvedValue({ ...ready, version: 8, stage: state === "stage" ? "bound" : ready.stage });
    vi.spyOn(api, "recordOutcome").mockImplementation(async (_, input) => {
      const day = state === "date" ? "2026-01-02" : input.occurred_on;
      if (state !== "missing") vi.mocked(api.handoff).mockResolvedValue({ ...handoff(pick("1", true)), outcomes: [...prior, {
        id: "q1", kind: state === "kind" ? "indicated" : "quoted", occurred_on: day,
        premium: input.premium, line_premiums: [], occurred_at: null, source: "person", recorded_by: { ...PRIYA, title: "" },
        note: null, import_id: null, lines_unknown: 2,
      }] });
      vi.mocked(api.activity).mockResolvedValue([system, logged("outcome.recorded", { kind: input.kind, occurred_on: input.occurred_on })]);
      throw new TypeError("Failed to fetch");
    });
    show(OUTCOMES!, ready, ["record_outcome"], "outcomes");
    const save = await screen.findByRole("button", { name: "Record quoted" });
    fireEvent.change(screen.getByLabelText("Date"), { target: { value: "2026-01-05" } });
    const amount = screen.getAllByRole("textbox")[0]!;
    await userEvent.type(amount, "12345.67");
    await userEvent.type(screen.getByLabelText("Note"), "From the broker");
    if (state === "missing") await keepInput("recordOutcome", save, "12345.67");
    await userEvent.click(save);
    if (state === "saved") {
      await waitFor(() => expect(changes()).toEqual([expect.stringMatching(/^New: .*quoted on .*, \$12,345\.67/)]));
      return;
    }
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
    expect(amount).toBeInTheDocument();
    expect(amount).toHaveValue("12345.67");
    expect(screen.getByLabelText("Date")).toHaveValue("2026-01-05");
    expect(screen.getByLabelText("Note")).toHaveValue("From the broker");
    expect(changes()).toEqual([]);
  });

  it("an outcome, and where the file went by it", async () => {
    const ready = file({ stage: "ready_for_rating", stage_label: "Ready for rating" });
    vi.spyOn(api, "handoff").mockResolvedValue(handoff(pick("1", true)));
    vi.spyOn(api, "recordOutcome").mockResolvedValue(file({ stage: "bound", stage_label: "Bound" }));
    show(OUTCOMES!, ready, ["record_outcome"], "outcomes");
    const form = await screen.findByRole("form", { name: "Record an outcome" });
    await userEvent.selectOptions(within(form).getAllByRole("combobox")[0]!, "bound");
    const date = formatDate(within(form).getByLabelText<HTMLInputElement>("Date").value);
    await userEvent.click(within(form).getByRole("button", { name: "Record bound" }));
    await row(`New: **bound on ${date}.** Stage: ~~Ready for rating~~ **Bound**. In the work queue it is now under Bound, in “History and all files”.`);
    expect(lastChange.get()?.marks).toEqual({ stage: { was: "Ready for rating", now: "Bound" } });
  });

  it("after an outcome nothing typed for the next one is lost: it is said, and the form is free, only with the new list", async () => {
    const ready = file({ stage: "ready_for_rating", stage_label: "Ready for rating" });
    const quoted = { id: "q1", kind: "quoted", occurred_on: "2026-12-29", occurred_at: null, premium: "18450.75", line_premiums: [], source: "user", recorded_by: null, note: null };
    vi.spyOn(api, "handoff").mockResolvedValue(handoff(pick("1", true)));
    vi.spyOn(api, "recordOutcome").mockResolvedValue(ready);
    show(OUTCOMES!, ready, ["record_outcome"], "outcomes");
    let arrived!: () => void;
    const save = await screen.findByRole("button", { name: "Record quoted" });
    const today = screen.getByLabelText<HTMLInputElement>("Date").value;
    const date = "2026-12-15";
    fireEvent.change(screen.getByLabelText("Date"), { target: { value: date } });
    fireEvent.change(screen.getByLabelText("Time (optional)"), { target: { value: "10:25" } });
    await userEvent.type(screen.getByLabelText("Note"), "As reported");
    await userEvent.type(screen.getByLabelText("Premium for excess"), "9225.50");
    await userEvent.type(screen.getAllByRole("textbox")[0]!, "18450.75");
    vi.mocked(api.handoff).mockReturnValue(new Promise((resolve) => { arrived = () => resolve({ ...handoff(pick("1", true)), outcomes: [{ ...quoted, occurred_on: date }] } as never); }));
    await userEvent.click(save);
    await waitFor(() => expect(api.handoff).toHaveBeenCalledTimes(2));
    expect(changes()).toEqual([]);
    expect(save).toBeDisabled();
    expect(screen.getByLabelText("Premium as reported")).toBeDisabled();
    expect(screen.getByLabelText("Premium as reported")).toHaveValue("18450.75");
    expect(screen.getByLabelText("Note")).toBeDisabled();
    act(() => arrived());
    await row(`New: **quoted on ${formatDate(date)}, $18,450.75.**`);
    expect(lastChange.get()?.marks).toEqual({});
    expect(await screen.findByRole("button", { name: "Record bound" })).toBeEnabled();
    expect(screen.getByLabelText("Outcome")).toHaveValue("bound");
    expect(screen.getByLabelText("Date")).toHaveValue(today);
    expect(screen.getByLabelText("Time (optional)")).toHaveValue("");
    expect(screen.getByLabelText("Note")).toHaveValue("");
    expect(screen.getByLabelText("Premium for excess")).toHaveValue("");
    const premium = screen.getAllByRole("textbox")[0]!;
    expect(premium).toHaveValue("");
    await userEvent.type(premium, "42375.50");
    await new Promise((done) => setTimeout(done, 50));
    expect(premium).toBeInTheDocument();
    expect(premium).toHaveValue("42375.50");
  });
});

describe("a wait", () => {
  it.each([
    ["broker", "the broker", "submission.waiting_on_broker", "submission.broker_replied"],
    ["underwriter", "the underwriter", "submission.waiting_on", "submission.waiting_ended"],
  ])("reads the entries when both replies about a wait on %s were lost", async (party, label, set, clear) => {
    const parties = [{ value: "broker", label: "the broker" }, { value: "underwriter", label: "the underwriter" }];
    const wait = { party, party_words: label, thing: "plans", since: "2026-12-29", due_on: null };
    vi.spyOn(api, "waitingOn").mockResolvedValue({ current: null, parties } as never);
    vi.spyOn(api, "submission").mockResolvedValue(file({ version: 8 }));
    vi.spyOn(api, "setWaitingOn").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "clearWaitingOn").mockRejectedValue(new TypeError("Failed to fetch"));
    show(WaitingControl, file(), ["set_waiting_on"], "findings");
    await userEvent.click(await screen.findByRole("button", { name: "Record who you’re waiting for" }));
    await userEvent.selectOptions(screen.getByLabelText("Waiting for"), party);
    await userEvent.type(screen.getByLabelText("What do you need? (required)"), "plans");
    await keepInput("setWaitingOn", screen.getByRole("button", { name: "Save" }), "plans");
    vi.mocked(api.waitingOn).mockResolvedValue({ current: wait, parties } as never);
    vi.mocked(api.activity).mockResolvedValue([logged(set)]);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await row(`New: **the file waits on ${label} for plans.**`);
    const button = await screen.findByRole("button", { name: "Clear wait" });
    vi.mocked(api.waitingOn).mockResolvedValue({ current: null, parties } as never);
    vi.mocked(api.activity).mockResolvedValue([logged(clear), logged(set)]);
    await userEvent.click(button);
    await row(`The wait on ${label} has ended.`);
  });

  it.each(["missing", "party", "thing", "due", "same wait", "opposite entry", "end", "end with opposite entry"])(
    "a previous wait is not this click (%s)", async (state) => {
      const end = state.startsWith("end");
      const parties = [{ value: "broker", label: "the broker" }];
      const wait = { party: "broker", party_words: "the broker", thing: "plans", since: "2026-12-20", due_on: "2027-01-06" };
      const current = end || state === "same wait" ? wait : null;
      vi.spyOn(api, "waitingOn").mockResolvedValue({ current, parties } as never);
      vi.spyOn(api, "submission").mockResolvedValue(file({ version: 8 }));
      vi.spyOn(api, "setWaitingOn").mockRejectedValue(new TypeError("Failed to fetch"));
      vi.spyOn(api, "clearWaitingOn").mockRejectedValue(new TypeError("Failed to fetch"));
      const ended = end !== state.endsWith("opposite entry");
      vi.mocked(api.activity).mockResolvedValue([system, logged(ended ? "submission.broker_replied" : "submission.waiting_on_broker")]);
      show(WaitingControl, file(), ["set_waiting_on"], "findings");
      if (!end) {
        await userEvent.click(await screen.findByRole("button", { name: current ? "Wait on someone else" : "Record who you’re waiting for" }));
        await userEvent.type(screen.getByLabelText("What do you need? (required)"), "plans");
        fireEvent.change(screen.getByLabelText("Due date"), { target: { value: wait.due_on } });
      }
      const submit = await screen.findByRole("button", { name: end ? "Clear wait" : "Save" });
      const after = state === "missing" || state === "end with opposite entry" ? null
        : { ...wait, ...({ party: { party: "insured" }, thing: { thing: "photos" }, due: { due_on: null } }[state]) };
      vi.mocked(api.waitingOn).mockResolvedValue({ current: after, parties } as never);
      await userEvent.click(submit);
      expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed.");
      expect(changes()).toEqual([]);
      if (!end) {
        expect(screen.getByLabelText("What do you need? (required)")).toHaveValue("plans");
        expect(screen.getByLabelText("Due date")).toHaveValue(wait.due_on);
      }
    },
  );

  it("names the default broker while the list of parties is still on its way", async () => {
    vi.spyOn(api, "waitingOn").mockReturnValue(new Promise(() => {}));
    vi.spyOn(api, "setWaitingOn").mockResolvedValue(file());
    show(WaitingControl, file(), ["set_waiting_on"], "findings");
    await userEvent.click(await screen.findByRole("button", { name: "Record who you’re waiting for" }));
    await userEvent.type(screen.getByLabelText("What do you need? (required)"), "photos.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await row("New: **the file waits on the broker for photos.**");
  });

  it("waits for the save, then names the chosen party and leaves out the date when none was given", async () => {
    const parties = [{ value: "broker", label: "the broker" }, { value: "insured", label: "the insured" }];
    vi.spyOn(api, "waitingOn").mockResolvedValue({ current: null, parties } as never);
    let finish!: (s: SubmissionDetail) => void;
    vi.spyOn(api, "setWaitingOn").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    show(WaitingControl, file(), ["set_waiting_on"], "findings");
    await userEvent.click(await screen.findByRole("button", { name: "Record who you’re waiting for" }));
    const save = screen.getByRole("button", { name: "Save" });
    expect(save).toBeDisabled();
    expect(screen.queryByText("Saving")).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Waiting for"), "insured");
    await userEvent.type(screen.getByLabelText("What do you need? (required)"), "photos");
    await userEvent.click(save);
    await screen.findByText("Saving");
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    expect(save).toBeDisabled();
    expect(changes()).toEqual([]);
    await act(async () => finish(file()));
    await row("New: **the file waits on the insured for photos.**");
  });

  it("a copy outside Findings leaves the row to Findings", async () => {
    vi.spyOn(api, "waitingOn").mockResolvedValue({ current: null, parties: [] } as never);
    lastChange.set({ file: "s1", time: 1, at: "findings/wait", seen: {}, did: ["The wait has ended."], followed: [], marks: {} });
    show(WaitingControl, file(), ["set_waiting_on"], "drafts");
    await screen.findByRole("button", { name: "Record who you’re waiting for" });
    expect(changes()).toEqual([]);
  });

  it("recorded and ended, and where the file is in the queue only when that moved", async () => {
    const wait = { party: "broker", party_words: "the broker", thing: "loss runs", since: "2026-12-29", due_on: "2027-01-06", overdue: false };
    const parties = [{ value: "broker", label: "the broker" }, { value: "insured", label: "the insured" }];
    vi.spyOn(api, "waitingOn").mockResolvedValue({ current: null, parties } as never);
    const review = file({ stage: "in_review", stage_label: "In review" });
    const held = file({ stage: "in_review", stage_label: "In review", waiting_on_broker_since: "2026-12-29" });
    vi.spyOn(api, "setWaitingOn").mockResolvedValue(held);
    show(({ submission, can, onChanged }) => <WaitingControl submission={submission} can={can} onChanged={onChanged} />, review, ["set_waiting_on"], "findings");
    await userEvent.click(await screen.findByRole("button", { name: "Record who you’re waiting for" }));
    await userEvent.type(screen.getByLabelText("What do you need? (required)"), "loss runs");
    fireEvent.change(screen.getByLabelText("Due date"), { target: { value: "2027-01-06" } });
    vi.mocked(api.waitingOn).mockResolvedValue({ current: wait, parties } as never);
    await userEvent.click(within(screen.getByRole("form", { name: "Record a wait" })).getAllByRole("button")[0]!);
    expect(api.setWaitingOn).toHaveBeenCalledWith("s1", "broker", "loss runs", "2027-01-06");
    await row("New: **the file waits on the broker for loss runs, until Jan 6.** In the work queue it is now under Waiting on broker.");
    vi.spyOn(api, "clearWaitingOn").mockRejectedValueOnce(new ApiError(409, "This wait has ended")).mockResolvedValue(review);
    await userEvent.click(await screen.findByRole("button", { name: "Clear wait" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed. This wait has ended.");
    await userEvent.click(screen.getByRole("button", { name: "Clear wait" }));
    // On this page the file was never under "Waiting on broker": nothing is said about the queue.
    await row("The wait on the broker has ended.");
    act(() => lastChange.set(null));
    cleanup();
    show(({ submission, can, onChanged }) => <WaitingControl submission={submission} can={can} onChanged={onChanged} />, held, ["set_waiting_on"], "findings");
    const clear = await screen.findByRole("button", { name: "Clear wait" });
    vi.mocked(api.waitingOn).mockResolvedValue({ current: null, parties } as never);
    await userEvent.click(clear);
    await row("The wait on the broker has ended. In the work queue the file is under In review again.");
    await userEvent.click(await screen.findByRole("button", { name: "Record who you’re waiting for" }));
    await userEvent.type(screen.getByLabelText("What do you need? (required)"), "photos");
    await userEvent.click(within(screen.getByRole("form", { name: "Record a wait" })).getAllByRole("button")[0]!);
    expect(api.setWaitingOn).toHaveBeenLastCalledWith("s1", "broker", "photos", null);
  });

  it("a refusal of the one goes when the other is saved", async () => {
    const held = file({ stage: "in_review", stage_label: "In review", waiting_on_broker_since: "2026-12-29" });
    const wait = { party: "broker", party_words: "the broker", thing: "loss runs", since: "2026-12-29", due_on: null, overdue: false };
    vi.spyOn(api, "waitingOn").mockResolvedValue({ current: wait, parties: [{ value: "broker", label: "the broker" }] } as never);
    const no = () => new ApiError(409, "Not now");
    vi.spyOn(api, "clearWaitingOn").mockRejectedValueOnce(no()).mockResolvedValue(held);
    vi.spyOn(api, "setWaitingOn").mockResolvedValueOnce(held).mockRejectedValue(no());
    show(({ submission, can, onChanged }) => <WaitingControl submission={submission} can={can} onChanged={onChanged} />, held, ["set_waiting_on"], "findings");
    const end = async () => userEvent.click(await screen.findByRole("button", { name: "Clear wait" }));
    const record = async () => {
      await userEvent.click(await screen.findByRole("button", { name: "Wait on someone else" }));
      await userEvent.type(screen.getByLabelText("What do you need? (required)"), "photos{Enter}");
    };
    for (const [first, second] of [[end, record], [record, end]]) {
      await first!();
      expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed. Not now.");
      await second!();
      await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    }
  });
});

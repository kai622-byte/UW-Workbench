import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, type ActivityEvent, type Findings, type Handoff, type NeedsYou, type SubmissionDetail, type Triage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { NEEDS_YOU } from "@/lib/needs-you";
import { lastChange } from "@/lib/what-changed";
import { aiCheck } from "@/test/ai-check";
import { changes } from "@/test/changed";
import { nexts } from "@/test/next";

import { FirstCard } from "./first-card";
import { RISK_TOPICS } from "./risk";
import type { Decided } from "./shared";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { ...reader, organisation: { id: "o1" }, permissions: ["submission:claim"] } }) }));

const AT = "2026-12-29T15:00:00Z";
const WHEN = formatDateTime(AT);
const PRIYA = { id: "priya", name: "Priya Venkataraman" };
let reader = PRIYA;
const HALIMA = { id: "halima", name: "Halima Osei" };

const moved = (to: string, by: string | null = PRIYA.name, details: object = {}): ActivityEvent => ({
  id: to, occurred_at: AT, actor_type: by ? "user" : "system", actor_name: by ?? "workflow",
  action: "submission.stage_changed", summary: "Moved", details: { to_stage: to, ...details },
});
const findings = {
  missing: [
    { kind: "proposed_value", field: "insured.sic_code", line: null, label: "SIC code is unconfirmed" },
    { kind: "loss_run_year", field: null, line: "excess", label: "Excess loss run for 2024" },
  ],
  unevaluated: [{ name: "Habitational", missing_labels: ["year built"] }],
  notes: [{ text: "Ask about the roof" }], documents: [{ kind: "document", field: null, line: null, label: "Named insureds" }],
  needs_attention: 17,
} as unknown as Findings;
const recommended = (n: number) => ({
  ran_at: AT, version_number: 1, waiting: null,
  lines: [{ line: "excess", label: "Excess", could_not_evaluate: [], selections: Array.from({ length: n + 2 }, (_, i) => ({ selection: { recommended: i < n } })) }],
}) as unknown as Handoff;

function file(stage: string, more: object = {}) {
  const action = (name: string, allowed = true) => ({ name, label: name, needs_person: true, allowed, reason: null, role_allows: true });
  return {
    id: "s1", stage, stage_label: { declined: "Declined", withdrawn: "Withdrawn", bound: "Bound", lost: "Lost", blocked: "Blocked at clearance", ready_for_rating: "Ready for rating" }[stage] ?? stage,
    stage_entered_at: "2026-12-27T11:30:00Z", assigned_underwriter: PRIYA,
    allowed_actions: ["adjust_endorsements", "hand_off", "review_facts", "copy_draft"].map((name) => action(name)),
    ...more,
  } as unknown as SubmissionDetail;
}

/** The reader's list, with this file as it says that it stands. */
const listed = (work: string[], stage = "ready_for_rating", today = "2026-12-31") =>
  ({ on: true, today, files: [{ id: "s1", stage, work }] }) as unknown as NeedsYou;

function Address() {
  const { pathname, search, hash } = useLocation();
  return <output data-testid="address">{pathname + search + hash}</output>;
}

async function show(s: SubmissionDetail, { decided = null, may = [], files = "" }: { decided?: Decided | null; may?: string[]; files?: string } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const can = (name: string) => may.includes(name) || s.allowed_actions.some((a) => (a.name as string) === name && a.allowed);
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/submissions/s1?loss_runs.page=2" + files]}>
        <FirstCard submission={s} can={can} onChanged={vi.fn()} decided={decided} claim={() => <button>Assign to me</button>} />
        <Address />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  asked = client;
  const card = (await screen.findAllByRole("region"))[0]!;
  return card;
}
let asked: QueryClient;
/** The links of the card, in order; the one that carries the label begins with it. */
const links = (card: HTMLElement) =>
  within(card).queryAllByRole("link").map((link) => link.textContent!.replace(/^Next/, "Next: "));

beforeEach(() => {
  reader = PRIYA;
  vi.spyOn(api, "activity").mockResolvedValue([]);
  vi.spyOn(api, "findings").mockResolvedValue(findings);
  vi.spyOn(api, "waitingOn").mockResolvedValue({ current: null, parties: [] });
  vi.spyOn(api, "handoff").mockResolvedValue(recommended(9));
  vi.spyOn(api, "needsYou").mockResolvedValue(listed([]));
  vi.spyOn(api, "aiCheck").mockResolvedValue(aiCheck());
  vi.spyOn(api, "triage").mockResolvedValue({ lines: [], missing: [], flags: null } as unknown as Triage);
});
afterEach(() => {
  act(() => lastChange.set(null));
  vi.restoreAllMocks();
});

describe("Continue review", () => {
  it("leads to the value to check, lists what else is open, and says that it stops nothing", async () => {
    vi.mocked(api.activity).mockResolvedValue([moved("in_review")]);
    const card = await show(file("in_review"));
    expect(await within(card).findByText("Still open (4)")).toBeVisible();
    expect(within(card).getByRole("heading", { level: 2 })).toHaveTextContent("Continue review");
    expect(within(card).getByText(`Risk review started by Priya Venkataraman on ${WHEN}`)).toBeVisible();
    expect(links(card)).toEqual(["Next: Check the value and its source", "Review broker requests"]);
    expect(within(card).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Habitational needs year built", "Ask about the roof", "Excess loss run for 2024", "Named insureds",
    ]);
    // Once: it is the next step, not one of what else is open.
    expect(within(card).getAllByText("SIC code is unconfirmed")).toHaveLength(1);
    expect(card).toHaveTextContent("Open items do not stop the hand-off.");
    expect(card).toHaveTextContent(/Open items do not stop the hand-off\.Results so far9 endorsements recommended on 1 line\. RefreshEarlier work \(0\)Nothing recorded yet/);
    // A link inside the file keeps what the other topics hold in the address.
    await userEvent.click(within(card).getByRole("link", { name: "Review broker requests" }));
    expect(screen.getByTestId("address")).toHaveTextContent("/submissions/s1?loss_runs.page=2&topic=drafts");
  });

  it.each([["", ""], ["&files=s1,s2", "&files=s1%2Cs2"]])("takes the files the person goes through along to the value, and only there: “%s”", async (files, kept) => {
    const card = await show(file("in_review"), { files });
    expect(await within(card).findByRole("link", { name: /Check the value/ })).toHaveAttribute("href", "/submissions/s1/review?field=insured.sic_code" + kept);
    cleanup();
    vi.mocked(api.activity).mockResolvedValue([moved("ready_for_rating")]);
    expect(await within(await show(file("ready_for_rating"), { files })).findByRole("link", { name: /Back to the work queue/ })).toHaveAttribute("href", "/queue");
  });

  describe("for values that a later paper gives otherwise", () => {
    const differs = (field: string, label: string, subject_id: string) =>
      ({ kind: "contradicted_value", field, subject_id, line: null, label: `${label} differs in a later document` }) as const;
    const date = differs("effective_date", "Effective date", "s1");
    const tax = differs("tax_id", "Federal tax ID", "i1");
    const at = (label: string) => screen.findByText(label, { selector: "p" });
    const lead = async (card: HTMLElement) => {
      const link = await within(card).findByRole("link", { name: "Check the value and its source" });
      await userEvent.click(link);
      return screen.getByTestId("address").textContent;
    };

    it("leads to each once, with the record it stands on, and then on for who decides nothing", async () => {
      vi.mocked(api.findings).mockResolvedValue({ ...findings, missing: [date, tax, ...findings.missing] });
      const card = await show(file("in_review"));
      expect(await at(date.label)).toBeVisible();
      expect(await lead(card)).toBe("/submissions/s1/review?field=effective_date&subjects=s1");
      expect(await at(tax.label)).toBeVisible();
      expect(await lead(card)).toBe("/submissions/s1/review?field=tax_id&subjects=i1");
      // A value nobody has confirmed yet keeps its place, as before.
      expect(await at("SIC code is unconfirmed")).toBeVisible();
      expect(await lead(card)).toBe("/submissions/s1/review?field=insured.sic_code");
      expect(await at("SIC code is unconfirmed")).toBeVisible();
      // Left as they were, both stand under what is still open, above what is missing.
      expect(within(card).getByText("Still open (6)")).toBeVisible();
      expect(within(card).getAllByRole("listitem").slice(0, 2).map((li) => li.textContent)).toEqual([date.label, tax.label]);
    });

    it("goes on to the hand-off when the last was looked at, and comes back to the rest once one is decided", async () => {
      vi.mocked(api.findings).mockResolvedValue({ ...findings, missing: [date, tax] });
      const card = await show(file("in_review"));
      await lead(card);
      await at(tax.label);
      await lead(card);
      expect(await within(card).findByText("Look through the 9 recommended endorsements, then hand the file off.")).toBeVisible();
      expect(nexts()).toEqual(["Endorsements and hand-off"]);
      expect(within(card).getAllByText(/differs in a later document/)).toHaveLength(2);
      // What the values page does when a person confirms or corrects one (`Review.test.tsx`).
      vi.mocked(api.findings).mockResolvedValue({ ...findings, missing: [tax] });
      act(() => asked.setQueryData(["looked", "s1", "values"], []));
      await act(() => asked.refetchQueries({ queryKey: ["findings", "s1"] }));
      expect(await at(tax.label)).toBeVisible();
      await lead(card);
      expect(await within(card).findByText("Look through the 9 recommended endorsements, then hand the file off.")).toBeVisible();
    });
  });

  const value = findings.missing[0]!;
  const onlyValue = { ...findings, missing: [value], unevaluated: [], notes: [], documents: [], needs_attention: 1 };
  const action = (name: string, allowed: boolean, role_allows = allowed, reason = allowed ? null : "Your role does not allow this") =>
    ({ name, allowed, role_allows, reason });

  for (const count of [1, 4]) {
    it.each([
      ["can take it", "claim", "This file is assigned to nobody. Assign it to yourself, then go on with the review."],
      ["can assign it", "assign", "Assign this file to an underwriter, at the top of this page."],
      ["cannot take it", "nobody", "Somebody who can assign files gives this one to an underwriter."],
      ["waiting", "wait", "This file waits on the broker."],
      ["held", "hold", "This file cannot be handed off yet. Clearance needs a check."],
      ["endorsements", "handoff", "Look through the 9 recommended endorsements, then hand the file off."],
    ])(`keeps the value in the list of ${count} when the row is about something else: %s`, async (_why, kind, sentence) => {
      const unassigned = ["claim", "assign", "nobody"].includes(kind);
      // A proposed value without a field cannot be a destination. The wait, hold or hand-off leads.
      const proposed = unassigned ? value : { ...value, field: null };
      const data = count === 1 ? onlyValue : { ...findings, documents: [], needs_attention: 4 };
      vi.mocked(api.findings).mockResolvedValue({ ...data, missing: [proposed, ...data.missing.slice(1)] });
      if (kind === "wait") vi.mocked(api.waitingOn).mockResolvedValue({
        current: { party: "broker", party_words: "the broker", since: "2026-12-10", due_on: null, thing: null, set_by: null, overdue: false }, parties: [],
      });
      const s = file("in_review", {
        assigned_underwriter: unassigned ? null : PRIYA,
        allowed_actions: [
          action("claim", kind === "claim"), action("assign", kind === "assign"),
          action("review_facts", kind !== "assign"), action("adjust_endorsements", !unassigned, kind !== "assign", unassigned ? "Not assigned yet" : null),
          action("hand_off", !unassigned && kind !== "hold", kind !== "assign", kind === "hold" ? "Clearance needs a check" : null),
        ],
      });
      const card = await show(s);
      expect(await within(card).findByText(sentence)).toBeVisible();
      const menu = RISK_TOPICS.find((topic) => topic.key === "findings")!.attention!(s);
      expect(menu).toBe(count === 1 ? "1 item to review" : "4 items to review");
      expect(card).toHaveTextContent(`Still open (${count})`);
      const items = within(card).getAllByRole("listitem");
      expect(items).toHaveLength(count);
      expect(items[0]).toHaveTextContent("SIC code is unconfirmed");
      expect(card).not.toHaveTextContent(/Nothing else is open|No open findings/);
    });
  }

  it("keeps the only value listed until the next step actually names it", async () => {
    let ready!: () => void;
    vi.mocked(api.waitingOn).mockReturnValue(new Promise((resolve) => {
      ready = () => resolve({ current: null, parties: [] });
    }));
    vi.mocked(api.findings).mockResolvedValue(onlyValue);
    const card = await show(file("in_review"));
    await within(card).findByText("In review since " + formatDateTime("2026-12-27T11:30:00Z"));
    expect(await within(card).findByText(/Still open|Nothing else is open/)).toHaveTextContent("Still open (1)");
    expect(within(card).getByRole("listitem")).toHaveTextContent(value.label);
    ready();
    expect(await within(card).findByText("Nothing else is open.")).toBeVisible();
    expect(within(card).queryByRole("listitem")).toBeNull();
    expect(within(card).getByText(value.label)).toBeVisible();
  });

  it.each([
    ["Priya", true, true, false, "Start here", true],
    ["Constance", true, true, true, "Next step for Priya Venkataraman", false],
    ["Dexter", true, false, false, "Start here", true],
    ["Margarethe", false, false, true, "Next step for Priya Venkataraman", false],
    ["Ignatius", false, false, false, "Next step for Priya Venkataraman", false],
  ] as const)("names the same open value for %s and links only for the person who should check it", async (name, check, decide, assign, heading, link) => {
    reader = { id: name.toLowerCase(), name };
    vi.mocked(api.findings).mockResolvedValue(onlyValue);
    const card = await show(file("in_review", { allowed_actions: [
      action("review_facts", check), action("assign", assign), action("adjust_endorsements", decide), action("hand_off", decide),
    ] }));
    const title = await within(card).findByRole("heading", { name: heading });
    expect(title.parentElement).toHaveTextContent(value.label);
    expect(links(card)).toEqual(link ? ["Next: Check the value and its source"] : []);
    expect(card).not.toHaveTextContent(/Your role does not allow this|recommended endorsements/);
    expect(card).toHaveTextContent("Nothing else is open.");
  });

  for (const held of [true, false]) {
    for (const owner of ["mine", "another", "nobody"] as const) {
      it.each([
        ["Priya", true, false],
        ["Constance", true, true],
        ["Dexter", false, false],
        ["Margarethe", false, true],
        ["Ignatius", false, false],
      ] as const)(`only promises a clear hand-off when the server says so for %s (${owner}, held=${held})`, async (name, decides, assigns) => {
        reader = { id: name.toLowerCase(), name };
        const assigned = owner === "mine" ? reader : owner === "another" ? HALIMA : null;
        const ownership = owner === "nobody" ? "No assignment" : "Assigned to a colleague";
        const may = decides && (owner === "mine" || assigns);
        const refused = !decides ? "Your role does not allow this" : may ? null : ownership;
        const hold = "Clearance needs a second look";
        vi.mocked(api.findings).mockResolvedValue({ ...findings, missing: [] });
        const card = await show(file("in_review", { assigned_underwriter: assigned, allowed_actions: [
          action("assign", assigns), action("adjust_endorsements", may, decides, refused),
          action("hand_off", may && !held, decides, decides && held ? hold : refused),
        ] }));
        const row = (await within(card).findByRole("heading", { name: /Next step|On hold/ })).parentElement!;
        if (!assigned && !may) {
          expect(row).toHaveTextContent(assigns ? "Assign this file to an underwriter" : "Somebody who can assign files");
        } else if (!decides) {
          expect(row).toHaveTextContent("Look through the 9 recommended endorsements.");
          expect(row).not.toHaveTextContent(/hand the file off|Clearance/);
        } else {
          expect(row).toHaveTextContent(held ? "This file cannot be handed off yet. Clearance needs a second look."
            : "Look through the 9 recommended endorsements, then hand the file off.");
          if (!may) expect(row).toHaveTextContent(ownership);
        }
        expect(card.textContent!.includes("Open items do not stop the hand-off.")).toBe(decides && !held);
      });
    }
  }

  it.each([true, false])("offers Manage wait only when allowed to set it (%s)", async (allowed) => {
    vi.mocked(api.waitingOn).mockResolvedValue({
      current: { party: "broker", party_words: "the broker", since: "2026-12-10", due_on: null, thing: null, set_by: null, overdue: false }, parties: [],
    });
    const card = await show(file("in_review", { allowed_actions: [action("set_waiting_on", allowed)] }));
    expect(await within(card).findByText("Waiting on the broker")).toBeVisible();
    const manage = within(card).queryByRole("link", { name: "Manage wait" });
    if (allowed) expect(manage).toHaveAttribute("href", "/submissions/s1?loss_runs.page=2&topic=findings#waiting");
    else expect(manage).toBeNull();
  });

  it("then leads to the endorsements, by their number", async () => {
    vi.mocked(api.findings).mockResolvedValue({ ...findings, missing: [], unevaluated: [], notes: [], documents: [] });
    const card = await show(file("in_review"));
    expect(await within(card).findByText("Look through the 9 recommended endorsements, then hand the file off.")).toBeVisible();
    expect(within(card).getByText("No open findings.")).toBeVisible();
    expect(links(card)).toEqual(["Next: Endorsements and hand-off"]);
  });

  it("on hold leads to the clearance, and does not say that open items stop nothing", async () => {
    vi.mocked(api.findings).mockResolvedValue({ ...findings, missing: [] });
    const s = file("in_review");
    const card = await show({ ...s, allowed_actions: s.allowed_actions.map((a) => ((a.name as string) === "hand_off" ? { ...a, allowed: false, reason: "A sanctions match is open" } : a)) });
    expect(await within(card).findByText("This file cannot be handed off yet. A sanctions match is open.")).toBeVisible();
    expect(links(card)[0]).toBe("Clearance");
    expect(card).not.toHaveTextContent("Open items do not stop the hand-off.");
    // Somebody else has to act there: no label.
    expect(nexts()).toEqual([]);
  });

  it.each(["triage", "waitingOn", "activity"] as const)("keeps the label at the row when only the %s cannot be read", async (what) => {
    vi.mocked(api[what]).mockRejectedValue(new TypeError("Failed to fetch"));
    const card = await show(file("in_review"));
    expect(await within(card).findByRole("link", { name: "Check the value and its source" })).toBeVisible();
    await waitFor(() => expect(nexts()).toEqual(["Check the value and its source"]));
  });

  it("says who sent a file on without what was missing, and their reason without the server's words", async () => {
    vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(40);
    vi.spyOn(Element.prototype, "scrollHeight", "get").mockReturnValue(100);
    const long = "The broker promised the industry type by Friday. ".repeat(5).trim();
    vi.mocked(api.activity).mockResolvedValue([moved("in_review", HALIMA.name, { reason: `sent on without the missing information: ${long}` })]);
    const card = await show(file("in_review"));
    expect(await within(card).findByText(`Sent on to review by Halima Osei on ${WHEN}`)).toBeVisible();
    const reason = within(card).getByText(`Reason: ${long}`);
    expect(reason).toHaveClass("line-clamp-2");
    await userEvent.click(within(card).getByRole("button", { name: "Show all" }));
    expect(reason).not.toHaveClass("line-clamp-2");
  });

  it("offers the whole reason only when it no longer fits, leaving focus where it is", async () => {
    let resized = () => {};
    vi.stubGlobal("ResizeObserver", class {
      constructor(private readonly callback: () => void) {}
      // The label watches the page too.
      observe(element: Element) { if (element.matches("p")) resized = this.callback; }
      disconnect() {}
    });
    try {
      const why = "The broker will send the details by Friday. The full schedule will follow next week.";
      vi.mocked(api.activity).mockResolvedValue([moved("in_review", HALIMA.name, { reason: `sent on without the missing information: ${why}` })]);
      const card = await show(file("in_review"));
      const reason = await within(card).findByText(`Reason: ${why}`);
      const all = () => within(card).queryByRole("button", { name: "Show all" });
      const link = within(card).getAllByRole("link")[0]!;
      link.focus();
      vi.spyOn(reason, "clientHeight", "get").mockReturnValue(40);
      const height = vi.spyOn(reason, "scrollHeight", "get").mockReturnValue(40);
      act(resized);
      expect(all()).toBeNull();
      height.mockReturnValue(60);
      act(resized);
      expect(all()).toBeVisible();
      expect(link).toHaveFocus();
      height.mockReturnValue(40);
      act(resized);
      expect(all()).toBeNull();
      expect(link).toHaveFocus();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it.each([
    ["nobody's name is known", () => Promise.resolve([moved("in_review", null)])],
    ["the activity cannot be read", () => Promise.reject(new TypeError("Failed to fetch"))],
  ])("invents no name when %s", async (_why, answer) => {
    vi.mocked(api.activity).mockImplementation(answer);
    const card = await show(file("in_review"));
    expect(await within(card).findByText(`In review since ${formatDateTime("2026-12-27T11:30:00Z")}`)).toBeVisible();
  });

  it("without the findings says so, leads nowhere, and reads them again on demand", async () => {
    vi.mocked(api.findings).mockRejectedValueOnce(new ApiError(503, "The database is starting", null));
    const card = await show(file("in_review"));
    expect(await within(card).findByRole("alert")).toHaveTextContent("Could not load findings. The database is starting. Try again");
    expect(links(card)).toEqual([]);
    expect(card).not.toHaveTextContent(/Still open|No open findings/);
    expect(card).toHaveTextContent("Open items do not stop the hand-off.");
    expect(card).toHaveTextContent(/Open items do not stop the hand-off\.Results so far9 endorsements recommended on 1 line\. RefreshEarlier work \(0\)Nothing recorded yet/);
    await userEvent.click(within(card).getByRole("button", { name: "Try again" }));
    expect(await within(card).findByRole("link", { name: "Check the value and its source" })).toBeVisible();
  });

  it("without the wait goes on as if there were none, and says so", async () => {
    vi.mocked(api.waitingOn).mockRejectedValue(new TypeError("Failed to fetch"));
    const card = await show(file("in_review"));
    expect(await within(card).findByRole("alert")).toHaveTextContent(
      "Could not check whether this file waits on somebody. The workbench did not answer. Try again",
    );
    expect(within(card).getByRole("link", { name: "Check the value and its source" })).toBeVisible();
  });

  it("shows the wait and the guide's suggestion for a line, each with the way to its place", async () => {
    vi.mocked(api.waitingOn).mockResolvedValue({
      current: { party: "broker", party_words: "the broker", thing: "loss runs", due_on: "2026-12-20", since: "2026-12-10", set_by: null, overdue: true }, parties: [],
    });
    vi.mocked(api.triage).mockResolvedValue({ lines: [{ line: "excess", decline_suggested: true }, { line: "property", decline_suggested: false }], flags: null, missing: [] } as unknown as Triage);
    const card = await show(file("in_review"));
    expect(await within(card).findByText(/loss runs · Since Dec 10, 2026 · Due Dec 20, 2026 \(overdue\)/)).toBeVisible();
    expect(await within(card).findByRole("link", { name: "Review XS in Triage" })).toHaveAttribute("href", "/submissions/s1?loss_runs.page=2&topic=triage#line-excess");
    expect(within(card).getByText(/^The guide suggests declining XS\./)).toBeVisible();
    // Overdue, it holds nothing: the value to check still comes first.
    expect(links(card)[0]).toBe("Next: Check the value and its source");
  });

  it("only informs on somebody else's file, and says when it had been started before", async () => {
    const s = file("in_review", { assigned_underwriter: HALIMA, allowed_actions: file("in_review").allowed_actions.map((a) => ({ ...a, allowed: (a.name as string) === "review_facts", reason: "Assigned to someone else" })) });
    const card = await show(s, { decided: { at: Date.now(), started: true, already: true } });
    expect(await within(card).findByText("Next step for Halima Osei")).toBeVisible();
    expect(within(card).getByText("This review had already been started.")).toBeVisible();
    expect(links(card)).toEqual([]);
  });

  it("after a start made here asks for the recommendations until they are there, and for nothing else twice", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true, now: new Date(AT) });
    try {
      const notYet = { version_number: null, waiting: null, ran_at: null, lines: [] } as unknown as Handoff;
      vi.mocked(api.handoff).mockResolvedValueOnce(notYet).mockResolvedValueOnce(notYet).mockResolvedValue(recommended(2));
      const card = await show(file("in_review"), { decided: { at: Date.now(), started: true, already: false } });
      await vi.advanceTimersByTimeAsync(3_100);
      expect(api.handoff).toHaveBeenCalledTimes(3);
      expect(card).toHaveTextContent("Still open");
      await vi.advanceTimersByTimeAsync(60_000);
      expect(api.handoff).toHaveBeenCalledTimes(3);
      for (const read of [api.triage, api.aiCheck]) expect(read).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("asks for recommendations that are still to come, also for who comes back a moment after the start", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.mocked(api.handoff).mockResolvedValueOnce({ version_number: null, waiting: null, ran_at: null, lines: [] } as unknown as Handoff);
      vi.mocked(api.findings).mockResolvedValue({ ...findings, missing: [] });
      const card = await show(file("in_review"));
      await vi.advanceTimersByTimeAsync(1_600);
      expect(await within(card).findByText("Look through the 9 recommended endorsements, then hand the file off.")).toBeVisible();
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not ask again for recommendations that cannot run yet, or long after the start", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const none = { version_number: null, waiting: null, ran_at: null, lines: [] } as unknown as Handoff;
      vi.mocked(api.handoff).mockResolvedValue({ ...none, waiting: "No endorsement rules are approved" });
      await show(file("in_review"));
      await vi.advanceTimersByTimeAsync(5_000);
      expect(api.handoff).toHaveBeenCalledTimes(1);
      cleanup();
      vi.mocked(api.handoff).mockResolvedValue(none);
      await show(file("in_review"), { decided: { at: Date.now() - 60_000, started: true, already: false } });
      await vi.advanceTimersByTimeAsync(5_000);
      expect(api.handoff).toHaveBeenCalledTimes(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("opened from the queue asks for nothing twice", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      await show(file("in_review"));
      await vi.advanceTimersByTimeAsync(30_000);
      for (const read of [api.activity, api.handoff, api.aiCheck, api.triage, api.findings, api.waitingOn]) expect(read).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("documents that came in", () => {
  const LOOK = "Something new came in. Look at it before you go on.";
  /** The broker's answer, or another email, as the opening of the file says it. */
  const come = (documents: boolean) => lastChange.set({
    file: "s1", time: Date.now(), at: "overview", did: ["The broker replied."], seen: {}, marks: {}, followed: [], documents,
  });
  const triaged = (more: object = {}) => file("triaged", {
    allowed_actions: ["decline", "review_facts"].map((name) => ({ name, allowed: true, role_allows: true, reason: null })), ...more,
  });
  const holds = () => vi.mocked(api.waitingOn).mockResolvedValue({
    current: { party: "broker", party_words: "the broker", since: "2026-12-10", due_on: null, thing: null, set_by: null, overdue: false }, parties: [],
  });
  const held = () => file("in_review", { allowed_actions: [
    { name: "adjust_endorsements", allowed: true, role_allows: true, reason: null },
    { name: "hand_off", allowed: false, role_allows: true, reason: "A sanctions match is open" },
  ] });

  it.each<[string, () => SubmissionDetail, string, () => void]>([
    ["to work", triaged, "Go to Triage", () => {}],
    ["to work, information missing", () => triaged({ score_state: "needs_information" }), "Review broker requests", () => {}],
    ["to work, waiting on somebody", triaged, "Back to the work queue", () => holds()],
    ["in review", () => file("in_review"), "Check the value and its source", () => {}],
    ["in review, waiting on somebody", () => file("in_review"), "Back to the work queue", () => { holds(); vi.mocked(api.findings).mockResolvedValue({ ...findings, missing: [] }); }],
    ["in review and on hold", held, "Clearance", () => vi.mocked(api.findings).mockResolvedValue({ ...findings, missing: [] })],
  ])("are the first step once, and then the file's own is: %s", async (_, s, own, given) => {
    given();
    come(true);
    const card = await show(s());
    const first = await within(card).findByRole("link", { name: "Open the documents" });
    expect(card).toHaveTextContent(`Start here${LOOK}`);
    await waitFor(() => expect(api.waitingOn).toHaveBeenCalled());
    // Once on the page: the row says that they came, the box leads to them.
    expect(screen.getAllByRole("link", { name: "Open the documents" })).toHaveLength(1);
    expect(changes()).toEqual(["The broker replied."]);
    expect(nexts()).toEqual(["Open the documents"]);
    expect(within(card).queryByRole("link", { name: own })).toBeNull();
    await userEvent.click(first);
    expect(screen.getByTestId("address")).toHaveTextContent("topic=files");
    expect(await within(card).findByRole("link", { name: own })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Open the documents" })).toBeNull();
    expect(card).not.toHaveTextContent(LOOK);
    expect(changes()).toEqual(["The broker replied."]);
  });

  it("stand before a value to check, which is then one of what is still open", async () => {
    come(true);
    const card = await show(file("in_review"));
    expect(await within(card).findByText("Still open (5)")).toBeVisible();
    await userEvent.click(await within(card).findByRole("link", { name: "Open the documents" }));
    expect(within(card).getByText("Still open (4)")).toBeVisible();
  });

  it("are there at once, also when nothing else can be read", async () => {
    vi.mocked(api.waitingOn).mockReturnValue(new Promise(() => {}));
    vi.mocked(api.findings).mockRejectedValue(new ApiError(503, "The database is starting", null));
    come(true);
    const card = await show(file("in_review"));
    expect(within(card).getByRole("link", { name: "Open the documents" })).toBeVisible();
    await waitFor(() => expect(api.findings).toHaveBeenCalled());
    await act(async () => { await new Promise((done) => setTimeout(done)); });
    await userEvent.click(within(card).getByRole("link", { name: "Open the documents" }));
    expect(await within(card).findByRole("alert")).toHaveTextContent("Could not load findings.");
  });

  it("come once more with the next ones, and an answer without any changes no step", async () => {
    come(true);
    const card = await show(file("in_review"));
    await userEvent.click(within(card).getByRole("link", { name: "Open the documents" }));
    act(() => come(false));
    expect(await within(card).findByRole("link", { name: "Check the value and its source" })).toBeVisible();
    act(() => come(true));
    expect(nexts()).toEqual(["Open the documents"]);
  });

  it.each(["received", "extracted", "cleared"])("are the only step of a file still arriving, in the row itself: %s", async (stage) => {
    come(true);
    void show(file(stage));
    const bar = document.body.appendChild(Object.assign(document.createElement("div"), { id: "next-bar" }));
    const link = await screen.findByRole("link", { name: "Open the documents" });
    expect(changes()).toEqual(["The broker replied. Open the documents"]);
    expect(nexts()).toEqual(["Open the documents"]);
    await userEvent.click(link);
    expect(screen.getByTestId("address")).toHaveTextContent("topic=files");
    expect(changes()).toEqual(["The broker replied."]);
    expect(nexts()).toEqual([]);
    bar.remove();
  });

  it.each(["blocked", "declined", "bound"])("are a plain link on a file on which nothing is left to do: %s", async (stage) => {
    come(true);
    await show(file(stage));
    expect(changes()).toEqual(["The broker replied. Open the documents"]);
    expect(nexts()).toEqual([]);
  });
});

describe("a file that is done, or ended", () => {
  it.each([
    [false, "Check the value and its source", "This file was handed off with the old value. Check the new one. If the rating uses it, change it in the rating system too."],
    [true, "Check the values and their sources", "This file was handed off with the old values. Check the new ones. If the rating uses them, change them in the rating system too."],
  ])("leads to what came back after the hand-off, each once, and then to the next file (several values: %s)", async (several, check, old) => {
    vi.mocked(api.activity).mockResolvedValue([moved("ready_for_rating")]);
    const path = "/submissions/s1/review?field=sic_code&subjects=i1";
    lastChange.set({ file: "s1", time: Date.now(), at: "overview", did: ["SIC code changed."], seen: {}, marks: {}, followed: [], value: path, several, documents: true });
    const card = await show(file("ready_for_rating"), { may: ["record_outcome"] });
    const next = async (name: string, words: string) => {
      const link = await within(card).findByRole("link", { name: new RegExp(name) });
      expect(links(card)).toEqual(["Next: " + name, "Outcomes"]);
      expect(card).toHaveTextContent(words);
      return link;
    };
    const value = await next(check, old);
    expect(value).toHaveAttribute("href", path);
    await userEvent.click(value);
    await userEvent.click(await next("Open the documents", "This came after the hand-off. If it changes the rating, enter it in the rating system too."));
    expect(screen.getByTestId("address")).toHaveTextContent("topic=files");
    await next("Back to the work queue", "This file is done for now. The next one is in your work queue.");
    act(() => lastChange.set(null));
  });

  describe("with work on it", () => {
    const DONE = "This file is done for now. The next one is in your work queue.";
    const STAYS = "This file stays in “Needs you”. The next one is in your work queue.";
    const step = () => screen.getByRole("heading", { name: "Next step" }).parentElement!.textContent!.replace("Next step", "");
    const at = async (sentence: string, name: string) => {
      await waitFor(() => expect(step()).toBe(sentence));
      expect(nexts()).toEqual([name]);
      return screen.getByRole("link", { name });
    };
    beforeEach(() => { vi.mocked(api.activity).mockResolvedValue([moved("ready_for_rating")]); });

    it.each([
      ["attention", "This file has a sanctions match. Look at it before the file is rated.", "Look at the match", "clearance"],
      ["past_due", "The date for this wait has passed. Record a new wait, or clear this one.", "Manage the wait", "findings#waiting"],
      ["waits_on_you", "This file waits on you. When it is done, clear the wait.", "Manage the wait", "findings#waiting"],
      ["follow_up_ready", "A follow-up to the broker is ready. Copy it into your email.", "Go to the follow-up", "drafts"],
      ["follow_ups_unanswered", "The broker has not answered the follow-ups. Call, then mark what you received.", "Review broker requests", "drafts"],
    ])("leads to it once, and then on: %s", async (reason, sentence, name, place) => {
      vi.mocked(api.needsYou).mockResolvedValue(listed([reason]));
      await show(file("ready_for_rating"));
      // Kept since the file was loaded, and the list knows better.
      const pages = ["waiting", "clearance", "file-follow-up", "ask"];
      for (const key of pages) for (const id of ["s1", "s2"]) asked.setQueryData([key, id], "kept");
      await userEvent.click(await at(sentence, name));
      expect(pages.map((key) => ["s1", "s2"].map((id) => asked.getQueryState([key, id])!.isInvalidated))).toEqual(pages.map(() => [true, false]));
      expect(screen.getByTestId("address").textContent).toMatch(new RegExp(`topic=${place}$`));
      await at(STAYS, "Back to the work queue");
      // Settled there: the list says so with its next answer.
      vi.mocked(api.needsYou).mockResolvedValue(listed([]));
      await act(() => asked.invalidateQueries({ queryKey: NEEDS_YOU }));
      await at(DONE, "Back to the work queue");
    });

    it("takes what is new first, then each page once, and the day after all of it again", async () => {
      lastChange.set({ file: "s1", time: Date.now(), at: "overview", did: ["An email arrived."], seen: {}, marks: {}, followed: [], documents: true });
      const work = ["waits_on_you", "past_due", "follow_up_ready"];
      vi.mocked(api.needsYou).mockResolvedValue(listed(work));
      await show(file("ready_for_rating"));
      await userEvent.click(await at("This came after the hand-off. If it changes the rating, enter it in the rating system too.", "Open the documents"));
      await userEvent.click(await at("The date for this wait has passed. Record a new wait, or clear this one.", "Manage the wait"));
      await userEvent.click(await at("A follow-up to the broker is ready. Copy it into your email.", "Go to the follow-up"));
      await at(STAYS, "Back to the work queue");
      vi.mocked(api.needsYou).mockResolvedValue(listed(work, "ready_for_rating", "2027-01-01"));
      await act(() => asked.invalidateQueries({ queryKey: NEEDS_YOU }));
      await at("The date for this wait has passed. Record a new wait, or clear this one.", "Manage the wait");
    });

    it("says nothing of it before the list has answered, nor from an answer older than the hand-off", async () => {
      let answers!: (list: NeedsYou) => void;
      vi.mocked(api.needsYou).mockReturnValue(new Promise((resolve) => { answers = resolve; }));
      const card = await show(file("ready_for_rating"));
      const waits = async () => {
        await waitFor(() => expect(card).toHaveTextContent(/Handed off ready for rating by .*Loading…/));
        expect(nexts()).toEqual([]);
      };
      await waits();
      await act(async () => answers(listed(["attention", "follow_up_ready"], "in_review")));
      await waits();
      vi.mocked(api.needsYou).mockResolvedValue(listed([]));
      await act(() => asked.invalidateQueries({ queryKey: NEEDS_YOU }));
      await at(DONE, "Back to the work queue");
    });

    it("does not say that it is done where the list cannot be read, and reads it again on demand", async () => {
      vi.mocked(api.needsYou).mockRejectedValueOnce(new TypeError("Failed to fetch"));
      const card = await show(file("ready_for_rating"));
      expect(await within(card).findByRole("alert")).toHaveTextContent("Could not check whether this file needs you.");
      expect(card).not.toHaveTextContent("done for now");
      await userEvent.click(within(card).getByRole("button", { name: "Try again" }));
      await at(DONE, "Back to the work queue");
    });

    it("does not wait for ever for a newer answer that cannot be had", async () => {
      vi.mocked(api.needsYou).mockResolvedValue(listed(["attention"], "in_review"));
      const card = await show(file("ready_for_rating"));
      await waitFor(() => expect(asked.getQueriesData<NeedsYou>({ queryKey: NEEDS_YOU })[0]![1]?.files[0]!.stage).toBe("in_review"));
      expect(card).toHaveTextContent(/Handed off ready for rating by .*Loading…/);
      vi.mocked(api.needsYou).mockRejectedValue(new TypeError("Failed to fetch"));
      await act(() => asked.invalidateQueries({ queryKey: NEEDS_YOU }));
      expect(await within(card).findByRole("alert")).toHaveTextContent("Could not check whether this file needs you.");
      expect(card).not.toHaveTextContent("Loading…");
    });

    it("is said to nobody but its underwriter", async () => {
      vi.mocked(api.needsYou).mockResolvedValue(listed(["past_due"]));
      await show(file("ready_for_rating", { assigned_underwriter: HALIMA }));
      await waitFor(() => expect(asked.getQueriesData({ queryKey: NEEDS_YOU }).some(([, list]) => list)).toBe(true));
      await at(DONE, "Back to the work queue");
    });
  });

  it.each(["declined", "withdrawn"])("dates a %s file without a stage change and invents no other details", async (stage) => {
    vi.mocked(api.activity).mockResolvedValue([{ ...moved(stage, HALIMA.name, { reason: "Imported" }), action: "submission.imported" }]);
    const s = file(stage);
    const card = await show(s);
    const when = `On ${formatDateTime(s.stage_entered_at)}.`;
    expect(await within(card).findByText(when)).toBeVisible();
    expect(card.textContent).toBe(s.stage_label + when);
  });

  it.each([
    ["ready for rating, one's own", file("ready_for_rating"), PRIYA.name, ["record_outcome"], ["Next: Back to the work queue", "Outcomes"],
      `Ready for ratingHanded off ready for rating by Priya Venkataraman on ${WHEN}.Next stepThis file is done for now. The next one is in your work queue.NextBack to the work queueWhen you have the outcome, record it under Outcomes.`],
    ["ready for rating, one's own, handed off by a manager", file("ready_for_rating"), HALIMA.name, ["record_outcome"], ["Next: Back to the work queue", "Outcomes"], null],
    ["ready for rating, handed off by a manager for somebody", file("ready_for_rating", { assigned_underwriter: HALIMA }), PRIYA.name, ["record_outcome"], ["Next: Back to the work queue", "Outcomes"], null],
    ["ready for rating, somebody else's", file("ready_for_rating", { assigned_underwriter: HALIMA }), HALIMA.name, ["record_outcome"], ["Outcomes"],
      `Ready for ratingHanded off ready for rating by Halima Osei on ${WHEN}.When you have the outcome, record it under Outcomes.`],
    ["ready for rating, for who records none", file("ready_for_rating", { assigned_underwriter: HALIMA }), HALIMA.name, [], [],
      `Ready for ratingHanded off ready for rating by Halima Osei on ${WHEN}.The outcome is recorded under Outcomes.`],
    ["bound", file("bound"), HALIMA.name, [], ["Outcomes"], `BoundRecorded by Halima Osei on ${WHEN}.Outcomes`],
    ["lost, by an import", file("lost"), null, [], ["Outcomes"], `LostRecorded on ${WHEN}.Outcomes`],
    ["declined", file("declined"), HALIMA.name, [], [], `DeclinedBy Halima Osei on ${WHEN}.Reason: Outside the appetite`],
    ["blocked", file("blocked"), null, [], ["Clearance"], `Blocked at clearanceOn ${WHEN}. Clearance`],
  ])("%s", async (_state, s, by, may, expected, words) => {
    vi.mocked(api.activity).mockResolvedValue([moved(s.stage, by, s.stage === "declined" ? { reason: "Outside the appetite" } : {})]);
    const card = await show(s, { may });
    await vi.waitFor(() => expect(links(card)).toEqual(expected));
    if (words) await vi.waitFor(() => expect(card.textContent).toBe(words));
  });

  it("tells a withdrawal before the hand-off from one after it", async () => {
    vi.mocked(api.activity).mockResolvedValue([moved("withdrawn", PRIYA.name, { from_stage: "ready_for_rating" })]);
    expect(await show(file("withdrawn"))).toHaveTextContent("Withdrawn");
    expect(await screen.findByText(`Recorded by Priya Venkataraman on ${WHEN}.`)).toBeVisible();
    expect(screen.getByRole("link", { name: "Outcomes" })).toBeVisible();
  });

  it("without the activity names nobody, and reads it again on demand", async () => {
    vi.mocked(api.activity).mockRejectedValueOnce(new TypeError("Failed to fetch")).mockResolvedValue([moved("declined")]);
    const card = await show(file("declined"));
    expect(await within(card).findByRole("alert")).toHaveTextContent("Could not find out who did this. The workbench did not answer. Try again");
    await userEvent.click(within(card).getByRole("button", { name: "Try again" }));
    expect(await within(card).findByText(`By Priya Venkataraman on ${WHEN}.`)).toBeVisible();
  });
});

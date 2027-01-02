import { describe, expect, it } from "vitest";

import type { Handoff, SubmissionDetail, Triage, WaitingView } from "@/lib/api";

import { beforeReview, handedOff, inReview, lookThrough, menuLabel, missingNames, recommendedCount, stillOpen, valueToCheck, waitsOnOthers, whose } from "./next-step";

const REASONS = {
  theirs: "Assigned to someone else: only they, or a person who can assign it, may do this",
  nobody: "Not assigned yet: it must be assigned to you first",
  role: "Your role does not allow this",
};
const PRIYA = { id: "priya", name: "Priya Venkataraman" };
type Who = "yours" | "take" | "open" | "manage" | "theirs" | "role" | "assistant" | "assign" | "nobody";

/** A file as the API draws it for one kind of person: only the parts the next step reads. */
function file(who: Who, stage: "triaged" | "in_review", more: Partial<SubmissionDetail> & { sendOn?: boolean; held?: string } = {}) {
  const { sendOn, held, ...rest } = more;
  const decides = !["role", "assistant", "assign"].includes(who);
  const may = ["yours", "open", "manage"].includes(who);
  const why = !decides ? REASONS.role : may ? null : who === "theirs" ? REASONS.theirs : REASONS.nobody;
  const action = (name: string, allowed: boolean, reason: string | null, role_allows = decides) => ({
    name, label: name, needs_person: true, allowed, reason, role_allows,
  });
  return {
    id: "s1",
    stage,
    score_state: "scored",
    assigned_underwriter: ["take", "open", "assign", "nobody"].includes(who) ? null : PRIYA,
    allowed_actions: [
      ...(stage === "triaged"
        ? [action("decline", may, why), ...(sendOn !== undefined ? [action("send_on_to_review", sendOn, null)] : [])]
        : [action("adjust_endorsements", may, why), action("hand_off", may && !held, held ?? why)]),
      action("claim", who === "take", null),
      action("assign", ["open", "manage", "assign"].includes(who), null, true),
      action("review_facts", decides || who === "assistant", null, decides || who === "assistant"),
    ],
    ...rest,
  } as unknown as SubmissionDetail;
}

const me = (who: Who) => (who === "yours" ? "priya" : "somebody");
const none = { missing: "", wait: null, value: null };
const wait = (more: object) => ({ current: { party: "broker", party_words: "the broker", due_on: "2027-01-06", overdue: false, ...more } }) as WaitingView;
const BROKER = waitsOnOthers(wait({}));
const VALUE = { label: "SIC code is unconfirmed", field: "insured.sic_code" };

it("says whose decision it is from the actions the API allows, and names no role", () => {
  for (const stage of ["triaged", "in_review"] as const) {
    for (const who of ["yours", "take", "open", "manage", "theirs", "role", "assign", "nobody"] as const) {
      expect(whose(file(who, stage), me(who)), `${who}, ${stage}`).toBe(who);
    }
  }
  // Held by clearance, it is still theirs.
  expect(whose(file("yours", "in_review", { held: "A sanctions match is open" }), "priya")).toBe("yours");
});

it("takes an unassigned file before a decision or a wait, even when both are possible", () => {
  const s = file("open", "triaged");
  const take = file("take", "triaged").allowed_actions.find((a) => a.name === "claim")!;
  s.allowed_actions = [take, ...s.allowed_actions.filter((a) => a.name !== "claim")];
  expect(whose(s, "priya")).toBe("take");
  expect(menuLabel(s, "priya", "coverages", { isPending: true, isError: false })).toBe("triage");
  expect(beforeReview(s, "priya", { ...none, wait: BROKER }).claim).toBe(true);
});

it("returns to Triage from Drafts when the wait cannot be read", () => {
  const s = file("yours", "triaged", { score_state: "needs_information" });
  expect(menuLabel(s, "priya", "drafts", { isPending: false, isError: true })).toBe("triage");
});

it("after a hand-off leads its underwriter back from where its steps lead to, and from nothing else", () => {
  const handed = { ...file("yours", "in_review"), stage: "ready_for_rating" } as SubmissionDetail;
  for (const topic of ["files", "clearance", "findings", "drafts"]) expect(menuLabel(handed, "priya", topic), topic).toBe("overview");
  for (const topic of ["overview", "coverages", "endorsements", "triage"]) expect(menuLabel(handed, "priya", topic), topic).toBeNull();
  expect(menuLabel(handed, "somebody", "files")).toBeNull();
  expect(menuLabel({ ...handed, assigned_underwriter: null }, undefined, "files")).toBeNull();
});

it("after a hand-off names what came first, then the work in its own order, and each page once", () => {
  const work = ["follow_ups_unanswered", "follow_up_ready", "waits_on_you", "past_due", "attention"];
  const steps = [];
  const known: { value?: string; documents?: boolean; seen: string[] } = { value: "/value", documents: true, seen: [] };
  while (steps.length < 9) {
    const { link, sentence } = handedOff({ ...known, work });
    steps.push(link.words);
    if (link.words === "Back to the work queue") {
      expect(sentence).toBe("This file stays in “Needs you”. The next one is in your work queue.");
      break;
    }
    if (known.value) known.value = undefined;
    else if (known.documents) known.documents = false;
    else if ("topic" in link) known.seen.push(link.topic);
  }
  expect(steps).toEqual(["Check the value and its source", "Open the documents", "Look at the match", "Manage the wait", "Go to the follow-up", "Back to the work queue"]);
  expect(handedOff({ seen: known.seen }).sentence).toBe("This file is done for now. The next one is in your work queue.");
});

it("gives no assignment reason to someone whose role cannot decide", () => {
  const s = file("role", "triaged", { assigned_underwriter: null });
  expect(beforeReview(s, "priya", none).note).toBeNull();
});

it("checking a value never takes precedence over another underwriter’s decision", () => {
  const s = file("theirs", "triaged");
  expect(beforeReview(s, "another", { ...none, value: VALUE }).link).toBeUndefined();
});

it("puts a current wait before missing information, after checking who decides", () => {
  const mine = file("yours", "triaged", { score_state: "needs_information" });
  const theirs = file("theirs", "in_review");
  const known = { ...none, wait: BROKER };
  expect(beforeReview(mine, "priya", known).link?.words).toBe("Back to the work queue");
  expect(inReview(theirs, "another", { ...known, recommended: 3 }).link).toBeUndefined();
});

it("keeps an assigned file with its owner when the header offers to take it", () => {
  const s = file("theirs", "triaged");
  s.allowed_actions = s.allowed_actions.map((a) => a.name === "claim" ? { ...a, allowed: true } : a);
  expect(whose(s, "another")).toBe("theirs");
});

it("keeps abbreviations when naming the missing values in a sentence", () => {
  const missing = ["SIC code", "ZIP code", "Industry type"].map((label) => ({ label, blocks_decline: true }));
  expect(missingNames({ missing } as Triage)).toBe("SIC code, ZIP code, industry type");
});

it("lets a wait hold the next step only while somebody else has to act", () => {
  expect(waitsOnOthers(wait({}))).not.toBeNull();
  expect(waitsOnOthers(wait({ overdue: true }))).toBeNull();
  expect(waitsOnOthers(wait({ party: "underwriter" }))).toBeNull();
  expect(waitsOnOthers({ current: null, parties: [] })).toBeNull();
  expect(waitsOnOthers(undefined)).toBeNull();
});

describe("before the review", () => {
  const step = (who: Who, more: Parameters<typeof file>[2] = {}, known: object = {}) =>
    beforeReview(file(who, "triaged", more), me(who), { ...none, ...known });
  const TRIAGE = { words: "Go to Triage", topic: "triage" };
  const missing = { missing: "industry type" };

  it.each([
    ["theirs to take", step("take"), "Start here", "This file is assigned to nobody. Assign it to yourself, then decide in Triage.", undefined],
    ["waiting with a date", step("yours", {}, { wait: BROKER }), "Next step", "This file waits on the broker until Jan 6.", { words: "Back to the work queue", path: "/queue" }],
    ["waiting without one", step("yours", {}, { wait: waitsOnOthers(wait({ due_on: null })) }), "Next step", "This file waits on the broker.", { words: "Back to the work queue", path: "/queue" }],
    ["incomplete, may send on", step("open", { score_state: "needs_information", sendOn: true }, missing), "Start here",
      "Information is missing: industry type. In Triage you can send the file on without it, or decline it.", TRIAGE],
    ["incomplete, may not", step("yours", { score_state: "needs_information", sendOn: false }, missing), "Start here",
      "Information is missing before this file can be reviewed: industry type. Ask the broker for it.", { words: "Review broker requests", topic: "drafts" }],
    ["incomplete, the score not read", step("yours", { score_state: "needs_information" }), "Start here",
      "Information is missing before this file can be reviewed. Ask the broker for it.", { words: "Review broker requests", topic: "drafts" }],
    ["a decline suggested", step("yours", { score_state: "decline_suggested" }), "Start here",
      "The appetite guide suggests declining this submission. Decide in Triage.", TRIAGE],
    ["nobody's, may decide and assign", step("open"), "Start here",
      "This file is assigned to nobody. Decide on it in Triage, or assign it to an underwriter at the top of this page.", TRIAGE],
    ["theirs, ready to decide", step("yours"), "Start here", "Decide in Triage whether to review this file.", TRIAGE],
  ])("leads on: %s", (_state, found, heading, sentence, link) => {
    expect(found).toMatchObject({ heading, sentence });
    expect(found.link).toEqual(link);
  });

  it("offers to take the file in place of a link, and says that a link only opens a page", () => {
    expect(step("take").claim).toBe(true);
    expect(step("yours").note).toBe("This only opens a page. The open items can wait.");
    expect(step("yours", { score_state: "needs_information" }, missing).note).toMatch(/^When you have asked, record the wait under Findings\./);
  });

  it.each([
    ["ready", {}, {}, "Decide in Triage whether to review this file."],
    ["waiting", {}, { wait: BROKER }, "This file waits on the broker until Jan 6."],
    ["incomplete", { score_state: "needs_information" as const }, missing, "Information is missing before this file can be reviewed: industry type."],
    ["a decline suggested", { score_state: "decline_suggested" as const }, {}, "The appetite guide suggests declining this submission."],
  ])("only informs on somebody else's file: %s", (_state, more, known, sentence) => {
    const heading = "Next step for Priya Venkataraman";
    expect(step("theirs", more, known)).toEqual({ heading, sentence, note: REASONS.theirs });
    expect(step("manage", more, known)).toEqual({ heading, sentence, note: "You can decide too, because you can assign files." });
    expect(step("role", more, known)).toEqual({ heading, sentence, note: null });
  });

  it("only informs on a file nobody has", () => {
    expect(step("assign")).toEqual({ heading: "Next step", sentence: "Assign this file to an underwriter, at the top of this page." });
    const sentence = "Somebody who can assign files gives this one to an underwriter.";
    expect(step("nobody")).toEqual({ heading: "Next step", sentence, note: REASONS.nobody });
  });

  it("leads who only checks values to the value, on every file", () => {
    const link = { words: "Check the value and its source", path: "/submissions/s1/review?field=insured.sic_code" };
    expect(step("assistant", {}, { value: VALUE })).toEqual({
      heading: "Start here", sentence: VALUE.label, link, note: "Priya Venkataraman decides on this file in Triage.",
    });
    expect(step("assistant", { assigned_underwriter: null }, { value: VALUE })).toMatchObject({ link, note: null });
    // The one who decides is led to the decision, not to the value.
    expect(step("yours", {}, { value: VALUE }).link).toEqual(TRIAGE);
  });
});

describe("in review", () => {
  const known = { wait: null, value: null, recommended: null };
  const step = (who: Who, more: object = {}, held?: string) => inReview(file(who, "in_review", { held }), me(who), { ...known, ...more });
  const HAND_OFF = { words: "Endorsements and hand-off", topic: "endorsements" };

  it("puts a value to check first, then a wait, then what holds the hand-off, then the endorsements", () => {
    const held = "A sanctions match is open";
    const all = { value: VALUE, wait: BROKER, recommended: 9 };
    expect(step("yours", all, held)).toEqual({
      heading: "Start here", sentence: VALUE.label, link: { words: "Check the value and its source", path: "/submissions/s1/review?field=insured.sic_code" },
    });
    expect(step("yours", { ...all, value: null }, held)).toMatchObject({ heading: "Next step", sentence: "This file waits on the broker until Jan 6." });
    expect(step("yours", { recommended: 9 }, held)).toEqual({
      heading: "On hold", sentence: "This file cannot be handed off yet. A sanctions match is open.", link: { words: "Clearance", topic: "clearance" }, held: true,
    });
    expect(step("yours", { recommended: 9 })).toEqual({
      heading: "Next step", sentence: "Look through the 9 recommended endorsements, then hand the file off.", link: HAND_OFF,
    });
  });

  it.each([
    [null, "Look through the recommended endorsements, then hand the file off."],
    [0, "No endorsement is recommended. Look at the list, then hand the file off."],
    [1, "Look through the recommended endorsement, then hand the file off."],
  ])("words the endorsements by their number: %s", (recommended, sentence) => {
    expect(step("open", { recommended })).toEqual({ heading: "Next step", sentence, link: HAND_OFF });
  });

  it("only informs on somebody else's file, and leads who checks values to the value", () => {
    const heading = "Next step for Priya Venkataraman";
    const sentence = "Look through the 9 recommended endorsements, then hand the file off.";
    expect(step("theirs", { recommended: 9 })).toEqual({ heading, sentence, note: REASONS.theirs });
    expect(step("theirs", { value: VALUE })).toEqual({ heading, sentence: VALUE.label, note: REASONS.theirs });
    expect(step("manage", { recommended: 9 })).toEqual({ heading, sentence, note: "You can do this too, because you can assign files." });
    expect(step("role", { recommended: 9 })).toEqual({ heading, sentence: "Look through the 9 recommended endorsements.", note: REASONS.role });
    expect(step("role", { recommended: 0 }).sentence).toBe("No endorsement is recommended. Look at the list.");
    expect(step("assistant", { value: VALUE })).toMatchObject({ heading: "Start here", link: { words: "Check the value and its source" } });
    expect(step("assistant", { recommended: 9 }).link).toBeUndefined();
    expect(step("take")).toMatchObject({ claim: true, sentence: "This file is assigned to nobody. Assign it to yourself, then go on with the review." });
  });
});

it("finds the value to check only for who may check it", () => {
  const findings = { missing: [{ kind: "loss_run_year", label: "x", line: null, field: null }, { kind: "proposed_value", line: null, ...VALUE }] } as never;
  expect(valueToCheck(file("yours", "in_review"), findings)).toMatchObject(VALUE);
  expect(valueToCheck(file("role", "in_review"), findings)).toBeNull();
  expect(valueToCheck(file("yours", "in_review"), undefined)).toBeNull();
  // To one that a later paper gives otherwise it leads once; every other waits for a word.
  const later = { missing: [{ kind: "contradicted_value", line: null, ...VALUE }, { kind: "proposed_value", line: null, ...VALUE, label: "Unconfirmed" }] } as never;
  expect(valueToCheck(file("yours", "in_review"), later)).toMatchObject(VALUE);
  expect(valueToCheck(file("yours", "in_review"), later, [VALUE.field])).toMatchObject({ label: "Unconfirmed" });
});

it("leads back to the path from every other topic, for whom the path leads on", () => {
  for (const [stage, to, own] of [["triaged", "triage", "triage"], ["in_review", "overview", "endorsements"]] as const) {
    for (const who of ["yours", "take", "open"] as const) {
      expect(menuLabel(file(who, stage), me(who), "coverages"), `${who}, ${stage}`).toBe(to);
      // The pages of the path carry the label themselves.
      expect(menuLabel(file(who, stage), me(who), "overview")).toBeNull();
      expect(menuLabel(file(who, stage), me(who), own)).toBeNull();
    }
    for (const who of ["manage", "theirs", "role", "assign", "nobody"] as const)
      expect(menuLabel(file(who, stage), me(who), "coverages"), `${who}, ${stage}`).toBeNull();
  }
  expect(menuLabel(file("yours", "in_review"), "priya", "triage")).toBe("overview");
  // Nobody's file can be taken at every stage.
  for (const stage of ["cleared", "blocked", "ready_for_rating"] as const)
    for (const who of ["yours", "take"] as const) expect(menuLabel({ ...file(who, "in_review"), stage }, me(who), "coverages")).toBeNull();
});

it("says in the bar what to look through before the hand-off", () => {
  expect([9, 1, 0, null].map((n) => lookThrough(n, true, true))).toEqual([
    "Look through the 9 endorsements, then hand off.",
    "Look through the endorsement, then hand off.",
    "No endorsement is recommended. Look at the list, then hand off.",
    "Look through the endorsements, then hand off.",
  ]);
});

it("counts what the rules recommended, not what a person added, and nothing before they have run", () => {
  const lines = [[true, false], [true]].map((line) => ({ selections: line.map((recommended) => ({ selection: { recommended } })) }));
  expect(recommendedCount({ version_number: 3, lines } as Handoff)).toBe(2);
  expect(recommendedCount({ version_number: null, lines } as Handoff)).toBeNull();
  expect(recommendedCount(undefined)).toBeNull();
});

it("says beside the hand-off how much is still open, and nothing when nothing is", () => {
  expect(stillOpen(4)).toBe("4 items are still open. You can hand off anyway.");
  expect(stillOpen(1)).toBe("1 item is still open. You can hand off anyway.");
  expect(stillOpen(0)).toBeNull();
  expect(stillOpen(undefined)).toBeNull();
});

it("does not point back from Clearance while the hand-off is on hold", () => {
  const held = file("yours", "in_review", { held: "A sanctions match is open" });
  expect(menuLabel(held, "priya", "clearance")).toBeNull();
  expect(menuLabel(held, "priya", "findings")).toBe("overview");
  expect(menuLabel(file("yours", "in_review"), "priya", "clearance")).toBe("overview");
});

it("returns to Overview from Triage only when the broker request is already waiting", () => {
  const read = { isError: false, isPending: false, data: wait({}) };
  const missing = { score_state: "needs_information" as const };
  const ask = file("yours", "triaged", missing);
  const send = file("open", "triaged", { ...missing, sendOn: true });
  expect(menuLabel(ask, "priya", "triage", read)).toBe("overview");
  expect(menuLabel(ask, "priya", "triage", { ...read, data: wait({ overdue: true }) })).toBeNull();
  expect(menuLabel(ask, "priya", "triage", { ...read, data: wait({ party: "underwriter" }) })).toBeNull();
  expect(menuLabel(send, "manager", "triage", read)).toBeNull();
  expect(menuLabel(send, "manager", "findings")).toBe("triage");
  expect(menuLabel(ask, "priya", "findings")).toBeNull();
  expect(menuLabel(file("yours", "triaged"), "priya", "triage", read)).toBeNull();
  expect(menuLabel(file("take", "triaged", missing), "priya", "triage", read)).toBeNull();
});

import type { Findings, Handoff, NeedsYouFile, SubmissionDetail, Triage, WaitingView } from "./api";
import { firstLower, formatDay } from "./format";
import { fullStop } from "./what-changed";

export type StepLink = { words: string } & ({ path: string } | { topic: string; place?: string });
export interface Step {
  heading: string;
  sentence: string;
  note?: string | null;
  link?: StepLink;
  claim?: boolean;
  held?: boolean;
  /** Fewer words, for the bar. */
  bar?: string;
  /** A way for a reader who is not on it: a link without "Next". */
  plain?: boolean;
}

type Value = { field: string; label: string; subject_id?: string | null };
// Whatever a caller passes in from the API must be current. After a change made elsewhere the
// old answer is still in memory: `invalidateQueries` keeps drawing it until the new one has
// arrived, and an answer nobody invalidated counts as fresh for 15 seconds (`main.tsx`). So
// what ends a step removes or resets the answer that offered it (`reviewed` in
// `pages/Review.tsx`, `done` in `pages/submission/risk/waiting.tsx`), or the step just done
// is offered again.
type Known = { wait: string | null; value: Value | null };

const action = (s: SubmissionDetail, name: string) => s.allowed_actions.find((a) => a.name === name);
// Clearance can hold the hand-off even for the underwriter doing the review.
const decision = (s: SubmissionDetail) => action(s, s.stage === "in_review" ? "adjust_endorsements" : "decline");

export function whose(s: SubmissionDetail, me?: string) {
  const owner = s.assigned_underwriter;
  const right = decision(s);
  if (!owner) {
    if (action(s, "claim")?.allowed) return "take";
    if (right?.allowed) return "open";
    return action(s, "assign")?.allowed ? "assign" : "nobody";
  }
  if (right?.allowed) return owner.id === me ? "yours" : "manage";
  return right?.role_allows ? "theirs" : "role";
}

export function goesOn(who: ReturnType<typeof whose>) {
  return who === "yours" || who === "open";
}

export function menuLabel(
  s: SubmissionDetail, me: string | undefined, topic: string,
  waiting?: { data?: WaitingView; isPending: boolean; isError: boolean },
) {
  const who = whose(s, me);
  // Where the steps of a file handed off lead to: the way on is on the overview.
  if (s.stage === "ready_for_rating")
    return ["files", "clearance", "findings", "drafts"].includes(topic) && me && s.assigned_underwriter?.id === me ? "overview" : null;
  if (topic === "overview" || !(goesOn(who) || who === "take")) return null;
  if (s.stage === "triaged") {
    const back = topic === "triage" ? null : "triage";
    if (who === "take" || waiting?.isError) return back;
    if (waiting?.isPending) return null;
    const { link } = beforeReview(s, me, { wait: null, value: null, missing: "" });
    const request = link === BROKER_REQUESTS;
    if (waitsOnOthers(waiting?.data)) return back || request ? "overview" : null;
    if (request && (topic === BROKER_REQUESTS.topic || (topic === "findings" && !waiting?.data?.current))) return null;
    return back;
  }
  if (s.stage === "in_review" && topic !== "endorsements") {
    // There "Next" stands at what they decide. Where nobody can decide anything, nowhere.
    if (topic === "clearance" && (s.hold ? s.hold.count && goesOn(who) : handoffStatus(s).reason)) return null;
    return "overview";
  }
  return null;
}

export function waitsOnOthers(view?: WaitingView) {
  const w = view?.current;
  if (!w || w.overdue || w.party === "underwriter") return null;
  return `This file waits on ${w.party_words}${w.due_on ? " until " + formatDay(w.due_on) : ""}.`;
}

export function missingNames(t?: Triage) {
  return t?.missing.filter((m) => m.blocks_decline)
    .map((m) => firstLower(m.label.split(" (")[0]!)).join(", ") ?? "";
}

export const isValue = (m: Findings["missing"][number]) => m.kind === "contradicted_value" || m.kind === "proposed_value";
/** The next value to look at. To one that a later paper contradicts "Next" leads once (`seen`): who leaves it as it is goes on. */
export function proposedValue(findings?: Findings, seen: string[] = []) {
  return findings?.missing.find((m): m is typeof m & Value =>
    isValue(m) && !!m.field && !(m.kind === "contradicted_value" && seen.includes(m.field))) ?? null;
}

export function valueToCheck(s: SubmissionDetail, findings?: Findings, seen?: string[]) {
  return action(s, "review_facts")?.allowed ? proposedValue(findings, seen) : null;
}

export const QUEUE = { words: "Back to the work queue", path: "/queue" };
/** Whether the work queue leads to this file: else its own page sends "Next" straight back (`QUEUE`). News goes with the opening,
 * and for its work it leads to a file handed off once a day. */
export const leadsOn = (file: NeedsYouFile) =>
  file.new || (file.stage === "ready_for_rating" ? file.work.length > 0 && !file.looked : !file.waits);
export const BROKER_REQUESTS = { words: "Review broker requests", topic: "drafts" };
const WAIT = { words: "Manage the wait", topic: "findings", place: "waiting" };
/** What can call after a hand-off, in the order the file names it. Of the warnings only a sanctions match can. */
const WORK: [kind: string, sentence: string, link: { words: string; topic: string }][] = [
  ["attention", "This file has a sanctions match. Look at it before the file is rated.", { words: "Look at the match", topic: "clearance" }],
  ["past_due", "The date for this wait has passed. Record a new wait, or clear this one.", WAIT],
  ["waits_on_you", "This file waits on you. When it is done, clear the wait.", WAIT],
  ["follow_up_ready", "A follow-up to the broker is ready. Copy it into your email.", { words: "Go to the follow-up", topic: "drafts" }],
  ["follow_ups_unanswered", "The broker has not answered the follow-ups. Call, then mark what you received.", BROKER_REQUESTS],
];
/** After a hand-off: what came back since, then the work on it, each page once (`seen`); else the next file. */
export function handedOff({ value, several, documents, work = [], seen = [] }: { value?: string; several?: boolean; documents?: boolean; work?: string[]; seen?: string[] }): Step & { link: StepLink } {
  const heading = "Next step";
  if (value && several) return { heading, link: { words: "Check the values and their sources", path: value },
    sentence: "This file was handed off with the old values. Check the new ones. If the rating uses them, change them in the rating system too." };
  if (value) return { heading, link: { words: "Check the value and its source", path: value },
    sentence: "This file was handed off with the old value. Check the new one. If the rating uses it, change it in the rating system too." };
  if (documents) return { heading, link: CAME_IN.link,
    sentence: "This came after the hand-off. If it changes the rating, enter it in the rating system too." };
  const [, sentence, link] = WORK.find(([kind, , { topic }]) => work.includes(kind) && !seen.includes(topic)) ?? [];
  if (sentence && link) return { heading, sentence, link };
  const stands = work.length ? "stays in “Needs you”" : "is done for now";
  return { heading, sentence: `This file ${stands}. The next one is in your work queue.`, link: QUEUE };
}
const TRIAGE = { words: "Go to Triage", topic: "triage" };
const DECIDE_TOO = "You can decide too, because you can assign files.";
const start = (sentence: string, link: StepLink) => ({ heading: "Start here", sentence, link });
/** Before the file's own step, once: the documents can change what it needs. */
export const CAME_IN = start("Something new came in. Look at it before you go on.", { words: "Open the documents", topic: "files" });

function check(s: SubmissionDetail, value: Value) {
  return start(value.label, {
    words: "Check the value and its source",
    path: `/submissions/${s.id}/review?field=${encodeURIComponent(value.field)}${value.subject_id ? "&subjects=" + value.subject_id : ""}`,
  });
}

function unassigned(s: SubmissionDetail, who: ReturnType<typeof whose>): Step | null {
  if (who === "take") {
    const then = s.stage === "triaged" ? "decide in Triage." : "go on with the review.";
    return { heading: "Start here", sentence: `This file is assigned to nobody. Assign it to yourself, then ${then}`, claim: true };
  }
  if (who === "assign") return { heading: "Next step", sentence: "Assign this file to an underwriter, at the top of this page." };
  if (who === "nobody") {
    const right = decision(s);
    return { heading: "Next step", sentence: "Somebody who can assign files gives this one to an underwriter.",
      note: right?.role_allows ? right.reason : null };
  }
  return null;
}

export function beforeReview(s: SubmissionDetail, me: string | undefined, { value, wait, missing }: Known & { missing: string }): Step {
  const who = whose(s, me);
  const owner = s.assigned_underwriter;
  if (value && !decision(s)?.role_allows && !decision(s)?.allowed) {
    return { ...check(s, value), note: owner ? `${owner.name} decides on this file in Triage.` : null };
  }
  const assign = unassigned(s, who);
  if (assign) return assign;
  const needs = s.score_state === "needs_information";
  const decline = s.score_state === "decline_suggested";
  const detail = missing ? ": " + missing : "";
  const incomplete = `Information is missing before this file can be reviewed${detail}.`;
  const suggestion = "The appetite guide suggests declining this submission.";
  const decide = "Decide in Triage whether to review this file.";
  if (owner && who !== "yours") {
    return {
      heading: `Next step for ${owner.name}`,
      sentence: wait ?? (needs ? incomplete : decline ? suggestion : decide),
      note: who === "manage" ? DECIDE_TOO : who === "theirs" ? decision(s)?.reason : null,
    };
  }
  if (wait) return { heading: "Next step", sentence: wait, link: QUEUE };
  if (needs) {
    if (action(s, "send_on_to_review")?.allowed)
      return start(`Information is missing${detail}. In Triage you can send the file on without it, or decline it.`, TRIAGE);
    return { ...start(`${incomplete} Ask the broker for it.`, BROKER_REQUESTS),
      note: "When you have asked, record the wait under Findings. If you know the answer, enter it in Triage. A person who can send files on can do so without it." };
  }
  if (decline) return start(`${suggestion} Decide in Triage.`, TRIAGE);
  if (!owner) return start("This file is assigned to nobody. Decide on it in Triage, or assign it to an underwriter at the top of this page.", TRIAGE);
  return { ...start(decide, TRIAGE), note: "This only opens a page. The open items can wait." };
}

export function triageWords(s: SubmissionDetail, me?: string) {
  const who = whose(s, me);
  if (who === "take") return "Assign this file to yourself to decide on it.";
  if (who === "theirs") return decision(s)?.reason;
  if (who === "role" || who === "manage")
    return `Next step for ${s.assigned_underwriter!.name}: decide on this file.${who === "manage" ? " " + DECIDE_TOO : ""}`;
  return unassigned(s, who)?.sentence;
}

export function recommendedCount(h?: Handoff) {
  if (h?.version_number == null) return null;
  return h.lines.flatMap((line) => line.selections).filter(({ selection }) => selection.recommended).length;
}

export function lookThrough(count: number | null, clear: boolean, short = false) {
  const then = short ? ", then hand off." : clear ? ", then hand the file off." : ".";
  if (count === 0) return "No endorsement is recommended. Look at the list" + then;
  const number = count === null || count === 1 ? "" : count + " ";
  return `Look through the ${number}${short ? "" : "recommended "}endorsement${count === 1 ? "" : "s"}${then}`;
}

export function handoffStatus(s: SubmissionDetail) {
  const handoff = action(s, "hand_off");
  if (!handoff?.role_allows) return { clear: false };
  // Both actions check assignment. Hand-off alone checks clearance first, without a separate code.
  if (handoff.allowed || (handoff.reason && handoff.reason === decision(s)?.reason)) return { clear: true };
  return { clear: false, reason: handoff.reason };
}

const stop = (text: string) => text + fullStop(text);
/** What a person decides before the hand-off, and the reader's way from it: to the decision, or past a file that somebody else decides. */
export function onHold(s: SubmissionDetail, me?: string) {
  const { hold } = s;
  if (!hold || !(hold.count || action(s, "hand_off")?.role_allows)) return null;
  const several = hold.count < 2 ? "" : hold.what === "match" ? "es" : "s";
  return {
    sentence: stop(hold.reason), bar: stop(hold.reason.split(/: |, because/)[0]!), plain: !goesOn(whose(s, me)),
    link: hold.count ? { words: `Decide the ${hold.what}${several}`, topic: "clearance" } : QUEUE,
  };
}

export function inReview(s: SubmissionDetail, me: string | undefined, { value, wait, recommended }: Known & { recommended: number | null }): Step {
  const who = whose(s, me);
  const other = s.assigned_underwriter && who !== "yours";
  if (value && action(s, "review_facts")?.allowed && (!decision(s)?.role_allows || who === "yours" || who === "open"))
    return check(s, value);
  const assign = unassigned(s, who);
  if (assign) return assign;
  const hold = onHold(s, me);
  const { clear, reason } = handoffStatus(s);
  const why = s.hold?.reason ?? reason;
  const sentence = value?.label ?? wait ?? (why ? `This file cannot be handed off yet. ${stop(why)}` : lookThrough(recommended, clear));
  const decide = !value && !wait && hold && { heading: "On hold", ...hold, sentence };
  if (decide && s.hold!.count) return decide;
  if (other) return {
    heading: `Next step for ${s.assigned_underwriter!.name}`, sentence,
    note: who === "manage" ? "You can do this too, because you can assign files."
      : value && who === "role" ? null : decision(s)?.reason,
  };
  if (wait) return { heading: "Next step", sentence, link: QUEUE };
  if (decide) return { ...decide, sentence: `${sentence} They find it in Clearance. When it is decided, this file comes up in your Work queue. If they block it, you find it under Closed, in History and all files.`,
    note: "You do not have to send anything. If it is urgent, talk to them." };
  if (why) return { heading: "On hold", sentence, link: { words: "Clearance", topic: "clearance" }, held: true };
  return { heading: "Next step", sentence, link: { words: "Endorsements and hand-off", topic: "endorsements" } };
}

/** How many open items a warning above the hand-off button names too: the click settles them with it. */
export const inWarnings = (f?: Findings) => f?.missing?.filter((m) => m.kind === "contradicted_value").length ?? 0;

/** `named` of the `n` open items stand in the warnings above as well. */
export function stillOpen(n = 0, score?: string | null, named = 0, warnings = 1) {
  const some = n === 1 ? "the one" : named < n ? `${named} of them` : n === 2 ? "both" : "all";
  const where = named ? `, ${some} in the warning${warnings > 1 ? "s" : ""} above` : "";
  const open = n ? `${n} ${n === 1 ? "item is" : "items are"} still open${where}` : "";
  const preliminary = score ? `${open ? `${where && ","} and the` : "The"} score of ${score} is preliminary` : "";
  return open || preliminary ? open + preliminary + ". You can hand off anyway." : null;
}

import { useSyncExternalStore } from "react";

import type { ActivityEvent, Findings, Score, SubmissionDetail, Triage } from "@/lib/api";
import { firstLower, label, lineCode, together } from "@/lib/format";

export type Mark = { was?: string; now: string; why?: string; fresh?: string };
export type Words = (string | Mark)[];
export type MarksByName = Record<string, Mark>;
export type Seen = { triage?: Triage; open?: number; items?: Map<string, string>; endorsements?: number | null; warnings?: number };
export type Change = {
  file: string; version?: number; time: number; at: string; did: Words; seen: Seen;
  marks: MarksByName; followed: Words | "waiting" | "failed" | "unscored"; entry?: RegExp; by?: string;
  // What came by itself is said at the lower edge (`bar`) until its row is in the window (`line`).
  bar?: string; line?: "unread" | "asked" | "read" | "closed"; check?: string;
  trigger?: WeakRef<HTMLElement>;
  consequence?: (event: ActivityEvent) => boolean;
  /** What a person has not looked at yet of what came back: the page of a value, the first of `several`, and the documents. */
  value?: string; several?: boolean; documents?: boolean; started?: boolean; results?: { endorsements?: Words; cost?: Words; open?: Words; pending?: Words };
};

export const fullStop = (value: string) => value.endsWith(".") ? "" : ".";

let current: Change | null = null;
const listeners = new Set<() => void>();
const tell = (change: Change | null) => { current = change; listeners.forEach((notify) => notify()); };
export const lastChange = {
  get: () => current,
  subscribe(notify: () => void) {
    listeners.add(notify);
    return () => { listeners.delete(notify); };
  },
  set: tell,
  add(change: Change, more: Partial<Change>) {
    if (current === change) tell({ ...change, ...more });
  },
  check(file: SubmissionDetail) {
    if (current?.file !== file.id || file.version <= (current.version ?? 0)) return;
    const { stage, assigned } = current.marks;
    if ((stage && stage.now !== file.stage_label) || (assigned && assigned.now !== assignee(file)))
      lastChange.set(null);
  },
};

export function useLastChange(file?: string) {
  const change = useSyncExternalStore(lastChange.subscribe, lastChange.get);
  return change?.file === file ? change : null;
}

export const assignee = (s: SubmissionDetail) => s.assigned_underwriter?.name ?? "Unassigned";
export const pair = (was: string | number, now: string | number) => ({ was: String(was), now: String(now) });
export const scoreText = (s: Pick<Score, "state" | "value">) =>
  s.state === "scored" ? String(Math.round(Number(s.value))) : firstLower(label(s.state));
export const tierText = (s: Pick<Score, "tier">) => s.tier === "none" ? "unknown" : label(s.tier);

export function inQueue({ stage, waiting_on_broker_since }: SubmissionDetail) {
  if (stage === "bound") return "Bound, in “History and all files”";
  if (["declined", "blocked", "lost", "withdrawn"].includes(stage)) return "Closed, in “History and all files”";
  if (waiting_on_broker_since) return "Waiting on broker";
  if (stage === "triaged") return "To work";
  if (stage === "in_review") return "In review";
  return stage === "ready_for_rating" ? "Ready for rating" : "Arriving";
}

export function movedInQueue(from: SubmissionDetail, to: SubmissionDetail) {
  return inQueue(from) === inQueue(to) ? "" : ` In the work queue it is now under ${inQueue(to)}.`;
}

export function stageChange(from: SubmissionDetail, to: SubmissionDetail, extra: Words = []) {
  const stage = pair(from.stage_label, to.stage_label);
  const did: Words = [" Stage: ", stage, ".", ...extra, movedInQueue(from, to)];
  const marks: MarksByName = { stage };
  if (to.stage === "in_review") marks["topic:endorsements"] = { now: "" };
  if (to.stage === "ready_for_rating") marks["topic:outcomes"] = { now: "" };
  return { did, marks };
}

export function newlyDeclined(was: Triage | undefined, now: Triage): Words {
  return now.lines.flatMap(({ line, decline_suggested }) =>
    decline_suggested && was?.lines.some((l) => l.line === line && !l.decline_suggested)
      ? [" ", { now: `the guide suggests declining ${lineCode(line)}.`, why: line }] : []);
}

export const openWords = (n: number) =>
  n === 0 ? "No item is open." : n === 1 ? "1 item is still open." : `${n} items are still open.`;

/** The open items by name. A rule that still waits is the same item, whatever it waits for. */
export const openItems = (f?: Findings) => new Map([
  ...[...(f?.missing ?? []), ...(f?.documents ?? [])].map((m): [string, string] => [m.label, m.label]),
  ...(f?.unevaluated ?? []).map((r): [string, string] => [`${r.rule_id} ${r.line}`, `${r.name} needs ${r.missing_labels.join(", ")}`]),
  ...(f?.notes ?? []).map((n): [string, string] => [n.text, n.text]),
]);

/** ", one of them new: Property: no loss run for 2026": one item can leave while another comes in. */
function newItems(before: Seen, after: Seen) {
  const names = [...after.items ?? []].filter(([key]) => !before.items?.has(key)).map(([, name]) => name.replace(/\.$/, ""));
  const n = names.length, all = n === after.open;
  if (!n) return {};
  const many = n === 1 ? (all ? "a new one" : "one") : n === 2 ? (all ? "both" : "two") : all ? "all" : n;
  const listed = n > 2 ? [...names.slice(0, 2), `${n - 2} more`] : names;
  return { fresh: `, ${many}${all ? n === 1 ? "" : " new" : " of them new"}: ${together(listed)}` };
}

// Another scoring can have come between the last look and the click. The server
// kept the previous score, but it has no such record for the open items or lines.
export function figures(before: Seen, after: Seen): [MarksByName, Words] {
  const now = after.triage!.score;
  const seen = before.triage?.score;
  const old = now?.id === seen?.id ? seen : after.triage!.earlier[0];
  const known = seen?.id === old?.id;
  const values: MarksByName = {};
  if (seen && old && now) {
    values.tier = pair(tierText(old), tierText(now));
    values.score = pair(scoreText(old), scoreText(now));
  }
  if (known && before.open != null && after.open != null) values.open = { ...pair(before.open, after.open), ...newItems(before, after) };
  if (before.endorsements != null && after.endorsements != null && before.endorsements !== after.endorsements)
    values.endorsements = pair(before.endorsements, after.endorsements);
  return [values, known ? newlyDeclined(before.triage, after.triage!) : []];
}

export function changed(values: MarksByName) {
  return Object.fromEntries(Object.entries(values).filter(([, mark]) => mark.was !== mark.now));
}

export function followed(values: MarksByName, more: Words): Words {
  const names: Record<string, string> = { tier: "Tier", score: "Score", open: "Open items", endorsements: "Endorsements" };
  const words: Words = [];
  const same: string[] = [];
  let still = "";
  for (const [key, value] of Object.entries(values)) {
    const { was, now, fresh = "" } = value;
    if (was !== now) words.push(` ${names[key]}: `, value, `${fresh}.`);
    else if (fresh) still = ` Open items: still ${now}${fresh}.`;
    else if (key === "open") same.push(firstLower(openWords(Number(now))).slice(0, -1));
    else {
      const text = key === "score" && !/^\d+$/.test(now) ? `“${now}”` : now;
      same.push(`the ${key} is still ${text}`);
    }
  }
  if (same.length === 3) words.push(" Tier, score and open items are unchanged.");
  else if (same.length === 2 && still) words.push(" Tier and score are unchanged.");
  else if (same.length) {
    const sentence = same.join(" and ");
    words.push(" " + sentence[0]!.toUpperCase() + sentence.slice(1) + ".");
  }
  return [...words, ...(still ? [still] : []), ...more];
}

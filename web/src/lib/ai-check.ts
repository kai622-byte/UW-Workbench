import { useQuery } from "@tanstack/react-query";

import { api, type AiCheck, type AiCheckPart as Part, type CheckPart } from "./api";
import { formatDateTime, plural, together } from "./format";
import { pair, type Words, type MarksByName } from "./what-changed";

export function useCheck(file: string, watch = false, enabled = true) {
  return useQuery({
    enabled, queryKey: ["ai-check", file], queryFn: () => api.aiCheck(file),
    refetchInterval: q => watch && q.state.data?.running ? 3_000 : false,
  });
}

const upper = (text: string) => text[0]!.toUpperCase() + text.slice(1);
const sentence = (text: string) => upper(text) + (/[.!?]$/.test(text) ? "" : ".");
const names = { casualty: "the casualty agent", property: "the property agent", playbook: "the check against the playbook", summary: "the summary" };
export const partName = (p: Part) => names[p.part];
const agent = (name: CheckPart) => name === "casualty" || name === "property";
const failed = (p: Part) => p.state === "failed" || p.state === "limit";
export const unfinished = (c: AiCheck) => c.parts.filter(p => !p.unavailable && (failed(p) || p.state === "missing"));
const outside = (c: AiCheck) => c.unchecked === "no_documents";
const changedSince = (c: AiCheck) => c.gap && !["incomplete", "not_run"].includes(c.gap);
const amount = (n: string | null) => n == null ? null : String(Math.round(Number(n)));
const limit = (c: AiCheck) => "$" + Number(c.run_cap).toFixed(2);
export const scoreLabel = (c: AiCheck) => c.gap ? "Preliminary" : "Recalculated";

export function belowScore(c: AiCheck, score: string, where: "left" | "triage" | "overview") {
  const before = amount(c.before_first), now = amount(score), after = amount(c.after);
  const status = (words: string) => where === "overview" ? "" : `The AI check ${words}.`;
  if (c.running) return status("is running");
  if (!c.id) return status(where === "left" ? "was not run" : c.ai_on ? "has not run yet" : "is not available here");
  if (changedSince(c)) return status("no longer covers the whole file");
  if (c.gap) return before && before !== now ? `${before} before the AI check, which is not complete.` : status("is not complete");
  if (before === null) return "No score before the AI check.";
  if (after && after !== now) return `${before} before the AI check, ${after} after it.`;
  return `${before === now ? "Also " : ""}${before} before the AI check.`;
}

function obstacle(c: AiCheck) {
  if (c.unchecked === "no_playbook") return "no playbook is approved yet";
  if (outside(c)) return "this file has no documents to check";
  const p = c.parts.find(p => p.state === "unavailable" && p.part !== "summary" && (agent(p.part) || p.reason === "not available here"));
  if (!p) return "";
  if (p.reason === "the instructions for the agents are not approved") return p.reason;
  return partName(p) + (p.reason === "not available here" ? " cannot run here" : " cannot run yet");
}

export function aboutScore(c: AiCheck, score: string | null, review: boolean) {
  const change = changedSince(c) ? c.gap_words : "";
  const reason = review && score && c.ai_on && obstacle(c);
  if (reason) return `${change ? change + " " : ""}The score of ${score} stays preliminary: ${reason}.`;
  return change ? change + (score ? " The score is preliminary." : "") : "";
}

const flags = (red: number, green: number) =>
  together([red > 0 ? plural(red, "red flag") : "", green > 0 ? plural(green, "green flag") : ""].filter(Boolean));

export function flagWords({ red, green, undecided }: Pick<AiCheck, "red" | "green" | "undecided">) {
  return (flags(red, green) || "no flag") + " counted" + (undecided ? `, ${undecided === 1 ? "" : undecided + " "}not yet confirmed` : "");
}

export function partWords(c: AiCheck, p: Part) {
  const why = p.reason || "not available here";
  switch (p.state) {
    case "deleted": return "Its result was removed when an email was deleted.";
    case "missing": return changedSince(c) && p.part !== "summary" ? "No longer covers the whole file." : "Not done yet.";
    case "waiting": return "Waiting";
    case "working": return "Working";
    case "failed": return "Failed." + (p.reason ? " " + sentence(p.reason) : "");
    case "review": return "Done. What it found waits below for somebody to accept it.";
    case "limit": return `Stopped at its limit of ${limit(c)}. What it found until then is kept below.`;
    case "empty":
    case "unavailable": return sentence(agent(p.part) && why !== "not available here" ? "Cannot run yet: " + why : why);
    case "done":
      if (p.part === "playbook") return sentence(flagWords(c));
      if (p.part === "summary") return "Written.";
      if (p.findings == null) return "Done.";
      if (p.findings === 1) return "1 finding. It changes nothing by itself.";
      return p.findings ? plural(p.findings, "finding") + ". They change nothing by themselves." : "Nothing found.";
  }
}

const failure = (c: AiCheck, p: Part) => p.state === "limit" ? "reached its limit of " + limit(c) : "failed";
const repeated = (p: Part) => p.part === "playbook" ? "The check of the documents" : upper(partName(p));

function stillStands(c: AiCheck, p: Part, date = "") {
  if (p.part === "summary") return "Writing the summary again failed. The one from before still stands.";
  return `${repeated(p)} was run again${date} and ${failure(c, p)}. What was found before still stands.`;
}

const NO_DOCUMENTS = ": this file has no documents to check.";

function incomplete(c: AiCheck, short = false) {
  const failures = c.parts.filter(p => failed(p) && (!short || p.part !== "summary"));
  if (failures.length) return ": " + together(failures.map(p => partName(p) + " " + failure(c, p))) + ".";
  if (!short) {
    const todo = c.parts.filter(p => p.state === "missing");
    if (todo.length) return ". Still to do: " + together(todo.map(partName)) + ".";
  }
  const review = c.parts.find(p => p.state === "review");
  if (review) return `. What ${partName(review)} found waits for somebody to accept it.`;
  if (short && outside(c)) return NO_DOCUMENTS;
  if (c.unchecked) return short ? ": the documents were not checked." :
    ". The documents were not checked: " + (outside(c) ? "this file has no documents." : "no playbook is approved yet.");
  const blocked = c.parts.filter(p => p.state === "unavailable");
  const waiting = blocked.find(p => agent(p.part) && p.reason && p.reason !== "not available here");
  if (waiting) return `. ${upper(partName(waiting))} cannot run yet: ${waiting.reason}.`;
  return blocked.length ? ". " + upper(together(blocked.map(partName))) + " cannot run here." : ".";
}

/** While it runs: what the reader may do meanwhile, and where the result turns up. */
export function runningWords({ comes_back_to: to }: AiCheck, me: string | undefined) {
  if (to && to.id === me)
    return "Running. You can go on working here or open another file. This one comes back in “Needs you” when the check is done.";
  return `Running. You can go on working here or leave this file. ${to ? `The result comes back to ${to.name}` : "The check goes on"}.`;
}

type NoScore = { missing?: string; declines?: boolean };
export function rowWords(c: AiCheck, score: string | null, none: NoScore, may: boolean, me?: string) {
  const stays = score ? ` The score of ${score} stays preliminary.` : "";
  if (c.running) return runningWords(c, me);
  if (changedSince(c)) return aboutScore(c, score, false);
  if (!c.id) {
    if (!c.ai_on) return `Not available here: AI is off.${stays} That does not hold up the review.`;
    if (!may) return "Not run yet. Your access does not include starting it.";
    const todo = unfinished(c).map(p => p.part);
    if (!todo.length) return "Not run yet" + incomplete(c) + stays;
    const start = "Optional, costs money. Not run yet";
    if (none.declines) return start + ". It can look for evidence, but it does not change the guide’s suggestion to decline.";
    if (none.missing) return `${start}. ${upper(none.missing)} is missing, so there is no score. The AI check can look for evidence, but it enters no value.`;
    const missing = [];
    if (todo.some(agent)) missing.push("the agents have not looked through the file");
    if (todo.includes("playbook")) missing.push((outside(c) ? "what outside sources found is" : "the documents are") + " not checked against the playbook");
    if (todo.includes("summary")) missing.push("no summary is written");
    return `${start}: ${together(missing)}. One button does ${["", "it", "both", "all three"][missing.length]}.`;
  }
  if (c.gap) return (c.parts.every(failed) ? "The AI check failed." : "Not complete" + incomplete(c)) + stays;
  const date = c.finished_at ? " on " + formatDateTime(c.finished_at) : "";
  const again = c.parts.find(p => failed(p) && p.stands && p.latest);
  let result = "Done" + (again ? "" : date);
  if (none.declines) result += ". The guide still suggests declining this submission.";
  else if (none.missing) result += `. There is still no score: ${none.missing} is missing.`;
  else result += ": " + flagWords(c) + ".";
  if (again) result += " " + stillStands(c, again, date);
  if (c.parts.some(p => p.part === "summary" && failed(p) && !p.stands)) result += " The summary could not be written.";
  return result;
}

export function startWords(c: AiCheck, score: string | null) {
  const todo = unfinished(c).map(p => p.part);
  const agents = todo.filter(agent);
  const steps = [];
  if (agents.length) steps.push((agents.length === 2 ? "The casualty and property agents look" : `The ${agents[0]} agent looks`) + " through the file for evidence.");
  if (todo.includes("playbook")) steps.push((outside(c) ? "What outside sources found is" : "The documents are") +
    " checked against the playbook. A flag that counts changes the score" + (score ? " of " + score : "") + ".");
  if (todo.includes("summary")) steps.push("A summary of the file is written.");
  const what = c.id || todo.length !== c.parts.length ? "what is missing" : ["", "one thing", "two things", "three things"][steps.length];
  return { lead: `Optional. One click starts ${what}:`, steps };
}

export function costs(c: AiCheck, todo: CheckPart[], again = false) {
  const n = todo.filter(agent).length, read = todo.includes("playbook"), write = todo.includes("summary");
  const playbook = c.parts.find(p => p.part === "playbook" && !p.unavailable)?.state;
  const following = (agents: number, check: boolean) => {
    const summary = (agents || check) && c.parts.some(p => p.part === "summary" && !p.unavailable && p.state === "done");
    if (agents && !check && (playbook === "done" || playbook === "empty")) {
      const run = playbook === "done" ? "run again too" : "run too";
      const when = agents === 1 ? "the agent finds" : "the agents find";
      return summary
        ? `The playbook check can ${run} if ${when} something new, and the summary is written again if what it is based on has changed by then: usually less than $1 together, without a limit.`
        : `If ${when} something new, the playbook check can ${run}: usually less than $1, without a limit.`;
    }
    return summary ? "If what the summary is based on has changed by then, the summary is written again too: usually less than $1, without a limit." : "";
  };
  const one = `agent: a limit of ${limit(c)}. The last step of the run can go over it.`;
  if (again) return [
    n ? ("An " + one + " " + following(1, false)).trim() : "",
    read ? ("The playbook check: usually less than $1, without a limit. " + following(0, true)).trim() : "",
    write ? "The summary: usually less than $1, without a limit." : "",
  ].filter(Boolean);
  const lines = [];
  if (n) lines.push(n === 1 ? "The " + one : `The agents: a limit of ${limit(c)} each, two for this file. The last step of a run can go over the limit.`);
  const price = (n ? "extra, " : "") + "usually less than $1";
  if (read && write) lines.push(`The playbook check and the summary: ${price} together. They have no limit.`);
  else if (read || write) lines.push(`The ${read ? "playbook check" : "summary"}: ${price}. It has no limit.`);
  const more = following(n, read);
  if (more) lines.push(more);
  const stopped = c.parts.filter(p => p.state === "limit" && todo.includes(p.part));
  if (stopped.length) lines.push(upper(together(stopped.map(partName))) + (stopped.length === 1
    ? " starts again from the beginning and can stop at its limit again." : " start again from the beginning and can stop at their limit again."));
  if (c.parts.some(p => p.state === "failed" && todo.includes(p.part))) lines.push("What failed costs again.");
  if (c.parts.some(p => p.state === "done")) lines.push("Nothing else runs, and nothing else costs anything.");
  return lines;
}

function moved(c: AiCheck) {
  const up = flags(c.red_moved, c.green_moved), down = flags(-c.red_moved, -c.green_moved);
  return together([up && up + " counted", down && down + " no longer counted"].filter(Boolean));
}

export function checkChanged(was: AiCheck, c: AiCheck) {
  const marks: MarksByName = {};
  const before = amount(c.before), after = amount(c.after);
  const different = before !== after;
  const again = !c.gap && c.parts.find(p => p.stands && failed(p) && p.latest);
  const partial = c.gap === "incomplete" || (c.gap && c.parts.some(p => p.part !== "summary" && failed(p)));
  const status = partial ? "The AI check is not complete" : "The AI check is done";
  const ending = partial ? incomplete(c, true) : ".";
  const did: Words = [again ? stillStands(c, again) : status + ending];
  let bar = status + (ending === NO_DOCUMENTS ? ending : ".");
  if (again) bar = again.part === "summary" ? "Writing the summary again failed." : `${repeated(again)} ${failure(c, again)}.`;
  if (scoreLabel(was) !== scoreLabel(c)) marks.label = pair(scoreLabel(was), scoreLabel(c));
  if (after === null) {
    if (!c.gap) did.push(" " + sentence((flags(c.red, c.green) || "no flag") + " counted"));
    did.push(" There is no score.");
  } else {
    const reason = moved(c);
    if (different && before) {
      marks.score = pair(before, after);
      did.push(" Score: ", marks.score);
    } else did.push(different ? " Score: " + after : " Still " + after);
    if (marks.label && !c.gap) did.push(", ", marks.label);
    if (different && before && reason) did.push(", because " + reason);
    if (c.gap) {
      did.push(", and preliminary");
      if (!partial && (was.gap !== c.gap || c.parts.some(p => p.latest && p.state === "missing"))) did.push(", because something changed while it ran");
    } else if (!different) did.push(": " + (flags(c.red, c.green) || "no flag") + " counted");
    did.push(".");
    if (different && before && !reason) did.push(" No new flag moved it: something else has changed since the score was last worked out.");
    if (!before && !c.gap) did.push(" " + sentence(flags(c.red, c.green) ? flags(c.red, c.green) + " counted" : "no flag counted"));
    if (different || !partial) {
      const value = !before ? `Score now ${after}` : different ? `Score ${before}, now ${after}` : again ? `The score stays ${after}` : `Still ${after}`;
      bar += " " + value + (c.gap && !partial ? ", and preliminary." : ".");
    }
  }
  const latest = c.parts.filter(p => p.latest && p.state === "done");
  const findings = latest.reduce((sum, p) => sum + (p.findings ?? 0), 0);
  const added = together([latest.some(p => p.part === "summary") ? "a summary" : "", findings ? plural(findings, "finding") : ""].filter(Boolean));
  if (added) did.push(" ", { now: added + "." });
  return { did, marks, bar };
}

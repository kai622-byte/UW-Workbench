import { describe, expect, it } from "vitest";

import type { AiCheck } from "@/lib/api";
import { aiCheck, doneCheck, part } from "@/test/ai-check";

import { aboutScore, belowScore, checkChanged, costs, flagWords, partWords, rowWords, runningWords, scoreLabel, startWords, unfinished } from "./ai-check";
import { formatDateTime } from "./format";
import type { Words } from "./what-changed";

const DONE = formatDateTime("2026-11-16T15:02:00Z");
const STANDS = { stands: true };
const NONE = {};
const HERE = { reason: "not available here" };
const UNREAD = { unchecked: "no_documents" as const, parts: [part("casualty"), part("playbook", "empty", { reason: "this file has no documents" }), part("summary")] };
const NO_SKILLS = part("casualty", "unavailable", { reason: "the instructions for the agents are not approved" });
const said = (words: Words) => words.map((w) => (typeof w === "string" ? w : w.was === undefined ? `[New: ${w.now}]` : `[${w.was} -> ${w.now}]`)).join("");
const failed = (over = {}) => doneCheck({ gap: "incomplete", gap_words: "The AI check is not complete.",
  parts: [part("casualty", "done", { findings: 1 }), part("property", "failed", { reason: "The model is overloaded" }), part("playbook", "done"), part("summary", "done")], ...over });

describe("a check whose result went with a deleted email", () => {
  it("says so, instead of that the part was not done", () => {
    const check = doneCheck({ parts: [part("casualty", "deleted"), part("summary", "deleted")] });
    expect(check.parts.map((p) => partWords(check, p))).toEqual(Array(2).fill("Its result was removed when an email was deleted."));
  });
});

describe("where the result of a running check turns up", () => {
  const priya = { id: "u1", name: "Priya Example", title: null };
  it.each([
    ["in the reader's own list", priya, "u1",
      "Running. You can go on working here or open another file. This one comes back in “Needs you” when the check is done."],
    ["with the file's underwriter", priya, "u2", "Running. You can go on working here or leave this file. The result comes back to Priya Example."],
    ["nowhere: nobody has the file, or the list is off", null, "u1", "Running. You can go on working here or leave this file. The check goes on."],
  ])("%s", (_, comes_back_to, me, words) =>
    expect(runningWords(aiCheck({ id: "c1", running: true, comes_back_to }), me)).toBe(words));
});

describe("what can follow an agent", () => {
  it.each(["missing", "waiting", "working", "failed", "limit", "done", "review", "empty", "unavailable"] as const)("charges only available parts in state %s", state => {
    for (const read of [true, false]) for (const write of [true, false]) for (const again of [true, false]) {
      const c = aiCheck({ parts: [part("casualty", again ? "done" : "missing"),
        part("playbook", state, { unavailable: read ? null : "not available here" }),
        part("summary", state, { unavailable: write ? null : "not available here" })] });
      const lines = costs(c, ["casualty"], again).join(" ");
      expect(lines.includes("playbook")).toBe(read && (state === "done" || state === "empty"));
      expect(lines.includes("summary")).toBe(write && state === "done");
    }
  });
});

describe("a later check", () => {
  it("does not date a failed repeat by a different part’s finish", () => {
    const c = doneCheck({ undecided: 0, parts: [part("casualty", "failed", { stands: true, latest: false }), part("summary", "done")] });
    expect(rowWords(c, "35", {}, true)).toBe(`Done on ${DONE}: 1 red flag counted.`);
  });

  it("gives the reason when a second document arrives during the new reading", () => {
    const late = { gap: "documents", before: "35", red_moved: 0 };
    const before = doneCheck({ ...late, running: true });
    const after = doneCheck({ ...late, parts: [part("playbook", "missing", { latest: true })] });
    expect(said(checkChanged(before, after).did)).toBe("The AI check is done. Still 35, and preliminary, because something changed while it ran.");
  });
});

describe("beside and below the score", () => {
  it.each([
    ["not run", aiCheck(), "50", false, "The AI check has not run yet."],
    ["not run, and never will be", aiCheck(), "50", true, "The AI check was not run."],
    ["AI off", aiCheck({ ai_on: false }), "50", false, "The AI check is not available here."],
    ["AI off, and the review is over", aiCheck({ ai_on: false }), "50", true, "The AI check was not run."],
    ["running", aiCheck({ id: "c1", running: true }), "50", false, "The AI check is running."],
    ["a second one running, over a complete one", doneCheck({ running: true }), "35", false, "The AI check is running."],
    ["not complete", failed({ after: "50.00" }), "50", false, "The AI check is not complete."],
    ["not complete, no score before", failed({ before_first: null }), "35", false, "The AI check is not complete."],
    ["not complete, the score moved", failed(), "35", false, "50 before the AI check, which is not complete."],
    ["left behind", doneCheck({ gap: "documents" }), "35", false, "The AI check no longer covers the whole file."],
    ["done, changed", doneCheck(), "35.00", false, "50 before the AI check."],
    ["done, the same", doneCheck({ after: "50.00" }), "50.00", false, "Also 50 before the AI check."],
    ["changed by a person since", doneCheck(), "40", false, "50 before the AI check, 35 after it."],
    ["no score right after it, one since", doneCheck({ after: null }), "35", false, "50 before the AI check."],
    ["changed back by a person since", doneCheck(), "50", false, "50 before the AI check, 35 after it."],
    ["no score before", doneCheck({ before_first: null, before: null }), "35", false, "No score before the AI check."],
  ] as const)("%s", (_state, check, score, left, words) => {
    expect(belowScore(check, score, left ? "left" : "triage")).toBe(words);
    // On the Overview the row "AI check" says how far it is; here stand only the numbers.
    if (!left) expect(belowScore(check, score, "overview")).toBe(/^([0-9]|Also|No score before)/.test(words) ? words : "");
  });

  it("is preliminary as long as the API gives a reason, and only then", () => {
    expect([aiCheck(), failed(), doneCheck({ gap: "lines" }), doneCheck()].map(scoreLabel))
      .toEqual(["Preliminary", "Preliminary", "Preliminary", "Recalculated"]);
  });

  it.each([
    [0, 0, 0, "no flag counted"],
    [1, 0, 1, "1 red flag counted, not yet confirmed"],
    [0, 2, 0, "2 green flags counted"],
    [2, 1, 2, "2 red flags and 1 green flag counted, 2 not yet confirmed"],
  ])("%i red, %i green, %i open", (red, green, undecided, words) => {
    expect(flagWords({ red, green, undecided })).toBe(words);
  });
});

describe("the row in “Continue review”", () => {
  it.each([
    ["not run", aiCheck(), "50", NONE, true, "Optional, costs money. Not run yet: the agents have not looked through the file, the documents are not checked against the playbook and no summary is written. One button does all three."],
    ["read and summed up before the change", aiCheck({ parts: [part("casualty"), part("playbook", "done"), part("summary", "done")] }), "50", NONE, true, "Optional, costs money. Not run yet: the agents have not looked through the file. One button does it."],
    ["no score, information missing", aiCheck(), null, { missing: "industry type" }, true, "Optional, costs money. Not run yet. Industry type is missing, so there is no score. The AI check can look for evidence, but it enters no value."],
    ["no score, declines", aiCheck(), null, { declines: true }, true, "Optional, costs money. Not run yet. It can look for evidence, but it does not change the guide’s suggestion to decline."],
    ["not for this person", aiCheck(), "50", NONE, false, "Not run yet. Your access does not include starting it."],
    ["AI off", aiCheck({ ai_on: false }), "50", NONE, true, "Not available here: AI is off. The score of 50 stays preliminary. That does not hold up the review."],
    ["AI off, no score", aiCheck({ ai_on: false }), null, NONE, true, "Not available here: AI is off. That does not hold up the review."],
    ["running", aiCheck({ id: "c1", running: true }), "50", NONE, true, "Running. You can go on working here or leave this file. The check goes on."],
    ["done, changed", doneCheck(), "35", NONE, true, `Done on ${DONE}: 1 red flag counted, not yet confirmed.`],
    ["done, the same", doneCheck({ after: "50", red: 0, undecided: 0 }), "50", NONE, true, `Done on ${DONE}: no flag counted.`],
    ["done, changed by a person since", doneCheck({ undecided: 0 }), "40", NONE, true, `Done on ${DONE}: 1 red flag counted.`],
    ["done, no score before", doneCheck({ before_first: null, before: null }), "35", NONE, true, `Done on ${DONE}: 1 red flag counted, not yet confirmed.`],
    ["done, information missing", doneCheck({ before_first: null, after: null }), null, { missing: "industry type" }, true, `Done on ${DONE}. There is still no score: industry type is missing.`],
    ["done, declines", doneCheck({ after: null }), null, { declines: true }, true, `Done on ${DONE}. The guide still suggests declining this submission.`],
    ["the summary failed", doneCheck({ parts: [part("casualty", "done"), part("playbook", "done"), part("summary", "failed")] }), "35", NONE, true, `Done on ${DONE}: 1 red flag counted, not yet confirmed. The summary could not be written.`],
    ["one agent failed", failed(), "50", NONE, true, "Not complete: the property agent failed. The score of 50 stays preliminary."],
    ["one at its limit", failed({ parts: [part("casualty", "limit"), part("playbook", "done")] }), "50", NONE, true, "Not complete: the casualty agent reached its limit of $3.00. The score of 50 stays preliminary."],
    ["everything failed", failed({ parts: [part("casualty", "failed"), part("playbook", "failed"), part("summary", "failed")] }), "50", NONE, true, "The AI check failed. The score of 50 stays preliminary."],
    ["an agent alone, from before the change", failed({ parts: [part("casualty", "done"), part("playbook"), part("summary")] }), "50", NONE, true, "Not complete. Still to do: the check against the playbook and the summary. The score of 50 stays preliminary."],
    ["what an agent found waits for a person", failed({ parts: [part("casualty", "review"), part("playbook", "done")] }), "50", NONE, true, "Not complete. What the casualty agent found waits for somebody to accept it. The score of 50 stays preliminary."],
    ["agents alone on a private installation", failed({ parts: [part("casualty", "done"), part("playbook", "unavailable", HERE), part("summary", "unavailable", HERE)] }), "50", NONE, true, "Not complete. The check against the playbook and the summary cannot run here. The score of 50 stays preliminary."],
    ["not run, no document but something from outside", aiCheck({ unchecked: "no_documents" }), "50", NONE, true, "Optional, costs money. Not run yet: the agents have not looked through the file, what outside sources found is not checked against the playbook and no summary is written. One button does all three."],
    ["not run, nothing to look at", aiCheck(UNREAD), "50", NONE, true, "Optional, costs money. Not run yet: the agents have not looked through the file and no summary is written. One button does both."],
    ["done, an agent run again failed", doneCheck({ parts: [part("casualty", "failed", STANDS), part("playbook", "done"), part("summary", "done")] }), "35", NONE, true, `Done: 1 red flag counted, not yet confirmed. The casualty agent was run again on ${DONE} and failed. What was found before still stands.`],
    ["done, an agent run again stopped at its limit", doneCheck({ parts: [part("casualty", "limit", STANDS)] }), "35", NONE, true, `Done: 1 red flag counted, not yet confirmed. The casualty agent was run again on ${DONE} and reached its limit of $3.00. What was found before still stands.`],
    ["done, the documents checked again failed", doneCheck({ parts: [part("playbook", "failed", STANDS)] }), "35", NONE, true, `Done: 1 red flag counted, not yet confirmed. The check of the documents was run again on ${DONE} and failed. What was found before still stands.`],
    ["done, the summary written again failed", doneCheck({ parts: [part("casualty", "done"), part("summary", "failed", STANDS)] }), "35", NONE, true, "Done: 1 red flag counted, not yet confirmed. Writing the summary again failed. The one from before still stands."],
    ["done, an agent run again failed, and so did the first summary", doneCheck({ parts: [part("casualty", "failed", STANDS), part("summary", "failed")] }), "35", NONE, true, `Done: 1 red flag counted, not yet confirmed. The casualty agent was run again on ${DONE} and failed. What was found before still stands. The summary could not be written.`],
    ["done, and no summary was ever written", doneCheck({ parts: [part("casualty", "done"), part("playbook", "done"), part("summary")] }), "35", NONE, true, `Done on ${DONE}: 1 red flag counted, not yet confirmed.`],
    ["an agent run again failed, and a document came meanwhile", doneCheck({ gap: "documents", gap_words: "The documents changed after the AI check.", parts: [part("casualty", "failed"), part("playbook", "missing"), part("summary", "done")] }), "35", NONE, true, "The documents changed after the AI check. The score is preliminary."],
    ["not run, and the agents cannot be", aiCheck({ parts: [NO_SKILLS, part("playbook"), part("summary")] }), "50", NONE, true, "Optional, costs money. Not run yet: the documents are not checked against the playbook and no summary is written. One button does both."],
    ["agents alone, and one waits for something", failed({ parts: [part("casualty", "unavailable", { reason: "complete the document reading before requesting a review" }), part("playbook", "unavailable", HERE), part("summary", "unavailable", HERE)] }), "50", NONE, true, "Not complete. The casualty agent cannot run yet: complete the document reading before requesting a review. The score of 50 stays preliminary."],
    ["not run, and nothing of it can be", aiCheck({ parts: [NO_SKILLS, part("playbook", "done"), part("summary", "done")] }), "50", { missing: "industry type" }, true, "Not run yet. The casualty agent cannot run yet: the instructions for the agents are not approved. The score of 50 stays preliminary."],
    ["the instructions are not approved", failed({ parts: [NO_SKILLS, part("playbook", "done"), part("summary", "done")] }), "50", NONE, true, "Not complete. The casualty agent cannot run yet: the instructions for the agents are not approved. The score of 50 stays preliminary."],
    ["no document", failed({ ...UNREAD, parts: [part("casualty", "done"), UNREAD.parts[1]!, part("summary", "done")] }), "50", NONE, true, "Not complete. The documents were not checked: this file has no documents. The score of 50 stays preliminary."],
    ["no approved playbook", failed({ unchecked: "no_playbook", parts: [part("casualty", "done"), part("playbook", "unavailable", { reason: "no playbook is approved yet" }), part("summary", "done")] }), "50", NONE, true, "Not complete. The documents were not checked: no playbook is approved yet. The score of 50 stays preliminary."],
    ["no document, and an agent failed: the first that holds", failed({ unchecked: "no_documents" }), "50", NONE, true, "Not complete: the property agent failed. The score of 50 stays preliminary."],
    ["left behind", doneCheck({ gap: "documents", gap_words: "The documents changed after the AI check." }), "35", NONE, true, "The documents changed after the AI check. The score is preliminary."],
    ["left behind, no score", doneCheck({ gap: "documents", gap_words: "The documents changed after the AI check." }), null, NONE, true, "The documents changed after the AI check."],
    ["done, no score now", doneCheck(), null, NONE, true, `Done on ${DONE}: 1 red flag counted, not yet confirmed.`],
    ["done, no score right after it, one since", doneCheck({ after: null }), "35", NONE, true, `Done on ${DONE}: 1 red flag counted, not yet confirmed.`],
  ] as const)("%s", (_state, check, score, none, may, words) => {
    expect(rowWords(check, score, none, may)).toBe(words);
  });
});

describe("what one click starts, and what is known of its cost", () => {
  const both = [part("casualty"), part("property"), part("playbook"), part("summary")];
  const EXTRA = "The playbook check and the summary: extra, usually less than $1 together. They have no limit.";
  const TOGETHER = "The playbook check and the summary: usually less than $1 together. They have no limit.";
  const TWO = "The agents: a limit of $3.00 each, two for this file. The last step of a run can go over the limit.";
  const REST = "Nothing else runs, and nothing else costs anything.";
  const SUMMARY_TOO = "If what the summary is based on has changed by then, the summary is written again too: usually less than $1, without a limit.";
  const PLAYBOOK_TOO = "If the agent finds something new, the playbook check can run again too: usually less than $1, without a limit.";
  const BOTH_TOO = "The playbook check can run again too if the agent finds something new, and the summary is written again if what it is based on has changed by then: usually less than $1 together, without a limit.";
  const ONE = "The agent: a limit of $3.00. The last step of the run can go over it.";

  it("the first time everything, for two agents", () => {
    const check = aiCheck({ parts: both });
    expect(startWords(check, "50")).toEqual({ lead: "Optional. One click starts three things:", steps: [
      "The casualty and property agents look through the file for evidence.",
      "The documents are checked against the playbook. A flag that counts changes the score of 50.",
      "A summary of the file is written.",
    ] });
    expect(costs(check, unfinished(check).map((p) => p.part))).toEqual([TWO, EXTRA]);
  });

  it("the first time what can be done, where the playbook cannot be read against", () => {
    const check = aiCheck({ parts: [part("casualty"), part("playbook", "unavailable", { reason: "no playbook is approved yet" }), part("summary")] });
    expect(startWords(check, null)).toEqual({ lead: "Optional. One click starts what is missing:", steps: [
      "The casualty agent looks through the file for evidence.", "A summary of the file is written."] });
    expect(partWords(check, check.parts[1]!)).toBe("No playbook is approved yet.");
  });

  it("after a failure only what failed, and that it costs again", () => {
    const check = failed();
    expect(startWords(check, "50")).toEqual({ lead: "Optional. One click starts what is missing:", steps: ["The property agent looks through the file for evidence."] });
    expect(costs(check, ["property"])).toEqual([ONE, BOTH_TOO, "What failed costs again.", REST]);
  });

  it("the summary alone brings nothing else with it", () => {
    const check = doneCheck({ parts: [part("casualty", "done"), part("playbook", "done"), part("summary", "failed")] });
    expect(costs(check, ["summary"])).toEqual(["The summary: usually less than $1. It has no limit.", "What failed costs again.", REST]);
  });

  it("where only the agents can run, nothing of what cannot", () => {
    const check = aiCheck({ parts: [part("casualty"), part("playbook", "unavailable"), part("summary", "unavailable")] });
    expect(costs(check, ["casualty"])).toEqual([ONE]);
  });

  it("names no number where there is none, and looks at what was found outside where there is no document", () => {
    const left = failed({ parts: [part("casualty", "done"), part("playbook", "failed"), part("summary", "done")] });
    expect(startWords(left, null).steps).toEqual(["The documents are checked against the playbook. A flag that counts changes the score."]);
    expect(startWords(aiCheck({ unchecked: "no_documents" }), "50").steps[1]).toBe("What outside sources found is checked against the playbook. A flag that counts changes the score of 50.");
    expect(startWords(aiCheck(UNREAD), "50")).toEqual({ lead: "Optional. One click starts what is missing:", steps: [
      "The casualty agent looks through the file for evidence.", "A summary of the file is written."] });
    const nothing = failed({ parts: [part("casualty", "failed"), part("playbook", "failed"), part("summary", "failed")] });
    expect(startWords(nothing, "50").lead).toBe("Optional. One click starts what is missing:");
  });

  // The rows of "Every state of the list" in the plan: what is in the list is "missing".
  const LONE = { playbook: "The playbook check: extra, usually less than $1. It has no limit.", summary: "The summary: extra, usually less than $1. It has no limit." };
  const once = (line: string) => line.replace("run again too", "run too");
  it.each([
    [1, "missing", "missing", [EXTRA]],
    [2, "missing", "done", [LONE.playbook, SUMMARY_TOO, REST]],
    [3, "done", "missing", [LONE.summary, PLAYBOOK_TOO, REST]],
    [4, "done", "done", [BOTH_TOO, REST]],
    [5, "empty", "missing", [LONE.summary, once(PLAYBOOK_TOO)]],
    [6, "empty", "done", [once(BOTH_TOO), REST]],
    [7, "unavailable", "missing", [LONE.summary]],
    [8, "unavailable", "done", [SUMMARY_TOO, REST]],
    [9, "unavailable", "unavailable", []],
  ] as const)("says in every state of the list what the click costs: row %i", (_row, playbook, summary, lines) => {
    const rest = [part("playbook", playbook), part("summary", summary)];
    const said = (agents: AiCheck["parts"]) => {
      const check = aiCheck({ parts: [...agents, ...rest] });
      return costs(check, unfinished(check).map((p) => p.part));
    };
    expect(said([part("casualty")])).toEqual([ONE, ...lines]);
    const two = lines.map((line) => line.replace("the agent finds", "the agents find"));
    expect(said([part("casualty"), part("property")])).toEqual([TWO, ...two]);
    expect(said([part("casualty", "done"), part("property")])).toEqual([ONE, ...lines.filter((line) => line !== REST), REST]);
    expect(said([part("casualty", "limit"), part("property", "failed")])).toEqual([TWO, ...two.filter((line) => line !== REST),
      "The casualty agent starts again from the beginning and can stop at its limit again.", "What failed costs again.", ...two.filter((line) => line === REST)]);
    expect(said([part("casualty", "limit"), part("property", "limit")])).toContain("The casualty agent and the property agent start again from the beginning and can stop at their limit again.");
  });

  it.each([
    [10, "missing", "missing", [TOGETHER, REST]],
    [11, "missing", "done", ["The playbook check: usually less than $1. It has no limit.", SUMMARY_TOO, REST]],
    [12, "done", "missing", ["The summary: usually less than $1. It has no limit.", REST]],
  ] as const)("says in every state of the list what the click costs: row %i", (_row, playbook, summary, lines) => {
    const said = (agent: AiCheck["parts"][number]) => {
      const check = aiCheck({ parts: [agent, part("playbook", playbook), part("summary", summary)] });
      return costs(check, unfinished(check).map((p) => p.part));
    };
    expect(said(part("casualty", "done"))).toEqual(lines);
    const nothingDone = playbook === "missing" && summary === "missing";
    expect(said(NO_SKILLS)).toEqual(nothingDone ? [TOGETHER] : lines);
  });

  it("names what can run or follow, and nothing else, whatever state each part is in", () => {
    const states = ["missing", "done", "failed", "limit", "review", "unavailable", "empty"] as const;
    const named = (lines: string[], part: string) => lines.some((line) => line.toLowerCase().includes(part));
    let seen = 0;
    for (const casualty of states) for (const property of [...states, null]) for (const playbook of states) for (const summary of states) {
      const check = aiCheck({ parts: [part("casualty", casualty), ...(property ? [part("property", property)] : []), part("playbook", playbook), part("summary", summary)] });
      const listed = unfinished(check).map((p) => p.part);
      if (!listed.length) continue;
      seen += 1;
      const lines = costs(check, listed);
      const agent = listed.includes("casualty") || listed.includes("property");
      const read = listed.includes("playbook");
      expect(named(lines, "agent")).toBe(agent);
      expect(named(lines, "playbook check")).toBe(read || (agent && (playbook === "done" || playbook === "empty")));
      expect(named(lines, "summary")).toBe(listed.includes("summary") || (summary === "done" && (agent || read)));
      // Said last, after everything that can still run has been named.
      expect(lines.indexOf(REST)).toBe(check.parts.some((p) => p.state === "done") ? lines.length - 1 : -1);
      expect(named(lines, "costs again")).toBe(check.parts.some((p) => p.state === "failed"));
      expect(named(lines, "from the beginning")).toBe(check.parts.some((p) => p.state === "limit"));
    }
    expect(seen).toBeGreaterThan(1000);
  });

  it("one part again, each by itself, with what follows it", () => {
    const an = ONE.replace("The", "An");
    expect(costs(doneCheck(), ["casualty", "playbook", "summary"], true)).toEqual([`${an} ${BOTH_TOO}`,
      `The playbook check: usually less than $1, without a limit. ${SUMMARY_TOO}`, "The summary: usually less than $1, without a limit."]);
    const two = doneCheck({ parts: [part("casualty", "done"), part("property", "done"), part("playbook", "empty"), part("summary", "failed")] });
    expect(costs(two, ["casualty", "property"], true)).toEqual([`${an} ${once(PLAYBOOK_TOO)}`]);
    expect(costs(doneCheck({ parts: [part("playbook", "done"), part("summary", "failed")] }), ["playbook"], true)).toEqual(["The playbook check: usually less than $1, without a limit."]);
    expect(costs(doneCheck(), ["summary"], true)).toEqual(["The summary: usually less than $1, without a limit."]);
  });

  it.each([
    ["no document", aiCheck(UNREAD), "The score of 50 stays preliminary: this file has no documents to check."],
    ["no document, after the check", failed({ unchecked: "no_documents" }), "The score of 50 stays preliminary: this file has no documents to check."],
    ["no approved playbook", aiCheck({ unchecked: "no_playbook" }), "The score of 50 stays preliminary: no playbook is approved yet."],
    ["no approved instructions", aiCheck({ parts: [NO_SKILLS, part("playbook")] }), "The score of 50 stays preliminary: the instructions for the agents are not approved."],
    ["an agent that waits for something else", aiCheck({ parts: [part("casualty", "unavailable", { reason: "assign this file first" })] }), "The score of 50 stays preliminary: the casualty agent cannot run yet."],
    ["agents alone", aiCheck({ parts: [part("casualty"), part("playbook", "unavailable", HERE), part("summary", "unavailable", HERE)] }), "The score of 50 stays preliminary: the check against the playbook cannot run here."],
    ["AI off", aiCheck({ ai_on: false, unchecked: "no_documents" }), ""],
    ["the playbook looks for nothing here", aiCheck({ parts: [part("casualty"), part("playbook", "unavailable", { reason: "the playbook looks for nothing in a file like this" })] }), ""],
    ["nothing in the way", aiCheck(), ""],
    ["a line came to a file without a document", doneCheck({ gap: "lines", gap_words: "A line was added after the AI check.", unchecked: "no_documents" }), "A line was added after the AI check. The score of 50 stays preliminary: this file has no documents to check."],
    ["a line came", doneCheck({ gap: "lines", gap_words: "A line was added after the AI check." }), "A line was added after the AI check. The score is preliminary."],
  ])("says before the click that the score stays preliminary, and why: %s", (_when, check, words) => {
    expect(aboutScore(check, "50", true)).toBe(words);
    // Before the review and after it nobody can pay, and without a score nothing is preliminary.
    expect(aboutScore(check, "50", false)).toBe(check.gap_words && check.gap !== "incomplete" ? `${check.gap_words} The score is preliminary.` : "");
    expect(aboutScore(check, null, true)).toBe(check.gap_words && check.gap !== "incomplete" ? check.gap_words : "");
  });

  it.each([
    [part("casualty", "done", { findings: 1 }), "1 finding. It changes nothing by itself."],
    [part("casualty", "done", { findings: 2 }), "2 findings. They change nothing by themselves."],
    [part("casualty", "done", { findings: 0 }), "Nothing found."],
    [part("casualty", "done"), "Done."],
    [part("playbook", "done"), "1 red flag counted, not yet confirmed."],
    [part("summary", "done"), "Written."],
    [part("property", "failed", { reason: "The model is overloaded." }), "Failed. The model is overloaded."],
    [part("property", "failed"), "Failed."],
    [part("property", "limit"), "Stopped at its limit of $3.00. What it found until then is kept below."],
    [part("property", "review"), "Done. What it found waits below for somebody to accept it."],
    [part("property"), "Not done yet."],
    [part("playbook", "empty", { reason: "this file has no documents" }), "This file has no documents."],
    [part("summary", "unavailable", HERE), "Not available here."],
    [part("property", "unavailable", HERE), "Not available here."],
    [NO_SKILLS, "Cannot run yet: the instructions for the agents are not approved."],
  ])("%#", (p, words) => expect(partWords(doneCheck(), p)).toBe(words));

  it("says of a part that was done that it no longer covers the file, not that it was never done", () => {
    expect(partWords(doneCheck({ gap: "documents" }), part("playbook"))).toBe("No longer covers the whole file.");
    for (const check of [aiCheck(), doneCheck(), failed()]) expect(partWords(check, part("summary"))).toBe("Not done yet.");
  });
});

describe("what it changed", () => {
  const running = aiCheck({ id: "c1", running: true });
  const SCORE = { was: "50", now: "35" };
  const LABEL = { was: "Preliminary", now: "Recalculated" };
  const NEW = " [New: a summary and 2 findings.]";
  const late = { gap: "documents", gap_words: "The documents changed after the AI check." };
  it.each([
    ["the score", running, doneCheck(), `The AI check is done. Score: [50 -> 35], [Preliminary -> Recalculated], because 1 red flag counted.${NEW}`, { score: SCORE, label: LABEL }, "The AI check is done. Score 50, now 35."],
    ["flags of both colours", running, doneCheck({ after: "45", red_moved: 2, green_moved: 1, red: 2, green: 1 }), `The AI check is done. Score: [50 -> 45], [Preliminary -> Recalculated], because 2 red flags and 1 green flag counted.${NEW}`, { score: { was: "50", now: "45" }, label: LABEL }, "The AI check is done. Score 50, now 45."],
    ["a second check, one flag more and one gone", doneCheck({ running: true }), doneCheck({ before: "35", after: "60", red_moved: -1, green_moved: 1, red: 0, green: 1, parts: [] }), "The AI check is done. Score: [35 -> 60], because 1 green flag counted and 1 red flag no longer counted.", { score: { was: "35", now: "60" } }, "The AI check is done. Score 35, now 60."],
    ["a score no flag has moved", running, doneCheck({ red_moved: 0, green_moved: 0 }), `The AI check is done. Score: [50 -> 35], [Preliminary -> Recalculated]. No new flag moved it: something else has changed since the score was last worked out.${NEW}`, { score: SCORE, label: LABEL }, "The AI check is done. Score 50, now 35."],
    ["the label alone", running, doneCheck({ after: "50", red: 0, undecided: 0, parts: [part("casualty", "done", { findings: 0 }), part("playbook", "done")] }), "The AI check is done. Still 50, [Preliminary -> Recalculated]: no flag counted.", { label: LABEL }, "The AI check is done. Still 50."],
    ["a second check, nothing", doneCheck({ running: true }), doneCheck({ before: "35", parts: [part("casualty", "done", { latest: false }), part("summary", "done", { latest: false })] }), "The AI check is done. Still 35: 1 red flag counted.", {}, "The AI check is done. Still 35."],
    ["no score", running, doneCheck({ before: null, after: null, red: 0, undecided: 0 }), `The AI check is done. No flag counted. There is no score.${NEW}`, { label: LABEL }, "The AI check is done."],
    ["a score where there was none", running, doneCheck({ before: null, parts: [part("summary", "failed")] }), "The AI check is done. Score: 35, [Preliminary -> Recalculated]. 1 red flag counted.", { label: LABEL }, "The AI check is done. Score now 35."],
    ["an older summary, no score any more", running, failed({ after: null }), `The AI check is not complete: the property agent failed. There is no score. [New: a summary and 1 finding.]`, {}, "The AI check is not complete."],
    ["a part failed", running, failed({ after: "50", parts: [part("property", "failed")] }), "The AI check is not complete: the property agent failed. Still 50, and preliminary.", {}, "The AI check is not complete."],
    ["a part failed, the score moved", running, failed(), "The AI check is not complete: the property agent failed. Score: [50 -> 35], because 1 red flag counted, and preliminary. [New: a summary and 1 finding.]", { score: SCORE }, "The AI check is not complete. Score 50, now 35."],
    ["a part failed, no flag moved the score", running, failed({ red_moved: 0, parts: [part("property", "failed")] }), "The AI check is not complete: the property agent failed. Score: [50 -> 35], and preliminary. No new flag moved it: something else has changed since the score was last worked out.", { score: SCORE }, "The AI check is not complete. Score 50, now 35."],
    ["a document came meanwhile", running, doneCheck({ ...late, after: "50" }), `The AI check is done. Still 50, and preliminary, because something changed while it ran.${NEW}`, {}, "The AI check is done. Still 50, and preliminary."],
    ["a document came meanwhile, the score moved", running, doneCheck({ ...late, parts: [part("casualty", "missing", { latest: true })] }), "The AI check is done. Score: [50 -> 35], because 1 red flag counted, and preliminary, because something changed while it ran.", { score: SCORE }, "The AI check is done. Score 50, now 35, and preliminary."],
    ["a document came meanwhile, over a complete check", doneCheck({ running: true }), doneCheck({ ...late, before: "35", parts: [] }), "The AI check is done. Still 35, and preliminary, because something changed while it ran.", { label: { was: "Recalculated", now: "Preliminary" } }, "The AI check is done. Still 35, and preliminary."],
    ["a document came meanwhile, and a part failed", running, failed({ ...late, after: "50", parts: [part("casualty", "failed"), part("playbook", "missing", { latest: true })] }), "The AI check is not complete: the casualty agent failed. Still 50, and preliminary.", {}, "The AI check is not complete."],
    ["a document came meanwhile, and the summary failed", running, doneCheck({ ...late, after: "50", parts: [part("summary", "failed")] }), "The AI check is done. Still 50, and preliminary, because something changed while it ran.", {}, "The AI check is done. Still 50, and preliminary."],
    ["one part again beside what was left behind before", doneCheck({ ...late, running: true }), doneCheck({ ...late, before: "35", parts: [part("casualty"), part("playbook"), part("summary", "done")] }), "The AI check is done. Still 35, and preliminary. [New: a summary.]", {}, "The AI check is done. Still 35, and preliminary."],
    ["a new playbook while two parts ran, beside one that still stands", running, doneCheck({ gap: "playbook", gap_words: "A new playbook was approved after the AI check.", after: "50", red_moved: 0, parts: [part("casualty", "done"), part("playbook", "missing", { latest: true }), part("summary", "done", { latest: false })] }), "The AI check is done. Still 50, and preliminary, because something changed while it ran.", {}, "The AI check is done. Still 50, and preliminary."],
    ["an agent run again failed", doneCheck({ running: true }), doneCheck({ before: "35", parts: [part("casualty", "failed", STANDS), part("playbook", "done", { latest: false })] }), "The casualty agent was run again and failed. What was found before still stands. Still 35: 1 red flag counted.", {}, "The casualty agent failed. The score stays 35."],
    ["an agent run again stopped at its limit", doneCheck({ running: true }), doneCheck({ before: "35", parts: [part("property", "limit", STANDS)] }), "The property agent was run again and reached its limit of $3.00. What was found before still stands. Still 35: 1 red flag counted.", {}, "The property agent reached its limit of $3.00. The score stays 35."],
    ["the documents checked again failed, no score", doneCheck({ running: true }), doneCheck({ before: null, after: null, parts: [part("playbook", "failed", STANDS)] }), "The check of the documents was run again and failed. What was found before still stands. 1 red flag counted. There is no score.", {}, "The check of the documents failed."],
    ["the summary written again failed, and the score moved with something else", doneCheck({ running: true }), doneCheck({ red_moved: 0, parts: [part("summary", "failed", STANDS)] }), "Writing the summary again failed. The one from before still stands. Score: [50 -> 35]. No new flag moved it: something else has changed since the score was last worked out.", { score: SCORE }, "Writing the summary again failed. Score 50, now 35."],
    ["an agent run again failed, and what is still missing too", running, failed({ after: "50", parts: [part("casualty", "failed", STANDS), part("playbook", "failed")] }), "The AI check is not complete: the casualty agent failed and the check against the playbook failed. Still 50, and preliminary.", {}, "The AI check is not complete."],
    ["the first summary failed", running, doneCheck({ parts: [part("casualty", "done"), part("summary", "failed")] }), "The AI check is done. Score: [50 -> 35], [Preliminary -> Recalculated], because 1 red flag counted.", { score: SCORE, label: LABEL }, "The AI check is done. Score 50, now 35."],
    ["no approved playbook", running, failed({ unchecked: "no_playbook", after: "50", parts: [part("casualty", "done", { findings: 1 }), part("summary", "done")] }), "The AI check is not complete: the documents were not checked. Still 50, and preliminary. [New: a summary and 1 finding.]", {}, "The AI check is not complete."],
    ["no document to check", running, failed({ unchecked: "no_documents", after: "50", parts: [part("casualty", "done", { findings: 1 }), part("summary", "done")] }), "The AI check is not complete: this file has no documents to check. Still 50, and preliminary. [New: a summary and 1 finding.]", {}, "The AI check is not complete: this file has no documents to check."],
    ["no document, and what was found outside moved the score", running, failed({ unchecked: "no_documents", parts: [part("playbook", "done")] }), "The AI check is not complete: this file has no documents to check. Score: [50 -> 35], because 1 red flag counted, and preliminary.", { score: SCORE }, "The AI check is not complete: this file has no documents to check. Score 50, now 35."],
    ["the instructions are not approved", running, failed({ after: "50", parts: [NO_SKILLS, part("playbook", "done")] }), "The AI check is not complete. The casualty agent cannot run yet: the instructions for the agents are not approved. Still 50, and preliminary.", {}, "The AI check is not complete."],
  ] as const)("%s", (_what, was, now, words, marks, bar) => {
    const change = checkChanged(was, now);
    expect(said(change.did)).toBe(words);
    expect(change.marks).toEqual(marks);
    expect(change.bar).toBe(bar);
  });
});

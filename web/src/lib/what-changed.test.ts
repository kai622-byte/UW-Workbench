import { describe, expect, it } from "vitest";

import type { Findings, SubmissionDetail, Triage } from "@/lib/api";

import { figures, followed, inQueue, movedInQueue, newlyDeclined, openItems, type Words } from "./what-changed";

const score = (id: string, value: string | null, tier = "considered", state = "scored") => ({ id, value, tier, state });
const triage = (now: object, earlier: object[] = [], lines: object[] = []) => ({ score: now, earlier, lines }) as unknown as Triage;
const said = (words: Words) => words.map((w) => (typeof w === "string" ? w : `~~${w.was}~~ **${w.now}**`)).join("").trim();

describe("the tier, the score and the open items after a click", () => {
  const before = triage(score("a", "50"));

  it("says what moved, old and new, and then what did not", () => {
    const now = triage(score("b", "35.4"), [score("a", "50")]);
    expect(said(followed(...figures({ triage: before, open: 5 }, { triage: now, open: 4 }))))
      .toBe("Score: ~~50~~ **35**. Open items: ~~5~~ **4**. The tier is still Considered.");
  });

  it("says in one sentence that none of them moved", () => {
    expect(said(followed(...figures({ triage: before, open: 5 }, { triage: before, open: 5 }))))
      .toBe("Tier, score and open items are unchanged.");
  });

  it("takes the old score from the server's own record, and claims no old number of open items when another scoring came between", () => {
    // A colleague's click gave "b" after this window had read "a"; this person's click gave "c".
    const now = triage(score("c", "35"), [score("b", "45", "undesirable"), score("a", "50")]);
    expect(said(followed(...figures({ triage: before, open: 5 }, { triage: now, open: 4 }))))
      .toBe("Tier: ~~Undesirable~~ **Considered**. Score: ~~45~~ **35**.");
  });

  it("claims nothing it did not know: no score or no open items read before the click", () => {
    const now = triage(score("b", "35"), [score("a", "50")]);
    expect(said(followed(...figures({}, { triage: now, open: 4 })))).toBe("");
    expect(said(followed(...figures({ triage: before }, { triage: now, open: 4 })))).toBe("Score: ~~50~~ **35**. The tier is still Considered.");
  });

  it("names a state without a number, and a missing tier, as words", () => {
    const old = triage(score("a", null, "none", "needs_information"));
    const now = triage(score("b", "50"), [score("a", null, "none", "needs_information")]);
    expect(said(followed(...figures({ triage: old, open: 1 }, { triage: now, open: 1 }))))
      .toBe("Tier: ~~unknown~~ **Considered**. Score: ~~needs information~~ **50**. 1 item is still open.");
  });

  it("names what stayed when only the open items moved, and that none is open", () => {
    const now = triage(score("b", "50"), [score("a", "50")]);
    expect(said(followed(...figures({ triage: before, open: 1 }, { triage: now, open: 0 }))))
      .toBe("Open items: ~~1~~ **0**. The tier is still Considered and the score is still 50.");
    const missing = triage(score("a", null, "considered", "needs_information"));
    const scored = triage(score("b", null, "preferred", "needs_information"), [score("a", null, "considered", "needs_information")]);
    expect(said(followed(...figures({ triage: missing, open: 0 }, { triage: scored, open: 0 }))))
      .toBe("Tier: ~~Considered~~ **Preferred**. The score is still “needs information” and no item is open.");
  });

  const items = (...names: string[]) => openItems({ missing: names.map((label) => ({ label })) } as unknown as Findings);
  const loss = (year: number, line = "General liability") => `${line}: no loss run for ${year}`;
  it.each<[string, string[], string[], string]>([
    ["one left and another came in", ["Effective date is unconfirmed", "A", "B"], ["A", "B", loss(2026)],
      `Tier and score are unchanged. Open items: still 3, one of them new: ${loss(2026)}.`],
    ["the number moved", ["A", "B"], ["A", "B", loss(2026, "Property")],
      `Open items: ~~2~~ **3**, one of them new: ${loss(2026, "Property")}. The tier is still Considered and the score is still 50.`],
    ["two came in", ["A", "B", "C"], ["A", loss(2025), loss(2026)],
      `Tier and score are unchanged. Open items: still 3, two of them new: ${loss(2025)} and ${loss(2026)}.`],
    ["three came in", ["A"], ["A", "B", "C", "D"],
      "Open items: ~~1~~ **4**, 3 of them new. The tier is still Considered and the score is still 50."],
    ["three came in and the number stayed", ["A", "B", "C", "D"], ["A", "E", "F", "G"], "Tier and score are unchanged. Open items: still 4, 3 of them new."],
    ["the only one is another", ["A"], ["B."], "Tier and score are unchanged. Open items: still 1, a new one: B."],
    ["both are others", ["A", "B"], ["C", "D"], "Tier and score are unchanged. Open items: still 2, both new: C and D."],
    ["all are others", [], ["A", "B", "C"], "Open items: ~~0~~ **3**, all new. The tier is still Considered and the score is still 50."],
    ["none came in", ["A", "B"], ["A"], "Open items: ~~2~~ **1**. The tier is still Considered and the score is still 50."],
    ["they stand in another order", ["A", "B"], ["B", "A"], "Tier, score and open items are unchanged."],
  ])("names the open items that are new: %s", (_when, was, now, expected) => {
    const at = (names: string[]) => ({ triage: before, open: names.length, items: items(...names) });
    expect(said(followed(...figures(at(was), at(now))))).toBe(expected);
  });

  it("counts a rule that waits for one thing less as the same item, and a note and a rule that came in as new", () => {
    const rule = (rule_id: string, ...missing_labels: string[]) => ({ rule_id, line: "property", name: `Rule ${rule_id}`, missing_labels });
    const at = (needs_attention: number, found: object) => ({ triage: before, open: needs_attention, items: openItems(found as Findings) });
    const was = at(1, { unevaluated: [rule("1", "roof age", "year built")] });
    expect(said(followed(...figures(was, at(1, { unevaluated: [rule("1", "roof age")] }))))).toBe("Tier, score and open items are unchanged.");
    expect(said(followed(...figures(was, at(3, { unevaluated: [rule("1", "roof age"), rule("2", "roof age", "stories")], notes: [{ text: "Ask for the survey." }] })))))
      .toBe("Open items: ~~1~~ **3**, two of them new: Rule 2 needs roof age, stories and Ask for the survey. The tier is still Considered and the score is still 50.");
  });

  it("names the endorsements only when their number moved", () => {
    const at = (endorsements: number) => ({ triage: before, open: 0, endorsements });
    expect(said(followed(...figures(at(9), at(7))))).toBe("Endorsements: ~~9~~ **7**. Tier, score and open items are unchanged.");
    expect(said(followed(...figures(at(9), at(9))))).toBe("Tier, score and open items are unchanged.");
  });

  it("names a line the guide now suggests declining, never one it suggested before or did not know", () => {
    const line = (name: string, decline_suggested: boolean) => ({ line: name, decline_suggested });
    const was = triage(score("a", "50"), [], [line("excess", false), line("property", true)]);
    const now = triage(score("b", "50"), [], [line("excess", true), line("property", true), line("general_liability", true)]);
    expect(newlyDeclined(was, now)).toEqual([" ", { now: "the guide suggests declining XS.", why: "excess" }]);
    expect(newlyDeclined(undefined, now)).toEqual([]);
  });
});

describe("where the file is in the work queue", () => {
  const file = (stage: string, waiting_on_broker_since: string | null = null) => ({ stage, waiting_on_broker_since }) as unknown as SubmissionDetail;

  it.each([
    ["triaged", null, "To work"], ["in_review", null, "In review"], ["in_review", "2026-12-20", "Waiting on broker"],
    ["ready_for_rating", null, "Ready for rating"], ["cleared", null, "Arriving"],
    ["declined", "2026-12-20", "Closed, in “History and all files”"], ["bound", null, "Bound, in “History and all files”"],
  ])("%s, waiting since %s: %s", (stage, since, tab) => {
    expect(inQueue(file(stage, since))).toBe(tab);
  });

  it("is said only when it moved", () => {
    expect(movedInQueue(file("triaged"), file("in_review"))).toBe(" In the work queue it is now under In review.");
    expect(movedInQueue(file("triaged"), file("triaged"))).toBe("");
  });
});

it("names no movement or new suggestion without both readings", () => {
  const a = score("a", "50");
  const before = triage(a, [], [{ line: "excess", decline_suggested: false }]);
  expect(newlyDeclined(before, before)).toEqual([]);
  expect(figures({ triage: before }, { triage: triage(score("b", "45")) })[0]).toEqual({});
  expect(figures({ triage: before }, { triage: { ...before, score: null, earlier: [a] } as unknown as Triage })[0]).toEqual({});
  expect(figures({ open: 3, endorsements: 1 }, { triage: before })[0]).toEqual({});
  expect(figures({}, { triage: before, endorsements: 2 })[0]).toEqual({});
  expect(said(followed(...figures({ open: 2 }, { triage: before, open: 2 })))).toBe("2 items are still open.");
});

it("names movements, then what stayed the same, before a new suggestion", () => {
  const values = { score: { was: "50", now: "35" }, open: { was: "4", now: "4" } };
  const suggestion = { now: "the guide suggests declining XS.", why: "excess" };
  expect(followed(values, [" ", suggestion])).toEqual([
    " Score: ", values.score, ".", " 4 items are still open.", " ", suggestion,
  ]);
});

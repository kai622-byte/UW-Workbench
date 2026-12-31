import type { AiCheck } from "@/lib/api";

type Part = AiCheck["parts"][number];

/** One part of an AI check, "missing" unless said otherwise. */
export const part = (name: Part["part"], state: Part["state"] = "missing", more: Partial<Part> = {}): Part => ({
  part: name, state, reason: null, unavailable: null, latest: state !== "missing", stands: state === "done", findings: null, ...more,
});

/** The AI check of a file nobody has run it on; `over` says what is different. */
export const aiCheck = (over: Partial<AiCheck> = {}): AiCheck => ({
  version: 1, running: false, id: null, started_by: null, started_at: null, finished_at: null, comes_back_to: null,
  parts: [part("casualty"), part("playbook"), part("summary")],
  gap: "not_run", gap_words: null, unchecked: null, before_first: null, before: null, after: null, red_moved: 0, green_moved: 0,
  red: 0, green: 0, undecided: 0, run_cap: "3.00", ai_on: true, ...over,
});

/** One that has ended with every part done: the score was 50 and is 35 with one red flag. */
export const doneCheck = (over: Partial<AiCheck> = {}): AiCheck => aiCheck({
  version: 2, id: "c1", started_by: { id: "u1", name: "Priya Venkataraman" } as AiCheck["started_by"],
  started_at: "2026-11-16T15:00:00Z", finished_at: "2026-11-16T15:02:00Z", gap: null,
  parts: [part("casualty", "done", { findings: 2 }), part("playbook", "done"), part("summary", "done")],
  before_first: "50.00", before: "50.00", after: "35.00", red_moved: 1, green_moved: 0, red: 1, undecided: 1, ...over,
});

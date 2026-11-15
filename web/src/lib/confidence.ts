import type { SlotConfidence } from "@/lib/api";

/** The wording for how sure a reading was. The figure comes from the API. */
export const CONFIDENCE_HELP =
  "Average of how sure the reading was of each value, lowered where a check found a problem. " +
  "It is the reading's own estimate, not measured accuracy.";

export const SLOT_NAMES: Record<SlotConfidence["slot"], string> = {
  submission_documents: "Submission documents",
  loss_runs: "Loss runs",
};

export function percent(confidence: string | number): string {
  return `${Math.round(Number(confidence) * 100)}%`;
}

export function lowNote(low: number): string {
  return low
    ? `${low} value${low === 1 ? "" : "s"} under 70%`
    : "none under 70%";
}

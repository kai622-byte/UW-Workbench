import type { SubmissionListItem } from "@/lib/api";
import { label } from "@/lib/format";

import { TIER_WORDS, wholeScore } from "./submission/triage";

/** A score kept from the earlier structure is never set beside the new ones unmarked. */
export const EARLIER = "earlier structure";

export function queueLabel(row: Pick<SubmissionListItem, "score_state" | "structure" | "score_label">) {
  return row.score_state === "scored" && row.structure !== 1 && row.score_label
    ? row.score_label.replace(/^./, c => c.toUpperCase()) : "";
}

/** The score column of the work queue's export, in the words the column shows. */
export function scoreExportText(r: SubmissionListItem): string {
  if (r.score_state === null) return "";
  const shown =
    r.score_state === "scored"
      ? `${wholeScore(r.score)}${queueLabel(r) ? ` (${queueLabel(r)})` : ""}`
      : label(r.score_state);
  return r.structure === 1 ? `${shown} (${EARLIER})` : shown;
}

/** The Lines column of the export: a file has no colour, so each line says its tier in words. */
export function linesExportText(r: SubmissionListItem): string {
  return r.lines
    .map((line) => {
      const found = r.line_tiers?.find((t) => t.line === line);
      if (!found) return label(line);
      return `${label(line)} (${found.tier === "none" ? "tier unknown" : TIER_WORDS[found.tier]})`;
    })
    .join("; ");
}

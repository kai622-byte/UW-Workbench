import type { SubmissionListItem } from "@/lib/api";
import { label } from "@/lib/format";

import { wholeScore } from "./submission/triage";

/** A score kept from the earlier structure is never set beside the new ones unmarked. */
export const EARLIER = "earlier structure";

/** The score column of the work queue's export, in the words the column shows. */
export function scoreExportText(r: SubmissionListItem): string {
  if (r.score_state === null) return "";
  const shown =
    r.score_state === "scored"
      ? `${wholeScore(r.score)}${r.flags_read === false ? " (not read yet)" : ""}`
      : label(r.score_state);
  return r.structure === 1 ? `${shown} (${EARLIER})` : shown;
}

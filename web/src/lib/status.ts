import type { MarkKind } from "@/components/ui/marks";
import type {
  Delivery,
  EmailStatus,
  ExtractionRun,
  Finding,
  SuggestionEmailState,
  VersionStatus,
} from "@/lib/api";

/*
 * Which mark goes beside a status the API reports. Only the choice of mark lives here;
 * the words always come from the API or the screen, and the signal colours, icons and
 * row tints from the marks (waiting is refer, failed and held are fail, done is pass).
 */

export const EMAIL_STATUS_MARK: Record<EmailStatus, MarkKind | null> = {
  received: "progress", // being read
  processed: "done",
  needs_review: "waiting",
  unrelated: null,
  failed: "failed",
};

export const VERSION_STATUS_MARK: Record<VersionStatus, MarkKind | null> = {
  draft: "waiting",
  submitted: "waiting",
  approved: "done",
  superseded: null,
  discarded: null,
};

export const DELIVERY_STATUS_MARK: Record<Delivery["status"], MarkKind | null> = {
  received: "waiting", // stored, waiting for a person (an unknown broker contact)
  processed: "done",
  rejected: "held",
  failed: "failed",
};

// Things that stop work until something changes, rather than wait on a decision.
const HELD = new Set(["model_unavailable", "extraction_unavailable", "uncertain_reading", "sanctions_match"]);
const FAILED = new Set([
  "model_error",
  "extraction_failed",
  "listener_failed",
  "loss_run_not_by_line",
]);

/** A reason something waits for a person (an email's or a submission's `attention`). None once settled. */
export function attentionMark(item: Pick<Finding, "code" | "settled">): MarkKind | null {
  if (item.settled) return null;
  if (HELD.has(item.code)) return "held";
  if (FAILED.has(item.code)) return "failed";
  return "waiting";
}

/** A check result on a document's reading. */
export function findingMark(finding: Pick<Finding, "code" | "severity">): MarkKind {
  if (HELD.has(finding.code)) return "held";
  return finding.severity === "error" ? "failed" : "waiting";
}

/** A reading that did not finish: held when nothing could run it, else failed. */
export function runMark(run: Pick<ExtractionRun, "status">): MarkKind {
  return run.status === "unavailable" ? "held" : run.status === "succeeded" ? "done" : "failed";
}

/**
 * A tier (docs/screens.md), drawn as a chip: Adverse is held (the fail
 * signal, the octagon), Caution waits on the reader (the refer signal, the triangle),
 * Attractive is pass (the green chip and check): the words a score kept from the earlier
 * structure keeps. The appetite guide's four tiers are not signals (depth contract T22)
 * and take no signal chip.
 */
export const TIER_MARK: Record<string, MarkKind | null> = {
  preferred: null,
  considered: null,
  undesirable: null,
  na: null,
  adverse: "held",
  caution: "waiting",
  attractive: "done",
  none: null,
};

/**
 * What happened to a suggestion's email: only a failed send is an exception. Emailed,
 * no mail set up and no email on record are plain words.
 */
export const SUGGESTION_EMAIL_MARK: Record<SuggestionEmailState, MarkKind | null> = {
  sent: null,
  failed: "failed",
  not_set_up: null,
  none: null,
};

/** A score's state, shown in place of the number when it is not scored. */
export const SCORE_STATE_MARK: Record<string, MarkKind | null> = {
  scored: null,
  needs_information: "waiting",
  decline_suggested: "held",
};

// The workbench's words for rules and versions, and the helpers for the versions query
// that the rules panel's modules share.

import type { QueryClient } from "@tanstack/react-query";

import type { MarkKind } from "@/components/ui/marks";
import type { Line, RuleOutcome, RuleRow, RuleSubject, VersionDetail } from "@/lib/api";

// The workbench's own words for what a rule says (docs/screens.md, "The words").
export const OUTCOME_WORDS: Record<RuleOutcome, string> = {
  prefer: "Attractive",
  flag: "Caution",
  decline: "Adverse",
  consider: "Considered",
  na: "N/A",
  comment: "Note",
  recommend: "Recommend",
};
// A tier carries a mark only when it asks for attention.
export const OUTCOME_MARK: Partial<Record<RuleOutcome, MarkKind>> = { flag: "waiting", decline: "held" };
export const APPETITE_OUTCOMES: RuleOutcome[] = ["prefer", "flag", "decline", "comment"];
/** What a playbook rule may give (depth contract D4): a flag or a comment. */
export const PLAYBOOK_OUTCOMES: RuleOutcome[] = ["flag", "comment"];

export const LINES: Line[] = [
  "general_liability",
  "commercial_auto",
  "workers_compensation",
  "excess",
  "property",
];
export const SUBJECTS: { value: RuleSubject; words: string; line?: Line }[] = [
  { value: "submission", words: "The submission" },
  { value: "line", words: "A requested line" },
  { value: "vehicle_group", words: "Each group of vehicles", line: "commercial_auto" },
  { value: "exposure", words: "Each general liability exposure", line: "general_liability" },
  { value: "location", words: "Each location", line: "property" },
  { value: "building", words: "Each building", line: "property" },
  { value: "claim", words: "Each claim" },
];
export const COMPARISON_WORDS: Record<string, string> = {
  equals: "is",
  is_not: "is not",
  is_one_of: "is one of",
  is_not_one_of: "is not one of",
  greater_than: "is more than",
  less_than: "is less than",
  is_missing: "is missing",
};
export const STATUS_MARK: Partial<Record<VersionDetail["status"], MarkKind>> = {
  draft: "waiting",
  submitted: "waiting",
  approved: "done",
};
export const STATUS_WORDS: Record<VersionDetail["status"], string> = {
  draft: "Draft",
  submitted: "Waiting for approval",
  approved: "Current",
  superseded: "Superseded",
  discarded: "Discarded",
};

export function outcomeWords(rule: Pick<RuleRow, "outcome" | "applies_to">): string {
  if (rule.outcome === "decline" && rule.applies_to === "submission") return "Decline suggested";
  return OUTCOME_WORDS[rule.outcome];
}

export function versionName(version: Pick<VersionDetail, "kind" | "number">): string {
  const kind = { appetite_rules: "Appetite rules", endorsement_rules: "Endorsement rules",
    score_settings: "Score settings", playbook: "Playbook",
    bind_model: "Likelihood model", skill_files: "Skill files" }[version.kind]; // prettier-ignore
  return `${kind} v${version.number}`;
}

export const VERSIONS_KEY = ["config", "versions", "appetite_rules"];

/** Put a version the API just returned into the list at once, then re-read the rest:
 * the screen shows the change without waiting on the re-read, which a slow link can
 * delay well past the click. */
export function keepVersion(queryClient: QueryClient, version: VersionDetail) {
  queryClient.setQueryData<VersionDetail[]>(VERSIONS_KEY, (all) =>
    !all
      ? [version]
      : all.some((v) => v.id === version.id)
        ? all.map((v) => (v.id === version.id ? version : v))
        : [version, ...all],
  );
  void queryClient.invalidateQueries({ queryKey: ["config"] });
}

/** Which version to open: the one in the address, else a draft, else the current one. */
export function chosenVersion(versions: VersionDetail[], wanted: string): VersionDetail | undefined {
  return (
    versions.find((v) => v.id === wanted) ??
    versions.find((v) => v.status === "draft") ??
    versions.find((v) => v.status === "submitted") ??
    versions.find((v) => v.status === "approved") ??
    versions[0]
  );
}

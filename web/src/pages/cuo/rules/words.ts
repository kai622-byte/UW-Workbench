// The workbench's words for rules and versions, and the helpers for the versions query
// that the rules panel's modules share.

import type { QueryClient } from "@tanstack/react-query";

import type { FilledTier, MarkKind, RuleGave } from "@/components/ui/marks";
import type { Line, RuleOutcome, RuleRow, RuleSubject, VersionDetail } from "@/lib/api";

// What a rule says, in the appetite guide's words for an appetite rule (depth contract T1, T2).
export const OUTCOME_WORDS: Record<RuleOutcome, string> = {
  prefer: "Preferred",
  consider: "Considered",
  na: "N/A",
  decline: "Undesirable",
  flag: "Red flag",
  comment: "Note",
  recommend: "Recommend",
};
// A playbook rule raises a red or a green flag, or comments (T13).
const PLAYBOOK_WORDS: Partial<Record<RuleOutcome, string>> = { flag: "Red flag", prefer: "Green flag", comment: "Note" };
// The tier an appetite rule gives (T2, T11): a decline on a line gives Undesirable.
const APPETITE_TIER: Partial<Record<RuleOutcome, FilledTier>> = {
  prefer: "preferred",
  consider: "considered",
  na: "na",
  decline: "undesirable",
};
/** What an appetite rule may give (T2): a tier, or a comment. It takes no points. */
export const APPETITE_OUTCOMES: RuleOutcome[] = ["prefer", "consider", "na", "decline", "comment"];
/** What a playbook rule may give (T13): a red flag, a green flag or a comment. */
export const PLAYBOOK_OUTCOMES: RuleOutcome[] = ["flag", "prefer", "comment"];
export const ENDORSEMENT_OUTCOMES: RuleOutcome[] = ["recommend"];

/** The outcomes a rule of this kind of version may give. */
export function outcomesFor(kind: VersionDetail["kind"]): RuleOutcome[] {
  if (kind === "playbook") return PLAYBOOK_OUTCOMES;
  if (kind === "endorsement_rules") return ENDORSEMENT_OUTCOMES;
  return APPETITE_OUTCOMES;
}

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

/** A rule's outcome in words; a playbook's `prefer` is a green flag. */
export function outcomeWords(rule: Pick<RuleRow, "outcome" | "applies_to">, kind?: VersionDetail["kind"]): string {
  if (kind === "playbook") return PLAYBOOK_WORDS[rule.outcome] ?? OUTCOME_WORDS[rule.outcome];
  if (rule.outcome === "decline" && rule.applies_to === "submission") return "Decline suggested";
  return OUTCOME_WORDS[rule.outcome];
}

/** A rule of a version as `RuleMark` draws it. */
export function ruleGave(rule: Pick<RuleRow, "outcome" | "applies_to">, kind: VersionDetail["kind"]): RuleGave {
  return {
    outcome: rule.outcome,
    tier: kind === "appetite_rules" ? (APPETITE_TIER[rule.outcome] ?? null) : null,
    on_submission: rule.applies_to === "submission",
    word: outcomeWords(rule, kind),
  };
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

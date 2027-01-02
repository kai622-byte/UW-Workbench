/**
 * The shapes the lanes share (docs/contracts/whole-path.md, section 7), matching
 * `api/app/schemas.py`. Lanes add calls that use them in their own files; a shape only
 * one lane's routes return may live in that lane's file. Money is a string.
 */

import type { UserSummary } from "./account";
import { queryString, request } from "./client";
import type { Line, Stage } from "./submission";

// The appetite guide's four tiers (depth contract T1), then the words a score of structure 1 keeps.
export type Tier =
  | "preferred" | "considered" | "undesirable" | "na"
  | "attractive" | "caution" | "adverse" | "none"; // prettier-ignore
export type ScoreState = "scored" | "needs_information" | "decline_suggested";
export type RuleSubject =
  | "submission" | "line" | "vehicle_group" | "exposure" | "location" | "building"
  | "claim" | "vehicle" | "underlying_policy" | "named_insured"; // prettier-ignore
export type RuleOutcome = "decline" | "flag" | "prefer" | "consider" | "na" | "comment" | "recommend";
export type RuleOrigin = "drafted" | "clarified" | "loaded" | "manual" | "carried";
export type Decision = "undecided" | "confirmed" | "rejected";
export type ConfigKind =
  | "appetite_rules"
  | "endorsement_rules"
  | "score_settings"
  | "playbook" // depth contract D4
  | "bind_model" // depth contract D6
  | "skill_files"; // depth contract A7
export type VersionStatus = "draft" | "submitted" | "approved" | "superseded" | "discarded";
export type RuleResultKind = "fired" | "did_not_fire" | "could_not_evaluate" | "not_applicable";
export type FeedbackSubject = "score" | "summary" | "finding" | "agent_finding";
export type Verdict = "up" | "down";

export interface IndustryType {
  key: string;
  name: string;
  segment: string;
}

/** One reason behind a score, worded by code (never by a model). */
export interface Reason {
  text: string;
  /** true helps, false hurts, null neither. */
  helps: boolean | null;
  /** tier, flags, hit_ratio, likelihood_to_bind; appetite and profitability on a kept score. */
  factor: string;
  link: string | null;
  /** A suggested decline, of the submission or one line. */
  decline?: boolean;
  /** Where a tier stands in `text`: only a line's decline and the tier have any. */
  marks?: ReasonMark[];
}

/**
 * The words of a reason that stand for a tier, as the API gives them: from `start` to just
 * before `end`, counted in characters (code points, as `Array.from(text)` gives them).
 * `line` is the line the words name, or null for the tier alone. The screen never looks
 * for a tier's word itself.
 */
export interface ReasonMark {
  start: number;
  end: number;
  tier: string;
  line: string | null;
}

export interface VehicleGroup {
  id: string;
  vehicle_type: string;
  truck_size: string | null;
  radius: string | null;
  count: number;
  /** Trucks, tractors and trailers only; all four may be empty (exposure research 6.1). */
  unit: "truck" | "tractor" | "trailer" | null;
  business_use: "service" | "retail" | "commercial" | null;
  garaging_state: string | null;
  total_value: string | null;
  removed_at: string | null;
  removed_reason: string | null;
}

export interface LossPeriod {
  id: string;
  line: Line;
  period_start: string;
  period_end: string;
  carrier: string | null;
  /** The date the loss run values its claims at; null when it gives none. */
  valuation_date: string | null;
}

export interface Approval {
  id: string;
  round: number;
  submitted_by: UserSummary;
  submitted_at: string;
  submitter_note: string | null;
  decision: "pending" | "approved" | "returned";
  decided_by: UserSummary | null;
  decided_at: string | null;
  comment: string | null;
}

export interface Version {
  id: string;
  kind: ConfigKind;
  number: number;
  status: VersionStatus;
  origin: "upload" | "rules_file" | "manual" | "seed";
  based_on_version_id: string | null;
  created_by: UserSummary | null;
  created_at: string;
  approved_at: string | null;
  approvals: Approval[];
}

export interface Condition {
  field: string;
  is: string;
  value: unknown;
}

export interface Rule {
  id: string;
  version_id: string;
  ordinal: number;
  name: string;
  rule_set: string;
  applies_to: RuleSubject;
  line: Line | null;
  conditions: Condition[];
  outcome: RuleOutcome;
  message: string;
  points: string | null;
  endorsement_code: string | null;
  passage_id: string | null;
  origin: RuleOrigin;
  decision: Decision;
  edited: boolean;
  decided_by: UserSummary | null;
  decided_at: string | null;
  /** The rule in plain words, written by code from the rule itself. */
  wording: string;
}

export interface Passage {
  id: string;
  document_id: string | null;
  ordinal: number;
  kind: "sentence" | "list_item" | "table_cell" | "heading";
  page: number | null;
  locator: string | null;
  text: string;
  context: string | null;
  disposition: "undecided" | "no_rule_needed";
  covered_by: "rule" | "note" | "none";
}

export interface Note {
  id: string;
  passage_id: string | null;
  text: string;
  origin: RuleOrigin;
  decision: Decision;
  /** A playbook's "look for": the colour of the flag it raises; empty is red. */
  colour?: FlagColour | null;
}

export type FlagColour = "red" | "green";

export interface Message {
  id: string;
  ordinal: number;
  author: "model" | "user";
  user: UserSummary | null;
  body: string;
  passage_ids: string[];
  proposed: Record<string, unknown>;
  model: string | null;
  created_at: string;
}

export interface CustomField {
  id: string;
  key: string;
  label: string;
  type: "text" | "number" | "money" | "yes_no" | "date" | "choice";
  choices: string[];
  scope: "submission" | "line";
  line: Line | null;
  status: "proposed" | "active" | "retired";
  origin: "manual" | "model";
}

export interface RuleResult {
  id: string;
  rule_id: string;
  result: RuleResultKind;
  subjects: { kind: string; id: string; label: string; line: Line | null }[];
  missing_fields: string[];
  facts_read: { field: string; status: "proposed" | "confirmed" | "overridden" }[];
}

export type ScoreComponentKey = "flags" | "hit_ratio" | "likelihood_to_bind" | "profitability";

/** A component of a score of structure 2: ticked or not, with its weight and value. */
export interface ScoreComponent {
  key: ScoreComponentKey;
  label: string;
  on: boolean;
  available: boolean;
  /** Always ticked, with a weight above zero (the flag score). */
  always_on: boolean;
  weight: string;
  value?: string | null;
  /** Its value in the average, or 50 when it could not be worked out. */
  counts_as?: string | null;
  counts_as_50_because?: string | null;
  why_not_worked_out?: string | null;
}

export interface Score {
  id: string;
  state: ScoreState;
  value: string | null;
  tier: Tier;
  /** 2 for the three readings; 1 for a score kept from the earlier structure. */
  structure: number;
  components: ScoreComponent[];
  reasons: Reason[];
  appetite_version_id: string | null;
  settings_version_id: string;
  computed_at: string;
}

/** A version's numbers: structure 2 holds the components and the tier values; a version
 * kept from structure 1 the three weights and the tier points. */
export interface ScoreSettings {
  version_id: string;
  structure: number;
  components: ScoreComponent[];
  tier_values: Record<string, string>;
  /** The points of a green flag. */
  points_prefer: string;
  /** The points of a red flag. */
  points_flag: string;
  hit_ratio_k: string;
  hit_ratio_min_quotes: number;
  weight_appetite: string | null;
  weight_profitability: string | null;
  weight_hit_ratio: string | null;
  tier_points: Record<string, string> | null;
}

export interface HitRatio {
  broker_id: string;
  binds: number;
  quotes: number;
  ratio: string | null;
  adjusted_ratio: string | null;
  book_average: string | null;
  level: "low" | "below_average" | "average" | "above_average" | "high" | null;
  enough_history: boolean;
}

export interface ClearanceFinding {
  id: string;
  /** Empty where the reader may not open the other file. */
  kind: "same_insured" | "duplicate" | "competing_broker" | "too_early" | "second_wholesaler" | null;
  other_submission_id: string | null;
  other_insured_id: string | null;
  basis: Record<string, unknown>;
  status: "open" | "resolved";
  resolution: string | null;
  reason: string | null;
  resolved_by: UserSummary | null;
  resolved_at: string | null;
}

export interface RenewalComparison {
  earlier_submission_id: string;
  values: {
    field: string;
    label: string;
    earlier: unknown;
    earlier_source: string | null;
    now: unknown;
    now_source: string | null;
    differs: boolean;
  }[];
  changed: number;
}

export interface Endorsement {
  id: string;
  code: string;
  /** Empty at home: shown as "Endorsement <code>". */
  title: string | null;
  description: string | null;
}

export interface EndorsementSelection {
  id: string;
  line: Line;
  endorsement: Endorsement;
  recommended: boolean;
  rule_result_id: string | null;
  selected: boolean;
  change_reason: string | null;
  changed_at: string | null;
}

export interface Outcome {
  id: string;
  /** "indicated" holds the figure typed from the rating system (depth contract DP2). */
  kind: "indicated" | "quoted" | "bound" | "lost" | "withdrawn";
  occurred_on: string;
  /** The time of day, where the source gave one (DP3). */
  occurred_at: string | null;
  /** Exactly as the existing system reported it, if the person had it. */
  premium: string | null;
  source: "person" | "import" | "synthetic_history" | "system_of_record";
  recorded_by: UserSummary | null;
  note: string | null;
  import_id: string | null;
  /** Each line's premium as reported (D2): never summed into `premium`, nor split from it. */
  line_premiums: { line: string; premium: string; source: Outcome["source"]; reported_on: string | null }[];
  /** Lines of a quoted or bound outcome with no premium reported: unknown, not zero. */
  lines_unknown: number;
}

export interface OutsideFinding {
  id: string;
  kind: string;
  occurred_on: string | null;
  summary: string;
  details: Record<string, unknown>;
  source_reference: string | null;
  matched_name: string | null;
  matched_is_insured: boolean;
  hidden: boolean;
  hidden_reason: string | null;
}

export interface OutsideDataResult {
  id: string;
  source: "workplace_safety" | "location_grades";
  connector: string;
  connector_version: string | null;
  requested_at: string;
  status: "returned" | "no_match" | "failed";
  /** A stand-in for a real source: shown as synthetic. */
  synthetic: boolean;
  findings: OutsideFinding[];
}

export interface LocationGrade {
  location_id: string;
  kind: "hazard" | "crime";
  subject: string;
  grade: "very_low" | "low" | "moderate" | "high" | "very_high";
}

export interface Summary {
  id: string;
  sections: Record<string, unknown>;
  model: string;
  prompt_version: string;
  written_at: string;
  /** Set when a value it cites has changed since it was written. */
  stale_since: string | null;
}

export interface LossGridCell {
  /** Claims reported. */
  count: number | null;
  /** Of them, open or reopened; null when a claim's status is not stated. */
  open: number | null;
  paid: string | null;
  reserved: string | null;
  incurred: string | null;
  state: "known" | "unknown" | "no_loss_run";
}

export interface LossGrid {
  years: number[];
  lines: Line[];
  cells: Record<string, Record<string, LossGridCell>>;
}

export interface MissingItem {
  kind: "field" | "governing_state" | "loss_run_year" | "contradicted_value" | "proposed_value" | "document";
  label: string;
  line: Line | null;
  field: string | null;
  /** Of a contradicted value: its record. */
  subject_id?: string | null;
}

export interface Sender {
  id: string;
  name: string;
  product: string;
  key_prefix: string;
  active: boolean;
  last_delivery_at: string | null;
  created_at: string;
  /** Present only when the key is issued. */
  key: string | null;
}

export interface Delivery {
  id: string;
  external_id: string;
  product: string;
  product_version: string | null;
  received_at: string;
  status: "received" | "processed" | "rejected" | "failed";
  findings: Record<string, unknown>[];
  error: string | null;
  value_count: number;
  submission_id: string | null;
}

export interface PortfolioTarget {
  id: string;
  year: number;
  dimension: "line" | "industry_type" | "state";
  key: string;
  measure: "submissions" | "bound";
  target: number;
}

export interface Funnel {
  stages: { stage: Stage; label: string; count: number }[];
  quoted: number;
  bound: number;
}

export interface MixRow {
  dimension: "line" | "industry_type" | "state";
  key: string;
  label: string;
  submissions: number;
  bound: number;
  target_submissions: number | null;
  target_bound: number | null;
}

export interface Feedback {
  id: string;
  subject_type: FeedbackSubject;
  subject_id: string;
  submission_id: string | null;
  verdict: Verdict;
  comment: string | null;
  user: UserSummary | null;
  updated_at: string;
}

export const contractApi = {
  giveFeedback: (subjectType: FeedbackSubject, subjectId: string, verdict: Verdict, comment?: string) =>
    request<Feedback>("/feedback", {
      method: "PUT",
      body: JSON.stringify({ subject_type: subjectType, subject_id: subjectId, verdict, comment }),
    }),
  feedback: (subjectType?: FeedbackSubject) =>
    request<Feedback[]>(`/feedback${queryString({ subject_type: subjectType })}`),
};

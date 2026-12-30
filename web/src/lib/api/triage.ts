/**
 * Triage's calls: a submission's three readings (the tier, the score and the
 * likelihood to bind), the decisions at triage, re-scoring, the score settings and the
 * profitability table. Shapes only these
 * routes return live here; the shared ones (`Score`, `Reason`, `HitRatio`,
 * `ScoreSettings`) are in `./contract.ts`.
 */

import { post, queryString, request, VERSION_HEADER } from "./client";
import type { UserSummary } from "./account";
import type {
  FlagColour,
  HitRatio,
  IndustryType,
  Score,
  ScoreComponentKey,
  ScoreSettings,
  ScoreState,
  Tier,
  Verdict,
  Version,
  VersionStatus,
} from "./contract";
import type { Line, SubmissionDetail } from "./submission";

/** A served line's or rule's tier: the appetite guide's four, or unknown. */
export type LineTier = "preferred" | "considered" | "undesirable" | "na" | "none";

export interface PassageRef {
  id: string;
  locator: string | null;
  text: string;
  context: string | null;
}

export interface FactRead {
  field: string;
  status: "proposed" | "confirmed" | "overridden" | null;
  fact_id: string | null;
}

/** A rule that applied, with its passage and the facts it read. */
export interface RuleApplied {
  rule_id: string;
  name: string;
  rule_set: string;
  outcome: string;
  tier: LineTier;
  /** Preferred, Considered, N/A, Undesirable, Note or Decline suggested. */
  word: string;
  /** The rule applies to the submission itself, not to a line or its records. */
  on_submission: boolean;
  message: string;
  /** The rule in plain words, written by code. */
  wording: string;
  passage: PassageRef | null;
  subjects: string[];
  facts: FactRead[];
}

export interface ProfitabilityRow {
  line: Line;
  state: string;
  industry_type_key: string;
  tier: string;
  note: string | null;
}

/** A line's expiring premium as held: a weight for the tier and nothing else. */
export interface Premium {
  amount: string;
  source: string | null;
  /** A person gave it as their own estimate. */
  estimated: boolean;
  fact_id: string | null;
}

export interface TriageLine {
  line: Line;
  label: string;
  tier: LineTier;
  word: string;
  decline_suggested: boolean;
  rules: RuleApplied[];
  governing_state: string | null;
  governing_state_facts: FactRead[];
  /** Its value and weight in the submission's average, or why it is left out of it. */
  value: string | null;
  weight: string | null;
  left_out: string | null;
  premium: Premium | null;
}

/** The submission's appetite tier: the average of its lines' tiers. */
export interface TierReading {
  tier: LineTier;
  word: string;
  value: string | null;
  weighted: boolean;
  why_not_weighted: string | null;
  /** How many of the weights are estimates. */
  estimates: number;
  lines: { line: Line; label: string; tier: LineTier; word: string; value: string; weight: string }[];
  left_out: { line: Line; label: string; why: string }[];
  words: string;
}

export interface Unevaluated {
  rule_id: string;
  name: string;
  outcome: string;
  word: string;
  line: Line | null;
  missing_fields: string[];
}

export interface MissingValue {
  field: string;
  label: string;
  rules: number;
  blocks_decline: boolean;
}

/** A missing value a person can give on the Triage topic. */
export interface Enterable {
  path: string;
  label: string;
  kind: string;
  hint: string | null;
  choices: string[];
  /** It has a value the rules cannot use: corrected on the review screen. */
  has_value: boolean;
  value: string | null;
  /** A person may give it as their own estimate (the expiring premium). */
  may_be_estimated?: boolean;
}

/** A broker's, office's or industry type's hit ratio, with its own counts. */
export interface GroupRecord {
  by: "broker" | "office" | "industry_type";
  label: string;
  key?: string | null;
  name: string | null;
  binds: number;
  quotes: number;
  ratio: string | null;
  adjusted_ratio: string | null;
  enough_history: boolean;
  level: HitRatio["level"];
  /** The submission has no office or industry type to look up. */
  unknown: boolean;
}

export interface HitRatios {
  by: GroupRecord["by"];
  items: GroupRecord[];
  book_binds: number;
  book_quotes: number;
  book_average: string | null;
  book_synthetic: number;
  min_quotes: number;
  k: string;
  since: string;
  until: string;
}

/** The likelihood to bind: a level from the broker's record, or from the likelihood model when
 * one is approved. Part of the score only when the hit ratio is ticked (`in_score`). */
export interface LikelihoodToBind {
  level: HitRatio["level"];
  level_words: string;
  words: string;
  helps: boolean | null;
  since: string;
  until: string;
  days_to_effective_date: number | null;
  min_quotes?: number | null;
  hit_ratio: HitRatio;
  records: GroupRecord[];
  /** The likelihood model tried, with each input and its value. */
  model: ModelPart | null;
  in_score: boolean;
}

export interface ModelInput {
  name: string;
  label: string;
  value: number | string | null;
  used?: string;
  term?: string;
  direction?: "raises" | "lowers" | "none";
  behind?: Record<string, unknown>;
}

export interface ModelPart {
  version_id: string;
  number: number;
  name: string;
  description: string;
  fitted_on: FittedOn;
  synthetic: boolean;
  evaluated: boolean;
  inputs: ModelInput[];
  missing?: { name: string; label: string; why: string }[];
  probability?: string;
  book_average?: string;
  factor_before_cap?: string;
  factor?: string;
  capped?: boolean;
}

export interface FittedOn {
  synthetic: boolean;
  outcomes: number;
  bound: number;
  from: string;
  to: string;
  source: string;
  method?: string;
}

/** A playbook passage the flag score counted, or listed as moving nothing. */
export interface PlaybookFlag {
  key: string;
  colour: FlagColour;
  /** "Red flag" or "Green flag". */
  colour_words: string;
  passage: { id: string; locator: string | null; text: string } | null;
  passage_words: string;
  statement: string;
  confirmation: string;
  counted: boolean;
  points: string | null;
  rules: { rule_id: string; name: string; message: string; subjects: (string | null)[] }[];
  spotted: {
    id: string;
    colour: FlagColour;
    statement: string;
    quote: string | null;
    page: number | null;
    document_id: string | null;
    status: "recorded" | "confirmed" | "dismissed";
    evidence: string;
    counts: boolean;
    confirmed_by: string | null;
    reason: string | null;
  }[];
}

/** The flag score: 50 moved by the playbook's flags, and what it rests on. */
export interface FlagScore {
  start: string;
  value: string;
  playbook_version: number | null;
  /** When the file was last read for the playbook in force; null when not yet. */
  read_at: string | null;
  passages: PlaybookFlag[];
  words: string;
}

/** A line a person dropped: on the file, out of the tier, the score and the missing list. */
export interface DroppedLine {
  line: Line;
  label: string;
  reason: string;
  user: string | null;
  at: string | null;
}

export interface EarlierScore {
  id: string;
  state: ScoreState;
  value: string | null;
  tier: Tier;
  structure: number;
  computed_at: string;
  trigger: "triage" | "fact_changed" | "rescore" | "review_started" | null;
  appetite_version: number | null;
  settings_version: number | null;
}

export interface Triage {
  score: Score | null;
  /** Why triage has not run yet. */
  waiting: string | null;
  /** 2 for the three readings; 1 for a score kept from the earlier structure. */
  structure: number | null;
  /** Said of a score kept from the earlier structure. */
  earlier_structure: string | null;
  tier: TierReading | null;
  flags: FlagScore | null;
  lines: TriageLine[];
  submission_rules: RuleApplied[];
  unevaluated: Unevaluated[];
  missing: MissingValue[];
  enterable: Enterable[];
  notes: { text: string; passage: PassageRef | null }[];
  likelihood_to_bind: LikelihoodToBind | null;
  facts_read: Record<string, number>;
  industry: IndustryType | null;
  industry_missing: string | null;
  appetite_version: number | null;
  settings_version: number | null;
  appetite_is_current: boolean;
  settings_is_current: boolean;
  how_worked_out: string[];
  my_feedback: Verdict | null;
  earlier: EarlierScore[];
  dropped: DroppedLine[];
  /** The assignment rule that assigned the current underwriter, when one did. */
  assigned_by: { rule_ordinal: number | null; rule: string | null; at: string } | null;
  playbook_version: number | null;
}

// -- the likelihood model, replays and the calibration memo -----------------------------------

export interface ModelVersion {
  version: Version;
  name: string;
  description: string;
  fitted_on: FittedOn;
  synthetic: boolean;
  intercept: string;
  inputs: { name: string; label: string; words: string }[];
  hit_ratio: { window_months: number; k: number } | null;
  filename: string | null;
  sha256: string | null;
  blockers: string[];
}

export interface LikelihoodModels {
  current: ModelVersion | null;
  waiting: ModelVersion | null;
  earlier: Version[];
  can_edit: boolean;
}

export interface ReplayVersion {
  kind: "appetite_rules" | "playbook" | "score_settings" | "bind_model";
  kind_words: string;
  id: string;
  number: number;
  status: VersionStatus;
}

export interface ReplayRun {
  id: string;
  scope: "open_book" | "closed_history";
  status: "running" | "done" | "failed";
  ran_at: string;
  requested_by: UserSummary | null;
  versions: ReplayVersion[];
  counts: {
    submissions?: number;
    tier_changed?: number | null;
    state_changed?: number | null;
    /** What the chosen side was set beside: approved versions, scores kept from the
     * earlier structure, or nothing (the closed history holds no kept score). */
    compared_with?: "approved" | "kept" | "nothing";
    moved_up?: number;
    moved_down?: number;
    tiers?: { current: Record<string, number>; replayed: Record<string, number> };
    outcomes_by_tier?: Record<"current" | "replayed", Record<string, { quoted: number; bound: number }>>;
  };
}

export interface Replays {
  runs: ReplayRun[];
  replayable: ReplayVersion[];
  can_run: boolean;
}

export interface ReplayRow {
  submission_id: string;
  reference: string;
  insured: string;
  state: ScoreState;
  value: string | null;
  tier: Tier;
  rank: number;
  current_state: ScoreState | "";
  current_value: string | null;
  current_tier: Tier | "";
  current_rank: number;
  /** The other side is a score kept from the earlier structure: shown by its order only. */
  current_kept: boolean;
  outcome: string | null;
}

export interface ReplayPage {
  run: ReplayRun;
  items: ReplayRow[];
  total: number;
  page: number;
  page_size: number;
}

export interface CalibrationMemo {
  for_week: string;
  written_at: string;
  sections: {
    key: string;
    title: string;
    rows: { label: string; quoted: number; bound: number; ratio: string | null; synthetic?: number }[];
  }[];
}

// -- the triage design assistant ------------------------------------------------------------

export interface AssistantMessage {
  id: string;
  author: "user" | "model";
  who: string | null;
  body: string;
  at: string;
  files: string[];
  rules: { id: string; words: string; decision: "undecided" | "confirmed" | "rejected" }[];
  notes: string[];
  settings: Record<string, string>;
  settings_version: number | null;
  problems: string[];
  replay: ReplayRun | null;
}

export interface Assistant {
  version: Version | null;
  state: "idle" | "asking" | "replying" | "failed";
  failure: string | null;
  messages: AssistantMessage[];
  blockers: string[];
  undecided: number;
  can_start: boolean;
  can_post: boolean;
}

// -- assignment rules ---------------------------------------------------------------------

export interface AssignmentRuleInput {
  line: Line | null;
  industry_segment: string | null;
  industry_type_key: string | null;
  state: string | null;
  broker_id: string | null;
  assign_to_user_id: string | null;
  team: string[] | null;
  active: boolean;
}

export interface AssignmentRule extends AssignmentRuleInput {
  id: string;
  ordinal: number;
  /** The rule in plain words, written by code. */
  words: string;
  /** How many submissions it has assigned. */
  assigned: number;
}

export interface AssignmentRules {
  rules: AssignmentRule[];
  underwriters: { id: string; name: string }[];
  brokers: { id: string; name: string }[];
  industry_types: IndustryType[];
  segments: string[];
  can_manage: boolean;
}

// -- the CUO view -------------------------------------------------------------------------

export interface SettingsVersion {
  version: Version;
  settings: ScoreSettings;
  words: string[];
  blockers: string[];
  /** Only for a draft of the earlier structure: the values its form starts from. */
  starts_from?: ScoreSettings | null;
}

export interface SettingsOverview {
  current: SettingsVersion | null;
  waiting: SettingsVersion | null;
  earlier: Version[];
  can_edit: boolean;
}

export interface SettingsInput {
  components: { key: ScoreComponentKey; on: boolean; weight: string }[];
  tier_values: Record<string, string>;
  points_prefer: string;
  points_flag: string;
  hit_ratio_k: string;
  hit_ratio_min_quotes: number;
}

export interface ProfitabilityLoad {
  id: string;
  filename: string;
  loaded_by: UserSummary | null;
  loaded_at: string;
  synthetic: boolean;
  row_count: number;
  is_current: boolean;
}

export interface ProfitabilityPage {
  load: ProfitabilityLoad | null;
  /** Each row with its industry type's name in the current appetite guide, when known. */
  items: (ProfitabilityRow & { industry_type_name: string | null })[];
  total: number;
  page: number;
  page_size: number;
  tiers: string[];
  states: string[];
}

export interface ProfitabilityQuery {
  q?: string;
  line?: string;
  state?: string;
  tier?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export const triageApi = {
  triage: (id: string) => request<Triage>(`/submissions/${id}/triage`),
  moveToReview: (id: string, note?: string, version?: number) =>
    post<SubmissionDetail>(`/submissions/${id}/triage/move-to-review`, { note: note || null }, version, "decision"),
  sendOnToReview: (id: string, reason: string, version?: number) =>
    post<SubmissionDetail>(`/submissions/${id}/triage/send-on`, { reason }, version, "decision"),
  decline: (id: string, reason: string, version?: number) =>
    post<SubmissionDetail>(`/submissions/${id}/triage/decline`, { reason }, version, "decision"),
  withdraw: (id: string, reason: string, version?: number) =>
    post<SubmissionDetail>(`/submissions/${id}/withdraw`, { reason }, version, "decision"),
  rescore: (id: string) => post<Triage>(`/submissions/${id}/triage/rescore`, undefined, undefined, "decision"),
  enterValue: (id: string, path: string, value: string, estimated?: boolean) =>
    post<Triage>(`/submissions/${id}/values`, estimated === undefined ? { path, value } : { path, value, estimated }, undefined, "decision"),
  dropLine: (id: string, line: Line, reason: string) =>
    post<Triage>(`/submissions/${id}/triage/drop-line`, { line, reason }, undefined, "decision"),
  restoreLine: (id: string, line: Line) =>
    post<Triage>(`/submissions/${id}/triage/restore-line`, { line }, undefined, "decision"),
  hitRatios: (by: GroupRecord["by"]) => request<HitRatios>(`/triage/hit-ratios${queryString({ by })}`),
  likelihoodModels: () => request<LikelihoodModels>("/triage/likelihood-models"),
  loadLikelihoodModel: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<LikelihoodModels>("/triage/likelihood-models", { method: "POST", body });
  },
  replays: () => request<Replays>("/triage/replays"),
  runReplay: (versions: Record<string, string>, scope: ReplayRun["scope"]) =>
    post<ReplayRun>("/triage/replays", { versions, scope }),
  replay: (id: string, query: { sort?: string; order?: "asc" | "desc"; changed?: boolean; page?: number; page_size?: number }) =>
    request<ReplayPage>(`/triage/replays/${id}${queryString(query)}`),
  calibrationMemo: () => request<CalibrationMemo | null>("/triage/calibration-memo"),
  /** Assign from the queue, guarded by the version the row was drawn from (DP18). */
  assignAtVersion: (id: string, underwriterId: string | null, version: number) =>
    request<SubmissionDetail>(`/submissions/${id}/assign`, {
      method: "POST",
      headers: { [VERSION_HEADER]: String(version) },
      body: JSON.stringify({ underwriter_id: underwriterId }),
    }),
  assistant: () => request<Assistant>("/triage/assistant"),
  startAssistant: () => post<Assistant>("/triage/assistant"),
  writeToAssistant: (text: string, files: File[]) => {
    const body = new FormData();
    body.append("text", text);
    for (const file of files) body.append("files", file);
    return request<Assistant>("/triage/assistant/messages", { method: "POST", body });
  },
  assignmentRules: () => request<AssignmentRules>("/triage/assignment-rules"),
  saveAssignmentRules: (rules: AssignmentRuleInput[]) =>
    request<AssignmentRules>("/triage/assignment-rules", {
      method: "PUT",
      body: JSON.stringify({ rules }),
    }),
  rescoreAll: () => post<{ rescored: number }>("/triage/rescore"),
  industryTypes: () => request<{ items: IndustryType[] }>("/triage/industry-types"),
  scoreSettings: () => request<SettingsOverview>("/triage/settings"),
  startSettingsDraft: () => post<SettingsOverview>("/triage/settings"),
  editSettingsDraft: (versionId: string, settings: SettingsInput) =>
    request<SettingsOverview>(`/triage/settings/${versionId}`, {
      method: "PUT",
      body: JSON.stringify(settings),
    }),
  profitability: (query: ProfitabilityQuery) =>
    request<ProfitabilityPage>(`/triage/profitability${queryString(query)}`),
  profitabilityLoads: () => request<{ loads: ProfitabilityLoad[] }>("/triage/profitability/loads"),
  loadProfitability: (file: File, synthetic: boolean) => {
    const body = new FormData();
    body.append("file", file);
    body.append("synthetic", String(synthetic));
    return request<ProfitabilityLoad>("/triage/profitability", { method: "POST", body });
  },
};

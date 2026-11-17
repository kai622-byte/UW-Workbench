/**
 * Triage's calls (`m2c-triage`): a submission's score explained, the decisions at
 * triage, re-scoring, the score settings and the profitability table. Shapes only these
 * routes return live here; the shared ones (`Score`, `Reason`, `HitRatio`,
 * `ScoreSettings`) are in `./contract.ts`.
 */

import { post, queryString, request } from "./client";
import type { UserSummary } from "./account";
import type {
  HitRatio,
  IndustryType,
  Score,
  ScoreSettings,
  ScoreState,
  Tier,
  Verdict,
  Version,
} from "./contract";
import type { Line, SubmissionDetail } from "./submission";

/** A line's tier: the submission's tiers, and Note for a comment that applied. */
export type LineTier = Tier | "note";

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
  /** Attractive, Caution, Adverse, Note or Decline suggested. */
  word: string;
  message: string;
  /** The rule in plain words, written by code. */
  wording: string;
  passage: PassageRef | null;
  subjects: string[];
  facts: FactRead[];
  /** What it moved appetite fit by, signed. */
  points: string | null;
  /** False when its passage was already counted. */
  counted: boolean;
}

export interface ProfitabilityRow {
  line: Line;
  state: string;
  industry_type_key: string;
  tier: string;
  note: string | null;
}

export interface LineProfitability {
  tier: string | null;
  points: string | null;
  note: string | null;
  row: { line: string; state: string; industry_type: string; tier: string; note: string | null } | null;
  why_none: string | null;
  /** The lowest tier among the lines: the one the factor uses. */
  lowest: boolean;
}

export interface TriageLine {
  line: Line;
  label: string;
  tier: LineTier;
  decline_suggested: boolean;
  rules: RuleApplied[];
  governing_state: string | null;
  governing_state_facts: FactRead[];
  profitability: LineProfitability;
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
}

export interface Likelihood {
  level: HitRatio["level"];
  level_words: string;
  words: string;
  helps: boolean | null;
  since: string;
  until: string;
  days_to_effective_date: number | null;
  hit_ratio: HitRatio;
}

export interface EarlierScore {
  id: string;
  state: ScoreState;
  value: string | null;
  tier: Tier;
  computed_at: string;
  trigger: "triage" | "fact_changed" | "rescore" | "review_started" | null;
  appetite_version: number | null;
  settings_version: number | null;
}

export interface Triage {
  score: Score | null;
  /** Why triage has not run yet. */
  waiting: string | null;
  lines: TriageLine[];
  submission_rules: RuleApplied[];
  unevaluated: Unevaluated[];
  missing: MissingValue[];
  enterable: Enterable[];
  notes: { text: string; passage: PassageRef | null }[];
  likelihood: Likelihood | null;
  facts_read: Record<string, number>;
  industry: IndustryType | null;
  industry_missing: string | null;
  appetite_version: number | null;
  settings_version: number | null;
  appetite_is_current: boolean;
  settings_is_current: boolean;
  how_worked_out: string[];
  profitability_synthetic: boolean | null;
  my_feedback: Verdict | null;
  earlier: EarlierScore[];
}

// -- the CUO view -------------------------------------------------------------------------

export interface SettingsVersion {
  version: Version;
  settings: ScoreSettings;
  words: string[];
  blockers: string[];
}

export interface SettingsOverview {
  current: SettingsVersion | null;
  waiting: SettingsVersion | null;
  earlier: Version[];
  can_edit: boolean;
}

export type SettingsInput = Omit<ScoreSettings, "version_id">;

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
  tiers_without_points: string[];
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
  moveToReview: (id: string, note?: string) =>
    post<SubmissionDetail>(`/submissions/${id}/triage/move-to-review`, { note: note || null }),
  sendOnToReview: (id: string, reason: string) =>
    post<SubmissionDetail>(`/submissions/${id}/triage/send-on`, { reason }),
  decline: (id: string, reason: string) =>
    post<SubmissionDetail>(`/submissions/${id}/triage/decline`, { reason }),
  withdraw: (id: string, reason: string) =>
    post<SubmissionDetail>(`/submissions/${id}/withdraw`, { reason }),
  rescore: (id: string) => post<Triage>(`/submissions/${id}/triage/rescore`),
  enterValue: (id: string, path: string, value: string) =>
    post<Triage>(`/submissions/${id}/values`, { path, value }),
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

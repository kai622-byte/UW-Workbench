/**
 * Risk analysis's calls: the loss runs and their claims, findings and what
 * is missing, waiting on the broker, workplace safety and the summary. Shapes only these
 * routes return live here; the shared ones (`LossGrid`, `MissingItem`,
 * `OutsideDataResult`, `OutsideFinding`, `Summary`) are in `./contract.ts`.
 */

import { post, queryString, request } from "./client";
import type {
  LossGrid,
  LossGridCell,
  MissingItem,
  OutsideDataResult,
  OutsideFinding,
  Summary,
  Verdict,
} from "./contract";
import type { LineTier, PassageRef } from "./triage";
import type { Loss, SubmissionDetail } from "./submission";

/** Where a claim was read from: a place in a document, a delivery, or a person. */
export interface ClaimSource {
  kind: "document" | "delivery" | "provider" | "person" | "unknown";
  label: string;
  document_id: string | null;
  filename: string | null;
  page: number | null;
  quote: string | null;
  cell: string | null;
  /** Other values of the same claim, to find its row on the page. */
  anchors: string[];
}

export interface Claim extends Loss {
  source: ClaimSource;
  excluded_by: string | null;
  excluded_at: string | null;
  /** Values of this claim no person has confirmed yet. */
  proposed: string[];
}

export interface Losses {
  effective_date: string | null;
  grid: LossGrid | null;
  /** Per line, the five years together. */
  totals: Record<string, LossGridCell>;
  unplaced: number;
  outside_years: number;
  excluded: number;
  /** One page of the claims that match the search. */
  claims: Claim[];
  /** Claims on the submission, before the search. */
  total: number;
  /** Claims that match the search. */
  matched: number;
  page: number;
  page_size: number;
}

export type ClaimSort =
  | "claim_number"
  | "line"
  | "date_of_loss"
  | "status"
  | "paid"
  | "reserved"
  | "incurred"
  | "source"
  | "description";

export interface LossesQuery {
  q?: string;
  sort?: ClaimSort;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

/** A claim added by hand. An amount left empty is missing, not zero. */
export interface ClaimInput {
  claim_number: string;
  line?: string | null;
  date_of_loss?: string | null;
  date_reported?: string | null;
  status?: string | null;
  paid?: string | null;
  reserved?: string | null;
  description?: string | null;
}

export interface FiredRule {
  rule_id: string;
  name: string;
  rule_set: string | null;
  outcome: string;
  tier: LineTier;
  /** Preferred, Considered, N/A, Undesirable, Decline suggested or Note, as the rule's outcome reads. */
  word: string;
  /** The rule applies to the submission itself, not to a line or its records. */
  on_submission: boolean;
  message: string | null;
  /** The rule in plain words, written by code. */
  wording: string | null;
  passage: PassageRef | null;
  subjects: (string | null)[];
  /** The lines it fired on; empty when it fired on the submission itself. */
  lines: string[];
  facts: { field: string; status: string | null; fact_id: string | null }[];
}

export interface UnevaluatedRule {
  rule_id: string;
  name: string;
  outcome: string;
  word: string;
  line: string | null;
  missing_fields: string[];
  missing_labels: string[];
}

export interface GuideNote {
  text: string;
  passage: PassageRef | null;
}

export interface Findings {
  triaged: boolean;
  state: string | null;
  appetite_version: number | null;
  rules: FiredRule[];
  comments: FiredRule[];
  unevaluated: UnevaluatedRule[];
  notes: GuideNote[];
  missing: MissingItem[];
  documents: MissingItem[];
  proposed_total: number;
  needs_attention: number;
}

export interface FindingWithFeedback extends OutsideFinding {
  my_feedback: Verdict | null;
  hidden_by: string | null;
}

export interface WorkplaceSafety {
  source_name: string;
  synthetic: boolean;
  result: OutsideDataResult | null;
  findings: FindingWithFeedback[];
  requested_by: string | null;
  fetches: number;
}

/**
 * Where a number stands in a sentence's text: its first character and the one after its
 * last, counted in characters (code points, as `Array.from(text)` gives them).
 */
export interface SummaryNumber {
  start: number;
  end: number;
}

/** One sentence of the summary and the sources it cites. */
export interface SummarySentence {
  text: string;
  cites: string[];
  /**
   * Every number the API's check matched to a cited source, set apart on screen (depth
   * contract 19, K10 and K11). The screen never looks for numbers itself.
   */
  numbers: SummaryNumber[];
}

export type SummarySection = "exposure" | "financials" | "claims" | "flags";

export interface SummarySource {
  kind: "fact" | "score" | "rule" | "note" | "grid" | "claim" | "finding" | "missing" | "exposure" | "flag";
  label: string;
  text: string;
  ref: Record<string, string | number | null>;
}

/** What `Summary.sections` holds: only sentences that passed the checks. */
export interface SummarySections {
  opening: SummarySentence[];
  lines: ({ line: string } & Record<SummarySection, SummarySentence[]>)[];
  missing: SummarySentence[];
  sources: Record<string, SummarySource>;
  dropped: number;
  dropped_reasons: string[];
  /** Kept within each part's limit (K12); false for a summary kept before the limits. */
  limited: boolean;
  /** Set when the scheduled work wrote it again after a cited value changed. */
  rewritten?: { after: string; by: string };
}

export interface SummaryView {
  model_configured: boolean;
  summary: Summary | null;
  requested_by: string | null;
  my_feedback: Verdict | null;
  earlier: number;
}

// -- the Exposure and Named insureds topics, class tables, factors ----------------

/** A sum that may be "at least": `value` only when every row has its amount. */
export interface AmountSum {
  value: string | null;
  known: string | null;
  unknown: number;
  rows: number;
}

export interface Part {
  key: string;
  label: string;
  amount: AmountSum;
}

/** A worked-out figure; `unit` is money, share (0 to 1), ratio or count. */
export interface Figure {
  key: string;
  label: string;
  value: string | null;
  unit: "money" | "share" | "ratio" | "count";
  why: string | null;
  /** Why the API holds the figure out of line, in words; null when it is not. */
  out_of_line: string | null;
}

export interface RowSource {
  kind: "document" | "delivery" | "person" | "provider" | "unknown";
  label: string;
  document_id: string | null;
  page: number | null;
  quote: string | null;
}

export type MeasureKind = "money" | "area" | "count" | "distance";

export interface ClassInfo {
  table: string | null;
  in_table: boolean;
  description: string | null;
  measure: string | null;
  unit_label: string | null;
  group: string | null;
  hazard_group: string | null;
}

export interface MeasureTotal {
  measure: string;
  kind: MeasureKind;
  unit_label: string | null;
  class_code: string | null;
  total: AmountSum;
  by_class: Part[];
  by_state: Part[];
  by_premises: Part[];
  largest_class: Figure | null;
}

export interface Removable {
  removed_at: string | null;
  removed_reason: string | null;
}

export interface ExposureLineRow extends Removable {
  id: string;
  line: string;
  class_code: string | null;
  class_description: string | null;
  state: string | null;
  location_id: string | null;
  premises: string | null;
  measure: string;
  kind: MeasureKind;
  unit_label: string | null;
  amount: string | null;
  class_info: ClassInfo | null;
  checks: string[];
  source: RowSource;
}

export interface YearRow extends Removable {
  id: string;
  measure: string;
  kind: MeasureKind;
  period_start: string;
  period_end: string;
  amount: string;
  stated_as: "estimated" | "audited" | "not_stated";
  change: string | null;
  source: RowSource;
}

export interface LineExposure {
  line: string;
  requested: boolean;
  totals: MeasureTotal[];
  figures: Figure[];
  rows: ExposureLineRow[];
  years: YearRow[];
  classes: number;
  classes_unknown: number;
}

export interface VehicleGroupRow extends Removable {
  id: string;
  label: string;
  vehicle_type: string;
  unit: string | null;
  radius: string | null;
  business_use: string | null;
  garaging_state: string | null;
  count: number;
  total_value: string | null;
  source: RowSource;
}

export interface VehicleRow extends Removable {
  id: string;
  vin: string;
  model_year: number | null;
  model_year_from: string | null;
  make: string | null;
  model: string | null;
  age: number | null;
  /** Fields a reader or a delivery gave that no person has confirmed. */
  proposed: string[];
  group_id: string | null;
  checks: string[];
  /** Why the vehicle needs a look, in words; the API lists these vehicles first. */
  attention: string[];
  source: RowSource;
}

export interface VehiclesView {
  power_units: AmountSum;
  trailers: AmountSum;
  stated: number | null;
  listed: number;
  without_age: number;
  without_make: number;
  without_model: number;
  fleet: boolean | null;
  oldest: number | null;
  newest: number | null;
  by_type: Part[];
  by_radius: Part[];
  by_use: Part[];
  garaged: Part[];
  by_age: Part[];
  groups: VehicleGroupRow[];
  vehicles: VehicleRow[];
}

export interface UnderlyingRow extends Removable {
  id: string;
  line: string;
  description: string | null;
  carrier: string | null;
  period_start: string | null;
  period_end: string | null;
  limit_each: string | null;
  limit_aggregate: string | null;
  premium: string | null;
  premium_source: RowSource | null;
  source: RowSource;
}

export interface Tower {
  limit: string | null;
  attachment_point: string | null;
  underlying: UnderlyingRow[];
}

export interface PropertyExposure {
  premises: number;
  insured_value: AmountSum;
  largest_premises: Figure | null;
  value_per_square_foot: Figure;
}

export interface ExposureView {
  effective_date: string | null;
  lines: LineExposure[];
  vehicles: VehiclesView | null;
  tower: Tower | null;
  property: PropertyExposure | null;
  property_years: YearRow[];
  insured_totals: Record<string, string | number | null>;
}

export interface NamedInsuredNode extends Removable {
  id: string;
  name: string;
  relation: string;
  relation_words: string;
  relation_note: string | null;
  operations: string | null;
  state: string | null;
  tax_id: string | null;
  under: string | null;
  depth: number;
  source: RowSource;
  proposed: string[];
}

export interface NamedInsureds {
  supplied: boolean;
  schedule_arrived: boolean;
  count: number;
  first_named: string | null;
  /** The node that is the first named insured; any other marked so is a node under it. */
  first_named_id: string | null;
  nodes: NamedInsuredNode[];
}

export interface ClassTableInfo {
  id: string;
  line: string;
  name: string;
  source: "own" | "licensed";
  states: string[];
  filename: string;
  row_count: number;
  is_current: boolean;
  loaded_by: string | null;
  loaded_at: string;
}

export interface ClassTables {
  tables: ClassTableInfo[];
  can_load: boolean;
}

export interface ClassTableDetail {
  table: ClassTableInfo;
  rows: { code: string; description: string; measure: string | null; unit_label: string | null; group: string | null; hazard_group: string | null }[];
}

export interface FactorLoadInfo {
  id: string;
  number: number;
  filename: string;
  note: string | null;
  row_count: number;
  is_current: boolean;
  synthetic: boolean;
  loaded_by: string | null;
  loaded_at: string;
}

export interface FactorRowInfo {
  line: string;
  kind: "development" | "loss_trend" | "exposure_trend";
  maturity_months: number | null;
  measure: string | null;
  factor: string | null;
  annual_rate: string | null;
}

export interface Factors {
  current: FactorLoadInfo | null;
  rows: FactorRowInfo[];
  loads: FactorLoadInfo[];
  can_load: boolean;
}

export interface WaitingView {
  current: {
    party: string;
    party_words: string;
    thing: string | null;
    due_on: string | null;
    since: string;
    set_by: string | null;
    overdue: boolean;
  } | null;
  parties: { value: string; label: string }[];
}

export interface AskItemInfo {
  id: string;
  kind: string;
  label: string;
  field: string | null;
  line: string | null;
  asked_on: string | null;
  received_on: string | null;
  received_by: "email" | "delivery" | "person" | null;
  by_hand: string | null;
}

export interface Ask {
  missing: { kind: string; label: string; field: string | null; line: string | null; asked_on: string | null }[];
  items: AskItemInfo[];
}

/** Text for a person to copy into their own mail. There is no sent time: nothing is sent. */
export interface DraftInfo {
  id: string;
  template: string;
  template_words: string;
  body: string;
  items: string[];
  written_by: "code" | "model";
  model: string | null;
  prompt_version: string | null;
  created_by: string | null;
  created_at: string;
  copied_at: string | null;
}

export interface Drafts {
  drafts: DraftInfo[];
  templates: { value: string; label: string }[];
  model_configured: boolean;
}

export interface DevelopedCell {
  year: number;
  /** As reported, as the loss grid has them: claims, open, paid, reserved and incurred. */
  count: number | null;
  open: number | null;
  paid: string | null;
  reserved: string | null;
  incurred: string | null;
  period_start: string | null;
  period_end: string | null;
  valuation_date: string | null;
  age_months: number | null;
  development_factor: string | null;
  factor_months: number | null;
  trend_rate: string | null;
  trend_years: string | null;
  trend_factor: string | null;
  developed_trended: string | null;
  exposure: {
    measure: string;
    kind: MeasureKind;
    period_start: string;
    period_end: string;
    amount: string;
    stated_as: string;
    trend_rate: string | null;
    trend_years: string | null;
    trended: string;
    as_reported: boolean;
  } | null;
  per_unit: string | null;
  missing: string[];
  /** The loss runs of a year that several share, newest loss evaluation date first; else empty. */
  loss_runs: DevelopedCell[];
}

export interface Developed {
  load_number: number | null;
  load_synthetic: boolean;
  load_filename: string | null;
  load_id: string | null;
  effective_date: string | null;
  years: number[];
  lines: {
    line: string;
    measure: string | null;
    measures: string[];
    scale: string | null;
    cells: DevelopedCell[];
    /** The five years as reported, as the loss grid totals them. */
    total: LossGridCell;
    /** The five years developed and trended; null unless every year has its figure. */
    developed_total: string | null;
    /** The five years' exposure of the line's measure as reported; null unless every year has its exposure. */
    reported_exposure_total: string | null;
    exposure_years_known: number;
  }[];
}

const base = (id: string) => `/submissions/${id}`;

export const riskApi = {
  losses: (id: string, query: LossesQuery = {}) =>
    request<Losses>(`${base(id)}/losses${queryString(query)}`),
  excludeClaim: (id: string, lossId: string, excluded: boolean, reason: string) =>
    post<Losses>(`${base(id)}/claims/${lossId}/exclude`, { excluded, reason }),
  addClaim: (id: string, claim: ClaimInput) => post<Losses>(`${base(id)}/claims`, claim),
  findings: (id: string) => request<Findings>(`${base(id)}/findings`),
  waitingOn: (id: string) => request<WaitingView>(`${base(id)}/waiting-on`),
  setWaitingOn: (id: string, party: string, thing: string, dueOn: string | null) =>
    post<SubmissionDetail>(`${base(id)}/waiting-on`, { party, thing, due_on: dueOn || null }, undefined, "decision"),
  clearWaitingOn: (id: string, note?: string) =>
    post<SubmissionDetail>(`${base(id)}/waiting-on/clear`, { note: note || null }, undefined, "decision"),
  ask: (id: string) => request<Ask>(`${base(id)}/ask`),
  askItemAgain: (id: string, itemId: string) => post<Ask>(`${base(id)}/ask/${itemId}/again`),
  askReceived: (id: string, itemId: string) => post<Ask>(`${base(id)}/ask/${itemId}/received`),
  drafts: (id: string) => request<Drafts>(`${base(id)}/drafts`),
  writeDraft: (id: string, template: string, options: { reason?: string; worded_by_model?: boolean; figure?: string } = {}) =>
    post<Drafts>(`${base(id)}/drafts`, { template, ...options }),
  copyDraft: (id: string, draftId: string) => post<Drafts>(`${base(id)}/drafts/${draftId}/copy`),
  workplaceSafety: (id: string) =>
    request<WorkplaceSafety>(`${base(id)}/outside/workplace-safety`),
  requestWorkplaceSafety: (id: string) =>
    post<WorkplaceSafety>(`${base(id)}/outside/workplace-safety`),
  hideFinding: (id: string, findingId: string, hidden: boolean, reason: string) =>
    post<WorkplaceSafety>(`${base(id)}/outside/findings/${findingId}/hide`, { hidden, reason }),
  summary: (id: string) => request<SummaryView>(`${base(id)}/summary`),

  exposure: (id: string) => request<ExposureView>(`${base(id)}/exposure`),
  developed: (id: string, measures: Record<string, string> = {}) =>
    request<Developed>(
      `${base(id)}/losses/developed${queryString({ measures: Object.entries(measures).map(([l, m]) => `${l}:${m}`).join(",") })}`,
    ),
  namedInsureds: (id: string) => request<NamedInsureds>(`${base(id)}/named-insureds`),
  classTables: () => request<ClassTables>("/risk/class-tables"),
  classTable: (tableId: string) => request<ClassTableDetail>(`/risk/class-tables/${tableId}`),
  loadClassTable: (file: File, line: string, name: string, states: string, source: "own" | "licensed") => {
    const body = new FormData();
    body.append("file", file);
    body.append("line", line);
    body.append("name", name);
    body.append("states", states);
    body.append("source", source);
    return request<ClassTableDetail>("/risk/class-tables", { method: "POST", body });
  },
  factors: () => request<Factors>("/risk/factors"),
  loadFactors: (file: File, note: string) => {
    const body = new FormData();
    body.append("file", file);
    body.append("note", note);
    return request<Factors>("/risk/factors", { method: "POST", body });
  },
};

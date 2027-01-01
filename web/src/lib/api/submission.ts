/** The work queue and what can be done to a submission at any stage. */

import type { AiCheck } from "./agent";
import type { UserSummary } from "./account";
import type { KeyFigures } from "./key-figures";
import type { Findings, WaitingView } from "./risk";
import type { Triage } from "./triage";
import type {
  IndustryType,
  LossPeriod,
  Reason,
  ScoreState,
  Tier,
  VehicleGroup,
} from "./contract";
import { ApiError, post, queryString, request } from "./client";

export type Line =
  | "general_liability" | "commercial_auto" | "workers_compensation" | "excess"
  | "property"; // prettier-ignore
export type Stage =
  | "received" | "extracted" | "cleared" | "triaged" | "in_review" | "ready_for_rating"
  | "bound" | "blocked" | "declined" | "lost" | "withdrawn"; // prettier-ignore

/** The work queue's tabs, in the order the API lists them. */
export type QueueTab =
  | "arriving" | "to_work" | "in_review" | "waiting" | "ready_for_rating" | "bound"
  | "closed"; // prettier-ignore
export interface QueueTabCount {
  key: QueueTab;
  label: string;
  count: number;
}

export interface SubmissionListItem {
  id: string;
  /** The version guard's counter: rises with every change to the file (DP18). */
  version: number;
  reference: string;
  insured: { id: string; legal_name: string };
  broker: { id: string; name: string };
  lines: Line[];
  effective_date: string | null;
  stage: Stage;
  stage_label: string;
  stage_entered_at: string;
  received_at: string;
  assigned_underwriter: UserSummary | null;
  /** Set while a person waits on the broker for something; cleared by their reply. */
  waiting_on_broker_since: string | null;
  waiting_reason: string | null;
  is_renewal: boolean;
  /** A demonstration case that names a real business (depth contract A20). */
  simulated: boolean;
  /** The insured's SIC code, and the broker's office (the producer's, in the history). */
  sic_code: string | null;
  office: BrokerOffice | null;
  /** Under the current appetite version; null with the reason in `industry_missing`. */
  industry_type: IndustryType | null;
  industry_missing: "no_sic_code" | "not_in_mapping" | "no_appetite_version" | null;
  /** Empty until triage has scored the submission. */
  score: string | null;
  score_state: ScoreState | null;
  tier: Tier | null;
  /** For a suggested decline, every decline reason; else the first three. */
  reasons: Reason[];
  /** 2 for the three readings; 1 for a score kept from the earlier structure. */
  structure?: number | null;
  /** Each requested line with its tier. */
  line_tiers?: { line: Line; label: string; tier: Tier }[];
  /** The likelihood to bind level in words ("Above average", "Not enough history"). */
  likelihood_to_bind?: string | null;
  likelihood_to_bind_words?: string | null;
  score_label?: string | null;
}
export interface NeedsYouFile extends Pick<SubmissionListItem,
  "id" | "reference" | "stage" | "effective_date" | "score" | "score_state" | "score_label" | "structure" | "tier"
> {
  insured: string | null;
  group: "needs_you" | "waiting" | "moving";
  /** Under "To work", and nobody has worked on it since it came there. */
  fresh: boolean;
  /** Waiting on somebody else, and not past the day given. */
  waits: boolean;
  title: string;
  text: string;
  also: string[];
  /** What there is to do on it, by kind; and whether its underwriter has looked at it today. */
  work: string[];
  looked: boolean;
  /** News, until the reader opens the file; `failed` is work after that too. */
  new: boolean;
  failed: boolean;
  /** An AI check is at work on it. */
  running: boolean;
  /** When the news came or the running check began. */
  at: string | null;
}
export interface NeedsYou {
  on: boolean;
  today: string | null;
  files: NeedsYouFile[];
  tabs: QueueTabCount[];
  unassigned: number;
  quiet_days: number;
}
export interface SubmissionPage {
  items: SubmissionListItem[];
  total: number;
  page: number;
  page_size: number;
}
export interface QueueFilters {
  stages: { stage: Stage; label: string; count: number }[];
  lines: Line[];
  brokers: { id: string; name: string }[];
  underwriters: UserSummary[];
  offices: BrokerOffice[];
}

export interface BrokerOffice {
  id: string;
  name: string;
  city: string | null;
  state: string | null;
}

export interface Building {
  id: string;
  number: number;
  description: string | null;
  construction_type: string | null;
  occupancy: string | null;
  year_built: number | null;
  stories: number | null;
  square_feet: number | null;
  protection_class: number | null;
  sprinklered: boolean | null;
  building_value: string | null;
  contents_value: string | null;
  business_income_value: string | null;
  /** Null when any of its three values is unknown (never counted as zero). */
  total_insured_value: string | null;
  /** What the values that were given add up to. */
  known_insured_value: string;
  /** The year the roof was laid or last replaced. */
  roof_year: number | null;
  /** Set when a person removed it (depth contract DP12): shown struck through. */
  removed_at: string | null;
}
export interface Location {
  id: string;
  number: number;
  street: string;
  city: string;
  state: string;
  postal_code: string;
  county: string | null;
  latitude: number | null;
  longitude: number | null;
  buildings: Building[];
  removed_at: string | null;
}
/** The removal mark of depth contract DP12. */
interface Removable {
  removed_at: string | null;
  removed_reason: string | null;
}
export type ExposureMeasureKey =
  | "payroll" | "sales" | "area" | "subcontracted_cost" | "admissions" | "units" | "each"
  | "operating_expenditures" | "employees" | "drivers" | "cost_of_hire" | "miles"
  | "power_units" | "insured_value"; // prettier-ignore
/** One measure of one line for the term asked for (exposure research 6.2). */
export interface Exposure extends Removable {
  id: string;
  line: Line;
  class_code: string | null;
  class_description: string | null;
  state: string | null;
  location_id: string | null;
  measure: ExposureMeasureKey;
  unit_label: string | null;
  /** Unknown when not given: never zero. */
  amount: string | null;
}
export interface ExposurePeriod extends Removable {
  id: string;
  line: Line;
  measure: ExposureMeasureKey;
  period_start: string;
  period_end: string;
  amount: string;
  kind: "estimated" | "audited" | "not_stated";
}
export interface Vehicle extends Removable {
  id: string;
  vehicle_group_id: string | null;
  vin: string;
  model_year: number | null;
  model_year_from: "vin" | "document" | null;
  make: string | null;
  model: string | null;
}
/** A policy under the excess; its premium exactly as reported, never calculated with. */
export interface UnderlyingPolicy extends Removable {
  id: string;
  line: "general_liability" | "commercial_auto" | "employers_liability" | "excess" | "other";
  description: string | null;
  carrier: string | null;
  period_start: string | null;
  period_end: string | null;
  limit_each: string | null;
  limit_aggregate: string | null;
  premium: string | null;
}
export interface NamedInsured extends Removable {
  id: string;
  name: string;
  relation:
    | "first_named" | "subsidiary" | "affiliate" | "parent" | "joint_venture"
    | "trading_name" | "other"; // prettier-ignore
  relation_note: string | null;
  operations: string | null;
  state: string | null;
  tax_id: string | null;
  under_named_insured_id: string | null;
}
export interface Loss {
  id: string;
  line: Line | null;
  policy_year: number | null;
  policy_period_start: string | null;
  policy_period_end: string | null;
  carrier: string | null;
  claim_number: string | null;
  date_of_loss: string | null;
  date_reported: string | null;
  description: string | null;
  /** Missing when the loss run did not give it: never zero. */
  paid: string | null;
  reserved: string | null;
  /** Paid plus reserved; null when either is missing. */
  incurred: string | null;
  status: string | null;
  valuation_date: string | null;
  excluded: boolean;
  excluded_reason: string | null;
}
export interface Finding {
  code: string;
  severity: "error" | "warning" | "info";
  message: string;
  fields: string[];
  /** A person's mark or the hand-off settled it: it stays to read and calls nobody. */
  settled?: boolean;
}
export interface AllowedAction {
  name: "assign" | "claim" | "add_note" | "review_facts" | "manage_documents";
  label: string;
  needs_person: boolean;
  allowed: boolean;
  reason: string | null;
  /** The role may take it; when not allowed, it is refused on this submission and `reason` says why. */
  role_allows: boolean;
}
export interface SubmissionDetail extends SubmissionListItem {
  insured: {
    id: string;
    legal_name: string;
    dba: string | null;
    tax_id: string | null;
    industry_code: string | null;
    industry_description: string | null;
    year_established: number | null;
    street: string | null;
    city: string | null;
    state: string | null;
    postal_code: string | null;
    annual_revenue: string | null;
    annual_payroll: string | null;
    employees: number | null;
    sic_code: string | null;
  };
  broker: {
    id: string;
    name: string;
    appointed: boolean;
    city: string;
    state: string;
    kind: "retailer" | "wholesaler";
  };
  /** The broker's office, and the retailer behind a wholesaler's submission. */
  office: { id: string; name: string; city: string | null; state: string | null } | null;
  retail_broker: { id: string; name: string } | null;
  /** Lines a person dropped (depth contract DP10). */
  dropped_lines: { line: Line; reason: string; user_id: string; at: string }[];
  producer: {
    id: string;
    name: string;
    email: string;
    phone: string | null;
  } | null;
  expiration_date: string | null;
  prior_carrier: string | null;
  originating_email: {
    sender: string;
    subject: string;
    body: string;
    received_at: string;
  } | null;
  /** What the broker asked for, by line; any value may be absent. */
  requested_coverage: {
    general_liability?: {
      each_occurrence?: string;
      general_aggregate?: string;
      products_aggregate?: string;
      deductible?: string;
      governing_state?: string;
    };
    commercial_auto?: { governing_state?: string; liability_limit?: string };
    workers_compensation?: { governing_state?: string; employers_liability_limit?: string };
    excess?: { governing_state?: string; limit?: string; attachment_point?: string };
    property?: { deductible?: string; valuation?: string; governing_state?: string };
  };
  /** Null when there are no buildings or any building's total is unknown. */
  total_insured_value: string | null;
  /** What the values that were given add up to: shown as "at least". */
  known_insured_value: string;
  locations: Location[];
  exposures: Exposure[];
  exposure_periods: ExposurePeriod[];
  underlying_policies: UnderlyingPolicy[];
  named_insureds: NamedInsured[];
  vehicles: Vehicle[];
  losses: Loss[];
  vehicle_groups: VehicleGroup[];
  loss_periods: LossPeriod[];
  fact_counts: FactCounts;
  attention: Finding[];
  conflicts: Finding[];
  /** Values of the fields the configuration owner added; a line's under the line. */
  custom_values: Record<string, unknown>;
  renewal_of_submission_id: string | null;
  follow_up_ready: boolean;
  document_count: number;
  allowed_actions: AllowedAction[];
  /** What a person decides before the hand-off, in words for the reader, and how many of it they can decide. */
  hold?: { what: "match" | "flag"; reason: string; count: number } | null;
  /** Handed off with a clearance flag open: what it is about and what to do, in words for the reader. */
  flag_open?: string | null;
}
export interface FactCounts {
  proposed: number;
  confirmed: number;
  overridden: number;
}
export interface ActivityEvent {
  id: string;
  occurred_at: string;
  actor_type: "user" | "system" | "model";
  actor_name: string;
  action: string;
  summary: string;
  details: Record<string, unknown>;
}

export interface QueueQuery {
  tab?: string;
  stage?: string;
  score_state?: string;
  tier?: string;
  industry_type?: string;
  renewal?: string;
  line?: string;
  broker_id?: string;
  office_id?: string;
  sic_code?: string;
  underwriter_id?: string;
  unassigned?: boolean;
  q?: string;
  /** The portfolio's filters, so a count there opens what it counted. */
  effective_from?: string;
  effective_to?: string;
  producer_id?: string;
  segment?: string;
  state?: string;
  triaged?: string;
  open?: boolean;
  outcome?: string;
  reached?: string;
  and_line?: string;
  and_state?: string;
  lacking?: string;
  /** A set a portfolio figure opens (`app.portfolio.cuts`). */
  cut?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

interface SubmissionOverview {
  ai_check: AiCheck;
  submission: SubmissionDetail;
  findings: Findings;
  waiting: WaitingView;
  triage: Triage;
  key_figures: KeyFigures;
}

interface QueueView {
  filters: QueueFilters | null;
  industries: IndustryType[];
  underwriter_id: string | null;
  tabs: QueueTabCount[];
  tab: QueueTab | "all";
  sort: string;
  results: SubmissionPage;
}

async function workQueue(query: QueueQuery & { anyone: boolean }) {
  try {
    const view = await request<QueueView>(`/submissions/queue${queryString(query)}`);
    return { ...view, filterError: null };
  } catch (error) {
    // If filter options are unavailable, keep explicit assignments and show the warning.
    if (!(error instanceof ApiError) || error.status < 500) throw error;
    const view = await request<QueueView>(`/submissions/queue${queryString({ ...query, include_filters: "false" })}`);
    return { ...view, filterError: error.message };
  }
}

export const submissionApi = {
  workQueue,
  needsYou: () => request<NeedsYou>("/submissions/needs-you"),
  submissions: (query: QueueQuery) =>
    request<SubmissionPage>(`/submissions${queryString(query)}`),
  queueFilters: () => request<QueueFilters>("/submissions/filters"),
  overview: (id: string) => request<SubmissionOverview>(`/submissions/${id}/overview`),
  submission: (id: string) => request<SubmissionDetail>(`/submissions/${id}`),
  activity: (id: string) =>
    request<ActivityEvent[]>(`/submissions/${id}/activity`),
  assign: (id: string, underwriterId: string | null) =>
    post<SubmissionDetail>(`/submissions/${id}/assign`, {
      underwriter_id: underwriterId,
    }, undefined, "decision"),
  claim: (id: string) => post<SubmissionDetail>(`/submissions/${id}/claim`, undefined, undefined, "decision"),
  addNote: (id: string, text: string) =>
    post<ActivityEvent>(`/submissions/${id}/notes`, { text }),
};

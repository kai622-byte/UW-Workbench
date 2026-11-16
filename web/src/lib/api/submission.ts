/** The work queue and what can be done to a submission at any stage. */

import type { UserSummary } from "./account";
import { post, queryString, request } from "./client";

export type Line = "property" | "general_liability";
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
}
export interface LiabilityExposure {
  id: string;
  class_code: string;
  class_description: string | null;
  exposure_basis: string;
  exposure_amount: string;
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
  paid: string;
  reserved: string;
  status: string | null;
  valuation_date: string | null;
}
export interface Finding {
  code: string;
  severity: "error" | "warning" | "info";
  message: string;
  fields: string[];
}
export interface AllowedAction {
  name: "assign" | "claim" | "add_note" | "review_facts" | "manage_documents";
  label: string;
  needs_person: boolean;
  allowed: boolean;
  reason: string | null;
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
  };
  broker: {
    id: string;
    name: string;
    appointed: boolean;
    city: string;
    state: string;
  };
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
  requested_coverage: {
    property?: { deductible: string; valuation: string };
    general_liability?: {
      each_occurrence: string;
      general_aggregate: string;
      products_aggregate: string;
      deductible: string;
    };
  };
  /** Null when there are no buildings or any building's total is unknown. */
  total_insured_value: string | null;
  /** What the values that were given add up to: shown as "at least". */
  known_insured_value: string;
  locations: Location[];
  liability_exposures: LiabilityExposure[];
  losses: Loss[];
  fact_counts: FactCounts;
  attention: Finding[];
  document_count: number;
  allowed_actions: AllowedAction[];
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
  line?: string;
  broker_id?: string;
  underwriter_id?: string;
  unassigned?: boolean;
  q?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export const submissionApi = {
  submissions: (query: QueueQuery) =>
    request<SubmissionPage>(`/submissions${queryString(query)}`),
  queueFilters: () => request<QueueFilters>("/submissions/filters"),
  /** Each tab's count under the same filters as the queue (the tab itself is ignored). */
  queueTabs: (query: QueueQuery) => {
    const { line, broker_id, underwriter_id, unassigned, q } = query;
    return request<QueueTabCount[]>(
      `/submissions/tabs${queryString({ line, broker_id, underwriter_id, unassigned, q })}`,
    );
  },
  submission: (id: string) => request<SubmissionDetail>(`/submissions/${id}`),
  activity: (id: string) =>
    request<ActivityEvent[]>(`/submissions/${id}/activity`),
  assign: (id: string, underwriterId: string | null) =>
    post<SubmissionDetail>(`/submissions/${id}/assign`, {
      underwriter_id: underwriterId,
    }),
  claim: (id: string) => post<SubmissionDetail>(`/submissions/${id}/claim`),
  addNote: (id: string, text: string) =>
    post<ActivityEvent>(`/submissions/${id}/notes`, { text }),
};

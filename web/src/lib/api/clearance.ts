/** Clearance: the queue of flags, a submission's flags and earlier submissions, the renewal. */

import { post, queryString, request } from "./client";
import type { ClearanceFinding, RenewalComparison } from "./contract";
import type { Line, Stage, SubmissionDetail } from "./submission";

export type ClearanceResolution =
  | "same_insured" | "not_the_same" | "carry_on" | "blocked_as_duplicate"
  | "this_one_proceeds" | "the_other_proceeds"; // prettier-ignore

/** A submission as clearance shows it beside another. */
export interface SubmissionBrief {
  id: string;
  reference: string;
  insured_name: string;
  broker_name: string;
  lines: Line[];
  effective_date: string | null;
  expiration_date: string | null;
  stage: Stage;
  stage_label: string;
  received_at: string;
}

/** One way to resolve a flag, and which submission it ends as blocked, if any. */
export interface ClearanceChoice {
  resolution: ClearanceResolution;
  label: string;
  ends: "this" | "other" | null;
}

export interface ClearanceItem {
  finding: ClearanceFinding;
  raised_at: string;
  /** The finding in words, written by code from what matched. */
  why: string;
  submission: SubmissionBrief;
  other: SubmissionBrief | null;
  other_insured: { id: string; legal_name: string; tax_id: string | null; address: string | null } | null;
  /** Empty once resolved. */
  choices: ClearanceChoice[];
  resolution_label: string | null;
  /** Whether the signed-in person may resolve it now. */
  can_resolve: boolean;
}

export interface SubmissionClearance {
  findings: ClearanceItem[];
  earlier: { earlier_submission_id: string; relation: "same_insured"; earlier: SubmissionBrief }[];
  cleared_at: string | null;
  cleared_by: string | null;
}

export type ClearanceTab = "waiting" | "not_qualifying" | "resolved" | "cleared_today";

export interface ClearanceRow {
  key: string;
  submission: SubmissionBrief;
  item: ClearanceItem | null;
  cleared_at: string | null;
  cleared_by: string | null;
  how: string | null;
  /** For a submission that does not qualify: what it lacks, and whether you may clear it anyway. */
  missing: string[];
  can_clear: boolean;
}

export interface ClearancePage {
  items: ClearanceRow[];
  total: number;
  page: number;
  page_size: number;
  tabs: { key: ClearanceTab; label: string; count: number }[];
}

export interface ClearanceQuery {
  tab?: ClearanceTab;
  q?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface Renewal {
  is_renewal: boolean;
  renewal_of: SubmissionBrief | null;
  comparison: RenewalComparison | null;
  /** The fields of the changes to name first. */
  largest: string[];
  /** Each compared field's type in the field schema (money, date, choice, …). */
  types: Record<string, string>;
  /** Earlier submissions of the same insured that it may renew. */
  candidates: SubmissionBrief[];
}

export const clearanceApi = {
  clearanceQueue: (query: ClearanceQuery) =>
    request<ClearancePage>(`/clearance${queryString(query)}`),
  clearance: (id: string) => request<SubmissionClearance>(`/submissions/${id}/clearance`),
  resolveClearance: (id: string, findingId: string, resolution: ClearanceResolution, reason: string) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/${findingId}/resolve`, { resolution, reason }),
  clearWithoutMinimum: (id: string, reason: string) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/clear-without-minimum`, { reason }),
  renewal: (id: string) => request<Renewal>(`/submissions/${id}/renewal`),
  setRenewal: (
    id: string,
    body: { is_renewal: boolean; renewal_of_submission_id?: string | null; reason?: string },
  ) =>
    request<SubmissionDetail>(`/submissions/${id}/renewal`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
};

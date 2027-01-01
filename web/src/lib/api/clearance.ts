/**
 * Clearance: the queue of flags, a submission's flags and earlier submissions, the renewal;
 * broker of record letters, escalation and revocation, sanctions matches and the clearance
 * settings.
 */

import { post, queryString, request } from "./client";
import type { ClearanceFinding, RenewalComparison } from "./contract";
import type { Line, Stage, SubmissionDetail } from "./submission";

export type ClearanceResolution =
  | "same_insured" | "not_the_same" | "carry_on" | "blocked_as_duplicate"
  | "this_one_proceeds" | "the_other_proceeds"; // prettier-ignore

/** A submission as clearance shows it beside another. */
export interface SubmissionBrief {
  id: string;
  version: number;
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
  /** Whether it may be made now; when not, what it waits for (a broker of record letter). */
  allowed: boolean;
  waits_for: string | null;
}

/** How long the clearance holds, and whether it lapsed, was escalated or revoked. */
export interface ClearanceStatus {
  cleared_until: string | null;
  status: "cleared" | "clearance lapsed" | "clearance revoked" | null;
  lapsed: boolean;
  revoked: boolean;
  /** The underwriting manager role's own title. */
  manager_role: string;
  /** The day the window opens, while the submission is held as too early. */
  opens_on: string | null;
  escalated_at: string | null;
  escalated_by: string | null;
  escalation_reason: string | null;
  revoked_at: string | null;
  revoked_by: string | null;
  revocation_reason: string | null;
}

export type LetterStatus = "pending" | "effective" | "rescinded" | "rejected";

export interface BrokerOfRecordLetter {
  id: string;
  submission_id: string | null;
  submission_reference: string | null;
  on_this_file: boolean;
  from_broker: string | null;
  to_broker: string;
  lines: Line[];
  document_id: string | null;
  document_name: string | null;
  on_letterhead: boolean;
  signed_by: string | null;
  signer_title: string | null;
  letter_date: string | null;
  received_at: string;
  effective_on: string;
  status: LetterStatus;
  status_reason: string | null;
  rescinding_document_name: string | null;
  recorded_by: string | null;
}

export interface DocumentChoice {
  id: string;
  filename: string;
  received_at: string;
}

export type SanctionsResolution = "not_a_match" | "confirmed_match";

/**
 * A possible match from OFAC screening. On OFAC's lists: the entry's kind, programmes,
 * list, number and the list's date, and the alternate name that matched, if it was one.
 * On the stand-in: its invented country, programme and day of listing.
 */
export interface SanctionsMatch {
  id: string;
  screened_name: string;
  matched_name: string;
  alternate_name: string | null;
  alternate_type: string | null;
  kind: string | null;
  programmes: string[];
  list_name: string | null;
  number: number | null;
  published: string | null;
  country: string | null;
  program: string | null;
  listed_on: string | null;
  closeness: number;
  summary: string;
  synthetic: boolean;
  /** When the match was first found (how long it has waited), and when the file was last screened. */
  screened_at: string;
  last_screened_at: string;
  resolution: SanctionsResolution | null;
  resolution_label: string | null;
  reason: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
}

/** The file's last OFAC screening, where its answer came from, and why it failed if it did. */
export interface SanctionsScreening {
  screened_at: string;
  names: string[];
  synthetic: boolean;
  connector: string;
  answered_by: string;
  /** Why the names count as not screened, and what happens next; the hand-off waits. */
  not_screened: string | null;
  /** Names that could not be compared, each in words; they do not hold the hand-off. */
  not_compared: string[];
}

export interface LetterInput {
  document_id: string;
  on_letterhead: boolean;
  signed: boolean;
  signed_by?: string;
  signer_title?: string;
  letter_date?: string;
  received_on?: string;
  lines: Line[];
  from_broker_id?: string;
}

export interface ClearanceSetting {
  key: string;
  label: string;
  value: number;
  default: number;
  minimum: number;
  maximum: number;
}

export interface ClearanceSettings {
  settings: ClearanceSetting[];
  changed_by: string | null;
  changed_at: string | null;
  can_edit: boolean;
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
  /** Who decides an open flag about a file they may not open. */
  elsewhere?: string | null;
}

export interface SubmissionClearance {
  findings: ClearanceItem[];
  earlier: { earlier_submission_id: string; relation: "same_insured"; earlier: SubmissionBrief }[];
  cleared_at: string | null;
  cleared_by: string | null;
  status: ClearanceStatus;
  letters: BrokerOfRecordLetter[];
  /** Documents a letter may be recorded from, and every document on the file. */
  letter_documents: DocumentChoice[];
  file_documents: DocumentChoice[];
  /** The brokers a letter may replace: those of the submissions this one clashes with. */
  brokers: { id: string; name: string }[];
  screening: SanctionsScreening | null;
  sanctions: SanctionsMatch[];
}

export type ClearanceTab =
  | "waiting" | "not_qualifying" | "too_early" | "escalated" | "sanctions"
  | "resolved" | "cleared_today"; // prettier-ignore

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
  /** For an escalated clearance: how it stands, and whether you may revoke it. */
  status: ClearanceStatus | null;
  can_revoke: boolean;
  /** For a possible sanctions match: the match, and whether you may decide it. */
  match: SanctionsMatch | null;
  can_decide: boolean;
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
  clearanceWaitingCount: () => request<number>("/clearance/waiting-count"),
  clearanceQueue: (query: ClearanceQuery) =>
    request<ClearancePage>(`/clearance${queryString(query)}`),
  clearance: (id: string) => request<SubmissionClearance>(`/submissions/${id}/clearance`),
  resolveClearance: (id: string, findingId: string, resolution: ClearanceResolution, reason: string, version: number) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/${findingId}/resolve`, { resolution, reason }, version),
  clearWithoutMinimum: (id: string, reason: string, version: number) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/clear-without-minimum`, { reason }, version),
  renewal: (id: string) => request<Renewal>(`/submissions/${id}/renewal`),
  recordLetter: (id: string, body: LetterInput) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/letters`, body),
  rejectLetter: (id: string, letterId: string, reason: string) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/letters/${letterId}/reject`, { reason }),
  recordRescission: (id: string, letterId: string, body: { document_id: string; received_on: string }) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/letters/${letterId}/rescind`, body),
  escalateClearance: (id: string, reason: string) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/escalate`, { reason }),
  revokeClearance: (id: string, reason: string, version: number) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/revoke`, { reason }, version),
  resolveSanctions: (id: string, findingId: string, resolution: SanctionsResolution, reason: string, version: number) =>
    post<SubmissionDetail>(`/submissions/${id}/clearance/sanctions/${findingId}/resolve`, {
      resolution,
      reason,
    }, version),
  clearanceSettings: () => request<ClearanceSettings>(`/clearance/settings`),
  setClearanceSettings: (body: Partial<Record<string, number>>) =>
    request<ClearanceSettings>(`/clearance/settings`, { method: "PUT", body: JSON.stringify(body) }),
  setRenewal: (
    id: string,
    body: { is_renewal: boolean; renewal_of_submission_id?: string | null; reason?: string },
  ) =>
    request<SubmissionDetail>(`/submissions/${id}/renewal`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
};

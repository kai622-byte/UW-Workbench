/**
 * Risk analysis's calls (`m2d-risk`): the loss runs and their claims, findings and what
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
import type { PassageRef } from "./triage";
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
  tier: string;
  /** Attractive, Caution, Adverse or Note, as the rule's outcome reads. */
  word: string;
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

/** One sentence of the summary and the sources it cites. */
export interface SummarySentence {
  text: string;
  cites: string[];
}

export type SummarySection = "exposure" | "financials" | "claims" | "flags";

export interface SummarySource {
  kind: "fact" | "score" | "rule" | "note" | "grid" | "claim" | "finding" | "missing";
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
}

export interface SummaryView {
  model_configured: boolean;
  summary: Summary | null;
  requested_by: string | null;
  my_feedback: Verdict | null;
  earlier: number;
}

const base = (id: string) => `/submissions/${id}`;

export const riskApi = {
  losses: (id: string, query: LossesQuery = {}) =>
    request<Losses>(`${base(id)}/losses${queryString(query)}`),
  excludeClaim: (id: string, lossId: string, excluded: boolean, reason: string) =>
    post<Losses>(`${base(id)}/claims/${lossId}/exclude`, { excluded, reason }),
  addClaim: (id: string, claim: ClaimInput) => post<Losses>(`${base(id)}/claims`, claim),
  findings: (id: string) => request<Findings>(`${base(id)}/findings`),
  markWaiting: (id: string, reason: string) =>
    post<SubmissionDetail>(`${base(id)}/waiting`, { reason }),
  markReplied: (id: string, note?: string) =>
    post<SubmissionDetail>(`${base(id)}/replied`, { note: note || null }),
  workplaceSafety: (id: string) =>
    request<WorkplaceSafety>(`${base(id)}/outside/workplace-safety`),
  requestWorkplaceSafety: (id: string) =>
    post<WorkplaceSafety>(`${base(id)}/outside/workplace-safety`),
  hideFinding: (id: string, findingId: string, hidden: boolean, reason: string) =>
    post<WorkplaceSafety>(`${base(id)}/outside/findings/${findingId}/hide`, { hidden, reason }),
  summary: (id: string) => request<SummaryView>(`${base(id)}/summary`),
  writeSummary: (id: string) => post<SummaryView>(`${base(id)}/summary`),
};

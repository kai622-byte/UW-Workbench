/** Intake: emails, documents, and reviewing the values read from them. */

import { download, post, request } from "./client";
import type { FactCounts, Finding, Line, Stage } from "./submission";

export type DocumentType =
  | "broker_email" | "application" | "statement_of_values" | "loss_run"
  | "named_insured_schedule" | "vehicle_schedule" | "broker_of_record_letter" | "other"
  | "unknown"; // prettier-ignore
export interface ExtractionRun {
  id: string;
  slot: "submission_documents" | "loss_runs";
  provider: string;
  provider_version: string | null;
  status: "succeeded" | "failed" | "unavailable";
  started_at: string;
  finished_at: string;
  error: string | null;
  findings: Finding[];
  value_count: number;
  /** Average confidence of the values read, 0 to 1, as a decimal string. */
  confidence: string | null;
  low_confidence_count: number;
}
export interface ReadingCoverage {
  source: string;
  unit: "page" | "sheet" | "file";
  complete: boolean;
  portions: {
    number: number | null;
    through: number | null;
    status: "read" | "empty" | "skipped" | "failed" | "unsupported" | "partial" | "truncated";
    cells: string[];
    missing: number;
  }[];
}

export interface DocumentInfo {
  id: string;
  filename: string;
  content_type: string;
  type: DocumentType;
  format: "pdf" | "spreadsheet" | "other";
  size_bytes: number;
  page_count: number | null;
  classification: { by?: string; confidence?: number; reason?: string } | null;
  /** The model's own answer, kept when a person sets the type. */
  classified_as: DocumentType | null;
  type_set_by_user_id: string | null;
  /** Read once already: another type is refused, and a new file asked for. */
  already_read: boolean;
  submission_id: string | null;
  inbound_email_id: string | null;
  /** "received Dec 30, 2026", only when another document of the file has the same name. */
  received?: string | null;
  latest_run: ExtractionRun | null;
}
export interface Sheet {
  name: string;
  rows: string[][];
}
export type FactValue = string | number | boolean | string[] | null;
export interface Fact {
  id: string;
  subject_type: string;
  subject_id: string;
  subject_label: string;
  field: string;
  label: string;
  value: FactValue;
  value_type:
    | "text"
    | "money"
    | "number"
    | "integer"
    | "date"
    | "boolean"
    | "choice"
    | "lines";
  choices: string[];
  status: "proposed" | "confirmed" | "overridden";
  confidence: string;
  source_type: "document" | "provider" | "user" | "delivery";
  document_id: string | null;
  page: number | null;
  cell: string | null;
  quote: string | null;
  provider: string | null;
  provider_version: string | null;
  evidence: "verified" | "not_found" | "unevidenced" | null;
  flags: string[];
  original_value: FactValue;
  override_reason: string | null;
  /** A person gave it as their own estimate. */
  estimated?: boolean;
  /** The field allows a person's estimate (the expiring premium). */
  may_be_estimated?: boolean;
  /** A person confirmed or corrected it before a paper came that says something else. */
  contradicted?: boolean;
  reviewed_by: string | null;
  reviewed_at: string | null;
}
export interface SlotConfidence {
  slot: "submission_documents" | "loss_runs";
  confidence: string;
  values: number;
  low: number;
}
export interface FactList {
  score_failed?: boolean;
  facts: Fact[];
  counts: FactCounts;
  needs_attention: number;
  confidence: SlotConfidence[];
}
export type EmailStatus =
  | "received"
  | "processed"
  | "needs_review"
  | "unrelated"
  | "failed";
export type EmailKind =
  | "new_submission"
  | "follow_up"
  | "unrelated"
  | "unknown";
export interface EmailListItem {
  id: string;
  source: "upload" | "mailbox";
  sender: string;
  sender_name: string | null;
  /** Who forwarded it to the mailbox; the sender is then the original's. */
  forwarded_by: string | null;
  subject: string;
  received_at: string;
  status: EmailStatus;
  kind: EmailKind;
  attention: Finding[];
  can_retry: boolean;
  attachment_count: number;
  submissions: {
    id: string;
    reference: string;
    insured_name: string;
    role: "origin" | "follow_up";
    stage: Stage;
    stage_label: string;
  }[];
}
export interface EmailDetail extends EmailListItem {
  uploaded_by: string | null;
  body: string;
  reading: {
    by?: string;
    reason?: string;
    confidence?: number;
    submissions?: {
      insured_name?: string;
      lines?: Line[];
      effective_date?: string;
    }[];
  } | null;
  documents: DocumentInfo[];
  deletion: EmailDeletion;
  duplicate: boolean;
  /** The broker the sender is matched to, if any. */
  sender_broker: { id: string; name: string } | null;
  /** The sender is one of the organisation's own people. */
  sender_internal: boolean;
  /** The emails attached to this one that intake opened, and who wrote each. */
  attached_emails: AttachedEmail[];
  /** When the sender is matched to no broker, the one broker the attached emails are. */
  suggested_broker: { id: string; name: string } | null;
}
export interface AttachedEmail {
  document_id: string;
  filename: string;
  /** Null when the file holds no internet address. */
  sender: string | null;
  sender_name: string | null;
  internal: boolean;
  broker: { id: string; name: string } | null;
}
export type BrokerKind = "retailer" | "wholesaler";
export interface IntakeBroker {
  id: string;
  name: string;
  kind: BrokerKind;
  appointed: boolean;
  email_domain: string | null;
  offices: { id: string; name: string; city: string | null; state: string | null }[];
}
export interface AddBroker {
  name: string;
  kind?: BrokerKind;
  appointed?: boolean;
  email_domain?: string | null;
  office: { name: string; city: string; state: string };
  contact?: { name: string; email: string; phone?: string | null } | null;
}
export interface SubmissionRef {
  id: string;
  reference: string;
  insured_name: string;
}
export interface ChangedSubmission extends SubmissionRef {
  name_after: string | null;
  reviewed: number;
  written: string[];
  score: "again" | "stays" | null;
}
export interface EmailDeletion {
  allowed: boolean;
  reason: string | null;
  submissions_deleted: SubmissionRef[];
  submissions_changed: ChangedSubmission[];
  documents: number;
  other_emails: number;
}
export interface EmailDeleted {
  submissions_deleted: string[];
  submissions_changed: string[];
  documents_deleted: number;
}
export interface EmailPage {
  items: EmailListItem[];
  total: number;
  page: number;
  page_size: number;
  needs_review: number;
}
export interface ResolveEmail {
  kind: Exclude<EmailKind, "unknown">;
  broker_id?: string;
  insured_name?: string;
  submission_id?: string;
}
export interface MailboxInfo {
  address: string;
  checked_at: string | null;
  taken: number;
  last_taken_at: string | null;
  error: string | null;
}
export interface IntakeConfig {
  slots: { slot: string; provider: string; available: string[] }[];
  model: "configured" | "replay" | "not_configured";
  model_name: string;
  model_route: "anthropic" | "foundry-claude" | "foundry-gpt";
  mailbox: MailboxInfo | null;
}

export const intakeApi = {
  intakeConfig: () => request<IntakeConfig>("/intake/config"),
  emails: (status?: EmailStatus[]) => {
    const search = new URLSearchParams();
    for (const value of status ?? []) search.append("status", value);
    const text = search.toString();
    return request<EmailPage>(`/intake/emails${text ? `?${text}` : ""}`);
  },
  email: (id: string) => request<EmailDetail>(`/intake/emails/${id}`),
  uploadEmail: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<EmailDetail>("/intake/emails", { method: "POST", body });
  },
  retryEmail: (id: string) => post<EmailDetail>(`/intake/emails/${id}/retry`),
  deleteEmail: (id: string, reason: string) =>
    post<EmailDeleted>(`/intake/emails/${id}/delete`, { reason }),
  resolveEmail: (id: string, decision: ResolveEmail) =>
    post<EmailDetail>(`/intake/emails/${id}/resolve`, decision),
  intakeBrokers: () => request<IntakeBroker[]>("/intake/brokers"),
  addBroker: (body: AddBroker) => post<IntakeBroker>("/intake/brokers", body),

  documents: (submissionId: string) =>
    request<DocumentInfo[]>(`/submissions/${submissionId}/documents`),
  documentContent: (id: string) => download(`/documents/${id}/content`),
  documentCoverage: (id: string) => request<ReadingCoverage>(`/documents/${id}/coverage`),
  documentSheets: (id: string) => request<Sheet[]>(`/documents/${id}/sheets`),
  setDocumentType: (id: string, type: DocumentType) =>
    post<DocumentInfo>(`/documents/${id}/type`, { type }),
  rereadDocument: (id: string) =>
    post<DocumentInfo>(`/documents/${id}/extract`),

  facts: (submissionId: string) =>
    request<FactList>(`/submissions/${submissionId}/facts`),
  confirmFact: (id: string) => post<FactList>(`/facts/${id}/confirm`, undefined, undefined, "decision"),
  confirmFacts: (submissionId: string, factIds: string[]) =>
    post<FactList>(`/submissions/${submissionId}/facts/confirm`, {
      fact_ids: factIds,
    }, undefined, "decision"),
  overrideFact: (id: string, value: FactValue, reason: string, estimated?: boolean) =>
    post<FactList>(
      `/facts/${id}/override`,
      estimated === undefined ? { value, reason } : { value, reason, estimated },
      undefined, "decision",
    ),
};

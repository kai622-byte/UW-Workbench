/** The only place the web app talks to the outside world: the workbench API. */

export type Line = "property" | "general_liability";
export type Stage =
  | "received" | "extracted" | "cleared" | "triaged" | "in_review" | "rated"
  | "quoted" | "bound" | "blocked" | "declined" | "lost" | "withdrawn"; // prettier-ignore

export interface Role {
  key: string;
  name: string;
}
export interface UserSummary {
  id: string;
  name: string;
  title: string | null;
}
export interface AuthorityLimit {
  line: Line;
  kind: string;
  amount: string;
}
export interface Me extends UserSummary {
  email: string;
  roles: Role[];
  authority_limits: AuthorityLimit[];
  organisation: { id: string; name: string };
  permissions: string[];
  /** Light, dark or match the device; saved on the account. Absent from older answers. */
  theme?: ThemeChoice;
}
export type ThemeChoice = "light" | "dark" | "device";
export interface DevUser {
  email: string;
  name: string;
  title: string | null;
  roles: Role[];
}
export interface Session {
  access_token: string;
  expires_at: string;
  user: Me;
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
  total_insured_value: string;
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
  total_insured_value: string;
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

// -- intake, documents and facts ---------------------------------------------

export type DocumentType =
  | "broker_email" | "application" | "statement_of_values" | "loss_run" | "other" | "unknown"; // prettier-ignore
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
export interface DocumentInfo {
  id: string;
  filename: string;
  content_type: string;
  type: DocumentType;
  format: "pdf" | "spreadsheet" | "other";
  size_bytes: number;
  page_count: number | null;
  classification: { by?: string; confidence?: number; reason?: string } | null;
  submission_id: string | null;
  inbound_email_id: string | null;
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
    | "integer"
    | "date"
    | "boolean"
    | "choice"
    | "lines";
  choices: string[];
  status: "proposed" | "confirmed" | "overridden";
  confidence: string;
  source_type: "document" | "provider" | "user";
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
}
export interface SubmissionRef {
  id: string;
  reference: string;
  insured_name: string;
}
export interface EmailDeletion {
  allowed: boolean;
  reason: string | null;
  submissions_deleted: SubmissionRef[];
  submissions_changed: SubmissionRef[];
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
  mailbox: MailboxInfo | null;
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
  stage?: string;
  line?: string;
  broker_id?: string;
  underwriter_id?: string;
  unassigned?: boolean;
  q?: string;
  sort?: string;
  order?: "asc" | "desc";
  page_size?: number;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

const TOKEN_KEY = "uw.session.token";
let onUnauthorised: (() => void) | null = null;

export const session = {
  get token(): string | null {
    return localStorage.getItem(TOKEN_KEY);
  },
  set(token: string) {
    localStorage.setItem(TOKEN_KEY, token);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
  },
  /** Called when the API rejects the session, so the app can return to sign-in. */
  onUnauthorised(handler: () => void) {
    onUnauthorised = handler;
  },
};

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (session.token) headers.set("Authorization", `Bearer ${session.token}`);
  if (typeof init.body === "string")
    headers.set("Content-Type", "application/json");
  const response = await send(path, { ...init, headers });
  return (await response.json()) as T;
}

/** Sends a request and returns the response, or throws what the API said went wrong. */
async function send(path: string, init: RequestInit): Promise<Response> {
  const response = await fetch(`/api${path}`, init);
  if (!response.ok) {
    let message = response.statusText;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // not JSON; keep the status text
    }
    if (response.status === 401 && session.token) {
      session.clear();
      onUnauthorised?.();
    }
    throw new ApiError(response.status, message);
  }
  return response;
}

/** A stored file, fetched with the session token (an <a href> could not send it). */
async function download(path: string): Promise<ArrayBuffer> {
  const headers = new Headers();
  if (session.token) headers.set("Authorization", `Bearer ${session.token}`);
  return (await send(path, { headers })).arrayBuffer();
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function queryString(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "" && value !== false)
      search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const api = {
  devUsers: () => request<DevUser[]>("/auth/dev-users"),
  devLogin: (email: string) => post<Session>("/auth/dev-login", { email }),
  me: () => request<Me>("/me"),
  updateMe: (changes: { theme: ThemeChoice }) =>
    request<Me>("/me", { method: "PATCH", body: JSON.stringify(changes) }),
  submissions: (query: QueueQuery) =>
    request<SubmissionPage>(`/submissions${queryString(query)}`),
  queueFilters: () => request<QueueFilters>("/submissions/filters"),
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

  documents: (submissionId: string) =>
    request<DocumentInfo[]>(`/submissions/${submissionId}/documents`),
  documentContent: (id: string) => download(`/documents/${id}/content`),
  documentSheets: (id: string) => request<Sheet[]>(`/documents/${id}/sheets`),
  setDocumentType: (id: string, type: DocumentType) =>
    post<DocumentInfo>(`/documents/${id}/type`, { type }),
  rereadDocument: (id: string) =>
    post<DocumentInfo>(`/documents/${id}/extract`),

  facts: (submissionId: string) =>
    request<FactList>(`/submissions/${submissionId}/facts`),
  confirmFact: (id: string) => post<FactList>(`/facts/${id}/confirm`),
  confirmFacts: (submissionId: string, factIds: string[]) =>
    post<FactList>(`/submissions/${submissionId}/facts/confirm`, {
      fact_ids: factIds,
    }),
  overrideFact: (id: string, value: FactValue, reason: string) =>
    post<FactList>(`/facts/${id}/override`, { value, reason }),
};

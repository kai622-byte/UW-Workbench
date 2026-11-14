/** The only place the web app talks to the outside world: the workbench API. */

export type Line = "property" | "general_liability";
export type Stage =
  | "received" | "extracted" | "cleared" | "triaged" | "in_review" | "priced"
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
}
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
  line: Line;
  policy_year: number;
  carrier: string | null;
  claim_number: string | null;
  date_of_loss: string | null;
  description: string | null;
  paid: string;
  reserved: string;
  status: string;
}
export interface AllowedAction {
  name: "assign" | "claim" | "add_note";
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
    street: string;
    city: string;
    state: string;
    postal_code: string;
    annual_revenue: string | null;
    annual_payroll: string | null;
    employees: number | null;
  };
  broker: { id: string; name: string; appointed: boolean; city: string; state: string };
  producer: { id: string; name: string; email: string; phone: string | null } | null;
  expiration_date: string | null;
  prior_carrier: string | null;
  originating_email: { sender: string; subject: string; body: string; received_at: string } | null;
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
  fact_counts: { proposed: number; confirmed: number; overridden: number };
  allowed_actions: AllowedAction[];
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
  if (init.body) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api${path}`, { ...init, headers });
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
  return (await response.json()) as T;
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
}

function queryString(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "" && value !== false) search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const api = {
  devUsers: () => request<DevUser[]>("/auth/dev-users"),
  devLogin: (email: string) => post<Session>("/auth/dev-login", { email }),
  me: () => request<Me>("/me"),
  submissions: (query: QueueQuery) => request<SubmissionPage>(`/submissions${queryString(query)}`),
  queueFilters: () => request<QueueFilters>("/submissions/filters"),
  submission: (id: string) => request<SubmissionDetail>(`/submissions/${id}`),
  activity: (id: string) => request<ActivityEvent[]>(`/submissions/${id}/activity`),
  assign: (id: string, underwriterId: string | null) =>
    post<SubmissionDetail>(`/submissions/${id}/assign`, { underwriter_id: underwriterId }),
  claim: (id: string) => post<SubmissionDetail>(`/submissions/${id}/claim`),
  addNote: (id: string, text: string) => post<ActivityEvent>(`/submissions/${id}/notes`, { text }),
};

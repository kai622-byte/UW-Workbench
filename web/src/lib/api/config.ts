/**
 * The CUO view's calls: versions of the rules, their rules and notes, a
 * rule by hand, submitting and approving, added fields. Shapes only these routes return
 * live here; the shared ones are in `./contract.ts`.
 */

import { post, queryString, request } from "./client";
import type {
  ConfigKind,
  Condition,
  CustomField,
  Decision,
  FlagColour,
  IndustryType,
  Note,
  Rule,
  RuleOutcome,
  RuleSubject,
  Version,
} from "./contract";
import type { Line } from "./submission";

export interface ConfigOverview {
  /** The configuration owner role's title, which heads the view. */
  owner_title: string;
  approver_title: string;
  waiting: number;
}

export interface VersionDetail extends Version {
  rule_count: number;
  undecided: number;
  rejected: number;
  note_count: number;
  sic_codes: number;
  industry_types: number;
  /** Why a draft cannot be submitted yet; empty when it can. */
  blockers: string[];
}

export interface RuleRow extends Rule {
  /** Submissions it fired on in their current run; only for the current version. */
  fired_on: number | null;
}

export interface RulePage {
  items: RuleRow[];
  total: number;
  page: number;
  page_size: number;
  sets: string[];
}

export interface RuleQuery {
  q?: string;
  rule_set?: string;
  outcome?: RuleOutcome | "";
  line?: Line | "";
  decision?: Decision | "";
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface CatalogueField {
  key: string;
  label: string;
  kind: "text" | "choice" | "number" | "money" | "date" | "yes_no";
  subjects: RuleSubject[];
  lines: Line[];
  choices: string[];
  comparisons: string[];
  added: boolean;
  active: boolean;
  description: string;
}

export interface Catalogue {
  fields: CatalogueField[];
  industry_types: IndustryType[];
  endorsements: string[];
}

export interface RuleInput {
  name: string;
  rule_set: string;
  applies_to: RuleSubject;
  line: Line | null;
  conditions: Condition[];
  outcome: RuleOutcome;
  message: string;
  points: string | null;
  endorsement_code?: string | null;
  /** The guide passage the rule stands for; kept when a rule is edited. */
  passage_id?: string | null;
}

export interface SicMappingRow {
  sic_code: string;
  description: string | null;
  industry_type_key: string;
}

/** An appetite version's industry types and the SIC codes that map to them. */
export interface VersionMapping {
  industry_types: IndustryType[];
  sic_codes: SicMappingRow[];
}

export interface CustomFieldInput {
  key: string;
  label: string;
  type: CustomField["type"];
  choices: string[];
  scope: CustomField["scope"];
  line: Line | null;
}

export const configApi = {
  configOverview: () => request<ConfigOverview>("/config"),
  versions: (kind?: ConfigKind) =>
    request<VersionDetail[]>(`/config/versions${queryString({ kind })}`),
  version: (id: string) => request<VersionDetail>(`/config/versions/${id}`),
  loadRulesFile: (file: File, kind: ConfigKind = "appetite_rules") => {
    const body = new FormData();
    body.append("file", file);
    body.append("kind", kind);
    return request<VersionDetail>("/config/versions/load", { method: "POST", body });
  },
  mapping: (id: string) => request<VersionMapping>(`/config/versions/${id}/mapping`),
  discardVersion: (id: string) => post<VersionDetail>(`/config/versions/${id}/discard`),
  rules: (versionId: string, query: RuleQuery = {}) =>
    request<RulePage>(`/config/versions/${versionId}/rules${queryString(query)}`),
  addRule: (versionId: string, rule: RuleInput) =>
    post<RuleRow>(`/config/versions/${versionId}/rules`, rule),
  editRule: (ruleId: string, rule: RuleInput) =>
    request<RuleRow>(`/config/rules/${ruleId}`, { method: "PUT", body: JSON.stringify(rule) }),
  removeRule: (ruleId: string) =>
    request<void>(`/config/rules/${ruleId}`, { method: "DELETE" }),
  decideRule: (ruleId: string, decision: Decision) =>
    post<RuleRow>(`/config/rules/${ruleId}/decision`, { decision }),
  decideAll: (versionId: string, decision: "confirmed" | "rejected") =>
    post<VersionDetail>(`/config/versions/${versionId}/decide-all`, { decision }),
  notes: (versionId: string) => request<Note[]>(`/config/versions/${versionId}/notes`),
  /** `colour` only on a playbook's "look for", in a draft. */
  decideNote: (noteId: string, decision: Decision, colour?: FlagColour) =>
    post<Note>(`/config/notes/${noteId}/decision`, colour ? { decision, colour } : { decision }),
  /** The fields a rule may test; given what it applies to and its line, only those. */
  catalogue: (query: { version_id?: string; applies_to?: RuleSubject; line?: Line | null } = {}) =>
    request<Catalogue>(`/config/catalogue${queryString({ ...query, line: query.line ?? "" })}`),
  submitVersion: (id: string, note?: string) =>
    post<VersionDetail>(`/config/versions/${id}/submit`, { note: note || null }),
  approveVersion: (id: string, round: number, comment?: string) =>
    post<VersionDetail>(`/config/versions/${id}/approve`, { round, comment: comment || null }),
  returnVersion: (id: string, round: number, comment: string) =>
    post<VersionDetail>(`/config/versions/${id}/return`, { round, comment }),
  waitingForApproval: () => request<VersionDetail[]>("/config/approvals"),
  addedFields: () => request<CustomField[]>("/config/fields"),
  addField: (field: CustomFieldInput) => post<CustomField>("/config/fields", field),
  changeField: (id: string, change: { label: string; choices: string[]; activate?: boolean }) =>
    request<CustomField>(`/config/fields/${id}`, { method: "PUT", body: JSON.stringify(change) }),
  retireField: (id: string) => post<CustomField>(`/config/fields/${id}/retire`),
};

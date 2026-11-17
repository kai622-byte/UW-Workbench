/**
 * The appetite guide's calls (`m2h-appetite-upload`): upload a guide as a new draft, its
 * walk-through, marking a passage as needing no rule, keeping a rule the new guide
 * dropped, drafting again, and the file as uploaded. The rules themselves are decided
 * and edited through `./config.ts`.
 */

import { download, post, request } from "./client";
import type { UserSummary } from "./account";
import type { CustomField, Message, Note, Passage, Rule, VersionStatus } from "./contract";

export interface GuideVersion {
  version_id: string;
  number: number;
  status: VersionStatus;
  filename: string;
  document_id: string;
  uploaded_at: string;
}

export interface GuideDocument {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  page_count: number | null;
  created_at: string;
}

/** How a drafted rule stands against the version the draft is based on. */
export type RuleChange = "new" | "changed" | "carried" | "kept" | "manual" | "clarified";

export interface RuleStep extends Rule {
  change: RuleChange;
  /** The rule it replaces, in plain words: a changed rule, or a replacement proposed. */
  was: string | null;
  /** Fields proposed in this draft that it tests, confirmed with it. */
  proposes: string[];
}

export interface NoteStep extends Note {
  by_model: boolean;
  created_at: string;
}

export interface PassageStep extends Passage {
  /** A cell's column heading. */
  column: string | null;
  /** The assistant asked about it. */
  asked: boolean;
  rules: RuleStep[];
  notes: NoteStep[];
}

export interface RemovedRule {
  rule_id: string;
  name: string;
  wording: string;
}

export interface GuideStep {
  title: string;
  /** A row of a table, or the text under a heading. */
  layout: "row" | "text";
  /** Something here is new, changed, removed or still to decide. */
  changed: boolean;
  open: number;
  passages: PassageStep[];
  removed: RemovedRule[];
  rules: RuleStep[];
  notes: NoteStep[];
}

export interface CodeChange {
  sic_code: string;
  change: "new" | "changed" | "removed";
  description: string | null;
  was: string | null;
  now: string | null;
}

export interface Drafting {
  state: "not_started" | "running" | "drafted" | "failed";
  at: string | null;
  message: string | null;
  model: string | null;
  prompt_version: string | null;
  counts: Record<string, number> | null;
  problems: string[] | null;
}

export interface GuideCounts {
  passages: number;
  uncovered: number;
  no_rule_needed: number;
  rules: number;
  undecided: number;
  new: number;
  changed: number;
  carried: number;
  removed: number;
  notes: number;
}

export interface Guide {
  version_id: string;
  document: GuideDocument | null;
  uploaded_by: UserSummary | null;
  drafting: Drafting;
  based_on_number: number | null;
  steps: GuideStep[];
  mapping_changes: CodeChange[];
  sic_codes: number;
  counts: GuideCounts;
  proposed_fields: ProposedField[];
}

export interface ProposedField extends CustomField {
  /** The draft's rules that test it. */
  rules: number;
}

export interface Chat {
  state: "idle" | "asking" | "replying" | "failed";
  failure: string | null;
  failed: "ask" | "reply" | null;
  messages: Message[];
}

export const guideApi = {
  guides: () => request<GuideVersion[]>("/guide"),
  uploadGuide: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<GuideVersion>("/guide/upload", { method: "POST", body });
  },
  guide: (versionId: string) => request<Guide>(`/guide/versions/${versionId}`),
  draftAgain: (versionId: string) => post<Guide>(`/guide/versions/${versionId}/draft`),
  markPassage: (passageId: string, disposition: "no_rule_needed" | "undecided") =>
    post<Passage>(`/guide/passages/${passageId}/disposition`, { disposition }),
  keepRule: (versionId: string, ruleId: string) =>
    post<Rule>(`/guide/versions/${versionId}/keep`, { rule_id: ruleId }),
  guideFile: (documentId: string) => download(`/guide/documents/${documentId}/file`),
  guideThread: (versionId: string) => request<Chat>(`/guide/versions/${versionId}/thread`),
  sayToAssistant: (versionId: string, body: string, passageIds: string[] = []) =>
    post<Chat>(`/guide/versions/${versionId}/messages`, { body, passage_ids: passageIds }),
  askAgain: (versionId: string) => post<Chat>(`/guide/versions/${versionId}/ask`),
  confirmWithFields: (ruleId: string) => post<Rule>(`/guide/rules/${ruleId}/confirm`),
  rejectField: (fieldId: string) => post<CustomField>(`/guide/fields/${fieldId}/reject`),
};

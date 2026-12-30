/**
 * The appetite guide's and the playbook's calls:
 * upload a guide or a playbook as a new draft, its walk-through, marking a passage as
 * needing no rule, keeping a rule the new one dropped, drafting again, and the file as
 * uploaded. The rules themselves are decided and edited through `./config.ts`. Also the
 * flags a model spotted on a submission for the playbook: read, confirm, dismiss.
 */

import { download, post, request } from "./client";
import type { UserSummary } from "./account";
import type { CustomField, FlagColour, Message, Note, Passage, Rule, VersionStatus } from "./contract";

/** What is uploaded as a document to draft from. */
export type UploadedKind = "appetite_rules" | "playbook";

export interface GuideVersion {
  version_id: string;
  kind: UploadedKind;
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
export type RuleChange =
  | "new"
  | "changed"
  | "carried"
  | "kept"
  | "manual"
  | "clarified"
  | "loaded";

export interface RuleStep extends Rule {
  change: RuleChange;
  /** The rule it replaces, in plain words: a changed rule, or a replacement proposed. */
  was: string | null;
  /** Fields proposed in this draft that it tests, confirmed with it. */
  proposes: string[];
}

export interface NoteStep extends Note {
  /** A note, or in a playbook a "look for": what a model reads the documents for. */
  kind: "note" | "look_for";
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
  look_fors: number;
}

export interface Guide {
  version_id: string;
  kind: UploadedKind;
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

export type FlagStatus = "recorded" | "confirmed" | "dismissed";

/** A flag a model spotted in a submission's documents for a playbook "look for". */
export interface SpottedFlag {
  id: string;
  status: FlagStatus;
  evidence: "verified" | "not_found" | "unevidenced";
  /** It moves the score: its words were found on its page and nobody dismissed it. */
  counts: boolean;
  /** Its passage's colour, the configuration owner's; empty reads as red. */
  colour?: FlagColour | null;
  statement: string;
  quote: string;
  page: number | null;
  document_id: string | null;
  document_filename: string | null;
  outside_finding_id: string | null;
  outside_finding_summary: string | null;
  /** The outside source is a synthetic stand-in, labelled so on screen. */
  outside_finding_synthetic: boolean | null;
  passage: {
    id: string;
    locator: string | null;
    text: string;
    context: string | null;
    look_for: string | null;
  };
  version_id: string;
  version_number: number;
  is_current: boolean;
  model: string;
  prompt_version: string;
  spotted_at: string;
  decided_by: UserSummary | null;
  decided_at: string | null;
  reason: string | null;
}

export interface SpottedFlags {
  flags: SpottedFlag[];
  last_reading: { at: string; summary: string; version_number: number | null } | null;
  current_version_number: number | null;
  can_read_again: boolean;
}

/** The appetite guide is the default; the playbook is asked for by name. */
const ofKind = (kind: UploadedKind) => (kind === "appetite_rules" ? "" : `?kind=${kind}`);

export const guideApi = {
  guides: (kind: UploadedKind = "appetite_rules") => request<GuideVersion[]>(`/guide${ofKind(kind)}`),
  uploadGuide: (file: File, kind: UploadedKind = "appetite_rules") => {
    const body = new FormData();
    body.append("file", file);
    return request<GuideVersion>(`/guide/upload${ofKind(kind)}`, { method: "POST", body });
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
  spottedFlags: (submissionId: string) =>
    request<SpottedFlags>(`/submissions/${submissionId}/flags`),
  confirmFlag: (submissionId: string, flagId: string) =>
    post<SpottedFlags>(`/submissions/${submissionId}/flags/${flagId}/confirm`, undefined, undefined, "decision"),
  dismissFlag: (submissionId: string, flagId: string, reason: string) =>
    post<SpottedFlags>(`/submissions/${submissionId}/flags/${flagId}/dismiss`, { reason }, undefined, "decision"),
  readForPlaybook: (submissionId: string) =>
    post<SpottedFlags>(`/submissions/${submissionId}/flags/read`),
};

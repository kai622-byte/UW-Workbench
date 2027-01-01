/**
 * The hand-off's calls: a submission's endorsements and
 * outcomes, adjusting the endorsements, running the recommendations again, the hand-off
 * ready for rating, recording an outcome, the endorsement catalogue, the endorsement rules
 * grid, and the outcome import.
 * The shared shapes (`Endorsement`, `EndorsementSelection`, `Outcome`) are in
 * `./contract.ts`. Loading, submitting and approving an endorsement rules version use the
 * configuration calls in `./config.ts` with the kind `endorsement_rules`.
 */

import { post, queryString, request } from "./client";
import type { UserSummary } from "./account";
import type { Endorsement, EndorsementSelection, Outcome } from "./contract";
import type { Line, SubmissionDetail } from "./submission";
import type { ChangedValue } from "./unattended";

/** The rule that recommended an endorsement, worded by code from the rule itself. */
export interface RecommendedBy {
  rule_id: string;
  name: string;
  wording: string;
  message: string;
  version_number: number;
}

export interface SelectionView {
  selection: EndorsementSelection;
  /** "Endorsement 4", or its title once titles are loaded. */
  name: string;
  rule: RecommendedBy | null;
  changed_by: UserSummary | null;
}

export interface LineEndorsements {
  line: Line;
  label: string;
  /** Selected first, then the recommendations a person removed. */
  selections: SelectionView[];
  /** Missing fields that kept rules on this line from being evaluated. */
  could_not_evaluate: string[];
  could_not_evaluate_labels: string[];
}

/** What stands above the hand-off button. The click settles it, or it `stays` open. */
export interface OpenWarning {
  code: string;
  fields: string[];
  text: string;
  label: string | null;
  was: string | null;
  now: string | null;
  /** The topic where a person sees to it. */
  stays: string | null;
}

export interface HandedOff {
  by: UserSummary | null;
  at: string;
  note: string | null;
  endorsements: Record<string, string[]>;
  settled: string[];
  changed_since: (ChangedValue & { at: string })[];
}

export interface Handoff {
  version_number: number | null;
  version_is_current: boolean;
  current_version_number: number | null;
  ran_at: string | null;
  waiting: string | null;
  stale: string[];
  lines: LineEndorsements[];
  catalogue: Endorsement[];
  handed_off: HandedOff | null;
  warnings: OpenWarning[];
  outcomes: Outcome[];
  /** What was known when the quote was recorded (DP14); reconstructed for an import. */
  quote_snapshot: { taken_at: string; reconstructed: boolean; known: Record<string, unknown> } | null;
}

export interface ChangeWords {
  line: Line;
  code: string;
  words: string;
}

export interface Rerun {
  version_number: number;
  newly_recommended: ChangeWords[];
  no_longer_recommended: ChangeWords[];
  kept: ChangeWords[];
  handoff: Handoff;
}

export interface EndorsementChange {
  line: Line;
  endorsement_code: string;
  selected: boolean;
  reason: string;
}

export interface OutcomeInput {
  kind: Outcome["kind"];
  occurred_on: string;
  /** "HH:MM", if the person has it. */
  occurred_at?: string | null;
  /** As the rating system reported it (for "indicated", the figure it gave); sent as typed, never computed. */
  premium: string | null;
  /** A premium for each line, as reported, with a quoted or bound outcome. */
  line_premiums?: Partial<Record<Line, string>>;
  note: string | null;
}

/** A row of an outcome import that waited for a person, and what became of it. */
export interface ImportRow {
  line: number;
  row: Record<string, string>;
  problem: "unmatched" | "ambiguous" | "refused";
  reason: string;
  candidates: { submission_id: string; reference: string; insured: string; effective_date: string | null; stage: string }[];
  state: "waiting" | "landed" | "dismissed";
  reference: string | null;
  dismiss_reason: string | null;
  settled_by: string | null;
  settled_at: string | null;
}

export interface OutcomeImport {
  id: string;
  filename: string;
  loaded_by: string | null;
  loaded_at: string;
  status: "loaded" | "unsettled" | "failed";
  row_count: number;
  matched: number;
  waiting: number;
  settled: number;
  /** One page of the waiting rows, from `offset`, then the latest settled rows. */
  offset: number;
  page_size: number;
  rows: ImportRow[];
}

export interface OutcomeImports {
  imports: OutcomeImport[];
  /** The published layout's columns (docs/contracts/outcome-import.md). */
  columns: string[];
}

export interface ImportLoaded {
  outcome_import: OutcomeImport;
  already_loaded: boolean;
  landed: number;
  held: number;
  replaced: number;
}

export interface EndorsementGrid {
  version_id: string | null;
  version_number: number | null;
  version_status: string | null;
  lines: Line[];
  line_labels: Record<string, string>;
  rows: {
    industry_type: string;
    name: string;
    segment: string | null;
    cells: { line: Line; codes: string[] }[];
  }[];
  other_rules: number;
  catalogue: Endorsement[];
}

const base = (id: string) => `/submissions/${encodeURIComponent(id)}`;

export const handoffApi = {
  handoff: (id: string) => request<Handoff>(`${base(id)}/handoff`),
  adjustEndorsement: (id: string, change: EndorsementChange) =>
    post<Handoff>(`${base(id)}/endorsements`, change, undefined, "decision"),
  runEndorsementsAgain: (id: string) => post<Rerun>(`${base(id)}/endorsements/run-again`, {}, undefined, "decision"),
  handOff: (id: string, note: string, version?: number) =>
    post<SubmissionDetail>(`${base(id)}/hand-off`, { note: note || null }, version, "decision"),
  recordOutcome: (id: string, outcome: OutcomeInput) =>
    post<SubmissionDetail>(`${base(id)}/outcomes`, outcome, undefined, "decision"),
  endorsementCatalogue: () => request<Endorsement[]>("/handoff/endorsements"),
  endorsementGrid: (versionId?: string) =>
    request<EndorsementGrid>(`/handoff/endorsement-rules${queryString({ version_id: versionId })}`),
  outcomeImports: () => request<OutcomeImports>("/outcome-imports"),
  outcomeImport: (importId: string, offset: number) =>
    request<OutcomeImport>(`/outcome-imports/${encodeURIComponent(importId)}${queryString({ offset })}`),
  loadOutcomeImport: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<ImportLoaded>("/outcome-imports", { method: "POST", body });
  },
  settleImportRow: (importId: string, line: number, reference: string) =>
    post<OutcomeImport>(`/outcome-imports/${encodeURIComponent(importId)}/rows/${line}/settle`, { reference }),
  dismissImportRow: (importId: string, line: number, reason: string) =>
    post<OutcomeImport>(`/outcome-imports/${encodeURIComponent(importId)}/rows/${line}/dismiss`, { reason }),
};

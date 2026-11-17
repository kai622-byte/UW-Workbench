/**
 * The hand-off's calls (`m2e-handoff`): a submission's endorsements and outcomes,
 * adjusting the endorsements, running the recommendations again, the hand-off ready for
 * rating, recording an outcome, the endorsement catalogue and the endorsement rules grid.
 * The shared shapes (`Endorsement`, `EndorsementSelection`, `Outcome`) are in
 * `./contract.ts`. Loading, submitting and approving an endorsement rules version use the
 * configuration calls in `./config.ts` with the kind `endorsement_rules`.
 */

import { post, queryString, request } from "./client";
import type { UserSummary } from "./account";
import type { Endorsement, EndorsementSelection, Outcome } from "./contract";
import type { Line, SubmissionDetail } from "./submission";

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

export interface HandedOff {
  by: UserSummary | null;
  at: string;
  note: string | null;
  endorsements: Record<string, string[]>;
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
  outcomes: Outcome[];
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
  /** As the rating system reported it; sent as typed, never computed. */
  premium: string | null;
  note: string | null;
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
    post<Handoff>(`${base(id)}/endorsements`, change),
  runEndorsementsAgain: (id: string) => post<Rerun>(`${base(id)}/endorsements/run-again`, {}),
  handOff: (id: string, note: string) =>
    post<SubmissionDetail>(`${base(id)}/hand-off`, { note: note || null }),
  recordOutcome: (id: string, outcome: OutcomeInput) =>
    post<SubmissionDetail>(`${base(id)}/outcomes`, outcome),
  endorsementCatalogue: () => request<Endorsement[]>("/handoff/endorsements"),
  endorsementGrid: (versionId?: string) =>
    request<EndorsementGrid>(`/handoff/endorsement-rules${queryString({ version_id: versionId })}`),
};

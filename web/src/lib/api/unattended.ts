/**
 * Time and the brief (depth contract, Part 1): the organisation's "today", each person's
 * daily brief, and a person opening a submission file.
 */

import { post, postReading, request } from "./client";

export interface Clock {
  /** The organisation's today: a review link may have moved it forward. */
  today: string;
  real_today: string;
  timezone: string;
  /** Whether this person may move today forward here (a review link only). */
  can_set: boolean;
}

export interface BriefItem {
  kind: string;
  /** Worded by code from what the workbench knows, never by a model. */
  text: string;
  source: string | null;
  submission_id: string | null;
  reference: string | null;
  insured: string | null;
  version_id: string | null;
  at: string | null;
  /** A follow-up ready to copy (depth contract 15): which, and its step. */
  follow_up_id?: string | null;
  step?: number | null;
}

/** One mark on a file's row: why it needs you, in words. */
export interface StandingMark {
  kind: string;
  text: string;
}

/** One open file of the person's, as it stood when the brief was written. */
export interface StandingFile {
  submission_id: string;
  reference: string;
  insured: string | null;
  stage: string;
  stage_label: string;
  stage_days: number;
  wait: {
    party: string;
    party_words: string;
    thing: string | null;
    since: string;
    days: number;
    due_on: string | null;
    late_days: number | null;
  } | null;
  effective_date: string | null;
  days_to_effective: number | null;
  open_asks: number;
  follow_up: {
    state: string;
    step: number | null;
    copied_on: string | null;
    follow_up_id: string | null;
    text: string | null;
  };
  attention: number;
  /** The day a follow-up naming it was last copied. */
  last_copy?: string | null;
  marks: StandingMark[];
  group: "needs_you" | "waiting" | "moving";
  /** Worded by code: the stage and its working days, then the wait. */
  line: string;
  /** Worded by code: what was asked, the follow-up step, the effective date. */
  detail: string;
  unknown: string[];
}

export interface TeamFilesRow {
  user_id: string;
  name: string;
  open: number;
  needs_them: number;
  on_the_broker: number;
  nothing_moved: number;
  past_a_date: number;
  effective_soon: number;
  to_copy: number;
  unanswered: number;
}

export interface Standing {
  /** Written while file status and follow-ups were switched off (depth contract 18): no files, no team. */
  switched_off?: boolean;
  written_at?: string;
  files?: StandingFile[];
  counts?: Record<"needs_you" | "waiting" | "moving", number>;
  unknown?: { effective_date: number };
  /** For a person who assigns work. */
  team?: {
    underwriters: TeamFilesRow[];
    unassigned: { submission_id: string; reference: string; insured: string | null }[];
    unassigned_count: number;
  };
}

export interface Brief {
  for_date: string;
  /** False until the scheduled work has written the brief for that day. */
  written: boolean;
  /** Briefs are written Monday to Friday; on a weekend there is none to wait for. */
  working_day: boolean;
  items: BriefItem[];
  written_at: string | null;
  opened_at: string | null;
  /** The person's earlier briefs, newest first. */
  earlier: string[];
  /** Where the person's files stood that day; empty on a brief written before it was kept. */
  standing: Standing;
}

/** What a file's underwriter sees for the first time with this opening. */
export interface Opened {
  replied: boolean;
  /** Null once the email was deleted. */
  documents: number | null;
  /** Emails nobody waited for, and the documents they brought. */
  emails: number;
  email_documents: number;
  /** What somebody else, or a document, changed after the hand-off. */
  changed: ChangedValue[];
}

/** A value that changed after the hand-off; nobody's name when a document gave it. */
export interface ChangedValue {
  field: string;
  subject_id: string;
  label: string;
  was: string;
  now: string;
  by: string | null;
}

export const unattendedApi = {
  clock: () => request<Clock>("/clock"),
  setToday: (today: string) => post<Clock>("/clock", { today }),
  brief: () => request<Brief>("/brief"),
  briefOn: (date: string) => request<Brief>(`/brief/${date}`),
  briefOpened: (date: string) => post<Brief>(`/brief/${date}/opened`),
  /** A person opened this submission file, or something came back while it was in front of
   *  them: not on each refetch. */
  fileOpened: (id: string) => postReading<Opened>(`/submissions/${id}/opened`),
};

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
}

export const unattendedApi = {
  clock: () => request<Clock>("/clock"),
  setToday: (today: string) => post<Clock>("/clock", { today }),
  brief: () => request<Brief>("/brief"),
  briefOn: (date: string) => request<Brief>(`/brief/${date}`),
  briefOpened: (date: string) => post<Brief>(`/brief/${date}/opened`),
  /** A person opened this submission file: once per opening, not on each refetch. */
  fileOpened: (id: string) => postReading(`/submissions/${id}/opened`),
};

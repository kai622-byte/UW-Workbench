/**
 * Follow-ups to a broker's contact and the tick's numbers (depth
 * contract 15), and the switch for file status and follow-ups (depth contract 18). A
 * follow-up is read and copied only by the person it was written for. Nothing is sent:
 * copying is all the workbench knows of one.
 */

import { post, request } from "./client";

export interface FollowUpItem {
  id: string;
  label: string;
  asked_on: string | null;
}

export interface FollowUpFile {
  submission_id: string;
  reference: string | null;
  insured: string | null;
  step: number;
  step_words: string;
  items: FollowUpItem[];
}

export interface FollowUp {
  id: string;
  /** The contact in words: the producer at the broker, an office, or the broker. */
  contact: string;
  written_for: string | null;
  /** Written by code. Empty once a deleted email took one of its files (`removed`). */
  body: string;
  written_at: string;
  copied_at: string | null;
  copied_by: string | null;
  removed: boolean;
  /** 1 for a first follow-up; the highest step among its files. */
  step: number;
  files: FollowUpFile[];
}

export interface FollowUps {
  ready: FollowUp[];
  copied: FollowUp[];
}

/** For a file's Drafts panel. */
export interface FileFollowUp {
  contact: string | null;
  follow_up: FollowUp | null;
  last_copied_at: string | null;
  held_until: string | null;
  days_between: number | null;
}

/** The answer to a copy refused because the follow-up changed since it was written. */
export const FOLLOW_UP_CHANGED = "follow_up_changed";

export interface TickSetting {
  key: string;
  label: string;
  /** What it does, in one line of plain words. */
  help: string;
  unit: string;
  value: number;
  default: number;
  minimum: number;
  maximum: number;
  /** One of the five with no effect while file status and follow-ups are switched off. */
  switched: boolean;
}

export interface TickSettings {
  settings: TickSetting[];
  changed_by: string | null;
  changed_at: string | null;
  can_edit: boolean;
  /** Whether file status and follow-ups are on. */
  standing_and_follow_ups: boolean;
}

/** File status and follow-ups: one switch for the organisation (depth contract 18). */
export interface StandingSwitch {
  label: string;
  on: boolean;
  /** Whether this person may change it (`config:edit`). */
  can_change: boolean;
  organisation: string;
}

export const followupsApi = {
  followUps: () => request<FollowUps>("/follow-ups"),
  followUp: (id: string) => request<FollowUp>(`/follow-ups/${id}`),
  /**
   * Mark copied with the text on screen. Refused (409
   * `follow_up_changed`) when it changed since: read it again.
   */
  copyFollowUp: (id: string, body: string) =>
    post<FollowUp>(`/follow-ups/${id}/copied`, { body }),
  fileFollowUp: (submissionId: string) => request<FileFollowUp>(`/submissions/${submissionId}/follow-up`),
  tickSettings: () => request<TickSettings>("/tick/settings"),
  setTickSettings: (changes: Record<string, number>) =>
    request<TickSettings>("/tick/settings", { method: "PUT", body: JSON.stringify(changes) }),
  standingSwitch: () => request<StandingSwitch>("/tick/switch"),
  /** Acts at once, for everyone in the organisation. */
  setStandingSwitch: (on: boolean) =>
    request<StandingSwitch>("/tick/switch", { method: "PUT", body: JSON.stringify({ on }) }),
};

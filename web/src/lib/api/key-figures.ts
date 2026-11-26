/**
 * A submission's key figures (depth contract 19): the card on the
 * overview. Every figure, its words and whether it is out of line come from the API.
 */

import { request } from "./client";
import type { Line } from "./submission";
import type { AmountSum } from "./risk";

export type KeyFigureUnit = "money" | "count" | "area" | "distance" | "days" | "years";

/** A fired appetite rule that gave Undesirable, or a playbook rule that raised a red
 * flag, that read a value the figure rests on (K9). */
export interface KeyFigureOutOfLine {
  kind: "appetite" | "playbook";
  tier: "decline" | "flag";
  /** Undesirable (Decline suggested on the submission), or Red flag. */
  word: string;
  /** The rule applies to the submission itself: a decline there is "Decline suggested". */
  on_submission?: boolean;
  rule_id: string;
  rule_name: string;
  passage_id: string | null;
  /** The rule in plain words, worded by code. */
  words: string;
}

export interface KeyFigure {
  key: string;
  label: string;
  unit: KeyFigureUnit;
  /** One amount, or two drawn "a / b", of the one unit. */
  amounts: AmountSum[];
  /** A line of counts under the figure, worded by the API. */
  note: string | null;
  /** The topic it lives in, which it opens. */
  topic: string;
  /** Rests on a value no person has confirmed. */
  unconfirmed: boolean;
  out_of_line: KeyFigureOutOfLine | null;
}

export interface KeyFiguresLine {
  line: Line;
  label: string;
  asked_for: KeyFigure[];
  exposure: KeyFigure[];
  losses: KeyFigure;
}

export interface KeyFigures {
  as_of: string;
  /** The days to the effective date, the years in business, the annual revenue. */
  submission: KeyFigure[];
  lines: KeyFiguresLine[];
  /** How many figures read "unknown". */
  unknown: number;
  losses_basis: string;
}

export const keyFiguresApi = {
  keyFigures: (id: string) => request<KeyFigures>(`/submissions/${id}/key-figures`),
};

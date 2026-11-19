/** Suggestions about the workbench (depth contract DP21). Nothing acts on one. */

import { post, request } from "./client";
import type { UserSummary } from "./account";

export type SuggestionSubject =
  | "wording"
  | "layout"
  | "data"
  | "rules_and_scores"
  | "new_feature"
  | "fault"
  | "other";

export const SUGGESTION_SUBJECTS: { value: SuggestionSubject; label: string }[] = [
  { value: "wording", label: "Wording" },
  { value: "layout", label: "Layout" },
  { value: "data", label: "Data" },
  { value: "rules_and_scores", label: "Rules and scores" },
  { value: "new_feature", label: "New feature" },
  { value: "fault", label: "Fault" },
  { value: "other", label: "Other" },
];

export type SuggestionStatus = "drafted" | "kept" | "withdrawn";

export interface Suggestion {
  id: string;
  user: UserSummary;
  screen: string;
  /** The person's own words. */
  said: string;
  /** The model's restating, or the person's words when no model restated them. */
  restated: string;
  subject: SuggestionSubject;
  /** Null when no model restated it: the person's words were kept as written. */
  model: string | null;
  prompt_version: string | null;
  status: SuggestionStatus;
  created_at: string;
  kept_at: string | null;
}

export const suggestionsApi = {
  suggest: (said: string, screen: string) => post<Suggestion>("/suggestions", { said, screen }),
  keepSuggestion: (id: string, changes: { restated?: string; subject?: SuggestionSubject }) =>
    post<Suggestion>(`/suggestions/${id}/keep`, changes),
  withdrawSuggestion: (id: string) => post<Suggestion>(`/suggestions/${id}/withdraw`),
  mySuggestions: () => request<Suggestion[]>("/suggestions/mine"),
  suggestions: (subject?: SuggestionSubject) =>
    request<Suggestion[]>(`/suggestions${subject ? `?subject=${subject}` : ""}`),
};

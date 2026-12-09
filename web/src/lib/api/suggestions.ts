/** Suggestions about the workbench (depth contract DP21 and section 22). Nothing acts on one. */

import { post, request } from "./client";
import type { UserSummary } from "./account";

export type SuggestionStatus = "drafted" | "kept" | "withdrawn";

/**
 * What happened to a suggestion's email, from its latest outcome: accepted by the mail
 * server, failed with a reason worded by the API, not sent because this copy has no mail
 * set up, or nothing on record (kept before suggestions were emailed, or the sending
 * stopped half way).
 */
export type SuggestionEmailState = "sent" | "failed" | "not_set_up" | "none";

export interface Suggestion {
  id: string;
  user: UserSummary;
  screen: string;
  /** The person's own words, exactly as typed. */
  said: string;
  /** A model's restating, kept from before suggestions were emailed; else the person's words. */
  restated: string;
  /** The model that restated it before suggestions were emailed; null for every later one. */
  model: string | null;
  status: SuggestionStatus;
  created_at: string;
  kept_at: string | null;
  email: { state: SuggestionEmailState; reason: string | null };
}

/** Whether this copy of the workbench emails suggestions, as `GET /health` says. */
export type SuggestionMail = "smtp" | "not_configured";

export const suggestionsApi = {
  suggest: (said: string, screen: string, screenshots: File[]) => {
    const body = new FormData();
    body.append("said", said);
    body.append("screen", screen);
    for (const file of screenshots) body.append("screenshots", file);
    return request<Suggestion>("/suggestions", { method: "POST", body });
  },
  suggestionMail: async () =>
    (await request<{ suggestion_mail: SuggestionMail }>("/health")).suggestion_mail,
  withdrawSuggestion: (id: string) => post<Suggestion>(`/suggestions/${id}/withdraw`),
  mySuggestions: () => request<Suggestion[]>("/suggestions/mine"),
  suggestions: () => request<Suggestion[]>("/suggestions"),
};

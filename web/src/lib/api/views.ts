/** A person's own named views of a table: the screen's filters, sort and columns. */

import { post, queryString, request } from "./client";

/** The screens whose tables can be saved as views. */
export type ViewScreen =
  | "queue" | "clearance" | "rules" | "loss_runs" | "premises" | "portfolio"
  | "deliveries"; // prettier-ignore

export interface SavedView {
  id: string;
  screen: ViewScreen;
  name: string;
  /** The screen's address parameters when the view was saved. */
  state: Record<string, string>;
  created_at: string;
}

export const viewsApi = {
  views: (screen: ViewScreen) => request<SavedView[]>(`/views${queryString({ screen })}`),
  saveView: (screen: ViewScreen, name: string, state: Record<string, string>) =>
    post<SavedView>("/views", { screen, name, state }),
  deleteView: (id: string) => request<void>(`/views/${id}`, { method: "DELETE" }),
};

/**
 * Rows added, removed and restored by hand (depth contract DP12): one set of calls for
 * every kind of row. The lanes draw the rows (`m5d-risk`, `m5i-property`) and read them
 * back through their own topics; a call answers only the row's id and removal mark.
 */

import { post } from "./client";

/** The kinds of row, as the field schema and the routes name them. */
export type RowKind =
  | "locations"
  | "buildings"
  | "exposures"
  | "exposure_periods"
  | "underlying"
  | "vehicles"
  | "vehicle_list"
  | "named_insureds";

export interface RowMark {
  kind: RowKind;
  id: string;
  removed_at: string | null;
  removed_reason: string | null;
}

const rows = (id: string, kind: RowKind) => `/submissions/${id}/rows/${kind}`;

export const rowsApi = {
  /** Values by field name, as in the field schema; one left out is missing, not zero. */
  addRow: (id: string, kind: RowKind, values: Record<string, unknown>) =>
    post<RowMark>(rows(id, kind), { values }),
  removeRow: (id: string, kind: RowKind, rowId: string, reason: string) =>
    post<RowMark>(`${rows(id, kind)}/${rowId}/remove`, { reason }),
  restoreRow: (id: string, kind: RowKind, rowId: string) =>
    post<RowMark>(`${rows(id, kind)}/${rowId}/restore`),
};

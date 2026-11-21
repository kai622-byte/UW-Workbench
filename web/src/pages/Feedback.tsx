/**
 * Feedback: what people said about scores, summaries and outside findings. A panel of the
 * configuration owner's view, and a page of its own for a role that reads feedback
 * without that view (`feedback:read`).
 */

import { useQuery } from "@tanstack/react-query";

import { columnHelper, DataTable, useDataTable } from "@/components/DataTable";
import { api, type Feedback } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

const feedbackHelper = columnHelper<Feedback>();
const feedbackColumns = feedbackHelper.columns([
  feedbackHelper.accessor("updated_at", {
    header: "When",
    enableSorting: false,
    cell: ({ getValue }) => <span className="whitespace-nowrap">{formatDateTime(getValue())}</span>,
  }),
  feedbackHelper.accessor((row) => row.user?.name ?? "", {
    id: "who",
    header: "Who",
    enableSorting: false,
  }),
  feedbackHelper.accessor("subject_type", {
    header: "On",
    enableSorting: false,
    cell: ({ getValue }) => label(getValue()),
  }),
  feedbackHelper.accessor("verdict", {
    header: "Said",
    enableSorting: false,
    cell: ({ getValue }) => (getValue() === "up" ? "Thumbs up" : "Thumbs down"),
  }),
  feedbackHelper.accessor("comment", {
    header: "Comment",
    enableSorting: false,
    cell: ({ getValue }) => getValue() || <span className="text-faint">No comment</span>,
  }),
]);
const NO_FEEDBACK: Feedback[] = [];

/** The feedback list: a panel of the configuration owner's view, or a page of its own. */
export function FeedbackPanel({ page = false }: { page?: boolean }) {
  const url = useUrlState();
  const feedback = useQuery({ queryKey: ["feedback"], queryFn: () => api.feedback() });
  const table = useDataTable({
    columns: feedbackColumns,
    data: feedback.data ?? NO_FEEDBACK,
    url,
    defaultSort: "updated_at",
  });
  return (
    <div className="space-y-3">
      <div>
        {page ? <h1 className="type-page-title">Feedback</h1> : <h2 className="type-section-header">Feedback</h2>}
        <p className="text-muted-foreground">
          What people said about scores, summaries and outside findings. It changes nothing by
          itself.
        </p>
      </div>
      <DataTable
        table={table}
        label="Feedback"
        error={feedback.isError ? `Could not load feedback: ${feedback.error.message}` : null}
        empty={feedback.isLoading ? "Loading…" : "No feedback yet."}
      />
    </div>
  );
}

export function FeedbackPage() {
  return <FeedbackPanel page />;
}

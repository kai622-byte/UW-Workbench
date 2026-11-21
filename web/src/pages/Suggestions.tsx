/**
 * Suggestions about the workbench (docs/screens.md, section 12): every kept suggestion,
 * for the roles that read them (`suggestion:read`). A panel of the configuration owner's
 * view beside Feedback, and a page of its own for a role without that view. Nothing acts
 * on a suggestion.
 */

import { useQuery } from "@tanstack/react-query";

import { columnHelper, DataTable, useDataTable } from "@/components/DataTable";
import { NativeSelect } from "@/components/ui/native-select";
import { api, SUGGESTION_SUBJECTS, type Suggestion, type SuggestionSubject } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

export function subjectLabel(subject: SuggestionSubject): string {
  return SUGGESTION_SUBJECTS.find((s) => s.value === subject)?.label ?? subject;
}

const helper = columnHelper<Suggestion>();
const columns = helper.columns([
  helper.accessor((row) => row.kept_at ?? row.created_at, {
    id: "kept_at",
    header: "When",
    enableSorting: false,
    cell: ({ getValue }) => <span className="whitespace-nowrap">{formatDateTime(getValue())}</span>,
  }),
  helper.accessor((row) => row.user.name, { id: "who", header: "Who", enableSorting: false }),
  helper.accessor("subject", {
    header: "Subject",
    enableSorting: false,
    cell: ({ getValue }) => subjectLabel(getValue()),
  }),
  helper.accessor("restated", {
    header: "Suggestion",
    enableSorting: false,
    cell: ({ getValue }) => <span className="whitespace-pre-line">{getValue()}</span>,
  }),
  helper.accessor("said", {
    header: "In their words",
    enableSorting: false,
    cell: ({ row, getValue }) =>
      getValue() === row.original.restated ? (
        <span className="text-faint">The same</span>
      ) : (
        <span className="whitespace-pre-line">{getValue()}</span>
      ),
  }),
  helper.accessor((row) => row.model ?? "", {
    id: "model",
    header: "Restated by",
    enableSorting: false,
    cell: ({ getValue }) =>
      getValue() || <span className="text-faint">No model: kept as written</span>,
  }),
  helper.accessor("screen", {
    header: "Screen",
    enableSorting: false,
    cell: ({ getValue }) => <span className="text-muted-foreground">{getValue()}</span>,
  }),
]);
const NONE: Suggestion[] = [];

export function SuggestionsPanel({ page = false }: { page?: boolean }) {
  const url = useUrlState();
  const asked = url.get("subject");
  const subject = SUGGESTION_SUBJECTS.some((s) => s.value === asked)
    ? (asked as SuggestionSubject)
    : undefined;
  const suggestions = useQuery({
    queryKey: ["suggestions", "kept", subject ?? "all"],
    queryFn: () => api.suggestions(subject),
  });
  const table = useDataTable({ columns, data: suggestions.data ?? NONE, url, defaultSort: "kept_at" });
  return (
    <div className="space-y-3">
      <div>
        {page ? (
          <h1 className="type-page-title">Suggestions</h1>
        ) : (
          <h2 className="type-section-header">Suggestions</h2>
        )}
        <p className="text-muted-foreground">
          What people suggested about the workbench, in the wording they confirmed. It changes
          nothing by itself.
        </p>
      </div>
      <label className="block max-w-56 text-xs">
        <span className="mb-1 block text-faint">Subject</span>
        <NativeSelect
          aria-label="Subject"
          value={subject ?? ""}
          onChange={(event) => url.update({ subject: event.target.value })}
        >
          <option value="">All subjects</option>
          {SUGGESTION_SUBJECTS.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </NativeSelect>
      </label>
      <DataTable
        table={table}
        label="Suggestions"
        error={
          suggestions.isError ? `Could not load suggestions: ${suggestions.error.message}` : null
        }
        empty={suggestions.isLoading ? "Loading…" : "No suggestions yet."}
      />
    </div>
  );
}

export function SuggestionsPage() {
  return <SuggestionsPanel page />;
}

/**
 * Suggestions about the workbench (docs/screens.md, section 12): every kept suggestion,
 * for the roles that read them (`suggestion:read`), with what happened to its email. A
 * panel of the configuration owner's view beside Feedback, and a page of its own for a
 * role without that view. Nothing acts on a suggestion.
 */

import { useQuery } from "@tanstack/react-query";

import { columnHelper, DataTable, useDataTable } from "@/components/DataTable";
import { Marked, rowTint } from "@/components/ui/marks";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import { api, type Suggestion } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { SUGGESTION_EMAIL_MARK } from "@/lib/status";
import { useUrlState } from "@/lib/url-state";

export const WENT_WRONG = "something went wrong while sending";

export function emailWords({ state, reason }: Suggestion["email"]): string {
  switch (state) {
    case "sent":
      return "Emailed";
    case "failed":
      return `Not emailed: ${reason ?? WENT_WRONG}`;
    case "not_set_up":
      return "Not emailed: no mail set up";
    case "none":
      return "No email on record";
  }
}

const emailMark = (row: Suggestion) => SUGGESTION_EMAIL_MARK[row.email.state];

const helper = columnHelper<Suggestion>();
const columns = helper.columns([
  helper.accessor((row) => row.kept_at ?? row.created_at, {
    id: "kept_at",
    header: "When",
    enableSorting: false,
    cell: ({ getValue }) => <span className="whitespace-nowrap">{formatDateTime(getValue())}</span>,
  }),
  helper.accessor((row) => row.user.name, { id: "who", header: "Who", enableSorting: false }),
  helper.accessor("said", {
    header: "Suggestion",
    enableSorting: false,
    cell: ({ row: { original: row } }) =>
      row.model ? (
        <div className="space-y-2">
          <WrittenByAI model={row.model} writtenAt={row.created_at}>
            <p className="whitespace-pre-line">{row.restated}</p>
          </WrittenByAI>
          <p className="whitespace-pre-line text-muted-foreground">In their words: {row.said}</p>
        </div>
      ) : (
        <span className="whitespace-pre-line">{row.said}</span>
      ),
  }),
  helper.accessor((row) => emailWords(row.email), {
    id: "email",
    header: "Email",
    enableSorting: false,
    cell: ({ row, getValue }) => <Marked kind={emailMark(row.original)}>{getValue()}</Marked>,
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
  const suggestions = useQuery({ queryKey: ["suggestions", "kept"], queryFn: api.suggestions });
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
          What people suggested about the workbench, as they wrote it, and whether it was
          emailed. A suggestion a model restated before 9 December 2026 keeps that wording,
          marked as written by AI. Nothing changes by itself.
        </p>
      </div>
      <DataTable
        table={table}
        label="Suggestions"
        rowClassName={(row) => rowTint(emailMark(row))}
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

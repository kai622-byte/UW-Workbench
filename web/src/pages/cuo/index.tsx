/**
 * The configuration owner's view (docs/screens.md, section 8), headed with that role's
 * title, which is data. Panels down the side; a lane adds its panel with one line in
 * `CUO_PANELS`.
 */

import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Navigate, NavLink, useParams } from "react-router";

import { columnHelper, DataTable, useDataTable } from "@/components/DataTable";
import { Notice } from "@/components/ui/marks";
import { api, type Feedback } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { EndorsementRulesPanel } from "./endorsements";
import { AddedFieldsPanel } from "./fields";
import { GuidePanel } from "./guide";
import { ProfitabilityPanel } from "./profitability";
import { RulesPanel } from "./rules";
import { ScoreSettingsPanel } from "./score";
import { TargetsPanel } from "./targets";

export interface CuoPanel {
  key: string;
  label: string;
  render: () => ReactNode;
}

export const CUO_PANELS: CuoPanel[] = [
  { key: "rules", label: "Appetite rules", render: () => <RulesPanel /> },
  { key: "guide", label: "Appetite guide", render: () => <GuidePanel /> },
  { key: "fields", label: "Added fields", render: () => <AddedFieldsPanel /> },
  { key: "score", label: "Score settings", render: () => <ScoreSettingsPanel /> },
  { key: "profitability", label: "Profitability table", render: () => <ProfitabilityPanel /> },
  { key: "endorsements", label: "Endorsement rules", render: () => <EndorsementRulesPanel /> },
  { key: "targets", label: "Portfolio targets", render: () => <TargetsPanel /> },
  { key: "feedback", label: "Feedback", render: () => <FeedbackPanel /> },
];

export function useConfigOverview() {
  return useQuery({ queryKey: ["config", "overview"], queryFn: api.configOverview });
}

/** The view's name in the main navigation: the owner role's title, then "view". */
export function CuoNavLabel() {
  const overview = useConfigOverview();
  return <>{overview.data ? `${overview.data.owner_title} view` : "Configuration view"}</>;
}

export function CuoPage() {
  const { panel } = useParams();
  const overview = useConfigOverview();
  const current = CUO_PANELS.find((p) => p.key === panel);
  if (!current) return <Navigate to={`/cuo/${CUO_PANELS[0]?.key ?? "rules"}`} replace />;
  return (
    <div>
      <h1 className="text-xl tracking-tight">
        {overview.data ? `${overview.data.owner_title} view` : "Configuration view"}
      </h1>
      {overview.isError && (
        <Notice kind="failed" role="alert" className="mt-2">
          Could not load the view: {overview.error.message}
        </Notice>
      )}
      <div className="mt-4 flex flex-col gap-6 md:flex-row">
        <nav aria-label="Panels" className="flex gap-1 md:w-48 md:shrink-0 md:flex-col md:gap-0.5">
          {CUO_PANELS.map((p) => (
            <NavLink
              key={p.key}
              to={`/cuo/${p.key}`}
              className={({ isActive }) =>
                cn(
                  "rounded-md px-2 py-1.5 text-muted-foreground hover:bg-accent hover:text-foreground",
                  isActive && "bg-accent text-foreground",
                )
              }
            >
              {p.label}
            </NavLink>
          ))}
        </nav>
        <section aria-label={current.label} className="min-w-0 flex-1">
          {current.render()}
        </section>
      </div>
    </div>
  );
}

// -- feedback: what people said about scores, summaries and findings (read-only) -----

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

function FeedbackPanel() {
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
        <h2 className="text-lg">Feedback</h2>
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

/**
 * The configuration owner's view (docs/screens.md, section 8), headed with that role's
 * title, which is data. Panels down the side; a lane adds its panel with one line in
 * `CUO_PANELS`.
 */

import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Navigate, NavLink, useParams } from "react-router";

import { Notice } from "@/components/ui/marks";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { FeedbackPanel } from "@/pages/Feedback";
import { SuggestionsPanel } from "@/pages/Suggestions";

import { AssignmentRulesPanel } from "./assignment";
import { AssistantPanel } from "./assistant";
import { BrokersPanel } from "./brokers";
import { ClassTablesPanel } from "./class-tables";
import { ClearanceSettingsPanel } from "./clearance";
import { EndorsementRulesPanel } from "./endorsements";
import { AddedFieldsPanel } from "./fields";
import { GuidePanel } from "./guide";
import { LikelihoodPanel } from "./likelihood";
import { PlaybookPanel } from "./playbook";
import { ProfitabilityPanel } from "./profitability";
import { ReplayPanel } from "./replay";
import { RulesPanel } from "./rules";
import { ScoreSettingsPanel } from "./score";
import { SkillFilesPanel } from "./skills";
import { TargetsPanel } from "./targets";
import { TickSettingsPanel } from "./tick";

export interface CuoPanel {
  key: string;
  label: string;
  render: () => ReactNode;
  /** Shown only to people whose roles hold it, beyond reading the view. */
  permission?: string;
  /** Out of the menu, still reachable at its address. */
  unlisted?: boolean;
}

const CUO_PANELS: CuoPanel[] = [
  { key: "rules", label: "Appetite rules", render: () => <RulesPanel /> },
  { key: "guide", label: "Appetite guide", render: () => <GuidePanel /> },
  { key: "playbook", label: "Playbook", render: () => <PlaybookPanel /> },
  { key: "skills", label: "Skill files", render: () => <SkillFilesPanel /> },
  { key: "fields", label: "Added fields", render: () => <AddedFieldsPanel /> },
  { key: "score", label: "How the score is worked out", render: () => <ScoreSettingsPanel /> },
  // No score reads the profitability table for now (depth contract T19); the table stays loadable.
  { key: "profitability", label: "Profitability table", render: () => <ProfitabilityPanel />, unlisted: true },
  { key: "class-tables", label: "Class tables", render: () => <ClassTablesPanel /> },
  { key: "endorsements", label: "Endorsement rules", render: () => <EndorsementRulesPanel /> },
  { key: "targets", label: "Portfolio targets", render: () => <TargetsPanel /> },
  { key: "clearance", label: "Clearance settings", render: () => <ClearanceSettingsPanel /> },
  { key: "tick", label: "The tick's numbers", render: () => <TickSettingsPanel /> },
  { key: "assignment", label: "Assignment rules", render: () => <AssignmentRulesPanel /> },
  { key: "likelihood", label: "Likelihood to bind", render: () => <LikelihoodPanel /> },
  { key: "replays", label: "Replays", render: () => <ReplayPanel /> },
  { key: "assistant", label: "Design assistant", render: () => <AssistantPanel /> },
  { key: "feedback", label: "Feedback", render: () => <FeedbackPanel /> },
  { key: "suggestions", label: "Suggestions", render: () => <SuggestionsPanel />, permission: "suggestion:read" },
  { key: "brokers", label: "Brokers", render: () => <BrokersPanel />, permission: "broker:remove" },
];

function useConfigOverview() {
  return useQuery({ queryKey: ["config", "overview"], queryFn: api.configOverview });
}

/** The view's name in the main navigation: the owner role's title, then "view". */
export function CuoNavLabel() {
  const overview = useConfigOverview();
  return <>{overview.data ? `${overview.data.owner_title} view` : "Configuration view"}</>;
}

export function CuoPage() {
  const { panel } = useParams();
  const { user } = useAuth();
  const overview = useConfigOverview();
  const panels = CUO_PANELS.filter(
    (p) => !p.permission || user?.permissions.includes(p.permission),
  );
  const current = panels.find((p) => p.key === panel);
  if (!current) return <Navigate to={`/cuo/${panels[0]?.key ?? "rules"}`} replace />;
  const listed = panels.filter((p) => !p.unlisted);
  return (
    <div>
      <h1 className="type-page-title">
        {overview.data ? `${overview.data.owner_title} view` : "Configuration view"}
      </h1>
      {overview.isError && (
        <Notice kind="failed" role="alert" className="mt-2">
          Could not load the view: {overview.error.message}
        </Notice>
      )}
      <div className="mt-4 flex flex-col gap-6 md:flex-row">
        <nav aria-label="Panels" className="flex gap-1 md:w-48 md:shrink-0 md:flex-col md:gap-0.5">
          {listed.map((p) => (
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

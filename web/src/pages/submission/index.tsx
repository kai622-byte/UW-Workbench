import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router";

import { StageBadge } from "@/components/StageBadge";
import { Notice, Working } from "@/components/ui/marks";
import { api, type SubmissionDetail } from "@/lib/api";
import { formatDuration } from "@/lib/format";

import { useAssignment } from "./assignment";
import { DocumentsPanel, ExposuresPanel, LocationsPanel, LossesPanel } from "./intake";
import { BackLink, type Panel } from "./shared";
import { ActivityPanel, SummaryPanel } from "./submission";

/**
 * The submission page shows each stage's panels in this order. A lane adds its stage's
 * panel with one line here (and its import); the panel lives in the stage's own file.
 */
const PANELS: Panel[] = [
  SummaryPanel,
  DocumentsPanel,
  LocationsPanel,
  ExposuresPanel,
  LossesPanel,
  ActivityPanel,
];

export function SubmissionPage() {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  const submission = useQuery({ queryKey: ["submission", id], queryFn: () => api.submission(id) });
  // Every panel's own data loads at the same time as the submission, not after it.
  useQueries({ queries: PANELS.flatMap((panel) => panel.queries?.(id) ?? []) });

  // Every action answers with the updated submission; the queue and log are refreshed.
  function changed(updated?: SubmissionDetail) {
    if (updated) queryClient.setQueryData(["submission", id], updated);
    void queryClient.invalidateQueries({ queryKey: ["activity", id] });
    void queryClient.invalidateQueries({ queryKey: ["submissions"] });
  }
  const assignment = useAssignment(id, changed);

  if (submission.isPending) {
    return (
      <p className="text-muted-foreground">
        <Working>Loading…</Working>
      </p>
    );
  }
  if (submission.isError) {
    return (
      <div>
        <BackLink />
        <Notice kind="failed" role="alert" className="mt-4">
          {submission.error.message}
        </Notice>
      </div>
    );
  }

  const s = submission.data;
  // The API says what may be done next; the page never works it out from the stage.
  const can = (name: string) => s.allowed_actions.some((a) => a.name === name && a.allowed);
  const actionError = assignment.error;

  return (
    <div className="space-y-4">
      <BackLink />

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl tracking-tight">{s.insured.legal_name}</h1>
            <StageBadge stage={s.stage} label={s.stage_label} />
          </div>
          <p className="mt-1 text-muted-foreground">
            {s.reference} · in this stage for {formatDuration(s.stage_entered_at)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">{assignment.controls(s, can)}</div>
      </header>
      {actionError && (
        <Notice kind="failed" role="alert">
          {actionError.message}
        </Notice>
      )}

      {PANELS.map((PanelView, index) => (
        // The list never changes while the page is open, so its position is its key.
        <PanelView key={index} submission={s} can={can} onChanged={changed} />
      ))}
    </div>
  );
}

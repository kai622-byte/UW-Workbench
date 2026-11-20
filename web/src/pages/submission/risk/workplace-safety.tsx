/** The Workplace safety topic: the inspections an outside register lists, each one hidden or shown with a reason. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { FeedbackControl } from "@/components/ui/feedback";
import { Marked, Notice, Tag, Working } from "@/components/ui/marks";
import { Failed, Loading } from "@/components/ui/states";
import { api, type FindingWithFeedback, type WorkplaceSafety } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, plural } from "@/lib/format";
import { cn } from "@/lib/utils";

import type { PanelProps } from "../shared";
import { known, loadWorkplaceSafety, ReasonForm } from "./pieces";

// -- workplace safety ------------------------------------------------------------------------

function FindingItem({
  submissionId,
  finding,
  canHide,
  canGiveFeedback,
  onChanged,
}: {
  submissionId: string;
  finding: FindingWithFeedback;
  canHide: boolean;
  canGiveFeedback: boolean;
  onChanged: (next: WorkplaceSafety) => void;
}) {
  const [open, setOpen] = useState(false);
  const hide = useMutation({
    mutationFn: (reason: string) => api.hideFinding(submissionId, finding.id, !finding.hidden, reason),
    onSuccess: (next) => {
      setOpen(false);
      onChanged(next);
    },
  });
  const details = finding.details as { city?: string | null; state?: string | null };
  return (
    <li className={cn("space-y-1 border-t py-3 first:border-t-0", finding.hidden && "text-muted-foreground")}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="tabular-nums text-muted-foreground">{formatDate(finding.occurred_on)}</span>
        <span>{finding.summary}</span>
        {finding.hidden && <Tag>Hidden</Tag>}
      </div>
      <p className="text-xs text-faint">
        {finding.source_reference ?? "No reference"} · matched to {finding.matched_name ?? "no name"}
        {details.city ? `, ${details.city}` : ""}
        {details.state ? ` ${details.state}` : ""}
      </p>
      {!finding.matched_is_insured && !finding.hidden && (
        <Marked kind="waiting" className="text-xs text-muted-foreground">
          Matched to a similar name: check it is this insured
        </Marked>
      )}
      {finding.hidden && (
        <p className="text-xs">
          Hidden{finding.hidden_by ? ` by ${finding.hidden_by}` : ""}: {finding.hidden_reason}
        </p>
      )}
      <div className="flex flex-wrap items-start gap-3">
        {canGiveFeedback && (
          <FeedbackControl subjectType="finding" subjectId={finding.id} given={finding.my_feedback} />
        )}
        {canHide && !open && (
          <Button variant="ghost" size="sm" onClick={() => setOpen(true)}>
            {finding.hidden ? "Show again" : "Hide: not this insured"}
          </Button>
        )}
      </div>
      {open && (
        <ReasonForm
          label={finding.hidden ? "Why show it again" : "Why hide this finding"}
          confirm={finding.hidden ? "Show" : "Hide"}
          pending={hide.isPending}
          onSubmit={(reason) => hide.mutate(reason)}
          onCancel={() => setOpen(false)}
        />
      )}
      {hide.error && (
        <Notice kind="failed" role="alert">
          {hide.error.message}
        </Notice>
      )}
    </li>
  );
}

export function WorkplaceSafetyPanel({ submission: s, can }: PanelProps) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const safety = useQuery({
    queryKey: ["workplace-safety", s.id],
    queryFn: () => loadWorkplaceSafety(s.id),
  });
  const set = (next: WorkplaceSafety) => {
    known.set(`safety:${s.id}`, next.result !== null);
    queryClient.setQueryData(["workplace-safety", s.id], next);
    void queryClient.invalidateQueries({ queryKey: ["activity", s.id] });
  };
  const fetch = useMutation({ mutationFn: () => api.requestWorkplaceSafety(s.id), onSuccess: set });
  if (safety.isError) {
    return <Failed what="workplace safety" error={safety.error} />;
  }
  if (!safety.data) {
    return <Loading what="workplace safety" />;
  }
  const data = safety.data;
  const result = data.result;
  const shown = data.findings.filter((f) => !f.hidden);
  const hidden = data.findings.length - shown.length;
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
        <div className="space-y-1">
          <CardTitle>Workplace safety inspections</CardTitle>
          <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            {data.synthetic && <Tag>Synthetic</Tag>}
            {result ? (
              <span>
                Fetched {formatDateTime(result.requested_at)}
                {data.requested_by ? ` by ${data.requested_by}` : ""} from {result.connector}
                {data.fetches > 1 ? ` · asked ${data.fetches} times` : ""}
              </span>
            ) : (
              <span>Not looked up yet</span>
            )}
          </p>
        </div>
        {can("request_outside_data") && (
          <span className="inline-flex items-center gap-2">
            {fetch.isPending && <Working>Asking</Working>}
            <Button variant="outline" size="sm" onClick={() => fetch.mutate()} disabled={fetch.isPending}>
              {result ? "Refresh" : "Look up"}
            </Button>
          </span>
        )}
      </CardHeader>
      <CardContent className="space-y-3">
        {fetch.error && (
          <Notice kind="failed" role="alert">
            {fetch.error.message}
          </Notice>
        )}
        {data.synthetic && (
          <p className="text-xs text-faint">
            Synthetic: a stand-in for an outside register, answering from the invented world.
          </p>
        )}
        {!result ? (
          <p className="text-muted-foreground">Nothing has been fetched for this insured.</p>
        ) : result.status === "no_match" ? (
          <p className="text-muted-foreground">
            The register found no business matching {s.insured.legal_name}.
          </p>
        ) : result.status === "failed" ? (
          <Notice kind="failed">The source did not answer. Try again later.</Notice>
        ) : data.findings.length === 0 ? (
          <p className="text-muted-foreground">
            The register knows {s.insured.legal_name} and lists no inspection.
          </p>
        ) : (
          <>
            <p className="text-muted-foreground">
              {plural(shown.length, "inspection")}
              {hidden > 0 ? `, and ${hidden} hidden as not this insured` : ""}.
            </p>
            <ul>
              {data.findings.map((finding) => (
                <FindingItem
                  key={finding.id}
                  submissionId={s.id}
                  finding={finding}
                  canHide={can("hide_finding")}
                  canGiveFeedback={user?.permissions.includes("feedback:give") ?? false}
                  onChanged={set}
                />
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  );
}
WorkplaceSafetyPanel.queries = (id: string) => [
  { queryKey: ["workplace-safety", id], queryFn: () => loadWorkplaceSafety(id) },
];

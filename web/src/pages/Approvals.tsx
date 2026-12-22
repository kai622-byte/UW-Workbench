/**
 * What waits for approval (docs/screens.md, section 9). The approver
 * approves or returns each version with a comment; the person who submitted it sees
 * the list without the two buttons, since someone else must decide.
 */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { ApprovalDecision } from "./ApprovalDecision";
import { Notice, WaitingCount } from "@/components/ui/marks";
import { api, type VersionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { versionName } from "@/pages/cuo/rules";

function useWaiting() {
  return useQuery({
    queryKey: ["config", "approvals"],
    queryFn: api.waitingForApproval,
    refetchInterval: 60_000,
  });
}

/** "Approvals" in the main navigation, with how many versions wait. */
export function ApprovalsNavLabel() {
  const waiting = useWaiting();
  const count = waiting.data?.length ?? 0;
  return (
    <>
      Approvals
      {count > 0 && (
        <WaitingCount count={count} aria-label={`${count} waiting`} className="ml-2.5" />
      )}
    </>
  );
}

export function ApprovalsPage() {
  const waiting = useWaiting();
  const count = waiting.data?.length;
  const client = useQueryClient();
  // Keep attempts in their original positions even after a poll removes a row.
  const [held, hold] = useState(new Map<string, { version: VersionDetail; index: number }>());
  const rows = [...(waiting.data ?? [])];
  for (const { version, index } of held.values()) {
    if (!rows.some(v => v.id === version.id)) rows.splice(index, 0, version);
  }
  return (
    <div>
      <header className="flex items-baseline justify-between gap-4">
        <h1 className="type-page-title">Approvals</h1>
        <p className="text-muted-foreground">
          {count === undefined ? "Loading…" : `${count} waiting`}
        </p>
      </header>
      {waiting.isError && (
        <Notice kind="failed" role="alert" className="mt-3">
          Could not load what waits: {waiting.error.message}
        </Notice>
      )}
      {count === 0 && rows.length === 0 && <p className="mt-4 text-muted-foreground">Nothing waits for approval.</p>}
      <ul className="mt-4 max-w-4xl space-y-3">
        {rows.map((version, index) => (
          <li key={version.id} className="rounded-lg border p-4 animate-enter">
            <ApprovalDecision
              version={version}
              read={api.version}
              onStart={() => hold(previous => new Map(previous).set(version.id, { version, index }))}
              onSuccess={() => {
                hold(previous => {
                  const next = new Map(previous);
                  next.delete(version.id);
                  return next;
                });
                client.setQueryData<VersionDetail[]>(["config", "approvals"], list =>
                  list?.filter(item => item.id !== version.id));
              }}
            >
              {(shown, controls, recovering) =>
                <Waiting version={shown} recovering={recovering}>{controls}</Waiting>}
            </ApprovalDecision>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Waiting({ version, recovering, children }: {
  version: VersionDetail; recovering: boolean; children: React.ReactNode;
}) {
  const { user } = useAuth();
  const round = version.approvals.at(-1);
  const mine = round?.submitted_by.id === user?.id;
  if (recovering && version.status !== "submitted")
    return <div className="space-y-3"><p className="type-section-header">{versionName(version)}</p>{children}</div>;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p className="type-section-header">{versionName(version)}</p>
        {round && (
          <span className="text-muted-foreground">
            submitted by {round.submitted_by.name} {formatDate(round.submitted_at)}, round {round.round}
          </span>
        )}
        {(version.kind === "appetite_rules" ||
          version.kind === "endorsement_rules" ||
          version.kind === "playbook") && (
          <span className="text-muted-foreground">
            {version.rule_count} rules
            {version.rejected > 0 && `, ${version.rejected} rejected`}
            {version.sic_codes > 0 && ` · ${version.sic_codes} SIC codes`}
          </span>
        )}
        {version.kind === "appetite_rules" && (
          <Link to={`/cuo/rules?version=${version.id}`} className="link ml-auto">
            Open
          </Link>
        )}
        {version.kind === "playbook" && (
          <Link to={`/cuo/playbook?guide=${version.id}`} className="link ml-auto">
            Open
          </Link>
        )}
        {version.kind === "score_settings" && (
          <Link to="/cuo/score" className="link ml-auto">
            Open
          </Link>
        )}
        {version.kind === "skill_files" && (
          <Link to={`/cuo/skills?version=${version.id}`} className="link ml-auto">
            Open
          </Link>
        )}
        {version.kind === "bind_model" && (
          <Link to="/cuo/likelihood" className="link ml-auto">
            Open
          </Link>
        )}
      </div>
      {round?.submitter_note && <p>“{round.submitter_note}”</p>}
      {mine && <p className="text-faint">You submitted it, so someone else decides.</p>}
      {children}
    </div>
  );
}

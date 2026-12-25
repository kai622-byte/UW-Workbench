/**
 * What waits for approval (docs/screens.md, section 9). The approver
 * approves or returns each version with a comment; the person who submitted it sees
 * the list without the two buttons, since someone else must decide.
 */

import { useState } from "react";
import { Link } from "react-router";

import { ApprovalDecision } from "./ApprovalDecision";
import { useDecided } from "./approval-decided";
import { useWaiting } from "./approval-queue";
import { Notice, WaitingCount } from "@/components/ui/marks";
import { api, type VersionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { versionName } from "@/pages/cuo/rules";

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
  const { heading, notice, clear, done } = useDecided();
  const count = waiting.data?.length;
  // A disappearing row can still own the reader's focus and unsent comment.
  // Keep its component mounted in place until exit or our own confirmed decision.
  const [display, setDisplay] = useState({ source: waiting.data, rows: waiting.data ?? [] });
  const listed = new Set(waiting.data?.map(version => version.id));
  if (waiting.data && display.source !== waiting.data) {
    const rows = [...waiting.data];
    display.rows.forEach((version, index) => {
      if (!listed.has(version.id)) rows.splice(index, 0, version);
    });
    setDisplay({ source: waiting.data, rows });
  }
  return (
    <div>
      <header className="flex items-baseline justify-between gap-4">
        <h1 ref={heading} tabIndex={-1} className="type-page-title">Approvals</h1>
        <p className="text-muted-foreground">
          {count === undefined ? "Loading…" : `${count} waiting`}
        </p>
      </header>
      {notice}
      {waiting.isError && (
        <Notice kind="failed" role="alert" className="mt-3">
          Could not load what waits: {waiting.error.message}
        </Notice>
      )}
      {count === 0 && display.rows.length === 0 && <p className="mt-4 text-muted-foreground">Nothing waits for approval.</p>}
      <ul className="mt-4 max-w-4xl space-y-3">
        {display.rows.map(version => (
          <li key={version.id} className="rounded-lg border p-4 animate-enter">
            <ApprovalDecision
              version={version}
              read={api.version}
              missing={!!waiting.data && !listed.has(version.id)}
              onStart={clear}
              onSuccess={(result, focus) => {
                done(result, focus);
                setDisplay(previous => ({
                  ...previous, rows: previous.rows.filter(item => item.id !== version.id),
                }));
              }}
            >
              {(shown, controls, statusOnly) =>
                <Waiting version={shown} statusOnly={statusOnly}>{controls}</Waiting>}
            </ApprovalDecision>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Waiting({ version, statusOnly, children }: {
  version: VersionDetail; statusOnly: boolean; children: React.ReactNode;
}) {
  const { user } = useAuth();
  const round = version.approvals.at(-1);
  const mine = round?.submitted_by.id === user?.id;
  const href = {
    appetite_rules: `/cuo/rules?version=${version.id}`,
    playbook: `/cuo/playbook?guide=${version.id}`,
    score_settings: "/cuo/score",
    skill_files: `/cuo/skills?version=${version.id}`,
    bind_model: "/cuo/likelihood",
    endorsement_rules: null,
  }[version.kind];
  const open = href && <Link to={href} className="link ml-auto">Open</Link>;
  if (statusOnly) return (
    <div className="space-y-3">
      <p className="type-section-header">{versionName(version)}</p>
      {children}
      {version.status !== "submitted" && open}
    </div>
  );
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
        {open}
      </div>
      {round?.submitter_note && <p>“{round.submitter_note}”</p>}
      {mine && <p className="text-faint">You submitted it, so someone else decides.</p>}
      {children}
    </div>
  );
}

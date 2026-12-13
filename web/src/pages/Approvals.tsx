/**
 * What waits for approval (docs/screens.md, section 9). The approver
 * approves or returns each version with a comment; the person who submitted it sees
 * the list without the two buttons, since someone else must decide.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { Notice, WaitingCount } from "@/components/ui/marks";
import { api, type VersionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { versionName } from "@/pages/cuo/rules";
import { SettingsChange } from "@/pages/cuo/score";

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
  return (
    <div>
      <header className="flex items-baseline justify-between gap-4">
        <h1 className="type-page-title">Approvals</h1>
        <p className="text-muted-foreground" aria-live="polite">
          {count === undefined ? "Loading…" : `${count} waiting`}
        </p>
      </header>
      {waiting.isError && (
        <Notice kind="failed" role="alert" className="mt-3">
          Could not load what waits: {waiting.error.message}
        </Notice>
      )}
      {count === 0 && <p className="mt-4 text-muted-foreground">Nothing waits for approval.</p>}
      <ul className="mt-4 max-w-4xl space-y-3">
        {waiting.data?.map((version) => (
          <Waiting key={`${version.id}-${version.approvals.at(-1)?.round}`} version={version} />
        ))}
      </ul>
    </div>
  );
}

function Waiting({ version }: { version: VersionDetail }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");
  const round = version.approvals.at(-1);
  const mine = round?.submitted_by.id === user?.id;
  const canDecide = (user?.permissions.includes("config:approve") ?? false) && !mine;
  const decide = useMutation({
    mutationFn: (what: "approve" | "return") => {
      if (!round) throw new Error("The approval round is missing. Reload the page.");
      return what === "approve"
        ? api.approveVersion(version.id, round.round, comment)
        : api.returnVersion(version.id, round.round, comment);
    },
    onSuccess: () => {
      setComment("");
      void queryClient.invalidateQueries({ queryKey: ["config"] });
    },
  });
  return (
    <li className="space-y-3 rounded-lg border p-4 animate-enter">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p className="type-section-header">{versionName(version)}</p>
        {round && (
          <span className="text-muted-foreground">
            submitted by {round.submitted_by.name} {formatDate(round.submitted_at)}
            {round.round > 1 && `, round ${round.round}`}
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
      {version.kind === "score_settings" && <SettingsChange />}
      {round?.submitter_note && <p>“{round.submitter_note}”</p>}
      {mine && <p className="text-faint">You submitted it, so someone else decides.</p>}
      {canDecide && (
        <div className="flex flex-wrap items-start gap-2">
          <textarea
            aria-label="Comment"
            placeholder="Comment (needed to return it)"
            rows={2}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            className="min-h-9 flex-1 rounded-md border border-input bg-card px-3 py-2 text-sm outline-none placeholder:text-faint focus-visible:ring-2 focus-visible:ring-ring"
          />
          <Button
            variant="outline"
            disabled={decide.isPending || !comment.trim()}
            onClick={() => decide.mutate("return")}
          >
            Return
          </Button>
          <Button disabled={decide.isPending} onClick={() => decide.mutate("approve")}>
            Approve
          </Button>
        </div>
      )}
      {decide.error && (
        <Notice kind="failed" role="alert">
          {decide.error.message}
        </Notice>
      )}
    </li>
  );
}

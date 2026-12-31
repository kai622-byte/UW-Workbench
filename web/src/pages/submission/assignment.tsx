/** Claiming and assigning a submission: the controls in the page header. */

import { useAuth } from "@/lib/auth";
import { useChange } from "@/lib/use-change";
import { assignee, fullStop, pair } from "@/lib/what-changed";
import type { ReactNode } from "react";

import { Next } from "@/components/next";
import { Button } from "@/components/ui/button";
import { api, type SubmissionDetail } from "@/lib/api";

import { AssignControl } from "./submission";

/** Claiming and assigning: the controls in the page header, and what went wrong. */
export function useAssignment(
  id: string, owner: string | undefined, at: string, onChanged: (updated: SubmissionDetail) => void, onClaimed: () => void,
) {
  const { user } = useAuth();
  const target = (to: string | null) => to === "claim" ? user?.id : to;
  const assign = useChange(id, {
    send: (to: string | null) => to === "claim" ? api.claim(id) : api.assign(id, to),
    entry: /^submission\.(un)?assigned$/, read: (file) => file,
    matches: (event, to) => event.details.to_user_id === target(to),
    shows: (file, to) => (file.assigned_underwriter?.id ?? null) === target(to),
    done: (file, to) => { onChanged(file); if (to === "claim") onClaimed(); },
    saved: (file, to) => ({
      at, version: file.version, marks: { assigned: pair(owner ?? "nobody", assignee(file)) },
      did: to === "claim" ? [
        `This file is assigned to you now${owner ? ", no longer to " + owner + fullStop(owner) : "."} In the work queue it is now one of your open files.`,
      ] : [],
    }),
  });
  return {
    error: assign.error,
    claim: (sentence?: string) => (
      <Next on={!!sentence && !assign.isPending} reserve={!!sentence} still={assign.isError}
        bar={sentence ? { sentence, go: "Go to “Assign to me”" } : undefined}>
        {({ tag, thing }) => (
          <span className="inline-flex items-center gap-2">
            {tag}
            <Button variant="outline" onClick={() => assign.mutate("claim")} disabled={assign.isPending} {...thing}>
              Assign to me
            </Button>
          </span>
        )}
      </Next>
    ),
    controls: (s: SubmissionDetail, can: (action: string) => boolean): ReactNode => (
      <>
        {can("assign") && (
          <AssignControl
            current={s.assigned_underwriter?.id ?? ""}
            disabled={false}
            onChange={(value) => { if (!assign.isPending) assign.mutate(value || null); }}
          />
        )}
      </>
    ),
  };
}

/** Claiming and assigning a submission: the controls in the page header. */

import { useMutation } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { api, type SubmissionDetail } from "@/lib/api";

import { AssignControl } from "./submission";

/** Claiming and assigning: the controls in the page header, and what went wrong. */
export function useAssignment(id: string, onChanged: (updated?: SubmissionDetail) => void) {
  const claim = useMutation({ mutationFn: () => api.claim(id), onSuccess: onChanged });
  const assign = useMutation({
    mutationFn: (underwriterId: string | null) => api.assign(id, underwriterId),
    onSuccess: onChanged,
  });
  return {
    error: claim.error ?? assign.error,
    controls: (s: SubmissionDetail, can: (action: string) => boolean): ReactNode => (
      <>
        {can("claim") && (
          // The page's main action while the work is still ahead; once handed off, only
          // outcomes remain, so it steps back to an outline (Step 3b).
          <Button
            variant={s.stage === "ready_for_rating" ? "outline" : "default"}
            onClick={() => claim.mutate()}
            disabled={claim.isPending}
          >
            Assign to me
          </Button>
        )}
        {can("assign") && (
          <AssignControl
            current={s.assigned_underwriter?.id ?? ""}
            disabled={assign.isPending}
            onChange={(value) => assign.mutate(value || null)}
          />
        )}
      </>
    ),
  };
}

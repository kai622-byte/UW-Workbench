/** Claiming and assigning a submission: the controls in the page header. */

import { useMutation } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { Next } from "@/components/next";
import { Button } from "@/components/ui/button";
import { api, type SubmissionDetail } from "@/lib/api";

import { AssignControl } from "./submission";

/** Claiming and assigning: the controls in the page header, and what went wrong. */
export function useAssignment(id: string, onChanged: (updated?: SubmissionDetail) => void, onClaimed: () => void) {
  const claim = useMutation({ mutationFn: () => api.claim(id), onSuccess: (file) => { onChanged(file); onClaimed(); } });
  const assign = useMutation({
    mutationFn: (underwriterId: string | null) => api.assign(id, underwriterId),
    onSuccess: onChanged,
  });
  return {
    error: claim.error ?? assign.error,
    claim: (sentence?: string) => (
      <Next on={!!sentence && !claim.isPending} reserve={!!sentence} still={claim.isError}
        bar={sentence ? { sentence, go: "Go to “Assign to me”" } : undefined}>
        {({ tag, thing }) => (
          <span className="inline-flex items-center gap-2">
            {tag}
            <Button variant="outline" onClick={() => claim.mutate()} disabled={claim.isPending} {...thing}>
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
            disabled={assign.isPending}
            onChange={(value) => assign.mutate(value || null)}
          />
        )}
      </>
    ),
  };
}

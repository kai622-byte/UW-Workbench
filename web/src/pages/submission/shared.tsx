/** Pieces every stage's panels on the submission page use. */

import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";

import type { SubmissionDetail } from "@/lib/api";

/** What each panel on the submission page is given. */
export interface PanelProps {
  submission: SubmissionDetail;
  /** Whether the API allows the signed-in person this action now. */
  can: (action: string) => boolean;
  /** Call after an action, with the updated submission if it answered with one. */
  onChanged: (updated?: SubmissionDetail) => void;
}

export function Field({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-faint">{name}</dt>
      <dd className="mt-0.5">{children}</dd>
    </div>
  );
}

export const numeric = "text-right tabular-nums";

export function BackLink() {
  return (
    <Link
      to="/queue"
      className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
    >
      <ArrowLeft className="size-3.5" aria-hidden />
      Work queue
    </Link>
  );
}

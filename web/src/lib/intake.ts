import type { EmailListItem } from "@/lib/api";

/** Whether a person can still say what an email is: one the pipeline could not place, or
 * one it read as unrelated (that reading can be wrong, and nothing is dropped silently).
 * An email already tied to a submission is past that point. */
export function canCorrect(email: EmailListItem): boolean {
  return (
    ["needs_review", "failed", "unrelated"].includes(email.status) && email.submissions.length === 0
  );
}

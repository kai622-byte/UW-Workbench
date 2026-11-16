import { Tag } from "@/components/ui/marks";
import type { Stage } from "@/lib/api";

/** A stage is where a submission is, not a call to look: a plain tag, no colour. */
export function StageBadge({ label }: { stage: Stage; label: string }) {
  return <Tag>{label}</Tag>;
}

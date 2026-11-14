import { Badge } from "@/components/ui/badge";
import type { Stage } from "@/lib/api";

const ENDED = new Set<Stage>(["blocked", "declined", "lost", "withdrawn"]);

export function StageBadge({ stage, label }: { stage: Stage; label: string }) {
  const variant = ENDED.has(stage) ? "ended" : (stage as Exclude<Stage, "blocked" | "declined" | "lost" | "withdrawn">);
  return <Badge variant={variant}>{label}</Badge>;
}

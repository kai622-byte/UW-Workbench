import type { ReactNode } from "react";

import { Notice, Working } from "@/components/ui/marks";
import { cn } from "@/lib/utils";

/** A value that was not given: "unknown" in the faint shade, never blank and never zero. */
export function Unknown({ children = "unknown", className }: { children?: ReactNode; className?: string }) {
  return <span className={cn("text-faint", className)}>{children}</span>;
}

/** "Loading the findings…" while a query a panel needs is on its way. */
export function Loading({ what, className }: { what: string; className?: string }) {
  return (
    <p className={cn("text-muted-foreground", className)}>
      <Working>Loading {what}…</Working>
    </p>
  );
}

/** "Could not load the findings: …" when a query a panel needs failed. */
export function Failed({ what, error }: { what: string; error: Error }) {
  return (
    <Notice kind="failed" role="alert">
      Could not load {what}: {error.message}
    </Notice>
  );
}

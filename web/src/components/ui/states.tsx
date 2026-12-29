import type { ReactNode } from "react";

import { Notice, Working } from "@/components/ui/marks";
import { failureWords } from "@/lib/api";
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

export function Failed({ what, error, retry, verb = "load" }: {
  what?: string;
  error: Error;
  retry?: () => void;
  verb?: "load" | "find out" | "check";
}) {
  return (
    <Notice kind="failed" role="alert">
      {retry ? (
        <>
          {what && `Could not ${verb} ${what}. `}{failureWords(error)}{" "}
          <button type="button" className="link" onClick={retry}>Try again</button>
        </>
      ) : `Could not load ${what}: ${error.message}`}
    </Notice>
  );
}

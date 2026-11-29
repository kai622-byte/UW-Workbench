import type { ReactNode } from "react";

import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Text a model wrote for a person to read (AGENTS.md, Web). The words "Written by AI",
 * the model and when stand above it, so it is never mistaken for a value a document or
 * a person gave. The text inside cites its sources; this only labels it.
 */
export function WrittenByAI({
  model,
  writtenAt,
  children,
  className,
  labelClassName,
}: {
  model: string;
  writtenAt: string;
  children: ReactNode;
  className?: string;
  labelClassName?: string;
}) {
  return (
    <section className={cn("space-y-2", className)} aria-label="Written by AI">
      <p className={cn("text-xs text-faint", labelClassName)}>
        Written by AI · {model} · {formatDateTime(writtenAt)}
      </p>
      <div>{children}</div>
    </section>
  );
}

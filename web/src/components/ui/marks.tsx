import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/utils";

/*
 * The only place the four mark colours are drawn (src/design-rules.test.ts checks it).
 * Colour means "look here". It appears only on a small icon, each kind with its own
 * shape, and always with words beside it, so colour is never the only signal:
 *
 *   waiting   ochre filled dot          waits on the reader
 *   progress  ultramarine ring          in progress
 *   held      burnt sienna diamond      held: cannot go on until something changes
 *   failed    vermilion triangle        failed
 *   done      dark tick, no colour      good news stays grey
 */
export type MarkKind = "waiting" | "progress" | "held" | "failed" | "done";

export const MARK_KINDS: readonly MarkKind[] = ["waiting", "progress", "held", "failed", "done"];

/** What each mark means, for a key or a tooltip. */
export const MARK_MEANING: Record<MarkKind, string> = {
  waiting: "Waits on you",
  progress: "In progress",
  held: "Held",
  failed: "Failed",
  done: "Done",
};

export function MarkIcon({ kind, className }: { kind: MarkKind; className?: string }) {
  return (
    <svg
      aria-hidden
      data-mark={kind}
      viewBox="0 0 12 12"
      className={cn("inline-block size-3 shrink-0", className)}
    >
      {kind === "waiting" && <circle cx="6" cy="6" r="4" className="fill-mark-ochre" />}
      {kind === "progress" && (
        <circle
          cx="6"
          cy="6"
          r="3.6"
          fill="none"
          strokeWidth="1.8"
          className="stroke-mark-ultramarine"
        />
      )}
      {kind === "held" && (
        <polygon points="6,1.2 10.8,6 6,10.8 1.2,6" className="fill-mark-sienna" />
      )}
      {kind === "failed" && (
        <polygon points="6,1 11.2,10.6 0.8,10.6" className="fill-mark-vermilion" />
      )}
      {kind === "done" && (
        <path
          d="M2.2 6.4 4.9 9 9.8 3.2"
          fill="none"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="stroke-foreground"
        />
      )}
    </svg>
  );
}

/** Words with a mark in front. With no kind, just the words. */
export function Marked({
  kind,
  children,
  className,
  ...props
}: { kind?: MarkKind | null; children: ReactNode } & ComponentProps<"span">) {
  return (
    <span className={cn("inline-flex items-start gap-1.5", className)} {...props}>
      {kind && <MarkIcon kind={kind} className="mt-[0.3em]" />}
      <span className="min-w-0">{children}</span>
    </span>
  );
}

/** A short label with a thin border: a stage, a line, a document type, a status. */
export function Tag({
  kind,
  children,
  className,
  ...props
}: { kind?: MarkKind | null; children: ReactNode } & ComponentProps<"span">) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm border px-1.5 py-0.5 text-xs whitespace-nowrap text-muted-foreground",
        className,
      )}
      {...props}
    >
      {kind && <MarkIcon kind={kind} className="size-2.5" />}
      {children}
    </span>
  );
}

/** A line of text that needs noticing: an error, a hold, something waiting. */
export function Notice({
  kind,
  children,
  className,
  ...props
}: { kind: MarkKind; children: ReactNode } & ComponentProps<"p">) {
  return (
    <p className={cn("flex items-start gap-2 animate-enter", className)} {...props}>
      <MarkIcon kind={kind} className="mt-[0.3em]" />
      <span className="min-w-0">{children}</span>
    </p>
  );
}

/** A list of things that need noticing, each with its own mark. */
export function NoticeList({
  items,
  className,
  ...props
}: { items: { kind: MarkKind; text: ReactNode }[] } & ComponentProps<"ul">) {
  return (
    <ul className={cn("space-y-1", className)} {...props}>
      {items.map((item, index) => (
        <li key={index} className="flex items-start gap-2">
          <MarkIcon kind={item.kind} className="mt-[0.3em]" />
          <span className="min-w-0">{item.text}</span>
        </li>
      ))}
    </ul>
  );
}

/** Work in progress: three ultramarine dots rising in turn, beside the words. */
export function Working({ children, className }: { children?: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <span aria-hidden className="inline-flex items-center gap-[3px]">
        {[0, 150, 300].map((delay) => (
          <span
            key={delay}
            data-mark="progress"
            className="size-1 rounded-full bg-mark-ultramarine animate-rise"
            style={{ animationDelay: `${delay}ms` }}
          />
        ))}
      </span>
      {children}
    </span>
  );
}

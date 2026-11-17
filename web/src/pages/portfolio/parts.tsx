/** Pieces the portfolio's views share: a count that opens the queue, bars, rates. */

import type { ReactNode } from "react";
import { Link } from "react-router";

import { Tag } from "@/components/ui/marks";
import type { PortfolioQuery, QueueParams } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { percent, queueLink } from "./filters";

/** A count, as a link to the work queue showing the submissions behind it. */
export function CountLink({
  bar,
  queue,
  count,
  label,
  className,
}: {
  bar: PortfolioQuery;
  queue: QueueParams;
  count: number;
  /** What the count is, for a screen reader ("Bound policies in Texas"). */
  label: string;
  className?: string;
}) {
  // Nothing to open. (Under a bar filter that excludes the row, the row's own filter
  // could otherwise open submissions the bar left out.)
  if (count === 0) return <span className={cn("tabular-nums text-faint", className)}>0</span>;
  return (
    <Link
      to={queueLink(bar, queue)}
      className={cn("link tabular-nums", className)}
      aria-label={`${formatNumber(count)} ${label}: open in the work queue`}
    >
      {formatNumber(count)}
    </Link>
  );
}

/** A rate, or why there is none. */
export function Rate({ value, none = "no quotes" }: { value: string | null; none?: string }) {
  if (value === null) return <span className="text-faint">{none}</span>;
  return <span className="tabular-nums">{percent(value)}</span>;
}

/** A horizontal bar for `value` out of `max`; a target, when given, is a hairline mark. */
export function Bar({
  value,
  max,
  target,
  className,
}: {
  value: number;
  max: number;
  target?: number | null;
  className?: string;
}) {
  const share = max > 0 ? Math.min(1, value / max) : 0;
  const targetAt = target !== null && target !== undefined && max > 0 ? Math.min(1, target / max) : null;
  return (
    <div aria-hidden className={cn("relative h-2 w-full rounded-sm bg-muted", className)}>
      <div
        className="h-2 rounded-sm bg-muted-foreground"
        style={{ width: `${(share * 100).toFixed(1)}%` }}
      />
      {targetAt !== null && (
        <div
          className="absolute -top-1 h-4 w-px bg-foreground"
          style={{ left: `${(targetAt * 100).toFixed(1)}%` }}
        />
      )}
    </div>
  );
}

/** Says when figures rest on the synthetic closed history (AGENTS.md, Synthetic data). */
export function SyntheticNote({ count, total }: { count: number; total?: number }) {
  if (!count) return null;
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
      <Tag>Synthetic history</Tag>
      {total !== undefined && count === total
        ? "Every submission here is from the synthetic closed history, standing in for an outcome import."
        : `${formatNumber(count)} of these submissions are from the synthetic closed history, standing in for an outcome import.`}
    </p>
  );
}

export function Section({
  title,
  children,
  aside,
}: {
  title: string;
  children: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <section aria-label={title} className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

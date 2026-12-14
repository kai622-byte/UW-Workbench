/** Pieces the portfolio's views share: a count that opens the queue, bars, rates. */

import type { ReactNode } from "react";
import { Link } from "react-router";

import { MeterBar } from "@/components/ui/chart";
import { Tag } from "@/components/ui/marks";
import type { Indications, PortfolioQuery, QueueParams, Ratio } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { percent, useQueueLink } from "./filters";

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
  const linkToQueue = useQueueLink(bar);
  // Nothing to open. (Under a bar filter that excludes the row, the row's own filter
  // could otherwise open submissions the bar left out.)
  if (count === 0) return <span className={cn("tabular-nums text-faint", className)}>0</span>;
  return (
    <Link
      to={linkToQueue(queue)}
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

/**
 * A ratio in words with what it rests on: "23% (31 of 140)", or why there is none. With
 * `opens`, its two counts open their submissions in the queue.
 */
export function RatioWords({
  ratio,
  none,
  opens,
}: {
  ratio: Ratio;
  none: string;
  opens?: { bar: PortfolioQuery; part: QueueParams; whole: QueueParams; label: string };
}) {
  if (ratio.value === null) return <span className="text-faint">{none}</span>;
  const count = (n: number, queue: QueueParams | undefined, what: string) =>
    opens && queue ? <CountLink bar={opens.bar} queue={queue} count={n} label={`${opens.label}, ${what}`} className="text-xs" /> : formatNumber(n);
  return (
    <span className="whitespace-nowrap tabular-nums">
      {percent(ratio.value)}
      <span className="ml-1 text-xs text-faint">
        ({count(ratio.part, opens?.part, "the part")} of {count(ratio.whole, opens?.whole, "the whole")})
      </span>
    </span>
  );
}

/** "Quoted per indication": every quote for each indication, with both counts. */
export function PerIndication({
  bar,
  indications,
  label,
}: {
  bar: PortfolioQuery;
  indications: Indications;
  label: string;
}) {
  const ratio = indications.quoted_per_indication;
  if (ratio.value === null) return <span className="text-faint">no indications</span>;
  return (
    <span className="whitespace-nowrap tabular-nums">
      {Number(ratio.value).toFixed(2)}
      <span className="ml-1 text-xs text-faint">
        (
        <CountLink bar={bar} queue={indications.quoted.queue} count={ratio.part} label={`${label}, the quotes`} className="text-xs" /> for{" "}
        <CountLink bar={bar} queue={indications.indicated.queue} count={ratio.whole} label={`${label}, the indications`} className="text-xs" />)
      </span>
    </span>
  );
}

/** An inline bar in a table (the shared chart's), coloured by `slot`. */
export const Bar = MeterBar;

/** Says when figures rest on the synthetic closed history (AGENTS.md, Synthetic data). */
export function SyntheticNote({ count, total }: { count: number; total?: number }) {
  if (!count) return null;
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
      <Tag>Synthetic history</Tag>
      {total !== undefined && count === total
        ? count === 1 ? "This submission is synthetic." : `All ${formatNumber(count)} submissions are synthetic.`
        : `Includes ${formatNumber(count)} synthetic historical ${count === 1 ? "submission" : "submissions"}.`}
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
  // A card: the header row (title, and anything aside on the right), then its body.
  return (
    <section aria-label={title} className="overflow-hidden rounded-lg border bg-card">
      <div className="flex flex-wrap items-baseline justify-between gap-2 px-4 py-3.5">
        <h2 className="type-section-header">{title}</h2>
        {aside}
      </div>
      <div className="space-y-3 px-4 pb-4">{children}</div>
    </section>
  );
}

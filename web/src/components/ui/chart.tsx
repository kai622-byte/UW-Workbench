/**
 * The shared charts: the only place the chart colours appear (src/index.css; the design
 * rules check it). Colour here tells categories apart, after Le Corbusier's Polychromie
 * architecturale; it never means "look here", which stays with the marks.
 *
 * - `BarChart`: a ranked horizontal bar chart, one bar per row, each a link to what it
 *   counts, with the value at the tip and its details on hover or focus.
 * - `ShareBar`: one whole split into a few parts (at most five), its shares printed
 *   inside the parts that have room.
 * - `MeterBar`: an inline bar in a table, with an optional target hairline.
 * - `Legend`: the swatch and name of each colour in use. Identity is never colour alone.
 *
 * Slots are assigned in a fixed order and never cycled: a sixth category takes the
 * neutral fill. "Unknown" is always neutral.
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router";

import { cn } from "@/lib/utils";

export type ChartSlot = 1 | 2 | 3 | 4 | 5;
const FILL: Record<ChartSlot, string> = {
  1: "bg-chart-1",
  2: "bg-chart-2",
  3: "bg-chart-3",
  4: "bg-chart-4",
  5: "bg-chart-5",
};
// Unknown, or a category past the fifth: a grey that still reads at 3:1.
const NEUTRAL = "bg-faint";

function fill(slot: ChartSlot | null | undefined): string {
  return slot ? FILL[slot] : NEUTRAL;
}

/** The slot for the `index`th of a fixed list of categories (-1: not in it). */
export function slotOf(index: number): ChartSlot | null {
  return index >= 0 && index < 5 ? ((index + 1) as ChartSlot) : null;
}

/** A small square of a category's colour, beside its name in a table. */
export function Swatch({ slot, className }: { slot: ChartSlot | null; className?: string }) {
  return <span aria-hidden className={cn("inline-block size-2.5 shrink-0 rounded-[2px]", fill(slot), className)} />;
}

export function Legend({
  items,
  className,
}: {
  items: { label: string; slot: ChartSlot | null }[];
  className?: string;
}) {
  return (
    <ul className={cn("flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground", className)}>
      {items.map((item) => (
        <li key={item.label} className="inline-flex items-center gap-1.5">
          <span aria-hidden className={cn("inline-block size-2.5 rounded-[2px]", fill(item.slot))} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}

export interface BarDatum {
  key: string;
  label: string;
  value: number;
  /** The value as shown at the tip ("$183M", "1,204"). */
  display: string;
  slot: ChartSlot | null;
  /** What opens when the bar is followed. */
  href?: string;
  /** More for the hover card ("13 submissions · 2 lack it"). */
  detail?: string;
  /** The row is unknown: its label is shown faint. */
  unknown?: boolean;
}

export function BarChart({
  label,
  data,
  legend,
}: {
  /** What the chart shows, for a screen reader. */
  label: string;
  data: BarDatum[];
  legend?: { label: string; slot: ChartSlot | null }[];
}) {
  const [active, setActive] = useState<string | null>(null);
  const max = Math.max(0, ...data.map((d) => d.value));
  return (
    <figure aria-label={label} className="space-y-2">
      {legend && legend.length > 1 && <Legend items={legend} />}
      <ul className="space-y-0.5">
        {data.map((d) => {
          const share = max > 0 ? d.value / max : 0;
          const card = active === d.key;
          const body: ReactNode = (
            <>
              <span
                className={cn("w-40 shrink-0 truncate text-xs", d.unknown ? "text-faint" : "text-muted-foreground")}
                title={d.label}
              >
                {d.label}
              </span>
              <span className="relative flex h-5 min-w-0 flex-1 items-center">
                <span
                  aria-hidden
                  className={cn(
                    "h-3.5 rounded-r-[4px] transition-opacity",
                    fill(d.slot),
                    active && !card && "opacity-60",
                  )}
                  style={{ width: `${(share * 100).toFixed(2)}%`, minWidth: d.value > 0 ? 2 : 0 }}
                />
                <span className="ml-1.5 shrink-0 text-xs text-foreground tabular-nums">{d.display}</span>
                {card && d.detail && (
                  <span
                    role="tooltip"
                    className="pointer-events-none absolute top-full left-0 z-10 mt-1 rounded-md border bg-card px-2 py-1 text-xs whitespace-nowrap animate-enter"
                  >
                    <span className="text-foreground">{d.display}</span>{" "}
                    <span className="text-muted-foreground">
                      {d.label} · {d.detail}
                    </span>
                  </span>
                )}
              </span>
            </>
          );
          const events = {
            onMouseEnter: () => setActive(d.key),
            onMouseLeave: () => setActive(null),
            onFocus: () => setActive(d.key),
            onBlur: () => setActive(null),
          };
          return (
            <li key={d.key}>
              {d.href && d.value > 0 ? (
                <Link
                  to={d.href}
                  {...events}
                  aria-label={`${d.label}: ${d.display}${d.detail ? `, ${d.detail}` : ""}. Open in the work queue`}
                  className="flex items-center gap-2 rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {body}
                </Link>
              ) : (
                <div {...events} className="flex items-center gap-2">
                  {body}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </figure>
  );
}

export function ShareBar({
  label,
  parts,
}: {
  label: string;
  parts: { label: string; value: number; slot: ChartSlot | null }[];
}) {
  const total = parts.reduce((sum, p) => sum + p.value, 0);
  if (total <= 0) return null;
  const shown = parts.filter((p) => p.value > 0);
  const words = shown.map((p) => `${p.label} ${Math.round((p.value / total) * 100)}%`).join(", ");
  return (
    <figure aria-label={`${label}: ${words}`} className="space-y-2">
      <div className="flex h-7 w-full gap-0.5" role="img" aria-label={words}>
        {shown.map((p) => {
          const share = p.value / total;
          return (
            <div
              key={p.label}
              title={`${p.label}: ${Math.round(share * 100)}%`}
              className={cn("flex items-center overflow-hidden rounded-[4px] px-1.5", fill(p.slot))}
              style={{ width: `${(share * 100).toFixed(2)}%` }}
            >
              {share >= 0.08 && (
                <span className="text-xs text-primary-foreground tabular-nums">{Math.round(share * 100)}%</span>
              )}
            </div>
          );
        })}
      </div>
      <Legend items={shown.map((p) => ({ label: p.label, slot: p.slot }))} />
    </figure>
  );
}

/** An inline bar for `value` out of `max`; a target, when given, is a hairline. */
export function MeterBar({
  value,
  max,
  target,
  slot = 1,
  className,
}: {
  value: number;
  max: number;
  target?: number | null;
  slot?: ChartSlot | null;
  className?: string;
}) {
  const share = max > 0 ? Math.min(1, value / max) : 0;
  const targetAt = target !== null && target !== undefined && max > 0 ? Math.min(1, target / max) : null;
  return (
    <div aria-hidden className={cn("relative h-2 w-full rounded-sm bg-muted", className)}>
      <div className={cn("h-2 rounded-r-[4px]", fill(slot))} style={{ width: `${(share * 100).toFixed(1)}%` }} />
      {targetAt !== null && (
        <div className="absolute -top-1 h-4 w-px bg-foreground" style={{ left: `${(targetAt * 100).toFixed(1)}%` }} />
      )}
    </div>
  );
}

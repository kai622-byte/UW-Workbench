/**
 * The shared charts: the only place the chart colours appear (src/index.css; the design
 * rules check it). Colour here tells categories apart; it never means "look here", which
 * stays with the exception signals in the marks.
 *
 * - `BarChart`: a ranked horizontal bar chart, one bar per row, each a link to what it
 *   counts, with the value at the tip and its details on hover or focus.
 * - `ShareBar`: one whole split into a few parts, the share of each beside its name.
 * - `MeterBar`: an inline bar in a table, with an optional target line.
 * - `Legend`: the swatch and name of each colour in use. Identity is never colour alone.
 * - `MAP_INK`: the inks the shared map (`map.tsx`) draws with, so its colours too come
 *   from here alone.
 *
 * Four categorical slots, assigned in a fixed order and never cycled (the owner's
 * tokens, 20 November 2026): a fifth category and beyond fold into "Other", and
 * "unknown" is drawn in the same neutral (--chart-other), always with the word beside
 * it. Text in charts uses the text inks, never a series colour.
 */

import { useEffect, useState, type FocusEvent, type MouseEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router";

import { cn } from "@/lib/utils";

export type ChartSlot = 1 | 2 | 3 | 4;
const FILL: Record<ChartSlot, string> = {
  1: "bg-chart-series-1",
  2: "bg-chart-series-2",
  3: "bg-chart-series-3",
  4: "bg-chart-series-4",
};
// Unknown, or a category past the fourth ("Other").
const OTHER = "bg-chart-other";

function fill(slot: ChartSlot | null | undefined): string {
  return slot ? FILL[slot] : OTHER;
}

/**
 * What the map draws with (`components/ui/map.tsx`): county lines in the grid ink, state
 * lines in the axis ink, places in the first series and their labels in the label ink.
 */
export const MAP_INK = {
  county: "stroke-chart-grid",
  state: "stroke-chart-axis",
  place: "fill-chart-series-1",
  label: "fill-chart-label",
} as const;

/** The slot for the `index`th of a fixed list of categories (-1: not in it; past the fourth: Other). */
export function slotOf(index: number): ChartSlot | null {
  return index >= 0 && index < 4 ? ((index + 1) as ChartSlot) : null;
}

/** The name a category goes by in a chart: past the fourth, "Other". */
export const OTHER_LABEL = "Other";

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
      {foldOther(items).map((item) => (
        <li key={item.label} className="inline-flex items-center gap-1.5">
          <span aria-hidden className={cn("inline-block size-2.5 rounded-[2px]", fill(item.slot))} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}

/**
 * Categories past the fourth share the neutral: in a legend they are one entry, "Other"
 * with their names, so a neutral swatch is never left to name two things. "Unknown" keeps
 * its own entry.
 */
function foldOther<T extends { label: string; slot: ChartSlot | null }>(items: T[]): { label: string; slot: ChartSlot | null }[] {
  const others = items.filter((item) => item.slot === null && !item.label.toLowerCase().startsWith("unknown"));
  if (others.length < 1) return items;
  const rest = items.filter((item) => !others.includes(item));
  const named = `${OTHER_LABEL}: ${others.map((item) => item.label).join(", ")}`;
  const at = items.indexOf(others[0]!);
  const before = rest.filter((item) => items.indexOf(item) < at);
  const after = rest.filter((item) => items.indexOf(item) > at);
  return [...before, { label: named, slot: null }, ...after];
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

/** The widest a bar's hover card grows; it is kept this far from the window's right edge. */
const CARD_WIDTH = 320;
const EDGE = 8;

/** Under the track, inside the window (the scrollbar left out). */
function cardPlace(track: Element): { top: number; left: number } {
  const box = track.getBoundingClientRect();
  const room = document.documentElement.clientWidth - CARD_WIDTH - EDGE;
  return { top: box.bottom + 4, left: Math.max(EDGE, Math.min(box.left, room)) };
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
  // The bar hovered or focused, and its track: the hover card goes under the track,
  // drawn over the page (a portal), so a card that clips its corners (overflow hidden)
  // does not cut it off.
  const [active, setActive] = useState<{ key: string; track: Element } | null>(null);
  const [at, setAt] = useState<{ top: number; left: number } | null>(null);
  const max = Math.max(0, ...data.map((d) => d.value));
  const shown = active ? data.find((d) => d.key === active.key) : undefined;
  // The card is fixed to the window: it follows its bar when the page scrolls (focus
  // scrolls a bar into view) or the window changes size.
  useEffect(() => {
    if (!active) return;
    const place = () => setAt(cardPlace(active.track));
    window.addEventListener("scroll", place, { capture: true, passive: true });
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, { capture: true });
      window.removeEventListener("resize", place);
    };
  }, [active]);
  return (
    <figure aria-label={label} className="space-y-2">
      {legend && legend.length > 1 && <Legend items={legend} />}
      <ul className="space-y-0.5">
        {data.map((d) => {
          const share = max > 0 ? d.value / max : 0;
          const card = active?.key === d.key;
          const body: ReactNode = (
            <>
              <span
                className={cn("w-40 shrink-0 truncate text-xs", d.unknown ? "text-faint" : "text-muted-foreground")}
                title={d.label}
              >
                {d.label}
              </span>
              <span className="flex h-5 min-w-0 flex-1 items-center">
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
              </span>
            </>
          );
          const open = (event: MouseEvent<HTMLElement> | FocusEvent<HTMLElement>) => {
            // The bar's track is the row's last element, after the label.
            const track = event.currentTarget.lastElementChild;
            if (!track) return;
            setActive({ key: d.key, track });
            setAt(cardPlace(track));
          };
          const events = {
            onMouseEnter: open,
            onMouseLeave: () => setActive(null),
            onFocus: open,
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
      {shown?.detail &&
        at &&
        createPortal(
          <span
            role="tooltip"
            style={{ top: at.top, left: at.left, maxWidth: CARD_WIDTH }}
            className="pointer-events-none fixed z-50 rounded-md border bg-card px-2 py-1 text-xs animate-enter"
          >
            <span className="text-foreground">{shown.display}</span>{" "}
            <span className="text-muted-foreground">
              {shown.label} · {shown.detail}
            </span>
          </span>,
          document.body,
        )}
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
  const pct = (value: number) => `${Math.round((value / total) * 100)}%`;
  const words = shown.map((p) => `${p.label} ${pct(p.value)}`).join(", ");
  return (
    <figure aria-label={`${label}: ${words}`} className="space-y-2">
      <div className="flex h-7 w-full gap-0.5" role="img" aria-label={words}>
        {shown.map((p) => (
          <div
            key={p.label}
            title={`${p.label}: ${pct(p.value)}`}
            className={cn("rounded-[4px]", fill(p.slot))}
            style={{ width: `${((p.value / total) * 100).toFixed(2)}%` }}
          />
        ))}
      </div>
      {/* The shares beside the names, in the text inks: never text on a series colour. */}
      <Legend items={shown.map((p) => ({ label: `${p.label} ${pct(p.value)}`, slot: p.slot }))} />
    </figure>
  );
}

/** An inline bar for `value` out of `max`; a target, when given, is the threshold line. */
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
    <div aria-hidden className={cn("relative h-2 w-full rounded-sm bg-chart-grid", className)}>
      <div className={cn("h-2 rounded-r-[4px]", fill(slot))} style={{ width: `${(share * 100).toFixed(1)}%` }} />
      {targetAt !== null && (
        <div className="absolute -top-1 h-4 border-l-[1.5px] border-dashed border-chart-threshold" style={{ left: `${(targetAt * 100).toFixed(1)}%` }} />
      )}
    </div>
  );
}

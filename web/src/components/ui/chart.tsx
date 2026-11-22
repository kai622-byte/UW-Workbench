/**
 * The shared charts: the only place the chart colours appear (src/index.css; the design
 * rules check it). Colour here tells categories apart; it never means "look here", which
 * stays with the exception signals in the marks.
 *
 * - `BarChart`: a ranked horizontal bar chart, one bar per row, each a link to what it
 *   counts, with the value at the tip and its details on hover or focus.
 * - `ShareBar`: one whole split into a few parts, the share of each beside its name.
 * - `MeterBar`: an inline bar in a table, with an optional target line and an optional
 *   "expected by today" tick (`m5g-portfolio`).
 * - `LineChart`: one series over time, each point a link to what it counts; a period with
 *   nothing to show is a gap, never a zero (`m5g-portfolio`).
 * - `SpreadBar`: a median with the middle half around it, on a shared scale
 *   (`m5g-portfolio`).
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
const OTHER_LABEL = "Other";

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

/**
 * An inline bar for `value` out of `max`; a target, when given, is the threshold line
 * (dashed), and `expected`, the share of it due by today, a short solid tick in the axis
 * ink.
 */
export function MeterBar({
  value,
  max,
  target,
  expected,
  slot = 1,
  className,
}: {
  value: number;
  max: number;
  target?: number | null;
  expected?: number | null;
  slot?: ChartSlot | null;
  className?: string;
}) {
  const share = max > 0 ? Math.min(1, value / max) : 0;
  const targetAt = target !== null && target !== undefined && max > 0 ? Math.min(1, target / max) : null;
  const expectedAt =
    expected !== null && expected !== undefined && max > 0 ? Math.min(1, expected / max) : null;
  return (
    <div aria-hidden className={cn("relative h-2 w-full rounded-sm bg-chart-grid", className)}>
      <div className={cn("h-2 rounded-r-[4px]", fill(slot))} style={{ width: `${(share * 100).toFixed(1)}%` }} />
      {targetAt !== null && (
        <div className="absolute -top-1 h-4 border-l-[1.5px] border-dashed border-chart-threshold" style={{ left: `${(targetAt * 100).toFixed(1)}%` }} />
      )}
      {expectedAt !== null && (
        <div className="absolute -top-0.5 h-3 w-[3px] -translate-x-1/2 rounded-full bg-chart-axis" style={{ left: `${(expectedAt * 100).toFixed(1)}%` }} />
      )}
    </div>
  );
}

export interface LinePoint {
  key: string;
  /** The period, under the axis ("Nov 2026"). */
  label: string;
  /** null: nothing to show for the period (no denominator), drawn as a gap. */
  value: number | null;
  /** The value in words ("23%", "1,204"). */
  display: string;
  /** What opens when the point is followed. */
  href?: string;
  /** More for the hover text and screen readers ("31 of 140 submissions"). */
  detail?: string;
}

// Drawn near the size it is shown at (a card of about 420 to 700 pixels), so its words
// keep their size.
const LINE_W = 520;
const LINE_H = 200;
const PAD_L = 44;
const PAD_R = 16;
const PAD_T = 12;
const PAD_B = 28;

/**
 * One series over time: a line in the first series colour through points that each open
 * what they count. A point with no value breaks the line and is marked on the axis, so a
 * period with nothing to divide by is never read as zero. The grid has three lines; the
 * axis labels are in the label ink.
 */
export function LineChart({
  label,
  points,
  max,
  format,
  slot = 1,
}: {
  label: string;
  points: LinePoint[];
  /** The top of the scale (1 for a share); the largest value when not given. */
  max?: number;
  /** How a grid value is written ("50%"). */
  format: (value: number) => string;
  slot?: ChartSlot;
}) {
  const top = max ?? Math.max(1, ...points.map((p) => p.value ?? 0));
  const width = LINE_W - PAD_L - PAD_R;
  const height = LINE_H - PAD_T - PAD_B;
  const step = points.length > 1 ? width / (points.length - 1) : 0;
  const x = (i: number) => PAD_L + (points.length > 1 ? i * step : width / 2);
  const y = (v: number) => PAD_T + height - (top > 0 ? (v / top) * height : 0);
  // The line, broken at every point without a value.
  const runs: string[] = [];
  let run: string[] = [];
  points.forEach((p, i) => {
    if (p.value === null) {
      if (run.length) runs.push(run.join(" "));
      run = [];
    } else run.push(`${run.length ? "L" : "M"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`);
  });
  if (run.length) runs.push(run.join(" "));
  // Label every point when few, else about eight along the axis.
  const every = Math.max(1, Math.ceil(points.length / 6));
  const stroke = { 1: "stroke-chart-series-1", 2: "stroke-chart-series-2", 3: "stroke-chart-series-3", 4: "stroke-chart-series-4" }[slot];
  const dot = { 1: "fill-chart-series-1", 2: "fill-chart-series-2", 3: "fill-chart-series-3", 4: "fill-chart-series-4" }[slot];
  return (
    <figure aria-label={label} className="space-y-1">
      <svg viewBox={`0 0 ${LINE_W} ${LINE_H}`} className="h-auto w-full" role="group" aria-label={label}>
        {[0, 0.5, 1].map((share) => (
          <g key={share}>
            <line x1={PAD_L} x2={LINE_W - PAD_R} y1={y(top * share)} y2={y(top * share)} className="stroke-chart-grid" strokeWidth={1} />
            <text x={PAD_L - 6} y={y(top * share) + 4} textAnchor="end" fontSize={12} className="fill-chart-label">
              {format(top * share)}
            </text>
          </g>
        ))}
        <line x1={PAD_L} x2={LINE_W - PAD_R} y1={PAD_T + height} y2={PAD_T + height} className="stroke-chart-axis" strokeWidth={1} />
        {runs.map((d) => (
          <path key={d} d={d} fill="none" className={stroke} strokeWidth={2} />
        ))}
        {points.map((p, i) => (
          <g key={p.key}>
            {i % every === 0 && (
              <text x={x(i)} y={LINE_H - 8} textAnchor="middle" fontSize={12} className="fill-chart-label">
                {p.label}
              </text>
            )}
            {p.value === null ? (
              <text x={x(i)} y={PAD_T + height - 4} textAnchor="middle" fontSize={12} className="fill-chart-label">
                <title>{`${p.label}: ${p.display}`}</title>–
              </text>
            ) : p.href ? (
              <Link to={p.href} aria-label={`${p.label}: ${p.display}${p.detail ? `, ${p.detail}` : ""}. Open in the work queue`} className="outline-none [&:focus-visible>circle]:stroke-ring [&:focus-visible>circle]:stroke-2">
                <circle cx={x(i)} cy={y(p.value)} r={4.5} className={dot}>
                  <title>{`${p.label}: ${p.display}${p.detail ? ` · ${p.detail}` : ""}`}</title>
                </circle>
              </Link>
            ) : (
              <circle cx={x(i)} cy={y(p.value)} r={4.5} className={dot}>
                <title>{`${p.label}: ${p.display}${p.detail ? ` · ${p.detail}` : ""}`}</title>
              </circle>
            )}
          </g>
        ))}
      </svg>
    </figure>
  );
}

/**
 * A median and the middle half around it (25th to 75th percentile), on a scale from 0 to
 * `max` shared by every bar in its table: the half in the first series colour, the
 * median a tick in the axis ink. Nothing is drawn when there is no figure.
 */
export function SpreadBar({
  median,
  low,
  high,
  max,
  className,
}: {
  median: number | null;
  low: number | null;
  high: number | null;
  max: number;
  className?: string;
}) {
  if (median === null || max <= 0) return <div aria-hidden className={cn("h-2 w-full", className)} />;
  const at = (v: number) => `${(Math.min(1, Math.max(0, v / max)) * 100).toFixed(1)}%`;
  const from = low ?? median;
  const to = high ?? median;
  return (
    <div aria-hidden className={cn("relative h-2 w-full rounded-sm bg-chart-grid", className)}>
      <div className="absolute h-2 rounded-[3px] bg-chart-series-1" style={{ left: at(from), width: `calc(${at(to)} - ${at(from)})`, minWidth: 2 }} />
      <div className="absolute -top-1 h-4 w-[2px] -translate-x-1/2 bg-chart-axis" style={{ left: at(median) }} />
    </div>
  );
}

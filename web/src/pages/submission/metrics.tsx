/**
 * The metric row at the head of the overview: label, figure and source, one card each
 * (the owner's layout tokens). A tile appears only when it shows something no overview
 * card shows (the owner, 21 November 2026): today that is the total insured value of a
 * submission whose insured-values card is not on the overview. With no tile, no row.
 */

import type { ReactNode } from "react";

import { formatMoney } from "@/lib/format";

import { PROPERTY_CARD } from "./property";
import type { PanelProps } from "./shared";

function Metric({ label, value, meta }: { label: string; value: ReactNode; meta?: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5 rounded-lg border bg-card p-4">
      <p className="type-label">{label}</p>
      <div className="type-metric">{value}</div>
      {meta && <p className="type-meta">{meta}</p>}
    </div>
  );
}

export function MetricRow({ submission: s }: PanelProps) {
  const tiles: { key: string; tile: ReactNode }[] = [];
  const valuesCardShown = !PROPERTY_CARD.shows || PROPERTY_CARD.shows(s);
  if (s.total_insured_value !== null && !valuesCardShown) {
    tiles.push({ key: "tiv", tile: <Metric label="Total insured value" value={formatMoney(s.total_insured_value)} /> });
  }
  if (tiles.length === 0) return null;
  return (
    <div
      aria-label="At a glance"
      role="group"
      className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-4"
    >
      {tiles.map(({ key, tile }) => (
        <div key={key} className="contents">
          {tile}
        </div>
      ))}
    </div>
  );
}

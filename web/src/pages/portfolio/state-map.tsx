/**
 * The portfolio's maps: by state, each state shaded by its figure on the sequential ramp,
 * in five equal steps of the largest state's figure, and its figure written at the state's
 * centre; by county, each county holding a figure shaded the same way and named on hover.
 * A state with rows but no known amount is not shaded and reads "unknown". A part with no
 * state or county is never placed: it is counted under the map as "unknown".
 */

import { useMemo } from "react";

import { RampLegend, rampSteps } from "@/components/ui/chart";
import { SMALL_STATES, UsMap, useCountyIndex, useStateCentres, type MapCounty, type MapPlace } from "@/components/ui/map";
import { Notice } from "@/components/ui/marks";
import { plural } from "@/lib/format";
import { matchCounties, type CountyIndex } from "@/lib/maps";

/** A figure of the measure, to at most `digits` decimal places (one when not given). */
type Format = (value: number, digits?: number) => string;
const NO_PLACES: MapPlace[] = [];

export interface StateFigure {
  state: string;
  /** Under the state's code at its centre: "$1.2M", "at least $1.2M", "unknown". */
  figure: string;
  /** Read aloud and on hover: "Texas: $1.2M across 4 risks, 11% of the total shown". */
  words: string;
  /** The known amount; null when unknown. */
  value: number | null;
}

function Failed({ error }: { error: Error }) {
  return <Notice kind="failed">Could not load the map's outlines: {error.message}</Notice>;
}

export function StateMap({
  label,
  measure,
  figures,
  format,
  whole,
  note,
}: {
  label: string;
  /** What the shade measures, lower case, for the legend. */
  measure: string;
  figures: StateFigure[];
  format: Format;
  /** The measure counts whole things. */
  whole?: boolean;
  /** A sentence for under the map. */
  note?: string;
}) {
  const { centres, error } = useStateCentres();
  if (error) return <Failed error={error} />;
  if (!centres) return null;
  const places: MapPlace[] = figures.map((f) => {
    const at = centres[f.state];
    return {
      id: f.state,
      mark: f.state,
      detail: f.figure,
      label: f.words,
      latitude: at ? at[1] : null,
      longitude: at ? at[0] : null,
      callout: SMALL_STATES.has(f.state),
    };
  });
  const max = Math.max(0, ...figures.map((f) => f.value ?? 0));
  const shaded = rampSteps(Object.fromEntries(figures.map((f) => [f.state, f.value])));
  return (
    <div className="space-y-3">
      <UsMap places={places} label={label} whole dots={false} shaded={shaded} note={note} />
      <RampLegend measure={measure} max={max} format={format} whole={whole} />
    </div>
  );
}

export interface CountyFigure {
  state: string;
  county: string;
  /** The county as the book names it: "Polk, IA". */
  label: string;
  /** The known amount; null when unknown. */
  value: number | null;
  /** Rows lacking their amount: the value is then "at least". */
  unknown: number;
  risks: number;
}

/**
 * The counties on the outlines, each with its parts' amounts added together where two
 * parts of the book land on one outline (the API merges the spellings it can tell are one
 * county; what is left may share submissions, so no count of risks is said for it). A
 * county matching no outline is counted, never placed.
 */
function placeCounties(index: CountyIndex, figures: CountyFigure[], format: Format) {
  const { found, missing } = matchCounties(index, figures);
  const byId = new Map<string, Omit<CountyFigure, "state" | "county"> & { parts: number }>();
  for (const f of found) {
    const at = byId.get(f.id);
    if (!at) byId.set(f.id, { label: f.label, value: f.value, unknown: f.unknown, risks: f.risks, parts: 1 });
    else {
      at.value = at.value === null && f.value === null ? null : (at.value ?? 0) + (f.value ?? 0);
      at.unknown += f.unknown;
      at.parts += 1;
    }
  }
  const total = [...byId.values()].reduce((sum, c) => sum + (c.value ?? 0), 0);
  const steps = rampSteps(Object.fromEntries([...byId].map(([id, c]) => [id, c.value])));
  const counties: MapCounty[] = [...byId].map(([id, c]) => {
    const shown = c.value === null ? "unknown" : c.unknown > 0 ? `at least ${format(c.value)}` : format(c.value);
    const words = [
      // Two parts on one outline may share a submission: their risks are not added.
      c.parts > 1 ? `${c.label}: ${shown}` : `${c.label}: ${shown} across ${plural(c.risks, "risk")}`,
      ...(c.unknown > 0 ? [`${c.unknown} without an amount`] : []),
      ...(c.value !== null && total > 0 ? [`${Math.round((c.value / total) * 100)}% of the total shown`] : []),
    ].join(", ");
    return { id, step: steps[id] ?? null, words };
  });
  return { counties, missing: missing.length, max: Math.max(0, ...[...byId.values()].map((c) => c.value ?? 0)) };
}

/**
 * The map by county: each county holding a figure shaded on the ramp by equal fifths of the
 * largest county's, every state outlined and named, no figure written on a county (too
 * small): its words are on hover and in the list read aloud.
 */
export function CountyMap({
  label,
  measure,
  figures,
  format,
  whole,
  unknownRisks,
  note,
}: {
  label: string;
  measure: string;
  figures: CountyFigure[];
  format: Format;
  whole?: boolean;
  /** Risks with rows that name no county, under "unknown" in the bars. */
  unknownRisks: number;
  note?: string;
}) {
  const { index, error } = useCountyIndex();
  const placed = useMemo(() => (index ? placeCounties(index, figures, format) : null), [index, figures, format]);
  if (error) return <Failed error={error} />;
  if (!placed) return null;
  const said = [
    `${plural(placed.counties.length, "county", "counties")} on the map`,
    ...(placed.missing > 0 ? [`${plural(placed.missing, "county", "counties")} not found on the map`] : []),
    ...(unknownRisks > 0 ? [`${plural(unknownRisks, "risk")} with no county under "unknown"`] : []),
  ].join("; ");
  return (
    <div className="space-y-3">
      <UsMap
        places={NO_PLACES}
        label={label}
        whole
        stateNames
        counties={placed.counties}
        zoomable
        backWords="Back to the whole country"
        note={`${said}.${note ? ` ${note}` : ""}`}
      />
      <RampLegend measure={measure} max={placed.max} format={format} whole={whole} />
    </div>
  );
}

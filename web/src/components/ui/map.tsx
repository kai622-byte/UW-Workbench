/**
 * A map of places in the United States, drawn over state and county outlines held in the
 * repository (`src/assets/maps/us-counties-10m.json`, from the us-atlas files made from
 * the US Census Bureau's boundary files; no outside tile service). Shared: the Premises
 * topic places a submission's premises on it, and the portfolio its own places.
 *
 * Its colours come only from the chart's inks (`MAP_INK` in `chart.tsx`): a colour on the
 * map tells nothing apart and never means "look here". A place is named beside its dot
 * and in a list for screen readers. A place whose position is not known is not drawn and
 * is counted under the map, never put at a guessed spot.
 */

import { useQuery } from "@tanstack/react-query";
import { geoAlbersUsa, geoPath } from "d3-geo";
import type { FeatureCollection, MultiLineString } from "geojson";
import { useMemo } from "react";
import { feature, mesh } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";

import outlinesUrl from "@/assets/maps/us-counties-10m.json?url";
import { MAP_INK } from "@/components/ui/chart";
import { Notice } from "@/components/ui/marks";
import { cn } from "@/lib/utils";

export interface MapPlace {
  id: string;
  /** Shown beside the dot: a premises' number, say. */
  mark: string;
  /** The place in words, for the hover text and the list read aloud. */
  label: string;
  latitude: number | null;
  longitude: number | null;
}

type Atlas = Topology<{ counties: GeometryCollection; states: GeometryCollection; nation: GeometryCollection }>;

const WIDTH = 975;
const HEIGHT = 610;
const PAD = 24;
// The least share of the country's width shown around the places, so one premises is
// seen in its region.
const MIN_VIEW = 0.3;

function useOutlines() {
  return useQuery({
    queryKey: ["map", "us-outlines"],
    queryFn: async (): Promise<Atlas> => {
      const response = await fetch(outlinesUrl);
      if (!response.ok) throw new Error(`the map outlines answered ${response.status}`);
      return (await response.json()) as Atlas;
    },
    staleTime: Infinity,
    gcTime: Infinity,
  });
}

/**
 * The part of the whole-country drawing to show: the box around the places, widened to
 * at least `MIN_VIEW` of the width, in the drawing's own shape, and kept inside it. The
 * projection stays fitted to the country, so every place is where the country map puts
 * it and nothing falls outside the frame.
 */
function viewAround(points: [number, number][]): { x: number; y: number; w: number; h: number } {
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  const [cx, cy] = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
  const span = Math.max(Math.max(...xs) - Math.min(...xs) + 2 * PAD, (Math.max(...ys) - Math.min(...ys) + 2 * PAD) * (WIDTH / HEIGHT));
  const w = Math.min(WIDTH, Math.max(span, WIDTH * MIN_VIEW));
  const h = w * (HEIGHT / WIDTH);
  return {
    x: Math.min(Math.max(cx - w / 2, 0), WIDTH - w),
    y: Math.min(Math.max(cy - h / 2, 0), HEIGHT - h),
    w,
    h,
  };
}

export function UsMap({
  places,
  label,
  whole = false,
  className,
}: {
  places: MapPlace[];
  /** What the map shows, for screen readers: "Premises of S-1042". */
  label: string;
  /** Show the whole country rather than the region around the places. */
  whole?: boolean;
  className?: string;
}) {
  const outlines = useOutlines();
  const placed = useMemo(
    () => places.filter((p): p is MapPlace & { latitude: number; longitude: number } => p.latitude !== null && p.longitude !== null),
    [places],
  );
  // The country and its outlines, drawn once per atlas: the places only choose the view.
  const country = useMemo(() => {
    if (!outlines.data) return null;
    const atlas = outlines.data;
    const nation = feature(atlas, atlas.objects.nation) as unknown as FeatureCollection;
    const projection = geoAlbersUsa().fitExtent([[PAD, PAD], [WIDTH - PAD, HEIGHT - PAD]], nation);
    const path = geoPath(projection);
    const counties = mesh(atlas, atlas.objects.counties, (a, b) => a !== b) as MultiLineString;
    const states = mesh(atlas, atlas.objects.states) as MultiLineString;
    return { projection, counties: path(counties) ?? "", states: path(states) ?? "" };
  }, [outlines.data]);
  const drawn = useMemo(() => {
    if (!country) return null;
    const dots = placed.map((p) => ({ place: p, at: country.projection([p.longitude, p.latitude]) }));
    const at = dots.flatMap((d) => (d.at ? [d.at as [number, number]] : []));
    const view = whole || at.length === 0 ? { x: 0, y: 0, w: WIDTH, h: HEIGHT } : viewAround(at);
    return { dots, view, zoom: WIDTH / view.w };
  }, [country, placed, whole]);

  const unplaced = places.length - placed.length;
  const offMap = drawn ? drawn.dots.filter((d) => d.at === null).length : 0;
  if (places.length > 0 && placed.length === 0)
    return (
      <p className={cn("text-muted-foreground", className)}>
        No position is known for {places.length === 1 ? "this place" : `any of these ${places.length} places`}, so the map
        has nothing to show. A position is never guessed from an address.
      </p>
    );
  return (
    <figure className={cn("space-y-2", className)}>
      {outlines.isError && <Notice kind="failed">Could not load the map's outlines: {outlines.error.message}</Notice>}
      {country && drawn && (
        <svg
          viewBox={`${drawn.view.x.toFixed(1)} ${drawn.view.y.toFixed(1)} ${drawn.view.w.toFixed(1)} ${drawn.view.h.toFixed(1)}`}
          role="img"
          aria-label={label}
          className="h-auto w-full"
        >
          <g fill="none">
            <path d={country.counties} className={MAP_INK.county} strokeWidth={0.5} vectorEffect="non-scaling-stroke" />
            <path d={country.states} className={MAP_INK.state} strokeWidth={1} vectorEffect="non-scaling-stroke" />
            {drawn.dots.map(({ place, at }) =>
              at === null ? null : (
                <g key={place.id} transform={`translate(${at[0].toFixed(1)},${at[1].toFixed(1)}) scale(${(1 / drawn.zoom).toFixed(3)})`}>
                  <title>{place.label}</title>
                  <circle r={7} className={MAP_INK.place} />
                  <text x={11} y={6} fontSize={18} className={MAP_INK.label}>
                    {place.mark}
                  </text>
                </g>
              ),
            )}
          </g>
        </svg>
      )}
      <figcaption className="text-xs text-faint">
        {placed.length - offMap} of {places.length} placed on the map
        {unplaced > 0 ? `; ${unplaced} with no known position` : ""}
        {offMap > 0 ? `; ${offMap} outside the map` : ""}. Outlines from the US Census Bureau's boundary files.
      </figcaption>
      <ul className="sr-only">
        {placed.map((p) => (
          <li key={p.id}>{p.label}</li>
        ))}
      </ul>
    </figure>
  );
}

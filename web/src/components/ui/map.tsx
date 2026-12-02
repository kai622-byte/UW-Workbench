/**
 * A map of places in the United States, drawn over state and county outlines held in the
 * repository (`src/assets/maps/us-counties-10m.json`, from the us-atlas files made from
 * the US Census Bureau's boundary files; no outside tile service). Shared: the Premises
 * topic places a submission's premises on it, and the portfolio its own places.
 *
 * Its colours come only from the chart's inks (`MAP_INK` in `chart.tsx`): a place's colour
 * tells nothing apart and never means "look here", and a shaded state or county is a step
 * of the sequential ramp. County lines are drawn only where counties are told apart. A
 * place is named beside its dot and in a list for screen readers. A place whose position
 * is not known is not drawn and is counted under the map, never put at a guessed spot.
 *
 * Words on the map keep their size on screen whatever the map's width or zoom: they are
 * drawn in screen pixels, scaled by the drawing's width over the width the map is shown at.
 */

import { useQuery } from "@tanstack/react-query";
import { geoAlbersUsa, geoCentroid, geoContains, geoPath, type GeoPath, type GeoProjection } from "d3-geo";
import type { Feature, FeatureCollection, MultiLineString } from "geojson";
import { Maximize2, Minimize2, ZoomIn, ZoomOut } from "lucide-react";
import { useCallback, useMemo, useRef, useState, type MouseEvent } from "react";
import { feature, mesh } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";

import outlinesUrl from "@/assets/maps/us-counties-10m.json?url";
import { Button } from "@/components/ui/button";
import { MAP_INK, type RampStep } from "@/components/ui/chart";
import { Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { countyIndex, STATE_NAMES, STATE_POSTAL, type CountyIndex } from "@/lib/maps";
import { cn } from "@/lib/utils";

export interface MapPlace {
  id: string;
  /** Shown beside the dot: a premises' number, say. */
  mark: string;
  /** A second line under the mark: a state's figure under its code. Left out on a narrow map. */
  detail?: string;
  /** The place in words, for the hover text and the list read aloud. */
  label: string;
  latitude: number | null;
  longitude: number | null;
  /**
   * Set the mark and its detail on one line in a column beside the country, with a line
   * back to the place: a small state's figure, on the whole-country view.
   */
  callout?: boolean;
}

/** A county filled with a step of the ramp (none: outlined only), named on hover and read aloud. */
export interface MapCounty {
  /** The county's five-digit FIPS code, as the outlines name it. */
  id: string;
  step: RampStep | null;
  words: string;
}

type Atlas = Topology<{ counties: GeometryCollection; states: GeometryCollection; nation: GeometryCollection }>;
interface View {
  x: number;
  y: number;
  w: number;
  h: number;
}

const WIDTH = 975;
const HEIGHT = 610;
const PAD = 24;
const WHOLE: View = { x: 0, y: 0, w: WIDTH, h: HEIGHT };
// The least share of the country's width shown around the places, so one premises is
// seen in its region.
const MIN_VIEW = 0.3;
const MIN_ZOOMED = 0.12;
const ZOOM_STEP = 2;
// Below this width on screen a state's two-line figure no longer fits it: the mark alone.
const NARROW = 560;
// Sizes on screen, in pixels. A state's name is drawn only once the state is NAME_ROOM
// across on screen, so the small eastern states do not pile their names on one another.
const NAME_PX = 11;
const NAME_ROOM = 24;
const NAME_LIFT = 14;
const MARK_PX = 14;
const DOT_PX = 5.5;
const FIGURE_PX = 12;
const CALLOUT_PX = 12;
// The column beside the country that holds the called-out figures, in the drawing's units.
const CALLOUT_ROOM = 140;

/** The states too small on the whole-country drawing to hold a figure. */
export const SMALL_STATES: ReadonlySet<string> = new Set(["VT", "NH", "MA", "RI", "CT", "NJ", "DE", "MD", "DC"]);

function useMapOutlines() {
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

/** Each state's outline with its postal code and the centre of its outline (longitude, latitude). */
function stateShapes(atlas: Atlas): { postal: string; shape: Feature; centre: [number, number] }[] {
  const states = feature(atlas, atlas.objects.states) as unknown as FeatureCollection;
  return states.features.flatMap((shape) => {
    const postal = STATE_POSTAL[String(shape.id)];
    return postal ? [{ postal, shape, centre: geoCentroid(shape) as [number, number] }] : [];
  });
}

function countyShapes(atlas: Atlas): Feature[] {
  return (feature(atlas, atlas.objects.counties) as unknown as FeatureCollection).features;
}

const countyName = (f: Feature) => String((f.properties as { name?: string } | null)?.name ?? "");

/**
 * Each state's centre (longitude, latitude), by postal code: null until the outlines
 * load, and the error when they could not be.
 */
export function useStateCentres(): { centres: Record<string, [number, number]> | null; error: Error | null } {
  const outlines = useMapOutlines();
  const centres = useMemo(
    () => (outlines.data ? Object.fromEntries(stateShapes(outlines.data).map((s) => [s.postal, s.centre])) : null),
    [outlines.data],
  );
  return { centres, error: outlines.error };
}

/** The counties of the outlines by state and name (`findCounty`), as `useStateCentres`. */
export function useCountyIndex(): { index: CountyIndex | null; error: Error | null } {
  const outlines = useMapOutlines();
  const index = useMemo(
    () => (outlines.data ? countyIndex(countyShapes(outlines.data).map((f) => ({ id: String(f.id), name: countyName(f) }))) : null),
    [outlines.data],
  );
  return { index, error: outlines.error };
}

/** A view `w` wide about (cx, cy), in the drawing's own shape, kept inside the drawing. */
function viewAt(cx: number, cy: number, width: number): View {
  const w = Math.min(WIDTH, width);
  const h = w * (HEIGHT / WIDTH);
  return {
    x: Math.min(Math.max(cx - w / 2, 0), WIDTH - w),
    y: Math.min(Math.max(cy - h / 2, 0), HEIGHT - h),
    w,
    h,
  };
}

/**
 * The part of the whole-country drawing to show: the box around the places, widened to
 * at least `MIN_VIEW` of the width, in the drawing's own shape, and kept inside it. The
 * projection stays fitted to the country, so every place is where the country map puts
 * it and nothing falls outside the frame.
 */
function viewAround(points: [number, number][]): View {
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  const [cx, cy] = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
  const span = Math.max(Math.max(...xs) - Math.min(...xs) + 2 * PAD, (Math.max(...ys) - Math.min(...ys) + 2 * PAD) * (WIDTH / HEIGHT));
  return viewAt(cx, cy, Math.max(span, WIDTH * MIN_VIEW));
}

const sameView = (a: View, b: View) => a.x === b.x && a.y === b.y && a.w === b.w;

function at(projection: GeoProjection, lonLat: [number, number]): [number, number] | null {
  return projection(lonLat) as [number, number] | null;
}

/**
 * The box the map is shown in, in screen pixels; the drawing's own size until it is laid
 * out (and where nothing is, as in tests).
 */
function useShownBox(): [(el: Element | null) => void, { w: number; h: number }] {
  const [box, setBox] = useState({ w: WIDTH, h: HEIGHT });
  const observer = useRef<ResizeObserver | null>(null);
  const ref = useCallback((el: Element | null) => {
    observer.current?.disconnect();
    observer.current = null;
    if (!el || typeof ResizeObserver === "undefined") return;
    const take = (w: number, h: number) => w > 0 && h > 0 && setBox((was) => (was.w === w && was.h === h ? was : { w, h }));
    const first = el.getBoundingClientRect();
    take(first.width, first.height);
    observer.current = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (rect) take(rect.width, rect.height);
    });
    observer.current.observe(el);
  }, []);
  return [ref, box];
}

/**
 * Screen pixels to a unit of the drawing for a view shown in a box: the smaller of the two
 * sides' ratios, as the drawing is fitted into its box (`xMidYMid meet`), so a box capped
 * in height on a wide screen scales by its height.
 */
export function drawingScale(box: { w: number; h: number }, view: { w: number; h: number }): number {
  return Math.min(box.w / view.w, box.h / view.h);
}

/** The county of the outlines holding each position, found by its outline, never by a guess. */
function countiesHolding(
  counties: Feature[],
  path: GeoPath,
  points: { id: string; lonLat: [number, number]; at: [number, number] }[],
): Map<string, Feature> {
  const found = new Map<string, Feature>();
  if (points.length === 0) return found;
  for (const county of counties) {
    const [[x0, y0], [x1, y1]] = path.bounds(county);
    for (const p of points) {
      if (found.has(p.id) || p.at[0] < x0 || p.at[0] > x1 || p.at[1] < y0 || p.at[1] > y1) continue;
      if (geoContains(county, p.lonLat)) found.set(p.id, county);
    }
  }
  return found;
}

export function UsMap({
  places,
  label,
  whole = false,
  dots = true,
  stateNames = false,
  shaded,
  counties,
  countyLinesIn,
  placeCountyStep,
  zoomable = false,
  backWords = "Back to the places",
  startWords = "The places",
  note,
  className,
}: {
  places: MapPlace[];
  /** What the map shows, for screen readers: "Premises of S-1042". */
  label: string;
  /** Show the whole country rather than the region around the places. */
  whole?: boolean;
  /** Draw a dot at each place with its mark beside it; without, the mark is centred on the place. */
  dots?: boolean;
  /** Each state's postal code at its centre. */
  stateNames?: boolean;
  /** States filled with a step of the sequential ramp, by postal code. */
  shaded?: Record<string, RampStep>;
  /** Counties told apart: each filled with its step and outlined. Keep the list the same between renders. */
  counties?: MapCounty[];
  /** The states, by postal code, whose county lines are drawn. */
  countyLinesIn?: string[];
  /** Fill the county holding each place with this step, found from the place's position. */
  placeCountyStep?: RampStep;
  /**
   * Zoom in, zoom out, the whole country and a chooser of a state to show, above the map;
   * a state's shape followed with the mouse shows that state.
   */
  zoomable?: boolean;
  /** The words that bring the view back to where it started. */
  backWords?: string;
  /** What the view starts on, as the chooser's first entry when that is not the whole country. */
  startWords?: string;
  /** A sentence for the caption under the map: what the shading means, say. */
  note?: string;
  /** On the whole map, its controls and caption with it: a cap on its width, say. */
  className?: string;
}) {
  const outlines = useMapOutlines();
  const [measured, shownBox] = useShownBox();
  const placed = useMemo(
    () => places.filter((p): p is MapPlace & { latitude: number; longitude: number } => p.latitude !== null && p.longitude !== null),
    [places],
  );
  // Room beside the country for the called-out figures, only when there are some.
  const room = placed.some((p) => p.callout) ? CALLOUT_ROOM : 0;
  // The country and its outlines, drawn once per atlas: the places only choose the view.
  const country = useMemo(() => {
    if (!outlines.data) return null;
    const atlas = outlines.data;
    const nation = feature(atlas, atlas.objects.nation) as unknown as FeatureCollection;
    const projection = geoAlbersUsa().fitExtent([[PAD, PAD], [WIDTH - PAD - room, HEIGHT - PAD]], nation);
    const path = geoPath(projection);
    const states = mesh(atlas, atlas.objects.states) as MultiLineString;
    const shapes = stateShapes(atlas).map((s) => {
      const bounds = path.bounds(s.shape);
      const [[x0, y0], [x1, y1]] = bounds;
      return { postal: s.postal, shape: s.shape, bounds, d: path(s.shape) ?? "", at: at(projection, s.centre), room: Math.min(x1 - x0, y1 - y0) };
    });
    const countyList = countyShapes(atlas);
    const countyById = new Map(countyList.map((f) => [String(f.id), f]));
    // A county's outline is worked out the first time it is drawn, then kept with the atlas.
    const drawnCounties = new Map<string, string>();
    const countyPath = (id: string) => {
      if (!drawnCounties.has(id)) {
        const shape = countyById.get(id);
        drawnCounties.set(id, shape ? (path(shape) ?? "") : "");
      }
      return drawnCounties.get(id)!;
    };
    return { atlas, projection, path, states: path(states) ?? "", shapes, countyList, countyPath };
  }, [outlines.data, room]);
  const linesKey = [...(countyLinesIn ?? [])].sort().join(",");
  const countyLines = useMemo(() => {
    if (!country || !linesKey) return "";
    const within = new Set(linesKey.split(","));
    const postal = (g: { id?: string | number }) => STATE_POSTAL[String(g.id).slice(0, 2)];
    const lines = mesh(country.atlas, country.atlas.objects.counties, (a, b) => a !== b && postal(a) === postal(b) && within.has(postal(a) ?? ""));
    return country.path(lines as MultiLineString) ?? "";
  }, [country, linesKey]);
  const drawn = useMemo(() => {
    if (!country) return null;
    const marks = placed.map((p) => ({ place: p, at: at(country.projection, [p.longitude, p.latitude]) }));
    const points = marks.flatMap((m) => (m.at ? [m.at] : []));
    const start = whole || points.length === 0 ? WHOLE : viewAround(points);
    const holding = placeCountyStep
      ? countiesHolding(
          country.countyList,
          country.path,
          marks.flatMap((m) => (m.at ? [{ id: m.place.id, lonLat: [m.place.longitude, m.place.latitude] as [number, number], at: m.at }] : [])),
        )
      : new Map<string, Feature>();
    return { marks, start, holding };
  }, [country, placed, whole, placeCountyStep]);
  const filledCounties = useMemo(
    (): MapCounty[] => [
      ...(counties ?? []),
      ...(placeCountyStep && drawn
        ? [...new Set([...drawn.holding.values()].map((f) => String(f.id)))].map((id) => ({ id, step: placeCountyStep, words: "" }))
        : []),
    ],
    [counties, drawn, placeCountyStep],
  );
  // Drawn once per set of counties: zooming or a change of width leaves the layer as it is.
  const countyLayer = useMemo(
    () =>
      country && filledCounties.length > 0 ? (
        <g>
          {filledCounties.map((c) => (
            <path
              key={c.id}
              d={country.countyPath(c.id)}
              className={cn(c.step ? MAP_INK.step[c.step] : "fill-none", MAP_INK.countyEdge)}
              strokeWidth={0.75}
              vectorEffect="non-scaling-stroke"
            >
              {c.words && <title>{c.words}</title>}
            </path>
          ))}
        </g>
      ) : null,
    [country, filledCounties],
  );
  // The states the chooser offers: those shaded, holding a shaded county or a place.
  const offered = useMemo(() => {
    const postal = new Set(Object.keys(shaded ?? {}));
    for (const c of filledCounties) postal.add(STATE_POSTAL[c.id.slice(0, 2)] ?? "");
    postal.delete("");
    return [...postal].sort((a, b) => (STATE_NAMES[a] ?? a).localeCompare(STATE_NAMES[b] ?? b));
  }, [shaded, filledCounties]);
  // The view a person chose and what the chooser shows for it, kept only while the places
  // it was chosen from stay the same.
  const [chosen, setChosen] = useState<{ from: View; view: View; pick: string } | null>(null);

  const unplaced = places.length - placed.length;
  const offMap = drawn ? drawn.marks.filter((m) => m.at === null).length : 0;
  if (places.length > 0 && placed.length === 0)
    return (
      <p className={cn("text-muted-foreground", className)}>
        No position is known for {places.length === 1 ? "this place" : `any of these ${places.length} places`}, so the map
        has nothing to show. A position is never guessed from an address.
      </p>
    );
  const current = drawn && chosen && sameView(chosen.from, drawn.start) ? chosen : null;
  const view = drawn ? (current?.view ?? drawn.start) : WHOLE;
  const showWhole = sameView(view, WHOLE);
  const startWhole = drawn ? sameView(drawn.start, WHOLE) : true;
  const atStart = drawn ? sameView(view, drawn.start) : true;
  // The chooser's entry: the start, the whole country, or the state last chosen.
  const picked = atStart ? "" : showWhole ? "whole" : (current?.pick ?? "");
  const choose = (next: View, pick = picked) => drawn && setChosen({ from: drawn.start, view: next, pick });
  const fitState = (postal: string) => {
    const shape = country?.shapes.find((s) => s.postal === postal);
    if (!shape) return;
    const [[x0, y0], [x1, y1]] = shape.bounds;
    const width = Math.max((x1 - x0) * 1.16, (y1 - y0) * 1.16 * (WIDTH / HEIGHT), WIDTH * MIN_ZOOMED);
    choose(viewAt((x0 + x1) / 2, (y0 + y1) / 2, width), postal);
  };
  const onPick = (value: string) => {
    if (!drawn) return;
    if (value === "") choose(drawn.start, "");
    else if (value === "whole") choose(WHOLE, "whole");
    else fitState(value);
  };
  const onMapClick = (event: MouseEvent<SVGSVGElement>) => {
    const matrix = event.currentTarget.getScreenCTM?.();
    if (!zoomable || !country || !matrix) return;
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    const lonLat = country.projection.invert?.([point.x, point.y]);
    const state = lonLat ? country.shapes.find((s) => geoContains(s.shape, lonLat)) : undefined;
    if (state) fitState(state.postal);
  };
  const centre: [number, number] = [view.x + view.w / 2, view.y + view.h / 2];
  // Back to where the view started, or out to the whole country from it.
  const back = showWhole === startWhole ? null : showWhole ? drawn?.start : WHOLE;
  // Drawing units to a screen pixel: what keeps the words one size.
  const pixels = drawingScale(shownBox, view);
  const k = 1 / pixels;
  // Narrow by the width the drawing itself takes on screen, not its box's.
  const narrow = view.w * pixels < NARROW;
  const scale = `scale(${k.toFixed(4)})`;
  const placeWords = (p: MapPlace) => {
    const county = drawn?.holding.get(p.id);
    return county ? `${p.label}; county: ${countyName(county)}` : p.label;
  };
  // A state's name with a place's dot on it moves up out of the dot's way.
  const crowded = (name: [number, number]) =>
    dots && (drawn?.marks ?? []).some(({ at: p }) => p && Math.hypot(p[0] - name[0], p[1] - name[1]) / k < NAME_LIFT);
  const called = (drawn?.marks ?? [])
    .flatMap((m) => (m.place.callout && m.at ? [{ place: m.place, at: m.at }] : []))
    .sort((a, b) => a.at[1] - b.at[1]);
  const rows: number[] = [];
  for (const c of called) rows.push(Math.max(c.at[1], (rows.at(-1) ?? -Infinity) + CALLOUT_PX * 1.5 * k));
  const over = Math.max(0, (rows.at(-1) ?? 0) - (HEIGHT - PAD));
  const choices = picked && picked !== "whole" && !offered.includes(picked) ? [...offered, picked] : offered;
  return (
    <figure className={cn("space-y-2", className)}>
      {outlines.isError && <Notice kind="failed">Could not load the map's outlines: {outlines.error.message}</Notice>}
      {zoomable && country && drawn && (
        <div className="flex flex-wrap items-center justify-end gap-2">
          <label className="inline-flex items-center gap-2 text-sm">
            <span className="text-muted-foreground">Show</span>
            <NativeSelect aria-label="Show" value={picked} onChange={(event) => onPick(event.target.value)}>
              <option value="">{startWhole ? "Whole country" : startWords}</option>
              {!startWhole && <option value="whole">Whole country</option>}
              {choices.map((postal) => (
                <option key={postal} value={postal}>
                  {STATE_NAMES[postal] ?? postal}
                </option>
              ))}
            </NativeSelect>
          </label>
          <Button
            variant="outline"
            size="sm"
            disabled={view.w <= WIDTH * MIN_ZOOMED + 0.01}
            onClick={() => choose(viewAt(...centre, Math.max(WIDTH * MIN_ZOOMED, view.w / ZOOM_STEP)))}
          >
            <ZoomIn aria-hidden />
            Zoom in
          </Button>
          <Button variant="outline" size="sm" disabled={showWhole} onClick={() => choose(viewAt(...centre, view.w * ZOOM_STEP))}>
            <ZoomOut aria-hidden />
            Zoom out
          </Button>
          <Button variant="outline" size="sm" disabled={!back && showWhole} onClick={() => choose(back ?? WHOLE, back === drawn.start ? "" : "whole")}>
            {back ? <Minimize2 aria-hidden /> : <Maximize2 aria-hidden />}
            {back ? backWords : "Whole country"}
          </Button>
        </div>
      )}
      {country && drawn && (
        <svg
          ref={measured}
          viewBox={`${view.x.toFixed(1)} ${view.y.toFixed(1)} ${view.w.toFixed(1)} ${view.h.toFixed(1)}`}
          role="img"
          aria-label={label}
          onClick={onMapClick}
          className={cn("h-auto w-full", zoomable && "cursor-pointer")}
        >
          {shaded && (
            <g stroke="none">
              {country.shapes.map((s) => {
                const step = shaded[s.postal];
                return step ? <path key={s.postal} d={s.d} className={MAP_INK.step[step]} /> : null;
              })}
            </g>
          )}
          {countyLayer}
          <g fill="none">
            {countyLines && <path d={countyLines} className={MAP_INK.county} strokeWidth={0.5} vectorEffect="non-scaling-stroke" />}
            <path d={country.states} className={MAP_INK.state} strokeWidth={1.25} vectorEffect="non-scaling-stroke" />
          </g>
          {stateNames && (
            <g aria-hidden fontSize={NAME_PX} textAnchor="middle" className={cn("pointer-events-none font-medium", MAP_INK.name, MAP_INK.halo)}>
              {country.shapes.map((s) =>
                s.at && s.room / k >= NAME_ROOM ? (
                  <text
                    key={s.postal}
                    transform={`translate(${s.at[0].toFixed(1)},${s.at[1].toFixed(1)}) ${scale}`}
                    y={NAME_PX * 0.35 - (crowded(s.at) ? NAME_LIFT : 0)}
                    strokeWidth={3}
                    strokeLinejoin="round"
                    paintOrder="stroke"
                  >
                    {s.postal}
                  </text>
                ) : null,
              )}
            </g>
          )}
          {drawn.marks.map(({ place, at: point }) => {
            if (point === null || place.callout) return null;
            const size = dots ? MARK_PX : FIGURE_PX;
            const x = dots ? DOT_PX + 3 : 0;
            const detail = narrow ? undefined : place.detail;
            return (
              <g key={place.id} transform={`translate(${point[0].toFixed(1)},${point[1].toFixed(1)}) ${scale}`}>
                <title>{placeWords(place)}</title>
                {dots && <circle r={DOT_PX} className={cn(MAP_INK.place, MAP_INK.ring)} strokeWidth={1.5} />}
                <text
                  x={x}
                  y={dots || !detail ? size * 0.35 : -1}
                  fontSize={size}
                  textAnchor={dots ? "start" : "middle"}
                  strokeWidth={3}
                  strokeLinejoin="round"
                  paintOrder="stroke"
                  className={cn("font-medium", MAP_INK.label, MAP_INK.halo)}
                >
                  <tspan className="font-semibold">{place.mark}</tspan>
                  {detail && (
                    <tspan x={x} dy={size} className="font-normal">
                      {detail}
                    </tspan>
                  )}
                </text>
              </g>
            );
          })}
          {called.map(({ place, at: point }, i) => {
            const x = WIDTH - PAD - room + CALLOUT_PX * k;
            const row = rows[i]! - over;
            return (
              <g key={place.id}>
                <title>{placeWords(place)}</title>
                <line
                  x1={point[0]}
                  y1={point[1]}
                  x2={x - 4 * k}
                  y2={row - CALLOUT_PX * 0.35 * k}
                  className={MAP_INK.leader}
                  strokeWidth={1}
                  vectorEffect="non-scaling-stroke"
                />
                <text x={x} y={row} fontSize={CALLOUT_PX * k} className={cn("font-medium", MAP_INK.label)}>
                  <tspan className="font-semibold">{place.mark}</tspan>
                  {place.detail && !narrow ? ` ${place.detail}` : ""}
                </text>
              </g>
            );
          })}
        </svg>
      )}
      <figcaption className="text-xs text-faint">
        {places.length > 0 &&
          `${placed.length - offMap} of ${places.length} placed on the map${unplaced > 0 ? `; ${unplaced} with no known position` : ""}${
            offMap > 0 ? `; ${offMap} outside the map` : ""
          }. `}
        {note ? `${note} ` : ""}Outlines from the US Census Bureau's boundary files.
      </figcaption>
      <ul className="sr-only">
        {placed.map((p) => (
          <li key={p.id}>{placeWords(p)}</li>
        ))}
        {(counties ?? []).map((c) => (
          <li key={c.id}>{c.words}</li>
        ))}
      </ul>
    </figure>
  );
}

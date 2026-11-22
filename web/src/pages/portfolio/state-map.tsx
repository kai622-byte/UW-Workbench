/**
 * The portfolio's map by state (`m5g-portfolio`): the shared map (`components/ui/map.tsx`,
 * `m5i-property`) with one place per state at the state's centre, worked out from the same
 * outlines the map draws, labelled with the state's figure. A part with no state is never
 * placed: it is counted under the map as "unknown".
 */

import { useQuery } from "@tanstack/react-query";
import { geoCentroid } from "d3-geo";
import type { Feature } from "geojson";
import { useMemo } from "react";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";

import outlinesUrl from "@/assets/maps/us-counties-10m.json?url";
import { UsMap, type MapPlace } from "@/components/ui/map";

type Atlas = Topology<{ counties: GeometryCollection; states: GeometryCollection; nation: GeometryCollection }>;

// The states' FIPS codes, as the outlines name them, and their postal codes.
const POSTAL: Record<string, string> = {
  "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE",
  "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA",
  "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
  "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
  "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
  "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
  "54": "WV", "55": "WI", "56": "WY",
}; // prettier-ignore

/** Each state's centre, by postal code. Shares the map's own copy of the outlines. */
function useCentres(): Record<string, [number, number]> | null {
  const outlines = useQuery({
    queryKey: ["map", "us-outlines"],
    queryFn: async (): Promise<Atlas> => {
      const response = await fetch(outlinesUrl);
      if (!response.ok) throw new Error(`the map outlines answered ${response.status}`);
      return (await response.json()) as Atlas;
    },
    staleTime: Infinity,
    gcTime: Infinity,
  });
  return useMemo(() => {
    if (!outlines.data) return null;
    const states = feature(outlines.data, outlines.data.objects.states) as unknown as { features: Feature[] };
    const out: Record<string, [number, number]> = {};
    for (const f of states.features) {
      const postal = POSTAL[String(f.id)];
      if (postal) out[postal] = geoCentroid(f) as [number, number];
    }
    return out;
  }, [outlines.data]);
}

export interface StateFigure {
  state: string;
  /** Beside the dot: "TX $1.2M". */
  display: string;
  /** Read aloud and on hover: "Texas: $1.2M across 4 risks". */
  words: string;
}

export function StateMap({ label, figures }: { label: string; figures: StateFigure[] }) {
  const centres = useCentres();
  const places: MapPlace[] = figures.map((f) => {
    const at = centres?.[f.state];
    return {
      id: f.state,
      mark: f.display,
      label: f.words,
      latitude: at ? at[1] : null,
      longitude: at ? at[0] : null,
    };
  });
  if (!centres) return null;
  return <UsMap places={places} label={label} whole />;
}

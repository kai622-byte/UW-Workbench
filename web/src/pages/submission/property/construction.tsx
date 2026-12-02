/** Construction and protection, a part of Property exposures. */

import { useQuery } from "@tanstack/react-query";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { BarChart, type BarDatum } from "@/components/ui/chart";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { type Bucket, type RoofBand, type RoofBandKey, type Sprinklered } from "@/lib/api";
import { formatDate, formatNumber, label, plural } from "@/lib/format";

import { Field, type PanelProps } from "../shared";
import { SPRINKLERED_WORD, sumText, shortSum, constructionQuery } from "./common";

// -- construction, occupancy and protection ----------------------------------------------------

function bucketWord(dimension: string, key: string): string {
  if (key === "unknown") return "Unknown";
  if (dimension === "construction") return label(key).replace(/^./, (c) => c.toUpperCase());
  if (dimension === "protection_class") return `Class ${key}`;
  if (dimension === "sprinklered") return SPRINKLERED_WORD[key as Sprinklered] ?? key;
  return key;
}

function Distribution({ title, dimension, buckets }: { title: string; dimension: string; buckets: Bucket[] }) {
  const data: BarDatum[] = buckets.map((b) => ({
    key: b.key,
    label: bucketWord(dimension, b.key),
    value: b.count,
    display: `${b.count} · ${shortSum(b.value)}`,
    slot: b.key === "unknown" ? null : 1,
    unknown: b.key === "unknown",
    detail: `${plural(b.count, "building")}, insured value ${sumText(b.value)}`,
  }));
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {data.length === 0 ? (
          <p className="text-muted-foreground">No buildings.</p>
        ) : (
          <BarChart label={`Buildings by ${title.toLowerCase()}`} data={data} />
        )}
      </CardContent>
    </Card>
  );
}

const ROOF_BAND_WORD: Record<RoofBandKey, string> = {
  under_5: "Under 5 years",
  "5_to_9": "5 to 9 years",
  "10_to_14": "10 to 14 years",
  "15_to_19": "15 to 19 years",
  "20_or_more": "20 years or more",
  unknown: "Unknown",
};

const percent = (share: string | null) => (share === null ? "share unknown" : `${Math.round(Number(share) * 100)}%`);

/** Roof age bands: the share of buildings, and of insured value, in each. */
function RoofAges({ bands, effective }: { bands: RoofBand[]; effective: string | null }) {
  const data: BarDatum[] = bands.map((b) => ({
    key: b.key,
    label: ROOF_BAND_WORD[b.key],
    value: b.count,
    display: `${b.count} · ${percent(b.share_of_buildings)} · ${shortSum(b.value)}`,
    slot: b.key === "unknown" ? null : 1,
    unknown: b.key === "unknown",
    detail: `${plural(b.count, "building")}, ${percent(b.share_of_buildings)} of the buildings; insured value ${sumText(b.value)}, ${
      b.share_of_value === null ? "its share unknown" : `${percent(b.share_of_value)} of the total`
    }`,
  }));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Roof age</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {data.length === 0 ? (
          <p className="text-muted-foreground">No buildings.</p>
        ) : (
          <BarChart label="Buildings by roof age" data={data} />
        )}
        <p className="text-xs text-faint">
          {effective ? `Age at the effective date, ${formatDate(effective)}` : "No effective date: no roof's age is known"}. Each bar
          gives the buildings, their share and their insured value; a share of value is in the details when every value is known.
        </p>
      </CardContent>
    </Card>
  );
}

export function ConstructionPanel({ submission: s }: PanelProps) {
  const found = useQuery(constructionQuery(s.id));
  if (found.isError) return <Failed what="construction and protection" error={found.error} />;
  if (!found.data) return <Loading what="construction and protection" />;
  const c = found.data;
  const range = (low: number | null, high: number | null, unknown: number, word = "") =>
    low === null ? (
      <Unknown />
    ) : (
      <>
        <span className="tabular-nums">
          {word}
          {low === high ? low : `${low} to ${high}`}
        </span>
        {unknown > 0 && <span className="block text-xs text-muted-foreground">{unknown} unknown</span>}
      </>
    );
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Construction, occupancy and protection</CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,160px),1fr))] gap-4">
            <Field name="Buildings">
              <span className="type-metric">{c.buildings}</span>
            </Field>
            <Field name="Year built">{range(c.year_built.low, c.year_built.high, c.year_built.unknown)}</Field>
            <Field name="Protection class">
              {range(c.protection.low, c.protection.high, c.protection.unknown)}
            </Field>
            <Field name="Roof year">{range(c.roof_year.low, c.roof_year.high, c.roof_year.unknown)}</Field>
            <Field name="Roof age">
              {c.roof_age.low === null ? (
                <Unknown />
              ) : (
                <span className="tabular-nums">
                  {c.roof_age.low === c.roof_age.high ? c.roof_age.low : `${c.roof_age.low} to ${c.roof_age.high}`} years
                </span>
              )}
              {c.roof_age.unknown > 0 && <span className="block text-xs text-muted-foreground">{c.roof_age.unknown} unknown</span>}
            </Field>
            <Field name="Average building area">
              {c.average_area !== null ? (
                <span className="tabular-nums">{formatNumber(c.average_area)} sq ft</span>
              ) : (
                <Unknown />
              )}
              <span className="block text-xs text-muted-foreground">
                Over {plural(c.area_averaged, "building")}
                {c.area_left_out > 0 ? `; ${c.area_left_out} left out, area unknown` : ""}
              </span>
            </Field>
          </dl>
        </CardContent>
      </Card>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,360px),1fr))] items-start gap-4">
        <Distribution title="Construction" dimension="construction" buckets={c.construction} />
        <Distribution title="Sprinklered" dimension="sprinklered" buckets={c.sprinklered} />
        <Distribution title="Decade built" dimension="decade_built" buckets={c.decade_built} />
        <Distribution title="Protection class" dimension="protection_class" buckets={c.protection_class} />
        <Distribution title="Occupancy" dimension="occupancy" buckets={c.occupancy} />
        <RoofAges bands={c.roof_bands} effective={c.effective_date} />
      </div>
      <p className="text-xs text-muted-foreground">
        Each bar gives the number of buildings and their insured value (≥: at least, a value was not
        given). Every building is counted, those with the value unknown included
        {c.removed_buildings > 0 ? `; ${plural(c.removed_buildings, "building")} removed by a person, counted in none` : ""}.
      </p>
    </div>
  );
}
ConstructionPanel.queries = (id: string) => [constructionQuery(id)];

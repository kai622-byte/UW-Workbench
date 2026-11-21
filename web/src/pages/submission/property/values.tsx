/** The Insured values topic and the overview's Insured values card. */

import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { BarChart, type BarDatum } from "@/components/ui/chart";
import { Marked } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { type Measure } from "@/lib/api";
import { formatMoney, plural } from "@/lib/format";
import { topicSearch, useUrlState } from "@/lib/url-state";

import { Field, type PanelProps } from "../shared";
import {
  MEASURES,
  PART_LABEL,
  GRADE_WORD,
  SUBJECT_WORD,
  Sum,
  sumText,
  valuesQuery,
  gradesQuery,
} from "./common";

// -- insured values --------------------------------------------------------------------------

export function InsuredValuesPanel({ submission: s }: PanelProps) {
  const url = useUrlState();
  const asked = url.get("measure") as Measure;
  const measure: Measure = MEASURES.some((m) => m.value === asked) ? asked : "total";
  const values = useQuery(valuesQuery(s.id));
  if (values.isError) return <Failed what="the insured values" error={values.error} />;
  if (!values.data) return <Loading what="the insured values" />;
  const v = values.data;
  const m = v.measures[measure];
  const named = MEASURES.find((x) => x.value === measure)!.label;
  const bars: BarDatum[] = m.by_premises.map((p) => ({
    key: p.location_id,
    label: `${p.number}. ${p.address}`,
    value: Number(p.value.value ?? p.value.at_least),
    display: sumText(p.value),
    slot: p.value.value === null ? null : 1,
    unknown: p.value.value === null,
    detail: `${plural(p.buildings, "building")}${p.value.unknown ? `, ${p.value.unknown} not given` : ""}`,
  }));
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
          <CardTitle>Insured values</CardTitle>
          <label className="inline-flex items-center gap-2 text-xs">
            <span className="text-muted-foreground">Measure</span>
            <NativeSelect
              aria-label="Measure"
              value={measure}
              onChange={(event) => url.update({ measure: event.target.value === "total" ? "" : event.target.value })}
            >
              {MEASURES.map((x) => (
                <option key={x.value} value={x.value}>
                  {x.label}
                </option>
              ))}
            </NativeSelect>
          </label>
        </CardHeader>
        <CardContent className="space-y-3">
          <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-4">
            <Field name={`${named}, sum`}>
              <span className="type-metric">
                <Sum sum={m.sum} />
              </span>
              {m.sum.value === null && (
                <span className="block text-xs text-muted-foreground">
                  Unknown: {plural(m.sum.unknown, "building")} without{" "}
                  {measure === "total" ? "all three values" : `a ${PART_LABEL[measure]} value`}
                </span>
              )}
            </Field>
            <Field name="Average per building">
              <span className="type-metric">
                {m.average !== null ? <span className="tabular-nums">{formatMoney(m.average)}</span> : <Unknown />}
              </span>
              <span className="block text-xs text-muted-foreground">
                Over {plural(m.averaged, "building")}
                {m.left_out > 0 ? `; ${m.left_out} left out, value unknown` : ""}
              </span>
            </Field>
            <Field name="Spread over">
              <span className="type-metric">
                {plural(v.premises, "premises", "premises")}, {plural(v.buildings, "building")}
              </span>
              {(v.removed_premises > 0 || v.removed_buildings > 0) && (
                <span className="block text-xs text-muted-foreground">
                  Not counted, removed by a person:{" "}
                  {v.removed_premises > 0 ? `${plural(v.removed_premises, "premises", "premises")}, ` : ""}
                  {plural(v.removed_buildings, "building")} in all
                </span>
              )}
            </Field>
          </dl>
          {v.unknown.length > 0 && (
            <ul className="space-y-1">
              {v.unknown.map((u) => (
                <li key={`${u.location_id}-${u.building_number}`}>
                  <Marked kind="waiting" className="text-muted-foreground">
                    Premises {u.location_number}, building {u.building_number} ({u.address}): no{" "}
                    {u.missing.map((p) => PART_LABEL[p]).join(" or ")} value given, so its total is unknown
                  </Marked>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
          <CardTitle>{named} by premises</CardTitle>
          <Link
            to={topicSearch("premises", { sort: measure === "total" ? "total" : `${measure}_value`, order: "desc" })}
            className="link text-xs"
          >
            Open as a table
          </Link>
        </CardHeader>
        <CardContent>
          {bars.length === 0 ? (
            <p className="text-muted-foreground">No premises on this submission.</p>
          ) : (
            <BarChart label={`${named} by premises`} data={bars} />
          )}
          {bars.some((b) => b.unknown) && (
            <p className="mt-2 text-xs text-faint">
              A grey bar is a premises whose value is unknown; its length is what was given.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
InsuredValuesPanel.queries = (id: string) => [valuesQuery(id)];

// -- the overview card -----------------------------------------------------------------------

export function InsuredValuesCard({ submission: s }: PanelProps) {
  const found = useQuery(gradesQuery(s.id));
  // A premises or building a person removed counts for nothing (DP12).
  const premises = s.locations.filter((l) => !l.removed_at);
  const buildings = premises.reduce((n, l) => n + l.buildings.filter((b) => !b.removed_at).length, 0);
  const high = found.data?.high_perils ?? [];
  const total = useQuery(valuesQuery(s.id)).data?.measures?.total.sum;
  return (
    <Card>
      <CardHeader className="flex flex-row items-baseline justify-between gap-2">
        <CardTitle>Insured values</CardTitle>
        <Link to="?topic=insured_values" className="link text-xs">
          Open
        </Link>
      </CardHeader>
      <CardContent className="space-y-1">
        {s.total_insured_value !== null ? (
          <p className="type-metric">{formatMoney(s.total_insured_value)}</p>
        ) : (
          <>
            <p className="type-metric text-faint">unknown</p>
            {/* The topic's own sum knows whether anything was given ("at least $0"). */}
            {(total ? total.given > 0 : Number(s.known_insured_value) > 0) && (
              <Marked kind="waiting" className="text-muted-foreground">
                At least {formatMoney(s.known_insured_value)}: some values were not given
              </Marked>
            )}
          </>
        )}
        <p className="text-muted-foreground">
          {plural(premises.length, "premises", "premises")}, {plural(buildings, "building")}
        </p>
        {found.data?.fetched_at ? (
          high.length > 0 ? (
            <ul className="text-muted-foreground">
              {high.map((c) => (
                <li key={c.subject}>
                  <Link to="?topic=grades" className="link">
                    {SUBJECT_WORD[c.subject]}: {GRADE_WORD[c.highest].toLowerCase()}
                  </Link>{" "}
                  at {plural(c.premises, "premises", "premises")}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-muted-foreground">No peril graded high or very high.</p>
          )
        ) : (
          <p className="text-xs text-faint">Hazard grades not fetched.</p>
        )}
        {found.data?.synthetic && found.data.fetched_at && (
          <p className="text-xs text-faint">Grades are synthetic.</p>
        )}
      </CardContent>
    </Card>
  );
}
InsuredValuesCard.queries = (id: string) => [gradesQuery(id), valuesQuery(id)];

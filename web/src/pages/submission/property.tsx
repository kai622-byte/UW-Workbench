/**
 * Property's topics in the submission file (`m2i-property`): Insured values,
 * Construction and protection, Premises, Hazard and crime grades, and the overview's
 * Insured values card. Every figure comes from the API; a value not given is "unknown"
 * and counted, never shown as zero.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  Pager,
  SavedViews,
  useDataTable,
} from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { BarChart, MeterBar, type BarDatum } from "@/components/ui/chart";
import { Input } from "@/components/ui/input";
import { Marked, Notice, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type Bucket,
  type Building,
  type Fact,
  type FactList,
  type GradeCard,
  type GradeLevel,
  type Grades,
  type Measure,
  type PremisesQuery,
  type PremisesRow,
  type PremisesSort,
  type Sprinklered,
  type ValueSum,
} from "@/lib/api";
import { formatDateTime, formatMoney, formatNumber, label } from "@/lib/format";
import { topicSearch, useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { Field, numeric, type OverviewCard, type PanelProps, type Topic } from "./shared";

// -- small pieces ----------------------------------------------------------------------------

const MEASURES: { value: Measure; label: string }[] = [
  { value: "total", label: "Total insured value" },
  { value: "building", label: "Building" },
  { value: "contents", label: "Contents" },
  { value: "business_income", label: "Business income" },
];
const PART_LABEL = { building: "building", contents: "contents", business_income: "business income" };
const GRADE_LEVELS: GradeLevel[] = ["very_low", "low", "moderate", "high", "very_high"];
const GRADE_WORD: Record<GradeLevel, string> = {
  very_low: "Very low",
  low: "Low",
  moderate: "Moderate",
  high: "High",
  very_high: "Very high",
};
const SUBJECT_WORD: Record<string, string> = {
  flood: "Flood",
  hail: "Hail",
  lightning: "Lightning",
  tornado: "Tornado",
  storm_surge: "Storm surge",
  earthquake: "Earthquake",
  burglary: "Burglary",
  theft: "Theft",
  vandalism: "Vandalism",
};
const SPRINKLERED_WORD: Record<Sprinklered, string> = {
  yes: "Yes",
  no: "No",
  partly: "Partly",
  unknown: "Unknown",
};
const plural = (n: number, word: string, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;

function Unknown({ children = "unknown" }: { children?: ReactNode }) {
  return <span className="text-faint">{children}</span>;
}

/** A sum over buildings: the value, or "unknown" with what was given as "at least". */
function Sum({ sum, compact = false }: { sum: ValueSum; compact?: boolean }) {
  if (sum.value !== null) return <span className="tabular-nums">{formatMoney(sum.value)}</span>;
  if (sum.given === 0) return <Unknown />;
  return (
    <span className="tabular-nums">
      <Unknown>{compact ? "≥ " : "at least "}</Unknown>
      {formatMoney(sum.at_least)}
    </span>
  );
}

function sumText(sum: ValueSum): string {
  if (sum.value !== null) return formatMoney(sum.value);
  return sum.given > 0 ? `at least ${formatMoney(sum.at_least)}` : "unknown";
}

const compact = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});

/** A sum in few characters, for the tip of a bar: "$18.3M", "≥ $6.1M", "unknown". */
function shortSum(sum: ValueSum): string {
  if (sum.value !== null) return compact.format(Number(sum.value));
  return sum.given > 0 ? `≥ ${compact.format(Number(sum.at_least))}` : "value unknown";
}

function Loading({ what }: { what: string }) {
  return (
    <p className="text-muted-foreground">
      <Working>Loading {what}…</Working>
    </p>
  );
}

function Failed({ what, error }: { what: string; error: Error }) {
  return (
    <Notice kind="failed" role="alert">
      Could not load {what}: {error.message}
    </Notice>
  );
}

const valuesQuery = (id: string) => ({
  queryKey: ["property", id, "values"],
  queryFn: () => api.insuredValues(id),
});
const constructionQuery = (id: string) => ({
  queryKey: ["property", id, "construction"],
  queryFn: () => api.construction(id),
});
const gradesQuery = (id: string) => ({
  queryKey: ["property", id, "grades"],
  queryFn: () => api.grades(id),
});

// -- insured values --------------------------------------------------------------------------

function InsuredValuesPanel({ submission: s }: PanelProps) {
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
          <dl className="grid gap-4 sm:grid-cols-3">
            <Field name={`${named}, sum`}>
              <span className="text-lg">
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
              <span className="text-lg">
                {m.average !== null ? <span className="tabular-nums">{formatMoney(m.average)}</span> : <Unknown />}
              </span>
              <span className="block text-xs text-muted-foreground">
                Over {plural(m.averaged, "building")}
                {m.left_out > 0 ? `; ${m.left_out} left out, value unknown` : ""}
              </span>
            </Field>
            <Field name="Spread over">
              <span className="text-lg">
                {plural(v.premises, "premises", "premises")}, {plural(v.buildings, "building")}
              </span>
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

function ConstructionPanel({ submission: s }: PanelProps) {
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
          <dl className="grid gap-4 sm:grid-cols-4">
            <Field name="Buildings">
              <span className="text-lg tabular-nums">{c.buildings}</span>
            </Field>
            <Field name="Year built">{range(c.year_built.low, c.year_built.high, c.year_built.unknown)}</Field>
            <Field name="Protection class">
              {range(c.protection.low, c.protection.high, c.protection.unknown)}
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
      <div className="grid gap-4 lg:grid-cols-2">
        <Distribution title="Construction" dimension="construction" buckets={c.construction} />
        <Distribution title="Sprinklered" dimension="sprinklered" buckets={c.sprinklered} />
        <Distribution title="Decade built" dimension="decade_built" buckets={c.decade_built} />
        <Distribution title="Protection class" dimension="protection_class" buckets={c.protection_class} />
        <Distribution title="Occupancy" dimension="occupancy" buckets={c.occupancy} />
      </div>
      <p className="text-xs text-faint">
        Each bar gives the number of buildings and their insured value (≥: at least, a value was not
        given). Every building is counted, those with the value unknown included.
      </p>
    </div>
  );
}
ConstructionPanel.queries = (id: string) => [constructionQuery(id)];

// -- premises --------------------------------------------------------------------------------

const premisesHelper = columnHelper<PremisesRow>();
const NO_ROWS: PremisesRow[] = [];
const SORTS: PremisesSort[] = [
  "number", "address", "city", "state", "total", "building_value", "contents_value",
  "business_income_value", "square_feet", "year_built", "stories",
]; // prettier-ignore
const PAGE_SIZE = 25;

function yearText(row: PremisesRow): ReactNode {
  const { low, high, unknown } = row.year_built;
  if (low === null) return <Unknown />;
  return (
    <span className="tabular-nums">
      {low === high ? low : `${low} to ${high}`}
      {unknown > 0 && <Unknown>, {unknown} unknown</Unknown>}
    </span>
  );
}

function premisesColumns(open: string, onOpen: (id: string) => void) {
  const money = (key: "total" | "building_value" | "contents_value" | "business_income_value", header: string) =>
    premisesHelper.accessor(key, {
      header,
      cell: ({ getValue }) => (
        <span className="block whitespace-nowrap text-right">
          <Sum sum={getValue()} compact />
        </span>
      ),
    });
  return premisesHelper.columns([
    premisesHelper.accessor("number", {
      header: "Premises",
      enableHiding: false,
      cell: ({ row }) => {
        const p = row.original;
        const current = open === p.location_id;
        const Icon = current ? ChevronDown : ChevronRight;
        return (
          <button
            type="button"
            aria-expanded={current}
            onClick={() => onOpen(current ? "" : p.location_id)}
            className="inline-flex items-center gap-1 whitespace-nowrap hover:text-foreground"
          >
            <Icon aria-hidden className="size-3.5" />
            <span className="tabular-nums">{p.number}</span>
            <span className="text-muted-foreground">· {plural(p.buildings.length, "building")}</span>
          </button>
        );
      },
    }),
    premisesHelper.accessor("address", {
      header: "Address",
      cell: ({ row }) => (
        <span className="block min-w-44">
          {row.original.street}
          <span className="block text-xs text-muted-foreground">
            {row.original.city} {row.original.state} {row.original.postal_code}
          </span>
        </span>
      ),
    }),
    premisesHelper.accessor("city", { header: "City" }),
    premisesHelper.accessor("state", { header: "State" }),
    money("total", "Insured value"),
    money("building_value", "Building"),
    money("contents_value", "Contents"),
    money("business_income_value", "Business income"),
    premisesHelper.accessor("square_feet", {
      header: "Area (sq ft)",
      cell: ({ getValue }) => {
        const v = getValue();
        return (
          <span className="block text-right tabular-nums">
            {v.value !== null ? formatNumber(v.value) : v.given > 0 ? (
              <>
                <Unknown>≥ </Unknown>
                {formatNumber(v.at_least)}
              </>
            ) : (
              <Unknown />
            )}
          </span>
        );
      },
    }),
    premisesHelper.accessor((r) => r.year_built.low, {
      id: "year_built",
      header: "Year built",
      cell: ({ row }) => yearText(row.original),
    }),
    premisesHelper.accessor((r) => r.stories.high, {
      id: "stories",
      header: "Stories",
      cell: ({ row }) => {
        const v = row.original.stories;
        return (
          <span className="block text-right whitespace-nowrap tabular-nums">
            {v.high === null ? <Unknown /> : v.high}
            {v.high !== null && v.unknown > 0 && <Unknown>, {v.unknown} unknown</Unknown>}
          </span>
        );
      },
    }),
    premisesHelper.accessor((r) => r.construction.join(","), {
      id: "construction",
      header: "Construction",
      enableSorting: false,
      cell: ({ row }) => (
        <span className="block min-w-32">
          {row.original.construction.length === 0 ? (
            <Unknown />
          ) : (
            row.original.construction.map((k, i) => (
              <span key={k} className={k === "unknown" ? "text-faint" : undefined}>
                {i > 0 ? ", " : ""}
                {k === "unknown" ? "unknown" : label(k)}
              </span>
            ))
          )}
        </span>
      ),
    }),
    premisesHelper.accessor("sprinklered", {
      header: "Sprinklered",
      enableSorting: false,
      cell: ({ getValue }) =>
        getValue() === "unknown" ? <Unknown /> : <span>{SPRINKLERED_WORD[getValue()]}</span>,
    }),
  ]);
}

function PremisesPanel({ submission: s, can, onChanged }: PanelProps) {
  const url = useUrlState();
  const { get, update } = url;
  const sortAsked = get("sort") as PremisesSort;
  // Largest insured value first; the shared table reads a missing order as descending.
  const sort: PremisesSort = SORTS.includes(sortAsked) ? sortAsked : "total";
  const order = get("order") === "asc" ? "asc" : "desc";
  const page = Math.max(1, Number(get("page")) || 1);
  const sprinkleredAsked = get("sprinklered") as Sprinklered;
  const query: PremisesQuery = {
    state: get("state"),
    city: get("city"),
    sprinklered: sprinkleredAsked in SPRINKLERED_WORD ? sprinkleredAsked : "",
    value_min: get("vmin"),
    value_max: get("vmax"),
    sort,
    order,
    page,
    page_size: PAGE_SIZE,
  };
  const list = useQuery({
    queryKey: ["property", s.id, "premises", query],
    queryFn: () => api.premises(s.id, query),
    placeholderData: (previous) => previous,
  });
  const open = get("premises");
  const table = useDataTable({
    columns: premisesColumns(open, (id) => update({ premises: id })),
    data: list.data?.rows ?? NO_ROWS,
    url,
    defaultSort: "total",
  });
  async function exportRows(): Promise<string[][]> {
    // Every matching premises, a page at a time.
    const rows: PremisesRow[] = [];
    for (let next = 1; ; next++) {
      const part = await api.premises(s.id, { ...query, page: next, page_size: 500 });
      rows.push(...part.rows);
      if (part.rows.length === 0 || rows.length >= part.matched) break;
    }
    // Never blank: a known sum, "at least" what was given, or "unknown".
    const money = (v: ValueSum) =>
      v.value ?? (v.given > 0 ? `at least ${v.at_least}` : "unknown");
    return [
      ["Premises", "Street", "City", "State", "Postal code", "Insured value", "Building", "Contents",
        "Business income", "Area (sq ft)", "Year built", "Stories", "Construction", "Sprinklered",
        "Buildings"], // prettier-ignore
      ...rows.map((r) => [
        String(r.number),
        r.street,
        r.city,
        r.state,
        r.postal_code,
        money(r.total),
        money(r.building_value),
        money(r.contents_value),
        money(r.business_income_value),
        money(r.square_feet),
        r.year_built.low === null ? "unknown" : r.year_built.low === r.year_built.high ? String(r.year_built.low) : `${r.year_built.low}-${r.year_built.high}`,
        r.stories.high === null ? "unknown" : `${r.stories.high}${r.stories.unknown ? ` (${r.stories.unknown} unknown)` : ""}`,
        r.construction.join("; ") || "unknown",
        r.sprinklered,
        String(r.buildings.length),
      ]),
    ];
  }

  if (list.isError) return <Failed what="the premises" error={list.error} />;
  if (!list.data) return <Loading what="the premises" />;
  const data = list.data;
  const chosen = data.rows.find((r) => r.location_id === open) ?? null;
  const filtered = Boolean(query.state || query.city || query.sprinklered || query.value_min || query.value_max);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <NativeSelect
          aria-label="State"
          value={query.state}
          onChange={(event) => update({ state: event.target.value, page: "" })}
        >
          <option value="">Every state</option>
          {data.states.map((st) => (
            <option key={st} value={st}>
              {st}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="City"
          value={query.city}
          onChange={(event) => update({ city: event.target.value, page: "" })}
        >
          <option value="">Every city</option>
          {data.cities.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Sprinklered"
          value={query.sprinklered}
          onChange={(event) => update({ sprinklered: event.target.value, page: "" })}
        >
          <option value="">Sprinklered or not</option>
          {(Object.keys(SPRINKLERED_WORD) as Sprinklered[]).map((k) => (
            <option key={k} value={k}>
              Sprinklered: {SPRINKLERED_WORD[k].toLowerCase()}
            </option>
          ))}
        </NativeSelect>
        {/* Keyed by the address bar, so a saved view or "Clear filters" resets the boxes. */}
        <ValueRange
          key={`${get("vmin")}|${get("vmax")}`}
          min={get("vmin")}
          max={get("vmax")}
          onApply={(min, max) => update({ vmin: min, vmax: max, page: "" })}
        />
        {filtered && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              update({ state: "", city: "", sprinklered: "", vmin: "", vmax: "", page: "" });
            }}
          >
            Clear filters
          </Button>
        )}
        <span className="ml-auto inline-flex flex-wrap items-center gap-2">
          <SavedViews screen="premises" url={url} />
          <ColumnChooser table={table} />
          <ExportButton filename={`${s.reference}-premises.csv`} load={exportRows} />
        </span>
      </div>

      <DataTable
        table={table}
        label="Premises"
        empty={data.total === 0 ? "No premises on this submission." : "No premises match these filters."}
      />
      <Pager page={page} pageSize={PAGE_SIZE} total={data.matched} onPage={(p) => update({ page: p > 1 ? String(p) : "" })} />
      <p className="text-xs text-faint">
        {data.matched === data.total
          ? plural(data.total, "premises", "premises")
          : `${data.matched} of ${data.total} premises`}
        {data.unknown_value_left_out > 0
          ? `. ${plural(data.unknown_value_left_out, "premises", "premises")} with an unknown insured value left out by the value range`
          : ""}
        . Open a premises to see its buildings.
      </p>

      {chosen && (
        <PremisesBuildings key={chosen.location_id} premises={chosen} submissionId={s.id} canCorrect={can("review_facts")} onChanged={onChanged} />
      )}
    </div>
  );
}
const FIRST_PAGE: PremisesQuery = {
  state: "", city: "", sprinklered: "", value_min: "", value_max: "", sort: "total", order: "desc",
  page: 1, page_size: PAGE_SIZE,
}; // prettier-ignore
PremisesPanel.queries = (id: string) => [
  { queryKey: ["property", id, "premises", FIRST_PAGE], queryFn: () => api.premises(id, FIRST_PAGE) },
];

/** The value range's two boxes; applied to the address bar only on Apply. */
function ValueRange({
  min,
  max,
  onApply,
}: {
  min: string;
  max: string;
  onApply: (min: string, max: string) => void;
}) {
  const [from, setFrom] = useState(min);
  const [to, setTo] = useState(max);
  function submit(event: FormEvent) {
    event.preventDefault();
    onApply(from.trim(), to.trim());
  }
  return (
    <form onSubmit={submit} className="inline-flex items-center gap-1.5">
      <span className="text-xs text-muted-foreground">Value from</span>
      <Input
        aria-label="Insured value from"
        inputMode="numeric"
        className="h-8 w-28"
        value={from}
        onChange={(event) => setFrom(event.target.value.replace(/[^0-9.]/g, ""))}
      />
      <span className="text-xs text-muted-foreground">to</span>
      <Input
        aria-label="Insured value to"
        inputMode="numeric"
        className="h-8 w-28"
        value={to}
        onChange={(event) => setTo(event.target.value.replace(/[^0-9.]/g, ""))}
      />
      <Button type="submit" variant="outline" size="sm">
        Apply
      </Button>
    </form>
  );
}

/** The building fields shown under a premises, in order, with the API's field names. */
const BUILDING_FIELDS: { field: keyof Building & string; name: string; kind: "money" | "number" | "year" | "text" | "choice" | "boolean" }[] = [
  { field: "building_value", name: "Building value", kind: "money" },
  { field: "contents_value", name: "Contents value", kind: "money" },
  { field: "business_income_value", name: "Business income value", kind: "money" },
  { field: "occupancy", name: "Occupancy", kind: "text" },
  { field: "construction_type", name: "Construction", kind: "choice" },
  { field: "year_built", name: "Year built", kind: "year" },
  { field: "stories", name: "Stories", kind: "number" },
  { field: "square_feet", name: "Area (sq ft)", kind: "number" },
  { field: "protection_class", name: "Protection class", kind: "number" },
  { field: "sprinklered", name: "Sprinklered", kind: "boolean" },
];

function shown(value: Building[keyof Building], kind: string): ReactNode {
  if (value === null || value === undefined || value === "") return <Unknown />;
  if (kind === "money") return <span className="tabular-nums">{formatMoney(value as string)}</span>;
  if (kind === "boolean") return value ? "Yes" : "No";
  if (kind === "choice") return label(String(value));
  if (kind === "number") return <span className="tabular-nums">{formatNumber(value as number)}</span>;
  if (kind === "year") return <span className="tabular-nums">{String(value)}</span>;
  return String(value);
}

const STATUS_WORD: Record<Fact["status"], string> = {
  proposed: "proposed",
  confirmed: "confirmed",
  overridden: "corrected",
};

function PremisesBuildings({
  premises: p,
  submissionId,
  canCorrect,
  onChanged,
}: {
  premises: PremisesRow;
  submissionId: string;
  canCorrect: boolean;
  onChanged: PanelProps["onChanged"];
}) {
  const facts = useQuery({ queryKey: ["facts", submissionId], queryFn: () => api.facts(submissionId) });
  const factFor = (building: Building, field: string) =>
    facts.data?.facts.find((f) => f.subject_type === "building" && f.subject_id === building.id && f.field === field) ?? null;
  return (
    <Card className="animate-enter">
      <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
        <CardTitle>
          Premises {p.number}: {p.address} {p.postal_code}
        </CardTitle>
        <span className="text-xs text-muted-foreground">
          {plural(p.buildings.length, "building")} · insured value {sumText(p.total)}
        </span>
      </CardHeader>
      <CardContent className="space-y-4">
        {facts.isError && <Notice kind="failed">Could not load where the values came from: {facts.error.message}</Notice>}
        {p.buildings.map((b) => (
          <section key={b.id} aria-label={`Building ${b.number}`} className="space-y-2 border-t pt-3 first:border-t-0 first:pt-0">
            <h3 className="flex flex-wrap items-baseline gap-2">
              Building {b.number}
              {b.description && <span className="text-muted-foreground">{b.description}</span>}
              <span className="ml-auto text-muted-foreground">
                Total{" "}
                {b.total_insured_value !== null ? (
                  <span className="tabular-nums text-foreground">{formatMoney(b.total_insured_value)}</span>
                ) : (
                  <Marked kind="waiting">
                    unknown
                    {[b.building_value, b.contents_value, b.business_income_value].some((v) => v !== null)
                      ? `, at least ${formatMoney(b.known_insured_value)}`
                      : ""}
                  </Marked>
                )}
              </span>
            </h3>
            <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2 xl:grid-cols-3">
              {BUILDING_FIELDS.map(({ field, name, kind }) => (
                <BuildingValue
                  key={field}
                  name={name}
                  value={shown(b[field], kind)}
                  fact={factFor(b, field)}
                  canCorrect={canCorrect}
                  submissionId={submissionId}
                  onChanged={onChanged}
                />
              ))}
            </dl>
          </section>
        ))}
        <p className="text-xs text-faint">
          A correction is made through the review of extracted values and keeps the value that was read
          beside it.{" "}
          <Link to={`/submissions/${submissionId}/review`} className="link">
            Open the review screen
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}

function BuildingValue({
  name,
  value,
  fact,
  canCorrect,
  submissionId,
  onChanged,
}: {
  name: string;
  value: ReactNode;
  fact: Fact | null;
  canCorrect: boolean;
  submissionId: string;
  onChanged: PanelProps["onChanged"];
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [next, setNext] = useState("");
  const [reason, setReason] = useState("");
  const correct = useMutation({
    mutationFn: () => api.overrideFact(fact!.id, next.trim(), reason.trim()),
    onSuccess: (updated: FactList) => {
      queryClient.setQueryData(["facts", submissionId], updated);
      void queryClient.invalidateQueries({ queryKey: ["property", submissionId] });
      void queryClient.invalidateQueries({ queryKey: ["submission", submissionId] });
      setEditing(false);
      onChanged();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (next.trim() && reason.trim()) correct.mutate();
  }
  return (
    <div>
      <dt className="text-xs text-faint">
        {name}
        {fact && <span> · {STATUS_WORD[fact.status]}</span>}
      </dt>
      <dd className="mt-0.5 flex flex-wrap items-baseline gap-2">
        {value}
        {fact && canCorrect && !editing && (
          <Button
            variant="link"
            size="sm"
            className="h-auto px-0 text-xs"
            onClick={() => {
              setNext(fact.value === null ? "" : String(fact.value));
              setReason("");
              correct.reset();
              setEditing(true);
            }}
          >
            Correct
          </Button>
        )}
      </dd>
      {editing && fact && (
        <form onSubmit={submit} className="mt-1 space-y-1.5">
          {fact.value_type === "choice" || fact.value_type === "boolean" ? (
            <NativeSelect aria-label={`New ${name.toLowerCase()}`} value={next} onChange={(event) => setNext(event.target.value)}>
              <option value="">Choose</option>
              {(fact.value_type === "boolean" ? ["true", "false"] : fact.choices).map((c) => (
                <option key={c} value={c}>
                  {fact.value_type === "boolean" ? (c === "true" ? "Yes" : "No") : label(c)}
                </option>
              ))}
            </NativeSelect>
          ) : (
            <Input aria-label={`New ${name.toLowerCase()}`} className="h-8" value={next} onChange={(event) => setNext(event.target.value)} autoFocus />
          )}
          <Input aria-label="Reason for the correction" placeholder="Reason" className="h-8" value={reason} onChange={(event) => setReason(event.target.value)} />
          <span className="flex gap-2">
            <Button type="submit" variant="outline" size="sm" disabled={!next.trim() || !reason.trim() || correct.isPending}>
              Save correction
            </Button>
            <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </span>
          {correct.error && (
            <Notice kind="failed" role="alert">
              {correct.error.message}
            </Notice>
          )}
        </form>
      )}
    </div>
  );
}

// -- hazard and crime grades -------------------------------------------------------------------

function GradeCardView({ card, grades }: { card: GradeCard; grades: Grades }) {
  const where = grades.by_premises.filter((p) => card.at_highest_premises.includes(p.number));
  return (
    <Card>
      <CardHeader className="flex flex-row items-baseline justify-between gap-2">
        <CardTitle>{SUBJECT_WORD[card.subject] ?? label(card.subject)}</CardTitle>
        <span className="text-lg">{card.highest ? GRADE_WORD[card.highest] : <Unknown>not graded</Unknown>}</span>
      </CardHeader>
      <CardContent className="space-y-2">
        <ul className="space-y-1" aria-label={`${SUBJECT_WORD[card.subject]}: premises by grade`}>
          {GRADE_LEVELS.map((g) => (
            <li key={g} className="grid grid-cols-[5.5rem_1fr_1.5rem] items-center gap-2 text-xs">
              <span className={card.spread[g] ? "text-muted-foreground" : "text-faint"}>{GRADE_WORD[g]}</span>
              <MeterBar value={card.spread[g]} max={grades.premises} />
              <span className={cn(numeric, card.spread[g] ? "text-foreground" : "text-faint")}>{card.spread[g]}</span>
            </li>
          ))}
          {card.not_graded > 0 && (
            <li className="grid grid-cols-[5.5rem_1fr_1.5rem] items-center gap-2 text-xs">
              <span className="text-faint">Not graded</span>
              <MeterBar value={card.not_graded} max={grades.premises} slot={null} />
              <span className={cn(numeric, "text-faint")}>{card.not_graded}</span>
            </li>
          )}
        </ul>
        {card.highest && grades.premises > 1 && (
          <p className="text-xs text-muted-foreground">
            {GRADE_WORD[card.highest]} at {where.map((p) => `${p.number}. ${p.address}`).join("; ")}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function GradesPanel({ submission: s, can }: PanelProps) {
  const queryClient = useQueryClient();
  const found = useQuery(gradesQuery(s.id));
  const fetch = useMutation({
    mutationFn: () => api.requestGrades(s.id),
    onSuccess: (next) => {
      queryClient.setQueryData(["property", s.id, "grades"], next);
      void queryClient.invalidateQueries({ queryKey: ["activity", s.id] });
    },
  });
  if (found.isError) return <Failed what="the hazard and crime grades" error={found.error} />;
  if (!found.data) return <Loading what="the hazard and crime grades" />;
  const g = found.data;
  const hazards = g.cards.filter((c) => c.kind === "hazard");
  const crimes = g.cards.filter((c) => c.kind === "crime");
  const moved = g.by_premises.filter((p) => p.address_changed);
  const ungraded = g.by_premises.filter((p) => Object.keys(p.grades).length === 0 && !p.address_changed);
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
          <div className="space-y-1">
            <CardTitle>Hazard and crime grades</CardTitle>
            <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              {g.synthetic && <Tag>Synthetic</Tag>}
              {g.fetched_at ? (
                <span>
                  Fetched {formatDateTime(g.fetched_at)}
                  {g.requested_by ? ` by ${g.requested_by}` : ""} from {g.source_name}
                  {g.fetches > 1 ? ` · fetched ${g.fetches} times` : ""}
                </span>
              ) : (
                <span>Not fetched yet</span>
              )}
            </p>
          </div>
          {can("request_location_grades") && (
            <span className="inline-flex items-center gap-2">
              {fetch.isPending && <Working>Fetching</Working>}
              <Button variant="outline" size="sm" onClick={() => fetch.mutate()} disabled={fetch.isPending}>
                {g.fetched_at ? "Refresh" : "Fetch grades"}
              </Button>
            </span>
          )}
        </CardHeader>
        <CardContent className="space-y-2">
          {fetch.error && (
            <Notice kind="failed" role="alert">
              {fetch.error.message}
            </Notice>
          )}
          {g.synthetic && (
            <p className="text-xs text-faint">
              Synthetic: a stand-in for an outside source, grading each premises from its place in the
              invented world. Grades inform; no rule reads them.
            </p>
          )}
          {!g.fetched_at ? (
            <p className="text-muted-foreground">
              No grades have been fetched for these premises.
              {!can("request_location_grades") && " They can be fetched while the submission is in review."}
            </p>
          ) : (
            <p className="text-muted-foreground">
              Each card gives the highest grade and how the {plural(g.premises, "premises", "premises")} spread
              across the grades.
            </p>
          )}
          {g.fetched_at && ungraded.length > 0 && (
            <ul className="space-y-1">
              {ungraded.map((p) => (
                <li key={p.location_id}>
                  <Marked kind="waiting" className="text-muted-foreground">
                    Premises {p.number} ({p.address}) has no grade
                    {p.not_graded_reason
                      ? `: ${p.not_graded_reason}. Correct the address on the review screen, then refresh`
                      : ": it was added after the grades were fetched. Refresh to grade it"}
                  </Marked>
                </li>
              ))}
            </ul>
          )}
          {moved.length > 0 && (
            <Marked kind="waiting" className="text-muted-foreground">
              {moved.map((p) => `Premises ${p.number}`).join(", ")}: the address changed after the grades were
              fetched. Refresh to grade it again.
            </Marked>
          )}
        </CardContent>
      </Card>
      {g.fetched_at && (
        <>
          <section aria-label="Hazards" className="space-y-2">
            <h3 className="text-muted-foreground">Hazards</h3>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {hazards.map((c) => (
                <GradeCardView key={c.subject} card={c} grades={g} />
              ))}
            </div>
          </section>
          <section aria-label="Crime" className="space-y-2">
            <h3 className="text-muted-foreground">Crime</h3>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {crimes.map((c) => (
                <GradeCardView key={c.subject} card={c} grades={g} />
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
GradesPanel.queries = (id: string) => [gradesQuery(id)];

// -- the overview card -----------------------------------------------------------------------

function InsuredValuesCard({ submission: s }: PanelProps) {
  const found = useQuery(gradesQuery(s.id));
  const buildings = s.locations.reduce((n, l) => n + l.buildings.length, 0);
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
          <p className="text-lg tabular-nums">{formatMoney(s.total_insured_value)}</p>
        ) : (
          <>
            <p className="text-lg">unknown</p>
            {/* The topic's own sum knows whether anything was given ("at least $0"). */}
            {(total ? total.given > 0 : Number(s.known_insured_value) > 0) && (
              <Marked kind="waiting" className="text-muted-foreground">
                At least {formatMoney(s.known_insured_value)}: some values were not given
              </Marked>
            )}
          </>
        )}
        <p className="text-muted-foreground">
          {plural(s.locations.length, "premises", "premises")}, {plural(buildings, "building")}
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

// -- registration ----------------------------------------------------------------------------

const hasProperty = (s: PanelProps["submission"]) => s.lines.includes("property");

/** Property's topics, added in `index.tsx` with one line; "premises" takes over the
 * contract's display-only topic in its place. */
export const PROPERTY_TOPICS: Topic[] = [
  {
    key: "premises",
    label: "Premises",
    content: PremisesPanel,
    hasData: (s) => s.locations.length > 0,
  },
  { key: "insured_values", label: "Insured values", content: InsuredValuesPanel, hasData: hasProperty },
  { key: "construction", label: "Construction and protection", content: ConstructionPanel, hasData: hasProperty },
  {
    key: "grades",
    label: "Hazard and crime grades",
    content: GradesPanel,
    hasData: (s) => hasProperty(s) && s.locations.length > 0,
  },
];

/** The overview's Insured values card, replacing the contract's in its place. */
export const PROPERTY_CARD: OverviewCard = {
  key: "insured_values",
  card: InsuredValuesCard,
  shows: hasProperty,
};

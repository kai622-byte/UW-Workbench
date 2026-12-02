/**
 * Premises, a part of Property exposures: the premises table, its filters and the value
 * range, the map, and premises added, removed (with a reason) and restored by a person (depth contract DP12).
 * A removed premises stays in the table, struck through, after the others; it counts in
 * no total, chart or count.
 */

import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, ExternalLink } from "lucide-react";
import { useMemo, useState, type FormEvent, type ReactNode } from "react";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  Pager,
  SavedViews,
  useDataTable,
} from "@/components/DataTable";
import { matchingRows } from "@/components/table-export";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { UsMap } from "@/components/ui/map";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import {
  api,
  type PremisesQuery,
  type PremisesRow,
  type PremisesSort,
  type Sprinklered,
  type ValueSum,
} from "@/lib/api";
import { formatNumber, label, plural } from "@/lib/format";
import { addressWords, satelliteViewUrl } from "@/lib/maps";
import { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { type PanelProps } from "../shared";
import { PremisesBuildings } from "./buildings";
import { SPRINKLERED_WORD, Sum } from "./common";
import { AddPremises, RemoveRow, RestoreButton, removalText } from "./rows";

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

export function AddressCell({ row }: { row: PremisesRow }) {
  const href = satelliteViewUrl(row);
  const lines = (
    <>
      {row.street}
      {href && <ExternalLink aria-hidden className="ml-1 inline size-3 align-baseline" />}
      <span className={cn("block text-xs", !href && "text-muted-foreground")}>
        {row.city} {row.state} {row.postal_code}
      </span>
    </>
  );
  if (!href) return <span className="block min-w-44">{lines}</span>;
  const words = `Open ${addressWords(row)} in Google Maps, satellite view (opens a new tab)`;
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      title={words}
      aria-label={words}
      onClick={(event) => event.stopPropagation()}
      className="link block min-w-44"
    >
      {lines}
    </a>
  );
}

interface RowActions {
  canRemove: boolean;
  canRestore: boolean;
  onRemove: (row: PremisesRow) => void;
  restore: (row: PremisesRow) => ReactNode;
}

function premisesColumns(open: string, onOpen: (id: string) => void, acts: RowActions) {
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
            <span className="text-muted-foreground">· {plural(p.buildings.filter((b) => !b.removal).length, "building")}</span>
          </button>
        );
      },
    }),
    premisesHelper.accessor("address", {
      header: "Address",
      cell: ({ row }) => <AddressCell row={row.original} />,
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
    premisesHelper.display({
      id: "actions",
      header: "",
      enableHiding: false,
      cell: ({ row }) => {
        const p = row.original;
        if (p.removal)
          return (
            // An inline block: the row's strike-through stops at its edge, so the reason
            // and Restore read plainly.
            <span className="inline-block min-w-48 text-xs">
              <span className="block text-muted-foreground">{removalText(p.removal)}</span>
              {acts.canRestore && acts.restore(p)}
            </span>
          );
        return acts.canRemove ? (
          <Button variant="link" size="sm" className="h-auto px-0 text-xs" onClick={() => acts.onRemove(p)} aria-label={`Remove premises ${p.number}`}>
            Remove…
          </Button>
        ) : null;
      },
    }),
  ]);
}

export function PremisesPanel({ submission: s, can, onChanged }: PanelProps) {
  const url = useUrlState();
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<PremisesRow | null>(null);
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
  // The premises that count, for the map: kept while the file is unchanged, so the map
  // does not redraw on every click.
  const places = useMemo(
    () =>
      s.locations
        .filter((loc) => !loc.removed_at)
        .map((loc) => ({
          id: loc.id,
          mark: String(loc.number),
          label: `Premises ${loc.number}: ${loc.street}, ${loc.city} ${loc.state}`,
          latitude: loc.latitude,
          longitude: loc.longitude,
        })),
    [s.locations],
  );
  const shaded = useMemo(
    () => Object.fromEntries(s.locations.filter((loc) => !loc.removed_at && loc.state).map((loc) => [loc.state, 1 as const])),
    [s.locations],
  );
  const acts: RowActions = {
    canRemove: can("remove_row"),
    canRestore: can("restore_row"),
    onRemove: (row) => setRemoving(row),
    restore: (row) => (
      <RestoreButton
        submissionId={s.id}
        what={`premises ${row.number}`}
        restore={() => api.restoreRow(s.id, "locations", row.location_id)}
        onChanged={onChanged}
      />
    ),
  };
  const table = useDataTable({
    columns: premisesColumns(open, (id) => update({ premises: id }), acts),
    data: list.data?.rows ?? NO_ROWS,
    url,
    defaultSort: "total",
  });
  // Never blank: a known sum, "at least" what was given, or "unknown".
  const money = (v: ValueSum) => v.value ?? (v.given > 0 ? `at least ${v.at_least}` : "unknown");
  const exportRows = () =>
    matchingRows({
      pageSize: 500,
      page: async (next, page_size) => {
        const part = await api.premises(s.id, { ...query, page: next, page_size });
        return { rows: part.rows, matching: part.matched };
      },
      header: ["Premises", "Street", "City", "State", "Postal code", "Insured value", "Building", "Contents",
        "Business income", "Area (sq ft)", "Year built", "Stories", "Construction", "Sprinklered",
        "Buildings", "Removed"], // prettier-ignore
      cells: (r) => [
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
        String(r.buildings.filter((b) => !b.removal).length),
        r.removal ? removalText(r.removal) : "",
      ],
    });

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
          {can("add_row") && !adding && (
            <Button variant="outline" size="sm" onClick={() => setAdding(true)}>
              Add a premises
            </Button>
          )}
          <SavedViews screen="premises" url={url} />
          <ColumnChooser table={table} />
          <ExportButton filename={`${s.reference}-premises.csv`} load={exportRows} />
        </span>
      </div>

      {adding && <AddPremises submissionId={s.id} onChanged={onChanged} onClose={() => setAdding(false)} />}
      {removing && (
        <RemoveRow
          key={removing.location_id}
          submissionId={s.id}
          what={`premises ${removing.number} (${removing.address})`}
          consequence={`It stays on the file, struck through, and leaves every total, chart, count and rule${
            removing.buildings.some((b) => !b.removal) ? `, with its ${plural(removing.buildings.filter((b) => !b.removal).length, "building")}` : ""
          }.`}
          remove={(reason) => api.removeRow(s.id, "locations", removing.location_id, reason)}
          onChanged={onChanged}
          onClose={() => setRemoving(null)}
        />
      )}

      <DataTable
        table={table}
        label="Premises"
        empty={data.total + data.removed === 0 ? "No premises on this submission." : "No premises match these filters."}
        rowClassName={(row) => (row.removal ? "text-muted-foreground line-through" : undefined)}
      />
      <Pager page={page} pageSize={PAGE_SIZE} total={data.matched} onPage={(p) => update({ page: p > 1 ? String(p) : "" })} className="text-muted-foreground" />
      <p className="text-xs text-muted-foreground">
        {filtered ? `${data.matched} of ${data.total + data.removed} premises` : plural(data.total, "premises", "premises")}
        {data.removed > 0 ? ` · ${data.removed} removed, struck through, counted in no total` : ""}
        {data.unknown_value_left_out > 0
          ? `. ${plural(data.unknown_value_left_out, "premises", "premises")} with an unknown insured value left out by the value range`
          : ""}
        . Open a premises to see its buildings.
      </p>

      {chosen && <PremisesBuildings key={chosen.location_id} premises={chosen} submissionId={s.id} can={can} onChanged={onChanged} />}

      {places.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Where the premises are</CardTitle>
          </CardHeader>
          <CardContent>
            <UsMap
              label={`Map of the premises of ${s.reference}`}
              places={places}
              stateNames
              shaded={shaded}
              countyLinesIn={Object.keys(shaded)}
              placeCountyStep={3}
              zoomable
              backWords="Back to the premises"
              startWords="The premises"
              note="States holding premises are shaded; the counties holding them are darker."
              className="max-w-[calc(70vh*975/610)]"
            />
          </CardContent>
        </Card>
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

/**
 * The profitability table panel of the CUO view (`m2c-triage`): read the current table,
 * searched, filtered and sorted by the API, and load a new one from a CSV file. A load
 * replaces the table and is logged; it needs no approval (contract P16). The table holds
 * a tier label and a note per line, state and industry type, never a premium.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useRef, useState } from "react";

import {
  columnHelper,
  ColumnChooser,
  DataTable,
  ExportButton,
  Pager,
  useDataTable,
} from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type ProfitabilityQuery, type ProfitabilityRow } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, label } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

type Row = ProfitabilityRow & { industry_type_name: string | null };
const helper = columnHelper<Row>();
const columns = helper.columns([
  helper.accessor("line", { header: "Line", cell: ({ getValue }) => label(getValue()) }),
  helper.accessor("state", { header: "State" }),
  helper.accessor("industry_type_key", {
    id: "industry_type",
    header: "Industry type",
    cell: ({ row }) =>
      row.original.industry_type_name ?? (
        <span>
          {row.original.industry_type_key}{" "}
          <span className="text-faint">(not in the current appetite guide)</span>
        </span>
      ),
  }),
  helper.accessor("tier", { header: "Tier", cell: ({ getValue }) => `Tier ${getValue()}` }),
  helper.accessor("note", {
    header: "Note",
    enableSorting: false,
    cell: ({ getValue }) => getValue() ?? <span className="text-faint">None</span>,
  }),
]);
const NO_ROWS: Row[] = [];
const PAGE_SIZE = 50;
const LINES = ["general_liability", "commercial_auto", "workers_compensation", "excess", "property"];

function LoadForm() {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [synthetic, setSynthetic] = useState(true);
  const load = useMutation({
    mutationFn: (file: File) => api.loadProfitability(file, synthetic),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["config", "profitability"] }),
  });
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          aria-label="Profitability table file"
          className="sr-only"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) load.mutate(file);
            event.target.value = "";
          }}
        />
        <Button variant="outline" size="sm" disabled={load.isPending} onClick={() => input.current?.click()}>
          <Upload aria-hidden />
          {load.isPending ? "Loading…" : "Load a new table"}
        </Button>
        <label className="inline-flex items-center gap-2 text-muted-foreground">
          <input type="checkbox" checked={synthetic} onChange={(event) => setSynthetic(event.target.checked)} />
          The file is synthetic (invented)
        </label>
        {load.isPending && <Working>Loading</Working>}
        {load.data && !load.isPending && (
          <Marked kind="done">
            Loaded {load.data.row_count} rows from {load.data.filename}
          </Marked>
        )}
      </div>
      <p className="text-xs text-faint">
        A CSV file with the columns line, state, industry_type, tier and note. It replaces the current table at
        once, and the load is logged. Scores change when the submissions are re-scored.
      </p>
      {load.error && (
        <div role="alert" className="max-w-2xl">
          {load.error.message.split("\n").map((line, index) => (
            <Notice key={index} kind={index === 0 ? "failed" : "waiting"} className="text-sm">
              {line}
            </Notice>
          ))}
        </div>
      )}
    </div>
  );
}

export function ProfitabilityPanel() {
  const { user } = useAuth();
  const url = useUrlState();
  const { get, update } = url;
  const page = Math.max(1, Number(get("page")) || 1);
  const [search, setSearch] = useState(get("q"));
  const query: ProfitabilityQuery = {
    q: get("q"),
    line: get("line"),
    state: get("state"),
    tier: get("tier"),
    sort: get("sort") || "line",
    order: get("order") === "desc" ? "desc" : "asc",
    page,
    page_size: PAGE_SIZE,
  };
  const table = useQuery({
    queryKey: ["config", "profitability", query],
    queryFn: () => api.profitability(query),
    placeholderData: keepPreviousData,
  });
  const loads = useQuery({ queryKey: ["config", "profitability", "loads"], queryFn: api.profitabilityLoads });
  const dataTable = useDataTable({ columns, data: table.data?.items ?? NO_ROWS, url, defaultSort: "line" });
  const filter = (changes: Record<string, string>) => update({ ...changes, page: "" });
  const canLoad = user?.permissions.includes("config:edit") ?? false;
  const current = table.data?.load;

  async function exportRows(): Promise<string[][]> {
    const rows: ProfitabilityRow[] = [];
    for (let next = 1; ; next++) {
      const result = await api.profitability({ ...query, page: next, page_size: 500 });
      rows.push(...result.items);
      if (rows.length >= result.total || result.items.length === 0) break;
    }
    return [
      ["line", "state", "industry_type", "tier", "note"],
      ...rows.map((r) => [r.line, r.state, r.industry_type_key, r.tier, r.note ?? ""]),
    ];
  }

  return (
    <div className="space-y-4">
      <div>
        <h2 className="type-section-header">Profitability table</h2>
        <p className="text-muted-foreground">
          A tier for each line, governing state and industry type, which triage looks up for each requested
          line. It never holds or estimates a premium.
        </p>
      </div>
      {current ? (
        <p className="flex flex-wrap items-center gap-2 text-muted-foreground">
          Loaded from {current.filename}
          {current.loaded_by ? ` by ${current.loaded_by.name}` : " by the seed"} {formatDateTime(current.loaded_at)}
          , {current.row_count} rows
          {current.synthetic && <Tag>Synthetic</Tag>}
        </p>
      ) : (
        table.isSuccess && <Notice kind="waiting">No table is loaded: no line has a profitability tier.</Notice>
      )}
      {table.data && table.data.tiers_without_points.length > 0 && (
        <Notice kind="waiting">
          The current score settings give no points to tier {table.data.tiers_without_points.join(", ")}: lines
          with it show no tier until the settings do.
        </Notice>
      )}
      {canLoad && <LoadForm />}

      <div className="flex flex-wrap items-center gap-2">
        <Input
          aria-label="Search industry type or note"
          placeholder="Search industry type or note"
          className="w-full sm:w-64"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") filter({ q: search.trim() });
          }}
          onBlur={() => filter({ q: search.trim() })}
        />
        <NativeSelect aria-label="Line" value={get("line")} onChange={(event) => filter({ line: event.target.value })}>
          <option value="">All lines</option>
          {LINES.map((line) => (
            <option key={line} value={line}>
              {label(line)}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect aria-label="State" value={get("state")} onChange={(event) => filter({ state: event.target.value })}>
          <option value="">All states</option>
          {table.data?.states.map((state) => (
            <option key={state} value={state}>
              {state}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect aria-label="Tier" value={get("tier")} onChange={(event) => filter({ tier: event.target.value })}>
          <option value="">All tiers</option>
          {table.data?.tiers.map((tier) => (
            <option key={tier} value={tier}>
              Tier {tier}
            </option>
          ))}
        </NativeSelect>
        <span className="ml-auto inline-flex items-center gap-2">
          <ColumnChooser table={dataTable} />
          <ExportButton filename="profitability-table.csv" load={exportRows} />
        </span>
      </div>
      <DataTable
        table={dataTable}
        label="Profitability table"
        error={table.isError ? `Could not load the table: ${table.error.message}` : null}
        empty={table.isPending ? "Loading…" : "No rows match."}
      />
      {table.data && (
        <Pager
          page={page}
          pageSize={PAGE_SIZE}
          total={table.data.total}
          onPage={(next) => update({ page: next === 1 ? "" : String(next) })}
        />
      )}
      {loads.data && loads.data.loads.length > 1 && (
        <details>
          <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
            Earlier loads ({loads.data.loads.length - 1})
          </summary>
          <ul className="mt-2 space-y-1 text-muted-foreground">
            {loads.data.loads
              .filter((x) => !x.is_current)
              .map((x) => (
                <li key={x.id}>
                  {x.filename}, {x.row_count} rows, {formatDateTime(x.loaded_at)}
                  {x.loaded_by ? ` by ${x.loaded_by.name}` : ""}
                  {x.synthetic ? ", synthetic" : ""}
                </li>
              ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/**
 * Producers: brokers, and their producers, on the shared table: submissions, quoted,
 * bound and the rates, each defined in words. A broker's hit ratio is triage's own
 * (`m2c-triage`), over its 24 months whatever the period here, with "not enough history"
 * below the minimum number of quotes.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  Pager,
  useDataTable,
} from "@/components/DataTable";
import { Input } from "@/components/ui/input";
import { Unknown } from "@/components/ui/states";
import { api, type PortfolioQuery, type ProducerQuery, type ProducerRow } from "@/lib/api";
import type { useUrlState } from "@/lib/url-state";

import { percent } from "./filters";
import { CountLink, Rate, SyntheticNote } from "./parts";

type UrlState = ReturnType<typeof useUrlState>;
const PAGE_SIZE = 25;
const NO_ROWS: ProducerRow[] = [];

const DEFINITIONS = [
  ["Quote rate", "quoted of submissions"],
  ["Bind rate", "bound of quoted, which is the hit ratio for the submissions here"],
  ["Bound of submissions", "bound of all submissions"],
  ["Hit ratio (24 months)", "triage's figure for the broker: bound of quoted over the 24 months to today, whatever the period here"],
] as const; // prettier-ignore

function columnsFor(bar: PortfolioQuery, brokers: boolean) {
  const helper = columnHelper<ProducerRow>();
  return helper.columns([
    helper.accessor("name", {
      header: brokers ? "Broker" : "Producer",
      enableHiding: false,
      cell: ({ getValue }) => <div className="min-w-40">{getValue()}</div>,
    }),
    ...(brokers
      ? []
      : [
          helper.accessor((row) => row.broker.name, {
            id: "broker",
            header: "Broker",
          }),
        ]),
    helper.accessor("submissions", {
      header: "Submissions",
      sortDescFirst: true,
      cell: ({ row }) => (
        <CountLink bar={bar} queue={row.original.queue} count={row.original.submissions} label={`submissions from ${row.original.name}`} />
      ),
    }),
    helper.accessor("quoted", {
      header: "Quoted",
      sortDescFirst: true,
      cell: ({ row }) => (
        <CountLink bar={bar} queue={row.original.quoted_queue} count={row.original.quoted} label={`quoted from ${row.original.name}`} />
      ),
    }),
    helper.accessor("bound", {
      header: "Bound",
      sortDescFirst: true,
      cell: ({ row }) => (
        <CountLink bar={bar} queue={row.original.bound_queue} count={row.original.bound} label={`bound from ${row.original.name}`} />
      ),
    }),
    helper.accessor("quote_rate", {
      header: "Quote rate",
      sortDescFirst: true,
      cell: ({ getValue }) => <Rate value={getValue()} none="no submissions" />,
    }),
    helper.accessor("bind_rate", {
      header: "Bind rate",
      sortDescFirst: true,
      cell: ({ getValue }) => <Rate value={getValue()} />,
    }),
    helper.accessor("bound_of_submissions", {
      header: "Bound of submissions",
      sortDescFirst: true,
      cell: ({ getValue }) => <Rate value={getValue()} none="no submissions" />,
    }),
    ...(brokers
      ? [
          helper.accessor((row) => row.hit_ratio?.ratio ?? null, {
            id: "hit_ratio",
            header: "Hit ratio (24 months)",
            enableSorting: false,
            cell: ({ row }) => {
              const h = row.original.hit_ratio;
              if (!h) return <Unknown />;
              return (
                <span title={row.original.hit_ratio_words ?? undefined} className="whitespace-nowrap">
                  <span className="tabular-nums">
                    {h.binds} of {h.quotes}
                    {h.ratio !== null && ` (${percent(h.ratio)})`}
                  </span>
                  {!h.enough_history && <span className="ml-2 text-xs text-faint">not enough history</span>}
                </span>
              );
            },
          }),
        ]
      : []),
  ]);
}

export function ProducersView({ bar, url }: { bar: PortfolioQuery; url: UrlState }) {
  const brokers = url.get("of") !== "producers";
  const page = Math.max(1, Number(url.get("page")) || 1);
  const q = url.get("q");
  const [search, setSearch] = useState(q);
  const [shownQ, setShownQ] = useState(q);
  if (q !== shownQ) {
    setShownQ(q);
    setSearch(q);
  }
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const query: ProducerQuery = {
    q,
    sort: url.get("sort") || "submissions",
    order: url.get("order") === "asc" ? "asc" : "desc",
    page,
    page_size: PAGE_SIZE,
  };
  const load = brokers ? api.portfolioBrokers : api.portfolioProducers;
  const result = useQuery({
    queryKey: ["portfolio", brokers ? "brokers" : "producers", bar, query],
    queryFn: () => load(bar, query),
    placeholderData: keepPreviousData,
  });
  const table = useDataTable({
    columns: columnsFor(bar, brokers),
    data: result.data?.items ?? NO_ROWS,
    url,
    defaultSort: "submissions",
  });

  async function exportRows(): Promise<string[][]> {
    const rows: ProducerRow[] = [];
    for (let next = 1; ; next++) {
      const got = await load(bar, { ...query, page: next, page_size: 200 });
      rows.push(...got.items);
      if (rows.length >= got.total || got.items.length === 0) break;
    }
    const rate = (v: string | null) => (v === null ? "" : percent(v));
    return [
      [
        brokers ? "Broker" : "Producer", ...(brokers ? [] : ["Broker"]), "Submissions", "Quoted",
        "Bound", "Quote rate", "Bind rate", "Bound of submissions",
        ...(brokers ? ["Hit ratio binds (24 months)", "Hit ratio quotes (24 months)", "Enough history"] : []),
      ], // prettier-ignore
      ...rows.map((r) => [
        r.name, ...(brokers ? [] : [r.broker.name]), String(r.submissions), String(r.quoted),
        String(r.bound), rate(r.quote_rate), rate(r.bind_rate), rate(r.bound_of_submissions),
        ...(brokers && r.hit_ratio
          ? [String(r.hit_ratio.binds), String(r.hit_ratio.quotes), r.hit_ratio.enough_history ? "yes" : "no"]
          : brokers ? ["", "", ""] : []),
      ]), // prettier-ignore
    ];
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <nav aria-label="Brokers or producers" className="inline-flex gap-1 rounded-md border p-0.5">
          {(["brokers", "producers"] as const).map((of) => (
            <button
              key={of}
              type="button"
              aria-current={(of === "brokers") === brokers ? "page" : undefined}
              onClick={() => url.update({ of: of === "brokers" ? "" : of, page: "", sort: "", order: "" })}
              className={
                (of === "brokers") === brokers
                  ? "rounded-sm bg-accent px-3 py-1 text-foreground"
                  : "rounded-sm px-3 py-1 text-muted-foreground hover:text-foreground"
              }
            >
              {of === "brokers" ? "Brokers" : "Producers"}
            </button>
          ))}
        </nav>
        <div className="relative w-full sm:w-64">
          <Search aria-hidden className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            aria-label={brokers ? "Search brokers" : "Search producers or brokers"}
            placeholder={brokers ? "Search brokers" : "Search producers or brokers"}
            className="pl-8"
            value={search}
            onChange={(event) => {
              const value = event.target.value;
              setSearch(value);
              clearTimeout(timer.current);
              timer.current = setTimeout(() => url.update({ q: value.trim(), page: "" }), 250);
            }}
          />
        </div>
        <span className="ml-auto inline-flex flex-wrap items-center gap-2">
          <ColumnChooser table={table} />
          <ExportButton filename={brokers ? "portfolio-brokers.csv" : "portfolio-producers.csv"} load={exportRows} />
        </span>
      </div>
      {result.data && <SyntheticNote count={result.data.synthetic} />}
      <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,260px),1fr))] gap-x-6 gap-y-1 text-sm">
        {DEFINITIONS.filter(([name]) => brokers || !name.startsWith("Hit ratio")).map(([name, words]) => (
          <div key={name}>
            <dt className="inline text-foreground">{name}: </dt>
            <dd className="inline text-muted-foreground">{words}.</dd>
          </div>
        ))}
      </dl>
      <DataTable
        table={table}
        label={brokers ? "Brokers" : "Producers"}
        error={result.isError ? `Could not load the ${brokers ? "brokers" : "producers"}: ${result.error.message}` : null}
        empty={result.isLoading ? "Loading…" : "No submissions match these filters."}
      />
      {result.data && (
        <Pager
          page={page}
          pageSize={PAGE_SIZE}
          total={result.data.total}
          onPage={(next) => url.update({ page: next === 1 ? "" : String(next) })}
        />
      )}
    </div>
  );
}

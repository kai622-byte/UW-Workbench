/**
 * Producers: brokers, their offices and their producers, on the shared table:
 * submissions, quoted, bound and the rates, each defined in words, with the indications
 * counted on their own beside the quotes (`m5g-portfolio`). A broker's hit ratio is triage's own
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
import { CountLink, PerIndication, Rate, RatioWords, SyntheticNote } from "./parts";

type UrlState = ReturnType<typeof useUrlState>;
const PAGE_SIZE = 25;
const NO_ROWS: ProducerRow[] = [];

type Of = "brokers" | "offices" | "producers";
const OF_WORDS: Record<Of, string> = { brokers: "Brokers", offices: "Offices", producers: "Producers" };
const ONE_WORD: Record<Of, string> = { brokers: "Broker", offices: "Office", producers: "Producer" };

const DEFINITIONS = [
  ["Quote rate", "quoted of submissions"],
  ["Bind rate", "bound of quoted, which is the hit ratio for the submissions here"],
  ["Bound of submissions", "bound of all submissions"],
  ["Hit ratio (24 months)", "triage's figure for the broker: bound of quoted over the 24 months to today, whatever the period here"],
  ["Indicated", "submissions with a recorded indication; an indication is never a quote"],
  ["Indicated to quoted", "of the indications, those that became a quote (indicated to bound likewise)"],
  ["Quoted per indication", "every quote, for each indication"],
] as const; // prettier-ignore

function columnsFor(bar: PortfolioQuery, of: Of) {
  const brokers = of === "brokers";
  const helper = columnHelper<ProducerRow>();
  return helper.columns([
    helper.accessor("name", {
      header: ONE_WORD[of],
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
    helper.accessor((row) => row.indications?.indicated.count ?? 0, {
      id: "indicated",
      header: "Indicated",
      enableSorting: false,
      cell: ({ row }) => {
        const i = row.original.indications;
        return i ? (
          <CountLink bar={bar} queue={i.indicated.queue} count={i.indicated.count} label={`indicated from ${row.original.name}`} />
        ) : null;
      },
    }),
    helper.accessor((row) => row.indications?.to_quoted.value ?? null, {
      id: "indicated_to_quoted",
      header: "Indicated to quoted",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.indications ? (
          <RatioWords
            ratio={row.original.indications.to_quoted}
            none="no indications"
            opens={{ bar, part: row.original.indications.indicated_quoted.queue, whole: row.original.indications.indicated.queue, label: `indicated to quoted from ${row.original.name}` }}
          />
        ) : null,
    }),
    helper.accessor((row) => row.indications?.to_bound.value ?? null, {
      id: "indicated_to_bound",
      header: "Indicated to bound",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.indications ? (
          <RatioWords
            ratio={row.original.indications.to_bound}
            none="no indications"
            opens={{ bar, part: row.original.indications.indicated_bound.queue, whole: row.original.indications.indicated.queue, label: `indicated to bound from ${row.original.name}` }}
          />
        ) : null,
    }),
    helper.accessor((row) => row.indications?.quoted_per_indication.value ?? null, {
      id: "quoted_per_indication",
      header: "Quoted per indication",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.indications ? <PerIndication bar={bar} indications={row.original.indications} label={`quoted per indication from ${row.original.name}`} /> : null,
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
  const of: Of = url.get("of") === "producers" ? "producers" : url.get("of") === "offices" ? "offices" : "brokers";
  const brokers = of === "brokers";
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
  const load = { brokers: api.portfolioBrokers, offices: api.portfolioOffices, producers: api.portfolioProducers }[of];
  const result = useQuery({
    queryKey: ["portfolio", of, bar, query],
    queryFn: () => load(bar, query),
    placeholderData: keepPreviousData,
  });
  const table = useDataTable({
    columns: columnsFor(bar, of),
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
        ONE_WORD[of], ...(brokers ? [] : ["Broker"]), "Submissions", "Quoted",
        "Bound", "Quote rate", "Bind rate", "Bound of submissions", "Indicated",
        "Indicated then quoted", "Indicated then bound",
        ...(brokers ? ["Hit ratio binds (24 months)", "Hit ratio quotes (24 months)", "Enough history"] : []),
      ], // prettier-ignore
      ...rows.map((r) => [
        r.name, ...(brokers ? [] : [r.broker.name]), String(r.submissions), String(r.quoted),
        String(r.bound), rate(r.quote_rate), rate(r.bind_rate), rate(r.bound_of_submissions),
        String(r.indications?.indicated.count ?? ""), String(r.indications?.indicated_quoted.count ?? ""),
        String(r.indications?.indicated_bound.count ?? ""),
        ...(brokers && r.hit_ratio
          ? [String(r.hit_ratio.binds), String(r.hit_ratio.quotes), r.hit_ratio.enough_history ? "yes" : "no"]
          : brokers ? ["", "", ""] : []),
      ]), // prettier-ignore
    ];
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <nav aria-label="Brokers, offices or producers" className="inline-flex gap-1 rounded-md border p-0.5">
          {(["brokers", "offices", "producers"] as const).map((choice) => (
            <button
              key={choice}
              type="button"
              aria-current={choice === of ? "page" : undefined}
              onClick={() => url.update({ of: choice === "brokers" ? "" : choice, page: "", sort: "", order: "" })}
              className={
                choice === of
                  ? "rounded-sm bg-accent px-3 py-1 font-semibold text-foreground"
                  : "rounded-sm px-3 py-1 text-muted-foreground hover:text-foreground"
              }
            >
              {OF_WORDS[choice]}
            </button>
          ))}
        </nav>
        <div className="relative w-full sm:w-64">
          <Search aria-hidden className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            aria-label={brokers ? "Search brokers" : `Search ${of} or brokers`}
            placeholder={brokers ? "Search brokers" : `Search ${of} or brokers`}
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
          <ExportButton filename={`portfolio-${of}.csv`} load={exportRows} />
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
        label={OF_WORDS[of]}
        error={result.isError ? `Could not load the ${of}: ${result.error.message}` : null}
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

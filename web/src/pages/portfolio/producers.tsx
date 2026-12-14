/**
 * Producers: brokers, their offices and their producers, on the shared table:
 * submissions, quoted, bound and the rates, each defined in words, with the indications
 * counted on their own beside the quotes. A broker's hit ratio is triage's own,
 * over its 24 months whatever the period here, with "not enough history"
 * below the minimum number of quotes.
 */

import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  Pager,
  TableToolbar,
  useDataTable,
} from "@/components/DataTable";
import { matchingRows } from "@/components/table-export";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { Unknown } from "@/components/ui/states";
import { api, type PortfolioQuery, type ProducerQuery, type ProducerRow } from "@/lib/api";
import { useUrlSearch, type UrlState } from "@/lib/url-state";

import { percent } from "./filters";
import { CountLink, PerIndication, Rate, RatioWords, SyntheticNote } from "./parts";

const PAGE_SIZE = 25;
const NO_ROWS: ProducerRow[] = [];

type Of = "brokers" | "offices" | "producers";
const OF_WORDS: Record<Of, string> = { brokers: "Brokers", offices: "Offices", producers: "Producers" };
const ONE_WORD: Record<Of, string> = { brokers: "Broker", offices: "Office", producers: "Producer" };

const INDICATION_COLUMNS = ["indicated", "indicated_to_quoted", "indicated_to_bound", "quoted_per_indication"];
const DEFINITIONS = [
  ["Quote rate", "Share of submissions quoted."],
  ["Bind rate", "Share of quotes bound in the selected period."],
  ["Bound of submissions", "Share of all submissions bound."],
  ["Hit ratio", "Share of the broker’s quotes bound in the last 24 months, regardless of the selected period."],
  ["Indicated", "Submissions with a recorded indication. An indication alone doesn’t count as a quote."],
  ["Indicated to quoted", "Share of indications that led to quotes."],
  ["Indicated to bound", "Share of indications that led to binds."],
  ["Quoted per indication", "Total quotes divided by total indications."],
] as const;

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
      meta: { numeric: true },
      sortDescFirst: true,
      cell: ({ row }) => (
        <CountLink bar={bar} queue={row.original.queue} count={row.original.submissions} label={`submissions from ${row.original.name}`} />
      ),
    }),
    helper.accessor("quoted", {
      header: "Quoted",
      meta: { numeric: true },
      sortDescFirst: true,
      cell: ({ row }) => (
        <CountLink bar={bar} queue={row.original.quoted_queue} count={row.original.quoted} label={`quoted from ${row.original.name}`} />
      ),
    }),
    helper.accessor("bound", {
      header: "Bound",
      meta: { numeric: true },
      sortDescFirst: true,
      cell: ({ row }) => (
        <CountLink bar={bar} queue={row.original.bound_queue} count={row.original.bound} label={`bound from ${row.original.name}`} />
      ),
    }),
    helper.accessor("quote_rate", {
      header: "Quote rate",
      meta: { numeric: true },
      sortDescFirst: true,
      cell: ({ getValue }) => <Rate value={getValue()} none="no submissions" />,
    }),
    helper.accessor("bind_rate", {
      header: "Bind rate · selected period",
      meta: { numeric: true, className: "whitespace-normal" },
      sortDescFirst: true,
      cell: ({ getValue }) => <Rate value={getValue()} />,
    }),
    helper.accessor("bound_of_submissions", {
      header: "Bound of submissions",
      meta: { numeric: true },
      sortDescFirst: true,
      cell: ({ getValue }) => <Rate value={getValue()} none="no submissions" />,
    }),
    helper.accessor((row) => row.indications?.indicated.count ?? null, {
      id: "indicated",
      header: "Indicated",
      meta: { numeric: true },
      enableSorting: false,
      cell: ({ row }) => {
        const i = row.original.indications;
        return i ? (
          <CountLink bar={bar} queue={i.indicated.queue} count={i.indicated.count} label={`indicated from ${row.original.name}`} />
        ) : <Unknown />;
      },
    }),
    helper.accessor((row) => row.indications?.to_quoted.value ?? null, {
      id: "indicated_to_quoted",
      header: "Indicated to quoted",
      meta: { numeric: true },
      enableSorting: false,
      cell: ({ row }) =>
        row.original.indications ? (
          <RatioWords
            ratio={row.original.indications.to_quoted}
            none="no indications"
            opens={{ bar, part: row.original.indications.indicated_quoted.queue, whole: row.original.indications.indicated.queue, label: `indicated to quoted from ${row.original.name}` }}
          />
        ) : <Unknown />,
    }),
    helper.accessor((row) => row.indications?.to_bound.value ?? null, {
      id: "indicated_to_bound",
      header: "Indicated to bound",
      meta: { numeric: true },
      enableSorting: false,
      cell: ({ row }) =>
        row.original.indications ? (
          <RatioWords
            ratio={row.original.indications.to_bound}
            none="no indications"
            opens={{ bar, part: row.original.indications.indicated_bound.queue, whole: row.original.indications.indicated.queue, label: `indicated to bound from ${row.original.name}` }}
          />
        ) : <Unknown />,
    }),
    helper.accessor((row) => row.indications?.quoted_per_indication.value ?? null, {
      id: "quoted_per_indication",
      header: "Quoted per indication",
      meta: { numeric: true },
      enableSorting: false,
      cell: ({ row }) =>
        row.original.indications ? <PerIndication bar={bar} indications={row.original.indications} label={`quoted per indication from ${row.original.name}`} /> : <Unknown />,
    }),
    ...(brokers
      ? [
          helper.accessor((row) => row.hit_ratio?.ratio ?? null, {
            id: "hit_ratio",
            header: "Hit ratio · last 24 months",
            meta: { numeric: true, className: "whitespace-normal" },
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
  // The page's own address state, the one its saved views replace: a view applied while
  // a search waits wins.
  const { q, text: search, type: onSearch } = useUrlSearch(url);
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
  });
  const indications = url.get("metrics") === "indications";
  const table = useDataTable({
    columns: columnsFor(bar, of),
    data: result.data?.items ?? NO_ROWS,
    url,
    defaultSort: "submissions",
    defaultHidden: indications
      ? ["quote_rate", "bind_rate", "bound_of_submissions", "hit_ratio"]
      : ["bound_of_submissions", ...INDICATION_COLUMNS],
  });

  const rate = (v: string | null) => (v === null ? "" : percent(v));
  const exportRows = () =>
    matchingRows({
      pageSize: 200,
      page: async (next, page_size) => {
        const got = await load(bar, { ...query, page: next, page_size });
        return { rows: got.items, matching: got.total };
      },
      header: [
        ONE_WORD[of], ...(brokers ? [] : ["Broker"]), "Submissions", "Quoted",
        "Bound", "Quote rate", "Bind rate", "Bound of submissions", "Indicated",
        "Indicated then quoted", "Indicated then bound",
        ...(brokers ? ["Hit ratio binds (24 months)", "Hit ratio quotes (24 months)", "Enough history"] : []),
      ], // prettier-ignore
      cells: (r) => [
        r.name, ...(brokers ? [] : [r.broker.name]), String(r.submissions), String(r.quoted),
        String(r.bound), rate(r.quote_rate), rate(r.bind_rate), rate(r.bound_of_submissions),
        String(r.indications?.indicated.count ?? ""), String(r.indications?.indicated_quoted.count ?? ""),
        String(r.indications?.indicated_bound.count ?? ""),
        ...(brokers && r.hit_ratio
          ? [String(r.hit_ratio.binds), String(r.hit_ratio.quotes), r.hit_ratio.enough_history ? "yes" : "no"]
          : brokers ? ["", "", ""] : []),
      ], // prettier-ignore
    });

  return (
    <div className="space-y-4">
      <TableToolbar
        actions={
          <>
            <NativeSelect
              aria-label="Measures"
              value={indications ? "indications" : ""}
              onChange={(event) => url.update({ metrics: event.target.value, hide: "", sort: "", order: "", page: "" })}
            >
              <option value="">Quote and bind rates</option>
              <option value="indications">Indications</option>
            </NativeSelect>
            <ColumnChooser table={table} />
            <ExportButton filename={`portfolio-${of}.csv`} load={exportRows} />
          </>
        }
      >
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
            onChange={(event) => onSearch(event.target.value)}
          />
        </div>
      </TableToolbar>
      {result.data && <SyntheticNote count={result.data.synthetic} />}
      <details>
        <summary className="link cursor-pointer">How these rates work</summary>
        <dl className="mt-2 grid grid-cols-[repeat(auto-fit,minmax(min(100%,260px),1fr))] gap-x-6 gap-y-2 text-sm">
          {DEFINITIONS.filter(([name]) => brokers || name !== "Hit ratio").map(([name, words]) => (
            <div key={name}>
              <dt className="type-subheading">{name}</dt>
              <dd className="text-muted-foreground">{words}</dd>
            </div>
          ))}
        </dl>
      </details>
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

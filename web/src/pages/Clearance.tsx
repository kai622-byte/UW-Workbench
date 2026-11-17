/**
 * The clearance queue: flags waiting on a person, each beside the submission it clashes
 * with and resolved in place with a reason; flags already resolved; and submissions
 * cleared today. Sorting, searching and paging are the API's; the state is in the address.
 */

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  Pager,
  SavedViews,
  useDataTable,
} from "@/components/DataTable";
import { Input } from "@/components/ui/input";
import { Marked } from "@/components/ui/marks";
import { api, type ClearanceQuery, type ClearanceRow, type ClearanceTab } from "@/lib/api";
import { formatDateTime, formatDuration, label } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";
import { Brief, ClearWithoutMinimumForm, ResolveForm } from "@/pages/submission/clearance";

const helper = columnHelper<ClearanceRow>();
const NO_ROWS: ClearanceRow[] = [];
const PAGE_SIZE = 25;

// Column ids that are the API's sort keys: "insured", "received", "waiting".
const thisSubmission = helper.accessor((row) => row.submission.insured_name, {
  id: "insured",
  header: "This submission",
  enableHiding: false,
  cell: ({ row }) => <Brief submission={row.original.submission} />,
});
const received = helper.accessor((row) => row.submission.received_at, {
  id: "received",
  header: "Received",
  cell: ({ getValue }) => <span className="whitespace-nowrap">{formatDateTime(getValue())}</span>,
});
const clashesWith = helper.display({
  id: "other",
  header: "Clashes with",
  cell: ({ row }) => {
    const item = row.original.item;
    if (item?.other) return <Brief submission={item.other} />;
    if (item?.other_insured) return <p>{item.other_insured.legal_name}</p>;
    return <span className="text-faint">Unknown</span>;
  },
});

function WaitingWhy({ row }: { row: ClearanceRow }) {
  const queryClient = useQueryClient();
  const item = row.item!;
  return (
    <div className="max-w-md space-y-3">
      <Marked kind="waiting">{item.why}</Marked>
      {item.can_resolve ? (
      <ResolveForm
        item={item}
        onResolved={() => {
          void queryClient.invalidateQueries({ queryKey: ["clearance"] });
          void queryClient.invalidateQueries({ queryKey: ["submission"] });
          void queryClient.invalidateQueries({ queryKey: ["submissions"] });
        }}
      />
      ) : (
        <p className="text-xs text-faint">
          {item.submission.stage === "ready_for_rating"
            ? "Found after the hand-off: it can no longer be resolved here."
            : "Waiting on a person who may resolve clearance flags."}
        </p>
      )}
    </div>
  );
}

function NotQualifyingWhy({ row }: { row: ClearanceRow }) {
  const queryClient = useQueryClient();
  return (
    <div className="max-w-md space-y-3">
      <Marked kind="waiting">{row.how}</Marked>
      {row.can_clear ? (
        <ClearWithoutMinimumForm
          submissionId={row.submission.id}
          onCleared={() => {
            void queryClient.invalidateQueries({ queryKey: ["clearance"] });
            void queryClient.invalidateQueries({ queryKey: ["submission"] });
            void queryClient.invalidateQueries({ queryKey: ["submissions"] });
          }}
        />
      ) : (
        <p className="text-xs text-faint">Cleared once these arrive, or by a person who may clear it anyway.</p>
      )}
    </div>
  );
}

const COLUMNS = {
  waiting: helper.columns([
    thisSubmission,
    clashesWith,
    helper.display({
      id: "why",
      header: "Why",
      cell: ({ row }) => <WaitingWhy row={row.original} />,
    }),
    helper.accessor((row) => row.item?.raised_at ?? "", {
      id: "waiting",
      header: "Waiting",
      sortDescFirst: true,
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap tabular-nums">{formatDuration(getValue())}</span>
      ),
    }),
    received,
  ]),
  not_qualifying: helper.columns([
    thisSubmission,
    helper.display({
      id: "why",
      header: "What is missing",
      cell: ({ row }) => <NotQualifyingWhy row={row.original} />,
    }),
    helper.accessor((row) => row.submission.received_at, {
      id: "waiting",
      header: "Since received",
      sortDescFirst: true,
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap tabular-nums">{formatDuration(getValue())}</span>
      ),
    }),
    received,
  ]),
  resolved: helper.columns([
    thisSubmission,
    clashesWith,
    helper.display({
      id: "why",
      header: "Why",
      cell: ({ row }) => <p className="max-w-md text-muted-foreground">{row.original.item?.why}</p>,
    }),
    helper.accessor((row) => row.item?.finding.resolved_at ?? "", {
      id: "waiting",
      header: "Resolved",
      sortDescFirst: true,
      cell: ({ row }) => {
        const f = row.original.item?.finding;
        return (
          <div className="max-w-xs space-y-0.5">
            <Marked kind="done">{row.original.item?.resolution_label}</Marked>
            <p className="text-xs text-muted-foreground">
              {f?.resolved_by ? f.resolved_by.name : "The system"}
              {f?.resolved_at ? `, ${formatDateTime(f.resolved_at)}` : ""}
            </p>
            {f?.reason && <p className="text-xs text-muted-foreground">{f.reason}</p>}
          </div>
        );
      },
    }),
    received,
  ]),
  cleared_today: helper.columns([
    thisSubmission,
    helper.accessor((row) => row.cleared_at ?? "", {
      id: "waiting",
      header: "Cleared",
      sortDescFirst: true,
      cell: ({ row }) => (
        <div className="space-y-0.5">
          <Marked kind="done">{row.original.how ?? "Cleared"}</Marked>
          <p className="text-xs text-muted-foreground">
            {row.original.cleared_by}
            {row.original.cleared_at ? `, ${formatDateTime(row.original.cleared_at)}` : ""}
          </p>
        </div>
      ),
    }),
    received,
  ]),
} satisfies Record<ClearanceTab, unknown>;

/** The header's count, in the tab's own words. */
function countWords(tab: ClearanceTab, total: number): string {
  if (tab === "cleared_today") return `${total} cleared`;
  const noun = tab === "not_qualifying" ? "submission" : "flag";
  return `${total} ${noun}${total === 1 ? "" : "s"}`;
}

const TABS: ClearanceTab[] = ["waiting", "not_qualifying", "resolved", "cleared_today"];

export function ClearancePage() {
  const url = useUrlState();
  const { get, update } = url;
  const tab = (TABS.includes(get("tab") as ClearanceTab) ? get("tab") : "waiting") as ClearanceTab;
  const page = Math.max(1, Number(get("page")) || 1);

  const q = get("q");
  const [search, setSearch] = useState(q);
  const [shownQ, setShownQ] = useState(q);
  if (q !== shownQ) {
    setShownQ(q);
    setSearch(q);
  }
  const searchTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(searchTimer.current), []);
  function onSearch(value: string) {
    setSearch(value);
    clearTimeout(searchTimer.current);
    const replacedAt = url.replacements();
    searchTimer.current = setTimeout(() => {
      if (url.replacements() === replacedAt) update({ q: value.trim(), page: "" });
    }, 250);
  }

  const query: ClearanceQuery = {
    tab,
    q,
    sort: get("sort") || "waiting",
    order: get("order") === "asc" ? "asc" : "desc",
    page,
    page_size: PAGE_SIZE,
  };
  const queue = useQuery({
    queryKey: ["clearance", "queue", query],
    queryFn: () => api.clearanceQueue(query),
    placeholderData: keepPreviousData,
  });
  const table = useDataTable({
    columns: COLUMNS[tab],
    data: queue.data?.items ?? NO_ROWS,
    url,
    defaultSort: "waiting",
  });
  const total = queue.data?.total;
  const tabLabel = queue.data?.tabs.find((t) => t.key === tab)?.label ?? "";

  async function exportRows(): Promise<string[][]> {
    const rows: ClearanceRow[] = [];
    for (let next = 1; ; next++) {
      const result = await api.clearanceQueue({ ...query, page: next, page_size: 200 });
      rows.push(...result.items);
      if (rows.length >= result.total || result.items.length === 0) break;
    }
    return [
      ["Reference", "Insured", "Broker", "Lines", "Clashes with", "Why", "Resolution", "Reason", "By"],
      ...rows.map((r) => [
        r.submission.reference,
        r.submission.insured_name,
        r.submission.broker_name,
        r.submission.lines.map(label).join("; "),
        r.item?.other?.reference ?? r.item?.other_insured?.legal_name ?? "",
        r.item?.why ?? r.how ?? "",
        r.item?.resolution_label ?? "",
        r.item?.finding.reason ?? "",
        r.item?.finding.resolved_by?.name ?? r.cleared_by ?? "",
      ]),
    ];
  }

  return (
    <div>
      <header className="flex items-baseline justify-between gap-4">
        <h1 className="text-xl tracking-tight">Clearance</h1>
        <p className="text-muted-foreground" aria-live="polite">
          {total === undefined ? "Loading…" : countWords(tab, total)}
        </p>
      </header>

      <nav aria-label="Clearance tabs" className="mt-4 flex flex-wrap gap-1 border-b">
        {queue.data?.tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            aria-current={t.key === tab ? "page" : undefined}
            onClick={() => update({ tab: t.key === "waiting" ? "" : t.key, page: "" })}
            className={
              t.key === tab
                ? "-mb-px rounded-t-md border border-b-0 bg-accent px-3 py-1.5 text-foreground"
                : "-mb-px rounded-t-md px-3 py-1.5 text-muted-foreground hover:text-foreground"
            }
          >
            {t.label} <span className="text-faint tabular-nums">{t.count}</span>
          </button>
        ))}
      </nav>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <Search
            aria-hidden
            className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            aria-label="Search insured or reference"
            placeholder="Search insured or reference"
            className="pl-8"
            value={search}
            onChange={(event) => onSearch(event.target.value)}
          />
        </div>
        <span className="ml-auto inline-flex flex-wrap items-center gap-2">
          <SavedViews screen="clearance" url={url} />
          <ColumnChooser table={table} />
          <ExportButton filename="clearance.csv" load={exportRows} />
        </span>
      </div>

      <div className="mt-4 space-y-3">
        <DataTable
          table={table}
          label={tabLabel ? `Clearance: ${tabLabel}` : "Clearance"}
          error={queue.isError ? `Could not load clearance: ${queue.error.message}` : null}
          empty={
            q
              ? "Nothing matches this search."
              : tab === "waiting"
                ? "No flag is waiting on a person."
                : `Nothing ${tabLabel ? tabLabel.toLowerCase() : "here"}.`
          }
        />
        {total !== undefined && (
          <Pager
            page={page}
            pageSize={PAGE_SIZE}
            total={total}
            onPage={(next) => update({ page: next === 1 ? "" : String(next) })}
          />
        )}
      </div>
    </div>
  );
}

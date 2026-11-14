import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  createColumnHelper,
  rowSortingFeature,
  tableFeatures,
  useTable,
  type SortingState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, Search, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { StageBadge } from "@/components/StageBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, type QueueQuery, type SubmissionListItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDuration, label } from "@/lib/format";

const features = tableFeatures({ rowSortingFeature });
const helper = createColumnHelper<typeof features, SubmissionListItem>();
const NO_ROWS: SubmissionListItem[] = [];

// Column ids are the API's sort keys. The API sorts; the table only shows the result.
const columns = helper.columns([
  helper.accessor((row) => row.insured.legal_name, {
    id: "insured",
    header: "Insured",
    cell: ({ row }) => (
      <div>
        <Link
          to={`/submissions/${row.original.id}`}
          className="font-medium text-foreground hover:text-primary hover:underline"
        >
          {row.original.insured.legal_name}
        </Link>
        <div className="text-xs text-muted-foreground">{row.original.reference}</div>
      </div>
    ),
  }),
  helper.accessor((row) => row.broker.name, { id: "broker", header: "Broker" }),
  helper.accessor("lines", {
    header: "Lines",
    enableSorting: false,
    cell: ({ getValue }) => (
      <div className="flex gap-1">
        {getValue().map((line) => (
          <Badge key={line} variant="outline">
            {label(line)}
          </Badge>
        ))}
      </div>
    ),
  }),
  helper.accessor("effective_date", {
    header: "Effective",
    cell: ({ getValue }) => (
      <span className="whitespace-nowrap tabular-nums">{formatDate(getValue())}</span>
    ),
  }),
  helper.accessor("stage", {
    header: "Stage",
    cell: ({ row }) => <StageBadge stage={row.original.stage} label={row.original.stage_label} />,
  }),
  helper.accessor((row) => row.assigned_underwriter?.name ?? "", {
    id: "underwriter",
    header: "Underwriter",
    cell: ({ getValue }) =>
      getValue() || <span className="text-muted-foreground">Unassigned</span>,
  }),
  helper.accessor("stage_entered_at", {
    id: "time_in_stage",
    header: "Time in stage",
    // First click shows the longest-waiting work.
    sortDescFirst: true,
    cell: ({ getValue }) => (
      <span className="whitespace-nowrap tabular-nums">{formatDuration(getValue())}</span>
    ),
  }),
]);

const DEFAULT_SORT = "time_in_stage";
const FILTER_KEYS = ["stage", "line", "broker", "underwriter", "q"] as const;

export function WorkQueuePage() {
  const { user } = useAuth();
  // Filters and sorting live in the address bar, so a view can be bookmarked or shared.
  const [params, setParams] = useSearchParams();
  const get = (key: string) => params.get(key) ?? "";
  const sort = get("sort") || DEFAULT_SORT;
  const order = get("order") === "asc" ? "asc" : "desc";

  // Changes are applied to the latest parameters, not the ones from the render that
  // scheduled them, so a delayed search update cannot undo a newer filter change.
  const latest = useRef(params);
  useEffect(() => {
    latest.current = params;
  }, [params]);
  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(latest.current);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    latest.current = next;
    setParams(next, { replace: true });
  }

  // The search box updates the address a moment after typing stops.
  const q = get("q");
  const [search, setSearch] = useState(q);
  const searchTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(searchTimer.current), []);
  function onSearch(value: string) {
    setSearch(value);
    clearTimeout(searchTimer.current);
    searchTimer.current = setTimeout(() => update({ q: value.trim() }), 250);
  }

  const underwriter = get("underwriter");
  const query: QueueQuery = {
    stage: get("stage"),
    line: get("line"),
    broker_id: get("broker"),
    underwriter_id: underwriter === "unassigned" ? "" : underwriter,
    unassigned: underwriter === "unassigned",
    q,
    sort,
    order,
    page_size: 200,
  };
  const filters = useQuery({ queryKey: ["queue-filters"], queryFn: api.queueFilters });
  const queue = useQuery({
    queryKey: ["submissions", query],
    queryFn: () => api.submissions(query),
    placeholderData: keepPreviousData,
  });

  const sorting: SortingState = [{ id: sort, desc: order === "desc" }];
  const table = useTable({
    features,
    columns,
    data: queue.data?.items ?? NO_ROWS,
    manualSorting: true,
    enableSortingRemoval: false,
    state: { sorting },
    onSortingChange: (updater) => {
      const next = typeof updater === "function" ? updater(sorting) : updater;
      const first = next[0];
      if (first) update({ sort: first.id, order: first.desc ? "desc" : "asc" });
    },
  });

  const filtered = FILTER_KEYS.some((key) => get(key));
  const total = queue.data?.total;
  const canFilterMine = user?.roles.some((role) => role.key === "underwriter");

  return (
    <div>
      <header className="flex items-baseline justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Work queue</h1>
        <p className="text-muted-foreground" aria-live="polite">
          {total === undefined
            ? "Loading…"
            : `${total} submission${total === 1 ? "" : "s"}${filtered ? " match" : ""}`}
        </p>
      </header>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <div className="relative w-64">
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
        <NativeSelect
          aria-label="Stage"
          value={get("stage")}
          onChange={(event) => update({ stage: event.target.value })}
        >
          <option value="">All stages</option>
          {filters.data?.stages.map((s) => (
            <option key={s.stage} value={s.stage}>
              {s.label} ({s.count})
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Line of business"
          value={get("line")}
          onChange={(event) => update({ line: event.target.value })}
        >
          <option value="">All lines</option>
          {filters.data?.lines.map((line) => (
            <option key={line} value={line}>
              {label(line)}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Broker"
          value={get("broker")}
          onChange={(event) => update({ broker: event.target.value })}
        >
          <option value="">All brokers</option>
          {filters.data?.brokers.map((broker) => (
            <option key={broker.id} value={broker.id}>
              {broker.name}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Underwriter"
          value={underwriter}
          onChange={(event) => update({ underwriter: event.target.value })}
        >
          <option value="">All underwriters</option>
          {canFilterMine && user && <option value={user.id}>Assigned to me</option>}
          <option value="unassigned">Unassigned</option>
          {filters.data?.underwriters
            .filter((u) => !(canFilterMine && u.id === user?.id))
            .map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
        </NativeSelect>
        {filtered && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              clearTimeout(searchTimer.current);
              setSearch("");
              update(Object.fromEntries(FILTER_KEYS.map((key) => [key, ""])));
            }}
          >
            <X aria-hidden />
            Clear filters
          </Button>
        )}
      </div>

      <div className="mt-4 rounded-lg border bg-card shadow-xs">
        <Table>
          <TableHeader>
            {table.getHeaderGroups().map((group) => (
              <TableRow key={group.id} className="hover:bg-transparent">
                {group.headers.map((header) => {
                  const sorted = header.column.getIsSorted();
                  const Icon = sorted === "asc" ? ArrowUp : sorted === "desc" ? ArrowDown : ArrowUpDown;
                  return (
                    <TableHead
                      key={header.id}
                      aria-sort={
                        sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined
                      }
                    >
                      {header.column.getCanSort() ? (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className="-mx-1 inline-flex items-center gap-1 rounded px-1 py-0.5 hover:text-foreground"
                        >
                          <table.FlexRender header={header} />
                          <Icon
                            aria-hidden
                            className={sorted ? "size-3.5 text-foreground" : "size-3.5 opacity-40"}
                          />
                        </button>
                      ) : (
                        <table.FlexRender header={header} />
                      )}
                    </TableHead>
                  );
                })}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {table.getRowModel().rows.map((row) => (
              <TableRow key={row.id}>
                {row.getAllCells().map((cell) => (
                  <TableCell key={cell.id}>
                    <table.FlexRender cell={cell} />
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {queue.isError && (
          <p role="alert" className="p-6 text-center text-destructive">
            Could not load the queue: {queue.error.message}
          </p>
        )}
        {queue.data?.items.length === 0 && (
          <p className="p-6 text-center text-muted-foreground">
            {filtered ? "No submissions match these filters." : "No submissions yet."}
          </p>
        )}
      </div>
    </div>
  );
}

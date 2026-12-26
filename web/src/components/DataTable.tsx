/**
 * The one table every screen uses (AGENTS.md, Web): sorting through the API, a column
 * chooser, paging, export and saved views. The table's state lives in the address bar
 * (`useUrlState`), so a view can be bookmarked, shared or saved by name.
 *
 * A screen builds its columns with `columnHelper<Row>()`, gets a table from
 * `useDataTable`, and lays out the pieces it wants: `TableToolbar`, `DataTable`,
 * `ColumnChooser`, `ExportButton`, `SavedViews`, `Pager`.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  columnVisibilityFeature,
  createColumnHelper,
  rowSortingFeature,
  tableFeatures,
  useTable,
  type ColumnDef,
  type ReactTable,
  type RowData,
  type SortingState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, Columns3, Download, X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, installed, session, type SavedView, type ViewScreen } from "@/lib/api";
import type { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

/** What a column may say about itself: `numeric` right-aligns it, in the value role. */
export interface DataColumnMeta {
  numeric?: boolean;
  /**
   * Classes for the column's header and cells. A column whose cells truncate to one line
   * takes `max-w-0` and a share of the width (`w-[24%]`), so it gives way before the
   * table scrolls; its cell shows the whole value on hover.
   */
  className?: string;
}

const dataTableFeatures = tableFeatures({
  rowSortingFeature,
  columnVisibilityFeature,
  columnMeta: {} as DataColumnMeta,
});
type Features = typeof dataTableFeatures;
export type DataTableInstance<Row extends RowData> = ReactTable<Features, Row>;

/** The column helper for a shared table of `Row`s. Column ids are the API's sort keys. */
export function columnHelper<Row extends RowData>() {
  return createColumnHelper<Features, Row>();
}

type UrlState = ReturnType<typeof useUrlState>;

/** `hide` when every column shows, so a table with columns hidden by default can show all. */
export const NONE_HIDDEN = "none";

/**
 * A table whose sort and hidden columns live in the address bar (`sort`, `order`, `hide`).
 * Columns in `defaultHidden` are hidden while the address says nothing about columns;
 * they stay in the column chooser.
 */
export function useDataTable<Row extends RowData>(options: {
  columns: ColumnDef<Features, Row, unknown>[];
  data: Row[];
  url: UrlState;
  defaultSort: string;
  defaultHidden?: string[];
  /** A row's own key. Without it a row is known by its position, and what a cell holds stays there. */
  getRowId?: (row: Row) => string;
}): DataTableInstance<Row> {
  const { url } = options;
  const defaultHidden = options.defaultHidden ?? [];
  const sort = url.get("sort") || options.defaultSort;
  const order = url.get("order") === "asc" ? "asc" : "desc";
  const sorting: SortingState = [{ id: sort, desc: order === "desc" }];
  const hide = url.get("hide");
  const hidden = hide === NONE_HIDDEN ? [] : hide ? hide.split(",") : defaultHidden;
  const columnVisibility = Object.fromEntries(hidden.map((id) => [id, false]));
  return useTable({
    features: dataTableFeatures,
    columns: options.columns,
    data: options.data,
    getRowId: options.getRowId,
    manualSorting: true,
    enableSortingRemoval: false,
    state: { sorting, columnVisibility },
    onSortingChange: (updater) => {
      const next = typeof updater === "function" ? updater(sorting) : updater;
      const first = next[0];
      // A new sort starts again from the first page.
      if (first) url.update({ sort: first.id, order: first.desc ? "desc" : "asc", page: "" });
    },
    onColumnVisibilityChange: (updater) => {
      const next = typeof updater === "function" ? updater(columnVisibility) : updater;
      const ids = Object.entries(next)
        .filter(([, visible]) => !visible)
        .map(([id]) => id);
      // The default needs no word in the address; showing everything does, when the
      // default hides something.
      const isDefault = ids.length === defaultHidden.length && ids.every((id) => defaultHidden.includes(id));
      url.update({ hide: isDefault ? "" : ids.length === 0 ? NONE_HIDDEN : ids.join(",") });
    },
  });
}

export function DataTable<Row extends RowData>({
  table,
  label,
  error,
  empty,
  rowClassName,
}: {
  table: DataTableInstance<Row>;
  /** What the table lists, for screen readers. */
  label: string;
  error?: string | null;
  /** Shown when there are no rows. */
  empty?: ReactNode;
  /**
   * A class for a row, from the row's own data: `rowTint(kind)` for a row that is itself
   * the exception (a failed email, a flag that waits). Queue rows stay untinted.
   */
  rowClassName?: (row: Row) => string | undefined;
}) {
  const rows = table.getRowModel().rows;
  return (
    <div className="overflow-hidden rounded-lg border bg-card">
      <Table aria-label={label}>
        <TableHeader>
          {table.getHeaderGroups().map((group) => (
            <TableRow key={group.id} className="hover:bg-transparent">
              {group.headers.map((header) => {
                const sorted = header.column.getIsSorted();
                const Icon =
                  sorted === "asc" ? ArrowUp : sorted === "desc" ? ArrowDown : ArrowUpDown;
                return (
                  <TableHead
                    key={header.id}
                    className={cn(
                      header.column.columnDef.meta?.numeric && "text-right",
                      header.column.columnDef.meta?.className,
                    )}
                    aria-sort={
                      sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined
                    }
                  >
                    {header.column.getCanSort() ? (
                      <button
                        type="button"
                        onClick={header.column.getToggleSortingHandler()}
                        className="-mx-1 inline-flex items-center gap-1 rounded px-1 type-label hover:text-foreground"
                      >
                        <table.FlexRender header={header} />
                        <Icon
                          aria-hidden
                          className={sorted ? "size-3.5 text-foreground" : "size-3.5 text-faint"}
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
          {rows.map((row) => (
            <TableRow key={row.id} className={rowClassName?.(row.original)}>
              {row.getVisibleCells().map((cell) => (
                <TableCell
                  key={cell.id}
                  className={cn(
                    cell.column.columnDef.meta?.numeric && "text-right whitespace-nowrap type-value",
                    cell.column.columnDef.meta?.className,
                  )}
                >
                  <table.FlexRender cell={cell} />
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {error && (
        <Notice kind="failed" role="alert" className="justify-center p-6">
          {error}
        </Notice>
      )}
      {!error && rows.length === 0 && empty && (
        <p className="p-6 text-center text-muted-foreground">{empty}</p>
      )}
    </div>
  );
}

/**
 * A table's filters and view controls: split left and right when both fit on one row,
 * dropping the view controls to a left-aligned row below the filters as the window narrows.
 */
export function TableToolbar({
  children,
  actions,
  className,
}: {
  children: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-center justify-between gap-2", className)}>
      <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2 max-sm:w-full">{children}</div>
      {actions ? <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

const COLUMN_POPOVER_WIDTH = 224;
const COLUMN_POPOVER_MARGIN = 16;

function chooseColumnPopoverAlign(rect: Pick<DOMRect, "left" | "right">, clientWidth: number): "left" | "right" {
  if (clientWidth <= 0) return "left";
  if (rect.left + COLUMN_POPOVER_WIDTH <= clientWidth - COLUMN_POPOVER_MARGIN) return "left";
  if (rect.right - COLUMN_POPOVER_WIDTH >= COLUMN_POPOVER_MARGIN) return "right";
  return clientWidth - rect.left >= rect.right ? "left" : "right";
}

/** Which columns show. Hidden columns are remembered in the address and in saved views. */
export function ColumnChooser<Row extends RowData>({ table }: { table: DataTableInstance<Row> }) {
  const columns = table.getAllLeafColumns().filter((column) => column.getCanHide());
  const detailsRef = useRef<HTMLDetailsElement>(null);
  const summaryRef = useRef<HTMLElement>(null);
  const measuredRef = useRef(false);
  const [open, setOpen] = useState(false);
  const [align, setAlign] = useState<"left" | "right">("left");

  function measureAlign() {
    const box = detailsRef.current?.getBoundingClientRect();
    if (box) setAlign(chooseColumnPopoverAlign(box, document.documentElement.clientWidth));
  }

  useLayoutEffect(() => {
    if (!open) return;
    function onPointerDown(event: PointerEvent) {
      if (detailsRef.current && !detailsRef.current.contains(event.target as Node)) {
        detailsRef.current.open = false;
        measuredRef.current = false;
        setOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && detailsRef.current?.open) {
        event.preventDefault();
        detailsRef.current.open = false;
        measuredRef.current = false;
        setOpen(false);
        summaryRef.current?.focus();
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <details
      ref={detailsRef}
      className="relative"
      onToggle={(event) => {
        const next = event.currentTarget.open;
        if (next && !measuredRef.current) measureAlign();
        measuredRef.current = false;
        setOpen(next);
      }}
    >
      <summary
        ref={summaryRef}
        onClick={() => {
          // Measure and sync open state before <details> toggles so first paint stays in
          // bounds and dismissal listeners attach without waiting on async toggle.
          const next = !detailsRef.current?.open;
          if (next) measureAlign();
          measuredRef.current = next;
          setOpen(next);
        }}
        className="inline-flex h-8 cursor-pointer list-none items-center gap-2 rounded-md border bg-card px-3 text-xs font-medium text-foreground hover:bg-accent"
      >
        <Columns3 aria-hidden className="size-4" />
        Columns
      </summary>
      <fieldset
        style={{ width: COLUMN_POPOVER_WIDTH }}
        className={cn(
          "absolute z-10 mt-1 max-h-80 max-w-[calc(100vw-2rem)] space-y-1 overflow-y-auto rounded-md border bg-card p-3 animate-enter",
          align === "left" ? "left-0" : "right-0",
        )}
      >
        <legend className="sr-only">Columns to show</legend>
        {columns.map((column) => {
          const header = column.columnDef.header;
          const name = typeof header === "string" ? header : column.id;
          return (
            <label key={column.id} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={column.getIsVisible()}
                onChange={column.getToggleVisibilityHandler()}
                className="size-4"
              />
              {name}
            </label>
          );
        })}
      </fieldset>
    </details>
  );
}

/** Downloads every row that matches the current filters as a CSV file. */
export function ExportButton({
  filename,
  load,
}: {
  filename: string;
  /** The rows to write, first the header row: `matchingRows` (`table-export.ts`) reads every page. */
  load: () => Promise<string[][]>;
}) {
  const run = useMutation({
    mutationFn: async () => {
      const token = session.token;
      if (installed) await api.authorizeExport();
      const rows = await load();
      if (token !== session.token) throw new Error("Session ended");
      const text = rows.map((row) => row.map(csvCell).join(",")).join("\r\n");
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
      link.download = filename;
      link.click();
      URL.revokeObjectURL(link.href);
    },
  });
  return (
    <div className="inline-flex min-w-0 max-w-full flex-wrap items-center gap-2">
      <Button variant="outline" size="sm" onClick={() => run.mutate()} disabled={run.isPending}>
        <Download aria-hidden />
        Export
      </Button>
      {run.error && (
        <Notice kind="failed" role="alert">
          Could not export: {run.error.message}
        </Notice>
      )}
    </div>
  );
}

export function csvCell(value: string): string {
  if (/^\s*[=+@\-＝＋＠－]|^[\t\r\n]/u.test(value)) value = "'" + value;
  return /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

/**
 * A key every saved view states, because leaving it out of the address means something
 * that has changed (a default added later). A view is saved with the key's value `now`;
 * a view saved without the key is read as it meant then, `before`, so it keeps showing
 * what it showed.
 */
export interface StatedKey {
  key: string;
  /** What the key is now when the address leaves it out. */
  now: string;
  /** What leaving it out meant when the view was saved (it may depend on when). */
  before: string | ((view: SavedView) => string);
}

const NO_STATED_KEYS: StatedKey[] = [];
const NO_RETIRED_KEYS: readonly string[] = [];

function statedNow(state: Record<string, string>, keys: StatedKey[], dropped: ReadonlySet<string>) {
  const filled = viewState(state, dropped);
  for (const k of keys) if (!filled[k.key]) filled[k.key] = k.now;
  return filled;
}

function statedThen(view: SavedView, keys: StatedKey[], dropped: ReadonlySet<string>) {
  const filled = viewState(view.state, dropped);
  for (const k of keys) {
    if (!filled[k.key]) filled[k.key] = typeof k.before === "function" ? k.before(view) : k.before;
  }
  return filled;
}

/** The person's own saved views of this screen: apply one, save the current one, delete. */
export function SavedViews({
  screen,
  url,
  statedKeys = NO_STATED_KEYS,
  retiredKeys = NO_RETIRED_KEYS,
  renderControls,
}: {
  screen: ViewScreen;
  url: UrlState;
  statedKeys?: StatedKey[];
  /** Query keys removed from the screen, dropped on save, apply and view matching. */
  retiredKeys?: readonly string[];
  /** A compact toolbar can keep the active view named even when the controls are folded. */
  renderControls?: (controls: ReactNode, activeName?: string) => ReactNode;
}) {
  const queryClient = useQueryClient();
  const views = useQuery({ queryKey: ["views", screen], queryFn: () => api.views(screen) });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["views", screen] });
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState("");
  const [pickedId, setPickedId] = useState<string | null>(null);
  const dropped = new Set(["page", ...retiredKeys]);
  const save = useMutation({
    mutationFn: () => api.saveView(screen, name.trim(), statedNow(url.all(), statedKeys, dropped)),
    onSuccess: (created) => {
      setPickedId(created.id);
      setNaming(false);
      setName("");
      void refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.deleteView(id),
    onSuccess: () => void refresh(),
  });
  const shown = statedNow(url.all(), statedKeys, dropped);
  const picked = pickedId ? views.data?.find((view) => view.id === pickedId) : undefined;
  const current =
    picked && sameState(statedThen(picked, statedKeys, dropped), shown)
      ? picked
      : views.data?.find((view) => sameState(statedThen(view, statedKeys, dropped), shown));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) save.mutate();
  }

  const controls = (
    <div className="inline-flex min-w-0 max-w-full flex-wrap items-center gap-2">
      <NativeSelect
        aria-label="Saved views"
        value={current?.id ?? ""}
        onChange={(event) => {
          const id = event.target.value;
          if (!id) {
            setPickedId(null);
            return;
          }
          const view = views.data?.find((v) => v.id === id);
          if (view) {
            setPickedId(view.id);
            url.replace(statedThen(view, statedKeys, dropped));
          }
        }}
      >
        <option value="">{views.data?.length ? "Saved views" : "No saved views"}</option>
        {views.data?.map((view) => (
          <option key={view.id} value={view.id}>
            {view.name}
          </option>
        ))}
      </NativeSelect>
      {current && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => remove.mutate(current.id)}
          disabled={remove.isPending}
        >
          <X aria-hidden />
          Delete view
        </Button>
      )}
      {naming ? (
        <form onSubmit={submit} className="inline-flex max-w-full flex-wrap items-center gap-2">
          <Input
            aria-label="Name of the view"
            placeholder="Name of the view"
            className="h-8 w-44 max-w-full"
            value={name}
            autoFocus
            onChange={(event) => setName(event.target.value)}
          />
          <Button type="submit" variant="outline" size="sm" disabled={!name.trim() || save.isPending}>
            Save
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={() => setNaming(false)}>
            Cancel
          </Button>
        </form>
      ) : (
        <Button variant="ghost" size="sm" onClick={() => setNaming(true)}>
          Save this view
        </Button>
      )}
      {(save.error ?? remove.error) && (
        <Notice kind="failed" role="alert">
          {(save.error ?? remove.error)?.message}
        </Notice>
      )}
    </div>
  );
  return renderControls ? renderControls(controls, current?.name) : controls;
}

function viewState(state: Record<string, string>, dropped: ReadonlySet<string>): Record<string, string> {
  const kept: Record<string, string> = {};
  for (const [key, value] of Object.entries(state)) {
    if (!dropped.has(key)) kept[key] = value;
  }
  return kept;
}

function sameState(a: Record<string, string>, b: Record<string, string>): boolean {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  return [...keys].every((key) => (a[key] ?? "") === (b[key] ?? ""));
}

/** Previous and next pages, with where this page sits in the whole. */
export function Pager({
  page,
  pageSize,
  total,
  onPage,
  className,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  className?: string;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  // The list may have shrunk under a page that no longer exists: go to the last one.
  useEffect(() => {
    if (page > pages) onPage(pages);
  }, [page, pages, onPage]);
  if (pages === 1) return null;
  const first = (page - 1) * pageSize + 1;
  const last = Math.min(total, page * pageSize);
  return (
    <nav aria-label="Pages" className={cn("flex items-center justify-end gap-2 text-xs text-faint", className)}>
      <span className="tabular-nums">
        {first} to {last} of {total}
      </span>
      <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Previous
      </Button>
      <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
        Next
      </Button>
    </nav>
  );
}

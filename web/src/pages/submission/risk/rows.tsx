/**
 * Rows added, removed and restored by hand (depth contract DP12), as the Exposure and
 * Named insureds topics draw them: a form to add a row of one kind, and the remove (with a
 * reason) and restore actions on a row. The rows themselves come back through each topic's
 * own answer; whether each action is offered is the API's to say.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { CardBleed } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { HotNumber, Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Unknown } from "@/components/ui/states";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type AmountSum, type Figure, type MeasureKind, type Removable, type RowKind, type YearRow } from "@/lib/api";
import { formatDate, formatMoney, formatNumber, label, plural } from "@/lib/format";
import { cn } from "@/lib/utils";

import { numeric } from "../shared";

// -- words and figures ----------------------------------------------------------------------

/** What each measure is called on screen (exposure research 6.1, our own words). */
const MEASURE_WORDS: Record<string, string> = {
  payroll: "Payroll",
  sales: "Sales",
  area: "Area",
  subcontracted_cost: "Subcontracted cost",
  admissions: "Admissions",
  units: "Living units",
  each: "Each",
  operating_expenditures: "Operating expenditures",
  employees: "Employees",
  drivers: "Drivers",
  cost_of_hire: "Cost of hire",
  miles: "Miles",
  power_units: "Power units",
  insured_value: "Insured value",
};

/** The measures a term's row may take, in the order the API lists them. */
export const TERM_MEASURES = [
  "payroll", "sales", "area", "subcontracted_cost", "admissions", "units", "each",
  "operating_expenditures", "employees", "drivers", "cost_of_hire", "miles",
]; // prettier-ignore

export function measureWords(measure: string, unit?: string | null): string {
  return measure === "each" && unit ? unit : (MEASURE_WORDS[measure] ?? label(measure));
}

/** An amount in its measure's kind: money, square feet, a count or miles. */
export function formatMeasure(value: string | number | null, kind: MeasureKind): string {
  if (value === null) return "unknown";
  if (kind === "money") return formatMoney(value);
  if (kind === "area") return `${formatNumber(value)} sq ft`;
  if (kind === "distance") return `${formatNumber(value)} miles`;
  return formatNumber(value);
}

/** A sum that may be "at least": the known part with how many amounts are unknown. */
export function SumOf({ sum, kind }: { sum: AmountSum; kind: MeasureKind }) {
  if (sum.rows === 0) return <Unknown />;
  if (sum.value !== null) return <span className="tabular-nums">{formatMeasure(sum.value, kind)}</span>;
  if (sum.known === null) return <Unknown />;
  return (
    <span className="tabular-nums">
      at least {formatMeasure(sum.known, kind)}{" "}
      <span className="text-faint">· {plural(sum.unknown, "amount")} unknown</span>
    </span>
  );
}

/** A worked-out figure: a share as a percentage, money, or a ratio; out of line only when the API says so. */
export function FigureValue({ figure }: { figure: Figure }) {
  if (figure.value === null) return <Unknown>{figure.why ? `unknown: ${figure.why}` : "unknown"}</Unknown>;
  const n = Number(figure.value);
  const shown =
    figure.unit === "share" ? `${Math.round(n * 100)}%` : figure.unit === "money" ? formatMoney(n) : formatNumber(n);
  if (!figure.out_of_line) return <span className="tabular-nums">{shown}</span>;
  return (
    <>
      <HotNumber title={figure.out_of_line}>{shown}</HotNumber> <span className="type-meta">{figure.out_of_line}</span>
    </>
  );
}

/** A removed row's mark: struck through, with the reason. */
function struck(row: Removable): string | undefined {
  return row.removed_at ? "text-muted-foreground line-through" : undefined;
}

function RemovedNote({ row }: { row: Removable }) {
  if (!row.removed_at) return null;
  return <span className="block text-xs text-muted-foreground no-underline">Removed: {row.removed_reason}</span>;
}

// -- after a change -------------------------------------------------------------------------

/** The exposure answer, read by Casualty exposures and by "Largest premises and earlier years". */
export const exposureQuery = (id: string) => ({
  queryKey: ["exposure", id],
  queryFn: () => api.exposure(id),
});

/** What to read again once a row has changed: every topic that shows rows, and the file. */
export function useRowsChanged(id: string, onChanged: () => void) {
  const queryClient = useQueryClient();
  return () => {
    for (const key of ["exposure", "named-insureds", "findings", "summary", "triage", "drafts", "ask", "developed"]) {
      void queryClient.invalidateQueries({ queryKey: [key, id] });
    }
    onChanged();
  };
}

// -- add a row ------------------------------------------------------------------------------

export interface RowField {
  name: string;
  label: string;
  type?: "text" | "number" | "money" | "date" | "choice";
  choices?: { value: string; label: string }[];
  required?: boolean;
  hint?: string;
  initial?: string;
}

/** A form to add one row of `kind`; each value left empty is missing, not zero. */
export function AddRowForm({
  submissionId,
  kind,
  title,
  fields,
  onDone,
  onCancel,
  note,
  fixed = {},
}: {
  submissionId: string;
  kind: RowKind;
  title: string;
  fields: RowField[];
  onDone: () => void;
  onCancel: () => void;
  note?: ReactNode;
  /** Values the row takes whatever is typed, not asked for: the line of a card about one line. */
  fixed?: Record<string, string>;
}) {
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(fields.map((f) => [f.name, f.initial ?? ""])),
  );
  const add = useMutation({
    mutationFn: () => {
      const given = Object.entries(values).filter(([, v]) => v.trim() !== "");
      return api.addRow(submissionId, kind, { ...Object.fromEntries(given.map(([k, v]) => [k, v.trim()])), ...fixed });
    },
    onSuccess: onDone,
  });
  const missing = fields.filter((f) => f.required && !values[f.name]?.trim());
  function submit(event: FormEvent) {
    event.preventDefault();
    if (missing.length === 0) add.mutate();
  }
  return (
    <form onSubmit={submit} aria-label={title} className="space-y-3 rounded-lg border bg-card p-3 animate-enter">
      <p className="type-subheading">{title}</p>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,180px),1fr))] gap-3">
        {fields.map((f) => (
          <label key={f.name} className="block text-xs">
            <span className="mb-1 block text-faint">
              {f.label}
              {f.required ? " (required)" : ""}
            </span>
            {f.type === "choice" ? (
              <NativeSelect
                value={values[f.name] ?? ""}
                onChange={(event) => setValues({ ...values, [f.name]: event.target.value })}
              >
                <option value="">{f.required ? "Choose" : "Not stated"}</option>
                {(f.choices ?? []).map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </NativeSelect>
            ) : (
              <Input
                type={f.type === "date" ? "date" : "text"}
                inputMode={f.type === "number" || f.type === "money" ? "decimal" : undefined}
                value={values[f.name] ?? ""}
                placeholder={f.hint}
                onChange={(event) => setValues({ ...values, [f.name]: event.target.value })}
              />
            )}
          </label>
        ))}
      </div>
      <p className="text-xs text-faint">
        {note ?? "An amount left empty is unknown, not zero."} The row is recorded as given by you.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" variant="outline" disabled={missing.length > 0 || add.isPending}>
          Add
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        {add.isPending && <Working>Saving</Working>}
      </div>
      {add.error && (
        <Notice kind="failed" role="alert">
          {add.error.message}
        </Notice>
      )}
    </form>
  );
}

/** A button that opens an add form in place. */
export function AddButton({ children, onClick, className }: { children: ReactNode; onClick: () => void; className?: string }) {
  return (
    <Button variant="outline" size="sm" className={cn(className)} onClick={onClick}>
      {children}
    </Button>
  );
}

export const LINE_CHOICES = ["general_liability", "commercial_auto", "workers_compensation", "excess", "property"].map(
  (value) => ({ value, label: label(value) }),
);

// -- a table of rows a person may remove or restore -------------------------------------------

export interface RowColumn<R> {
  header: string;
  cell: (row: R) => ReactNode;
  numeric?: boolean;
  className?: string;
}

type EditableRow = Removable & { id: string; source: { label: string } };

/**
 * A table of rows (DP12) with the source said once above it when every row shares it, and
 * a "Remove rows" switch: switched on, each row takes a box, and the ticked rows are
 * removed with one reason, or restored. Nothing to click on a row otherwise.
 */
export function RowsTable<R extends EditableRow>({
  label: name,
  kind,
  submissionId,
  rows,
  columns,
  canRemove,
  canRestore,
  onChanged,
  tint,
  note,
  pickable = () => true,
}: {
  label: string;
  kind: RowKind;
  submissionId: string;
  rows: R[];
  columns: RowColumn<R>[];
  canRemove: boolean;
  canRestore: boolean;
  onChanged: () => void;
  tint?: (row: R) => string | undefined;
  /** Under a row's first cell: its checks, say. */
  note?: (row: R) => ReactNode;
  /** Whether a row may be removed at all (the first named insured may not). */
  pickable?: (row: R) => boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [reason, setReason] = useState("");
  const sources = new Set(rows.map((r) => r.source.label));
  const oneSource = sources.size === 1 ? [...sources][0] : null;
  const chosen = rows.filter((r) => picked.has(r.id));
  const toRemove = chosen.filter((r) => !r.removed_at);
  const toRestore = chosen.filter((r) => r.removed_at);
  const done = () => {
    setPicked(new Set());
    setReason("");
    setEditing(false);
    onChanged();
  };
  const remove = useMutation({
    mutationFn: async () => {
      for (const r of toRemove) await api.removeRow(submissionId, kind, r.id, reason.trim());
    },
    onSuccess: done,
  });
  const restore = useMutation({
    mutationFn: async () => {
      for (const r of toRestore) await api.restoreRow(submissionId, kind, r.id);
    },
    onSuccess: done,
  });
  const error = remove.error ?? restore.error;
  if (rows.length === 0) return null;
  const toggle = (id: string) => {
    const next = new Set(picked);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setPicked(next);
  };
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="type-meta">{oneSource ? `Source: ${oneSource}` : ""}</span>
        {(canRemove || canRestore) && (
          <Button
            variant="ghost"
            size="sm"
            aria-pressed={editing}
            onClick={() => {
              setEditing(!editing);
              setPicked(new Set());
            }}
          >
            {editing ? "Done" : "Remove rows"}
          </Button>
        )}
      </div>
      <CardBleed>
        <Table aria-label={name}>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              {editing && <TableHead className="w-8"><span className="sr-only">Pick</span></TableHead>}
              {columns.map((c) => (
                <TableHead key={c.header} className={cn(c.numeric && numeric, c.className)}>
                  {c.header}
                </TableHead>
              ))}
              {!oneSource && <TableHead>Source</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.id} className={cn(!r.removed_at && tint?.(r))}>
                {editing && (
                  <TableCell className="w-8">
                    {pickable(r) && <input
                      type="checkbox"
                      aria-label={r.removed_at ? "Pick this row to restore" : "Pick this row to remove"}
                      checked={picked.has(r.id)}
                      disabled={r.removed_at ? !canRestore : !canRemove}
                      onChange={() => toggle(r.id)}
                    />}
                  </TableCell>
                )}
                {columns.map((c, i) => (
                  <TableCell key={c.header} className={cn(c.numeric && numeric, c.className, struck(r))}>
                    {c.cell(r)}
                    {i === 0 && <RemovedNote row={r} />}
                    {i === 0 && !r.removed_at && note?.(r)}
                  </TableCell>
                ))}
                {!oneSource && <TableCell className="text-xs text-muted-foreground">{r.source.label}</TableCell>}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardBleed>
      {editing && (
        <form
          aria-label={`Remove or restore ${name}`}
          className="flex flex-wrap items-end gap-2 animate-enter"
          onSubmit={(event) => {
            event.preventDefault();
            if (toRemove.length > 0 && reason.trim()) remove.mutate();
          }}
        >
          {canRemove && (
            <label className="block min-w-64 flex-1 text-xs">
              <span className="mb-1 block text-faint">Why remove them (required)</span>
              <Input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={500} />
            </label>
          )}
          {canRemove && (
            <Button type="submit" variant="outline" disabled={toRemove.length === 0 || !reason.trim() || remove.isPending}>
              Remove {toRemove.length || ""}
            </Button>
          )}
          {canRestore && toRestore.length > 0 && (
            <Button type="button" variant="outline" disabled={restore.isPending} onClick={() => restore.mutate()}>
              Restore {toRestore.length}
            </Button>
          )}
          {(remove.isPending || restore.isPending) && <Working>Saving</Working>}
        </form>
      )}
      {error && (
        <Notice kind="failed" role="alert">
          {error.message}
        </Notice>
      )}
    </div>
  );
}

// -- earlier years ------------------------------------------------------------------------------

function change(y: YearRow) {
  return y.change === null ? (
    <span className="text-faint">-</span>
  ) : (
    `${Number(y.change) > 0 ? "+" : ""}${Math.round(Number(y.change) * 100)}%`
  );
}

/** A line's earlier years, estimated or audited, the latest first. */
export function YearsTable({ years, submissionId, can, changed }: {
  years: YearRow[];
  submissionId: string;
  can: (action: string) => boolean;
  changed: () => void;
}) {
  const latest = [...years].sort((a, b) => b.period_start.localeCompare(a.period_start));
  return (
    <RowsTable
      label="Earlier years"
      kind="exposure_periods"
      submissionId={submissionId}
      rows={latest}
      canRemove={can("remove_row")}
      canRestore={can("restore_row")}
      onChanged={changed}
      columns={[
        { header: "Earlier year", className: "whitespace-nowrap tabular-nums",
          cell: (y) => `${formatDate(y.period_start)} to ${formatDate(y.period_end)}` },
        { header: "Measured by", cell: (y) => measureWords(y.measure) },
        { header: "Amount", numeric: true, cell: (y) => formatMeasure(y.amount, y.kind) },
        { header: "Stated as", cell: (y) => (y.stated_as === "not_stated" ? "not stated" : y.stated_as) },
        { header: "Change", numeric: true, cell: change },
      ]} // prettier-ignore
    />
  );
}

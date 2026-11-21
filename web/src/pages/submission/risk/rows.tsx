/**
 * Rows added, removed and restored by hand (depth contract DP12), as the Exposure and
 * Named insureds topics draw them: a form to add a row of one kind, and the remove (with a
 * reason) and restore actions on a row. The rows themselves come back through each topic's
 * own answer; whether each action is offered is the API's to say.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Unknown } from "@/components/ui/states";
import { api, type AmountSum, type Figure, type MeasureKind, type Removable, type RowKind } from "@/lib/api";
import { formatMoney, formatNumber, label, plural } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ReasonForm } from "./pieces";

// -- words and figures ----------------------------------------------------------------------

/** What each measure is called on screen (exposure research 6.1, our own words). */
export const MEASURE_WORDS: Record<string, string> = {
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

/** A worked-out figure: a share as a percentage, money, or a ratio. */
export function FigureValue({ figure }: { figure: Figure }) {
  if (figure.value === null) return <Unknown>{figure.why ? `unknown: ${figure.why}` : "unknown"}</Unknown>;
  const n = Number(figure.value);
  if (figure.unit === "share") return <span className="tabular-nums">{Math.round(n * 100)}%</span>;
  if (figure.unit === "money") return <span className="tabular-nums">{formatMoney(n)}</span>;
  return <span className="tabular-nums">{formatNumber(n)}</span>;
}

/** A removed row's mark: struck through, with the reason. */
export function struck(row: Removable): string | undefined {
  return row.removed_at ? "text-muted-foreground line-through" : undefined;
}

export function RemovedNote({ row }: { row: Removable }) {
  if (!row.removed_at) return null;
  return <span className="block text-xs text-muted-foreground no-underline">Removed: {row.removed_reason}</span>;
}

// -- after a change -------------------------------------------------------------------------

/** What to read again once a row has changed: every topic that shows rows, and the file. */
export function useRowsChanged(id: string, onChanged: () => void) {
  const queryClient = useQueryClient();
  return () => {
    for (const key of ["exposure", "named-insureds", "findings", "summary", "triage", "drafts", "ask"]) {
      void queryClient.invalidateQueries({ queryKey: [key, id] });
    }
    onChanged();
  };
}

// -- remove and restore ---------------------------------------------------------------------

/** Remove (with a reason) or restore one row, when the API offers it. */
export function RowActions({
  submissionId,
  kind,
  row,
  canRemove,
  canRestore,
  onChanged,
  what,
}: {
  submissionId: string;
  kind: RowKind;
  row: Removable & { id: string };
  canRemove: boolean;
  canRestore: boolean;
  onChanged: () => void;
  /** The row in words, for the form's label ("exposure row G-101"). */
  what: string;
}) {
  const [asking, setAsking] = useState(false);
  const remove = useMutation({
    mutationFn: (reason: string) => api.removeRow(submissionId, kind, row.id, reason),
    onSuccess: () => {
      setAsking(false);
      onChanged();
    },
  });
  const restore = useMutation({
    mutationFn: () => api.restoreRow(submissionId, kind, row.id),
    onSuccess: onChanged,
  });
  const error = remove.error ?? restore.error;
  if (row.removed_at) {
    if (!canRestore) return null;
    return (
      <span className="inline-flex flex-col items-start gap-1">
        <Button variant="link" size="sm" className="h-auto px-0" disabled={restore.isPending} onClick={() => restore.mutate()}>
          Restore
        </Button>
        {error && <Notice kind="failed" role="alert">{error.message}</Notice>}
      </span>
    );
  }
  if (!canRemove) return null;
  if (asking) {
    return (
      <span className="block min-w-72">
        <ReasonForm
          label={`Why remove ${what}`}
          confirm="Remove"
          pending={remove.isPending}
          onSubmit={(reason) => remove.mutate(reason)}
          onCancel={() => setAsking(false)}
        />
        {error && <Notice kind="failed" role="alert">{error.message}</Notice>}
      </span>
    );
  }
  return (
    <Button variant="link" size="sm" className="h-auto px-0" onClick={() => setAsking(true)}>
      Remove…
    </Button>
  );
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
}: {
  submissionId: string;
  kind: RowKind;
  title: string;
  fields: RowField[];
  onDone: () => void;
  onCancel: () => void;
  note?: ReactNode;
}) {
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(fields.map((f) => [f.name, f.initial ?? ""])),
  );
  const add = useMutation({
    mutationFn: () => {
      const given = Object.entries(values).filter(([, v]) => v.trim() !== "");
      return api.addRow(submissionId, kind, Object.fromEntries(given.map(([k, v]) => [k, v.trim()])));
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

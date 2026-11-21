/**
 * The Exposure topic (`m5d-risk`; exposure research 6.8, docs/screens.md section 12): one
 * row per line, each measure with its total and its source, a chart where the measure has
 * parts, the earlier years estimated or audited, the excess tower, the vehicles' ages, and
 * the catastrophe and crime grades with the insured value at each. Unlike measures are
 * never added: each measure is its own figure. Every figure comes from the API.
 */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { BarChart, type BarDatum } from "@/components/ui/chart";
import { CardBleed, SectionCard } from "@/components/ui/card";
import { Notice, rowTint, Tag } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  api,
  type ExposureLineRow,
  type ExposureView,
  type LineExposure,
  type MeasureKind,
  type MeasureTotal,
  type Part,
  type SubmissionDetail,
  type VehiclesView,
  type YearRow,
} from "@/lib/api";
import { formatDate, formatDateTime, formatMoney, formatNumber, label, plural } from "@/lib/format";
import { cn } from "@/lib/utils";

import {
  AddButton,
  AddRowForm,
  FigureValue,
  formatMeasure,
  LINE_CHOICES,
  measureWords,
  RemovedNote,
  RowActions,
  struck,
  SumOf,
  TERM_MEASURES,
  useRowsChanged,
} from "./risk/rows";
import { numeric, offered, type PanelProps, type Topic } from "./shared";

export const exposureQuery = (id: string) => ({
  queryKey: ["exposure", id],
  queryFn: () => api.exposure(id),
});

// -- small pieces ---------------------------------------------------------------------------

function partsChart(title: string, parts: Part[], kind: MeasureKind): BarDatum[] {
  return parts.map((p) => ({
    key: `${title}:${p.key}`,
    label: p.label,
    value: Number(p.amount.known ?? 0),
    display: p.amount.value !== null ? formatMeasure(p.amount.value, kind) : p.amount.known !== null
      ? `at least ${formatMeasure(p.amount.known, kind)}`
      : "unknown",
    // One series: every bar in the first slot; "unknown" in the other ink, with its word.
    slot: p.key === "unknown" ? null : 1,
    unknown: p.key === "unknown",
    detail: p.amount.unknown ? `${plural(p.amount.unknown, "amount")} unknown` : undefined,
  }));
}

function Parts({ total }: { total: MeasureTotal }) {
  const cuts: [string, Part[]][] = [
    ["by class", total.by_class],
    ["by state", total.by_state],
    ["by premises", total.by_premises],
  ];
  const shown = cuts.filter(([, parts]) => parts.length > 1);
  if (shown.length === 0) return null;
  const name = measureWords(total.measure, total.unit_label);
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))] gap-4">
      {shown.map(([cut, parts]) => (
        <div key={cut} className="space-y-1">
          <p className="type-label">
            {name} {cut}
          </p>
          <BarChart label={`${name} ${cut}`} data={partsChart(cut, parts, total.kind)} />
        </div>
      ))}
    </div>
  );
}

function YearsTable({ years, submissionId, can, changed }: {
  years: YearRow[];
  submissionId: string;
  can: (action: string) => boolean;
  changed: () => void;
}) {
  if (years.length === 0) return null;
  return (
    <CardBleed>
      <Table aria-label="Earlier years">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Earlier year</TableHead>
            <TableHead>Measured by</TableHead>
            <TableHead className={numeric}>Amount</TableHead>
            <TableHead>Stated as</TableHead>
            <TableHead className={numeric}>Change</TableHead>
            <TableHead>Source</TableHead>
            <TableHead className="sr-only">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {years.map((y) => (
            <TableRow key={y.id}>
              <TableCell className={cn("whitespace-nowrap tabular-nums", struck(y))}>
                {formatDate(y.period_start)} to {formatDate(y.period_end)}
                <RemovedNote row={y} />
              </TableCell>
              <TableCell className={struck(y)}>{measureWords(y.measure)}</TableCell>
              <TableCell className={cn(numeric, struck(y))}>{formatMeasure(y.amount, y.kind)}</TableCell>
              <TableCell className={struck(y)}>{y.stated_as === "not_stated" ? "not stated" : y.stated_as}</TableCell>
              <TableCell className={cn(numeric, struck(y))}>
                {y.change === null ? <span className="text-faint">-</span> : `${Number(y.change) > 0 ? "+" : ""}${Math.round(Number(y.change) * 100)}%`}
              </TableCell>
              <TableCell className="text-xs text-muted-foreground">{y.source.label}</TableCell>
              <TableCell>
                <RowActions
                  submissionId={submissionId}
                  kind="exposure_periods"
                  row={y}
                  what={`the year from ${formatDate(y.period_start)}`}
                  canRemove={can("remove_row")}
                  canRestore={can("restore_row")}
                  onChanged={changed}
                />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </CardBleed>
  );
}

function ClassCell({ row }: { row: ExposureLineRow }) {
  const info = row.class_info;
  return (
    <span className="block min-w-40">
      <span className="tabular-nums">{row.class_code ?? "-"}</span>{" "}
      <span className="text-body">
        {row.class_description ?? info?.description ?? (row.class_code === null ? "" : <Unknown />)}
      </span>
      {info?.in_table && (info.group || info.hazard_group) && (
        <span className="block text-xs text-faint">
          {[info.group, info.hazard_group ? `hazard group ${info.hazard_group}` : null].filter(Boolean).join(" · ")}
        </span>
      )}
    </span>
  );
}

function RowsTable({ line, submissionId, can, changed }: {
  line: LineExposure;
  submissionId: string;
  can: (action: string) => boolean;
  changed: () => void;
}) {
  if (line.rows.length === 0) return null;
  return (
    <CardBleed>
      <Table aria-label={`${label(line.line)} exposure rows`}>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Class</TableHead>
            <TableHead>State</TableHead>
            <TableHead>Premises</TableHead>
            <TableHead>Measured by</TableHead>
            <TableHead className={numeric}>Amount</TableHead>
            <TableHead>Source</TableHead>
            <TableHead className="sr-only">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {line.rows.map((row) => (
            <TableRow key={row.id} className={cn(row.checks.length > 0 && !row.removed_at && rowTint("waiting"))}>
              <TableCell className={struck(row)}>
                <ClassCell row={row} />
                <RemovedNote row={row} />
                {!row.removed_at &&
                  row.checks.map((check) => (
                    <Notice key={check} kind="waiting" plain className="text-xs">
                      {check}
                    </Notice>
                  ))}
              </TableCell>
              <TableCell className={struck(row)}>{row.state ?? "-"}</TableCell>
              <TableCell className={struck(row)}>{row.premises ?? "-"}</TableCell>
              <TableCell className={struck(row)}>
                {measureWords(row.measure, row.unit_label)}

              </TableCell>
              <TableCell className={cn(numeric, struck(row))}>
                {row.amount === null ? <Unknown /> : formatMeasure(row.amount, row.kind)}
              </TableCell>
              <TableCell className="text-xs text-muted-foreground">{row.source.label}</TableCell>
              <TableCell>
                <RowActions
                  submissionId={submissionId}
                  kind="exposures"
                  row={row}
                  what={`the row ${row.class_code ?? measureWords(row.measure)}`}
                  canRemove={can("remove_row")}
                  canRestore={can("restore_row")}
                  onChanged={changed}
                />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </CardBleed>
  );
}

// -- one line ----------------------------------------------------------------------------------

function totalsLine(line: LineExposure) {
  return line.totals.map((t) => (
    <span key={`${t.measure}:${t.class_code}`} className="inline-flex items-baseline gap-1.5">
      <span className="type-label">
        {measureWords(t.measure, t.unit_label)}
        {t.class_code ? ` (${t.class_code})` : ""}
      </span>
      <span className="type-value">
        <SumOf sum={t.total} kind={t.kind} />
      </span>
    </span>
  ));
}

function LineCard({ line, s, can, changed }: {
  line: LineExposure;
  s: SubmissionDetail;
  can: (action: string) => boolean;
  changed: () => void;
}) {
  const [adding, setAdding] = useState<"row" | "year" | null>(null);
  const done = () => {
    setAdding(null);
    changed();
  };
  const unknownClasses = line.classes_unknown
    ? `${line.classes_unknown} of ${plural(line.classes, "class", "classes")}: amount unknown`
    : null;
  return (
    <SectionCard
      level={3}
      title={`${label(line.line)}${line.requested ? "" : ", under the excess"}`}
      meta={unknownClasses ?? (line.rows.length === 0 ? "no measure held" : "the term asked for")}
    >
      {line.totals.length > 0 ? (
        <p className="flex flex-wrap gap-x-6 gap-y-1">{totalsLine(line)}</p>
      ) : (
        <p className="text-muted-foreground">
          No measure is held for this line: <Unknown />.
        </p>
      )}
      {line.figures.length > 0 && (
        <p className="flex flex-wrap gap-x-6 gap-y-1">
          {line.figures.map((f) => (
            <span key={f.key} className="inline-flex items-baseline gap-1.5">
              <span className="type-label">{f.label}</span>
              <span className="type-value">
                <FigureValue figure={f} />
              </span>
            </span>
          ))}
          {line.totals
            .filter((t) => t.largest_class)
            .map((t) => (
              <span key={`largest:${t.measure}`} className="inline-flex items-baseline gap-1.5">
                <span className="type-label">
                  {t.largest_class!.label}, of {measureWords(t.measure, t.unit_label).toLowerCase()}
                </span>
                <span className="type-value">
                  <FigureValue figure={t.largest_class!} />
                </span>
              </span>
            ))}
        </p>
      )}
      {line.totals.map((t) => (
        <Parts key={`${t.measure}:${t.class_code}`} total={t} />
      ))}
      <RowsTable line={line} submissionId={s.id} can={can} changed={changed} />
      <YearsTable years={line.years} submissionId={s.id} can={can} changed={changed} />
      {line.years.length === 0 && <p className="text-xs text-faint">No earlier year is held for this line.</p>}
      {can("add_row") && adding === null && (
        <div className="flex flex-wrap gap-2">
          <AddButton onClick={() => setAdding("row")}>Add an exposure row</AddButton>
          <AddButton onClick={() => setAdding("year")}>Add an earlier year</AddButton>
        </div>
      )}
      {adding === "row" && (
        <AddRowForm
          submissionId={s.id}
          kind="exposures"
          title={`Add an exposure row to ${label(line.line).toLowerCase()}`}
          fields={[
            { name: "line", label: "Line", type: "choice", choices: LINE_CHOICES, required: true, initial: line.line },
            { name: "measure", label: "Measured by", type: "choice", required: true,
              choices: TERM_MEASURES.map((m) => ({ value: m, label: measureWords(m) })) }, // prettier-ignore
            { name: "class_code", label: "Class code" },
            { name: "class_description", label: "Description" },
            { name: "state", label: "State", hint: "two letters" },
            { name: "location_number", label: "Premises number", type: "number", hint: "when for one premises" },
            { name: "unit_label", label: "What is counted", hint: "for each only" },
            { name: "amount", label: "Amount", type: "number" },
          ]}
          onDone={done}
          onCancel={() => setAdding(null)}
        />
      )}
      {adding === "year" && (
        <AddRowForm
          submissionId={s.id}
          kind="exposure_periods"
          title={`Add an earlier year to ${label(line.line).toLowerCase()}`}
          note="An earlier year is held only with its figure."
          fields={[
            { name: "line", label: "Line", type: "choice", choices: LINE_CHOICES, required: true, initial: line.line },
            { name: "measure", label: "Measured by", type: "choice", required: true,
              choices: [...TERM_MEASURES, "power_units", "insured_value"].map((m) => ({ value: m, label: measureWords(m) })) }, // prettier-ignore
            { name: "period_start", label: "From", type: "date", required: true },
            { name: "period_end", label: "To", type: "date", required: true },
            { name: "amount", label: "Amount", type: "number", required: true },
            { name: "kind", label: "Estimated or audited", type: "choice",
              choices: [{ value: "estimated", label: "Estimated" }, { value: "audited", label: "Audited" }] }, // prettier-ignore
          ]}
          onDone={done}
          onCancel={() => setAdding(null)}
        />
      )}
    </SectionCard>
  );
}

// -- commercial auto ----------------------------------------------------------------------------

function VehiclesCard({ v, s, can, changed }: {
  v: VehiclesView;
  s: SubmissionDetail;
  can: (action: string) => boolean;
  changed: () => void;
}) {
  const [adding, setAdding] = useState(false);
  const count = (sum: VehiclesView["power_units"]) => <SumOf sum={sum} kind="count" />;
  const chart = (title: string, parts: Part[]) =>
    parts.length > 0 && (
      <div className="space-y-1">
        <p className="type-label">{title}</p>
        <BarChart label={title} data={partsChart(title, parts, "count")} />
      </div>
    );
  return (
    <SectionCard
      level={3}
      title="Commercial auto · vehicles"
      meta={v.stated !== null ? `${plural(v.stated, "vehicle")} stated · ${v.listed} on the list` : "no vehicles held"}
    >
      <p className="flex flex-wrap gap-x-6 gap-y-1">
        <span className="inline-flex items-baseline gap-1.5">
          <span className="type-label">Power units</span>
          <span className="type-value">{count(v.power_units)}</span>
        </span>
        <span className="inline-flex items-baseline gap-1.5">
          <span className="type-label">Trailers</span>
          <span className="type-value">{count(v.trailers)}</span>
        </span>
        {v.fleet !== null && <span className="type-value">{v.fleet ? "A fleet: 5 or more power units" : "Not a fleet"}</span>}
        {v.oldest !== null && (
          <span className="inline-flex items-baseline gap-1.5">
            <span className="type-label">Ages</span>
            <span className="type-value tabular-nums">
              {v.newest} to {v.oldest} years
            </span>
          </span>
        )}
        <span className="type-value">
          {v.without_age === 0 ? "Every vehicle has an age" : `${plural(v.without_age, "vehicle")} with no age`}
        </span>
      </p>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,280px),1fr))] gap-4">
        {chart("Vehicles by type and size", v.by_type)}
        {chart("Vehicles by radius", v.by_radius)}
        {chart("Vehicles by use", v.by_use)}
        {chart("Garaged in", v.garaged)}
        {chart("Vehicles by age", v.by_age)}
      </div>
      {v.vehicles.length > 0 && (
        <CardBleed>
          <Table aria-label="Vehicles by identification number">
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Identification number</TableHead>
                <TableHead className={numeric}>Model year</TableHead>
                <TableHead className={numeric}>Age</TableHead>
                <TableHead>Source</TableHead>
                <TableHead className="sr-only">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {v.vehicles.map((x) => (
                <TableRow key={x.id} className={cn(x.checks.length > 0 && !x.removed_at && rowTint("waiting"))}>
                  <TableCell className={cn("font-mono text-xs", struck(x))}>
                    {x.vin}
                    <RemovedNote row={x} />
                    {!x.removed_at &&
                      x.checks.map((c) => (
                        <Notice key={c} kind="waiting" plain className="font-sans text-xs">
                          {c}
                        </Notice>
                      ))}
                  </TableCell>
                  <TableCell className={cn(numeric, struck(x))}>
                    {x.model_year ?? <Unknown />}
                    {x.model_year_from === "vin" && <span className="block text-xs text-faint">from the number</span>}
                  </TableCell>
                  <TableCell className={cn(numeric, struck(x))}>{x.age === null ? <Unknown /> : x.age}</TableCell>
                  <TableCell className="text-xs text-muted-foreground">{x.source.label}</TableCell>
                  <TableCell>
                    <RowActions
                      submissionId={s.id}
                      kind="vehicle_list"
                      row={x}
                      what={`vehicle ${x.vin}`}
                      canRemove={can("remove_row")}
                      canRestore={can("restore_row")}
                      onChanged={changed}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardBleed>
      )}
      {can("add_row") && !adding && <AddButton onClick={() => setAdding(true)}>Add a vehicle</AddButton>}
      {adding && (
        <AddRowForm
          submissionId={s.id}
          kind="vehicle_list"
          title="Add a vehicle"
          note="The model year is read from a well-formed number; one that fails its check is kept and flagged."
          fields={[
            { name: "vin", label: "Identification number", required: true, hint: "17 characters" },
            { name: "model_year", label: "Model year", type: "number" },
            { name: "vehicle_type", label: "Type of vehicle", type: "choice",
              choices: ["trucks_tractors_trailers", "private_passenger", "public", "special", "dealers_garages"].map((value) => ({ value, label: label(value) })) }, // prettier-ignore
            { name: "truck_size", label: "Truck size", type: "choice",
              choices: ["light", "medium", "heavy", "extra_heavy"].map((value) => ({ value, label: label(value) })) }, // prettier-ignore
            { name: "unit", label: "Truck, tractor or trailer", type: "choice",
              choices: ["truck", "tractor", "trailer"].map((value) => ({ value, label: label(value) })) }, // prettier-ignore
          ]}
          onDone={() => {
            setAdding(false);
            changed();
          }}
          onCancel={() => setAdding(false)}
        />
      )}
    </SectionCard>
  );
}

// -- excess ----------------------------------------------------------------------------------------

function TowerCard({ view, s, can, changed }: {
  view: ExposureView;
  s: SubmissionDetail;
  can: (action: string) => boolean;
  changed: () => void;
}) {
  const [adding, setAdding] = useState(false);
  const tower = view.tower!;
  return (
    <SectionCard
      level={3}
      title="Excess · the tower"
      meta={
        <>
          {tower.limit !== null ? formatMoney(tower.limit) : "limit unknown"} over{" "}
          {tower.attachment_point !== null ? formatMoney(tower.attachment_point) : "an attachment point not given"}
        </>
      }
    >
      {tower.underlying.length === 0 ? (
        <p className="text-muted-foreground">No underlying policy is held.</p>
      ) : (
        <CardBleed>
          <Table aria-label="Underlying policies">
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Underlying</TableHead>
                <TableHead>Carrier</TableHead>
                <TableHead className={numeric}>Each</TableHead>
                <TableHead className={numeric}>Aggregate</TableHead>
                <TableHead className={numeric}>Premium as reported</TableHead>
                <TableHead>Source</TableHead>
                <TableHead className="sr-only">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {tower.underlying.map((u) => (
                <TableRow key={u.id}>
                  <TableCell className={struck(u)}>
                    {label(u.line)}
                    {u.description ? <span className="block text-xs text-faint">{u.description}</span> : null}
                    <RemovedNote row={u} />
                  </TableCell>
                  <TableCell className={struck(u)}>{u.carrier ?? <Unknown />}</TableCell>
                  <TableCell className={cn(numeric, struck(u))}>
                    {u.limit_each === null ? <Unknown /> : formatMoney(u.limit_each)}
                  </TableCell>
                  <TableCell className={cn(numeric, struck(u))}>
                    {u.limit_aggregate === null ? <Unknown /> : formatMoney(u.limit_aggregate)}
                  </TableCell>
                  <TableCell className={cn(numeric, struck(u))}>
                    {u.premium === null ? <Unknown /> : formatMoney(u.premium)}
                    {u.premium_source && <span className="block text-xs text-faint">{u.premium_source.label}</span>}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">{u.source.label}</TableCell>
                  <TableCell>
                    <RowActions
                      submissionId={s.id}
                      kind="underlying"
                      row={u}
                      what={`the underlying ${label(u.line).toLowerCase()}`}
                      canRemove={can("remove_row")}
                      canRestore={can("restore_row")}
                      onChanged={changed}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardBleed>
      )}
      <p className="text-xs text-faint">
        Each premium is shown as the submission reports it, with its source; the workbench calculates nothing from it.
      </p>
      {can("add_row") && !adding && <AddButton onClick={() => setAdding(true)}>Add an underlying policy</AddButton>}
      {adding && (
        <AddRowForm
          submissionId={s.id}
          kind="underlying"
          title="Add an underlying policy"
          fields={[
            { name: "line", label: "Line", type: "choice", required: true,
              choices: ["general_liability", "commercial_auto", "employers_liability", "excess", "other"].map((value) => ({ value, label: label(value) })) }, // prettier-ignore
            { name: "description", label: "Description", hint: "for other, or what a lower layer sits on" },
            { name: "carrier", label: "Carrier" },
            { name: "limit_each", label: "Each occurrence or accident", type: "money" },
            { name: "limit_aggregate", label: "Aggregate", type: "money" },
            { name: "premium", label: "Premium as reported", type: "money" },
          ]}
          onDone={() => {
            setAdding(false);
            changed();
          }}
          onCancel={() => setAdding(false)}
        />
      )}
    </SectionCard>
  );
}

// -- property, catastrophe and crime ------------------------------------------------------------

function PropertyCard({ view, s, can, changed }: {
  view: ExposureView;
  s: SubmissionDetail;
  can: (action: string) => boolean;
  changed: () => void;
}) {
  const p = view.property!;
  return (
    <SectionCard level={3} title="Property" meta={`${plural(p.premises, "premises", "premises")} · all premises together`}>
      <p className="flex flex-wrap gap-x-6 gap-y-1">
        <span className="inline-flex items-baseline gap-1.5">
          <span className="type-label">Insured value</span>
          <span className="type-value">
            <SumOf sum={p.insured_value} kind="money" />
          </span>
        </span>
        {p.largest_premises && (
          <span className="inline-flex items-baseline gap-1.5">
            <span className="type-label">{p.largest_premises.label}</span>
            <span className="type-value">
              <FigureValue figure={p.largest_premises} />
            </span>
          </span>
        )}
        <span className="inline-flex items-baseline gap-1.5">
          <span className="type-label">{p.value_per_square_foot.label}</span>
          <span className="type-value">
            <FigureValue figure={p.value_per_square_foot} />
          </span>
        </span>
      </p>
      {p.by_premises.length > 1 && (
        <BarChart label="Insured value by premises" data={partsChart("premises", p.by_premises, "money")} />
      )}
      <YearsTable years={view.property_years} submissionId={s.id} can={can} changed={changed} />
      <p className="text-xs text-faint">Premises and buildings are added, corrected and removed on the Premises topic.</p>
    </SectionCard>
  );
}

const GRADE_WORDS: Record<string, string> = {
  very_high: "Very high",
  high: "High",
  moderate: "Moderate",
  low: "Low",
  very_low: "Very low",
};

function GradesCard({ view }: { view: ExposureView }) {
  const rows = (kind: "hazard" | "crime") => view.grades.filter((g) => g.kind === kind);
  const total = view.property?.insured_value;
  return (
    <SectionCard
      level={3}
      title="Catastrophe · crime"
      meta={
        <>
          {view.grades_synthetic && <Tag>Synthetic</Tag>}{" "}
          {view.grades_fetched_at ? `fetched ${formatDateTime(view.grades_fetched_at)}` : ""}
        </>
      }
    >
      {(["hazard", "crime"] as const).map((kind) =>
        rows(kind).length === 0 ? null : (
          <div key={kind} className="space-y-1">
            <p className="type-subheading">{kind === "hazard" ? "Catastrophe" : "Crime"}</p>
            <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,260px),1fr))] gap-x-6 gap-y-1">
              {rows(kind).map((g) => (
                <li key={g.subject}>
                  <span className="type-label">{label(g.subject)}</span>{" "}
                  {g.grades.map((at, i) => (
                    <span key={at.grade} className="type-value">
                      {i > 0 ? " · " : ""}
                      {GRADE_WORDS[at.grade] ?? label(at.grade)} at {plural(at.premises, "premises", "premises")}
                      {at.insured_value.rows > 0 && total && total.rows > 0 && (
                        <span className="text-muted-foreground">
                          {" "}
                          (<SumOf sum={at.insured_value} kind="money" /> of <SumOf sum={total} kind="money" />)
                        </span>
                      )}
                    </span>
                  ))}
                </li>
              ))}
            </ul>
          </div>
        ),
      )}
    </SectionCard>
  );
}

// -- the topic -------------------------------------------------------------------------------------

export function ExposureTopic({ submission: s, can, onChanged }: PanelProps) {
  const query = useQuery(exposureQuery(s.id));
  const changed = useRowsChanged(s.id, () => onChanged());
  if (query.isPending) return <Loading what="the exposure" />;
  if (query.isError) return <Failed what="the exposure" error={query.error} />;
  const view = query.data;
  const totals = view.insured_totals;
  return (
    <div className="space-y-4">
      <SectionCard
        title="Exposure"
        meta={`the term asked for${view.effective_date ? `, effective ${formatDate(view.effective_date)}` : ""} · each measure apart`}
      >
        <ul className="space-y-1.5">
          {view.lines.map((line) => (
            <li key={line.line} className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
              <span className="w-48 shrink-0 type-subheading">{label(line.line)}</span>
              {line.totals.length > 0 ? totalsLine(line) : <Unknown>no measure held</Unknown>}
              {line.classes_unknown > 0 && (
                <span className="text-xs text-faint">
                  {line.classes_unknown} of {plural(line.classes, "class", "classes")}: amount unknown
                </span>
              )}
            </li>
          ))}
          {view.vehicles && (
            <li className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
              <span className="w-48 shrink-0 type-subheading">Vehicles</span>
              <span className="type-value">
                <SumOf sum={view.vehicles.power_units} kind="count" /> power units
              </span>
              <span className="type-value">
                <SumOf sum={view.vehicles.trailers} kind="count" /> trailers
              </span>
            </li>
          )}
          {view.tower && (
            <li className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
              <span className="w-48 shrink-0 type-subheading">Excess</span>
              <span className="type-value">
                {view.tower.limit !== null ? formatMoney(view.tower.limit) : <Unknown />} over{" "}
                {view.tower.attachment_point !== null ? formatMoney(view.tower.attachment_point) : <Unknown />}
              </span>
              <span className="text-xs text-faint">{plural(view.tower.underlying.filter((u) => !u.removed_at).length, "underlying policy", "underlying policies")}</span>
            </li>
          )}
          {view.property && (
            <li className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
              <span className="w-48 shrink-0 type-subheading">Property</span>
              <span className="type-value">
                <SumOf sum={view.property.insured_value} kind="money" />
              </span>
              <span className="text-xs text-faint">{plural(view.property.premises, "premises", "premises")}</span>
            </li>
          )}
        </ul>
        {(totals.annual_revenue !== null || totals.annual_payroll !== null || totals.employees !== null) && (
          <p className="text-xs text-faint">
            The insured's own totals, never put in place of a line's measure: revenue{" "}
            {totals.annual_revenue === null ? "unknown" : formatMoney(totals.annual_revenue)}, payroll{" "}
            {totals.annual_payroll === null ? "unknown" : formatMoney(totals.annual_payroll)}, employees{" "}
            {totals.employees === null ? "unknown" : formatNumber(totals.employees)}.
          </p>
        )}
      </SectionCard>
      {view.lines.map((line) =>
        line.line === "commercial_auto" && view.vehicles ? (
          <div key={line.line} className="space-y-4">
            <LineCard line={line} s={s} can={can} changed={changed} />
            <VehiclesCard v={view.vehicles} s={s} can={can} changed={changed} />
          </div>
        ) : (
          <LineCard key={line.line} line={line} s={s} can={can} changed={changed} />
        ),
      )}
      {view.tower && <TowerCard view={view} s={s} can={can} changed={changed} />}
      {view.property && <PropertyCard view={view} s={s} can={can} changed={changed} />}
      {view.grades.length > 0 && <GradesCard view={view} />}
    </div>
  );
}
ExposureTopic.queries = (id: string) => [exposureQuery(id)];

/** Whether the submission has anything for the topic: a measure, a vehicle, an excess or property, or a row may be added. */
export function hasExposure(s: SubmissionDetail): boolean {
  return (
    s.exposures.length > 0 ||
    s.exposure_periods.length > 0 ||
    s.vehicle_groups.length > 0 ||
    s.underlying_policies.length > 0 ||
    s.lines.includes("excess") ||
    s.lines.includes("property") ||
    offered(s, "add_row")
  );
}

/** Takes the place of the display-only Exposure topic, under the same key. */
export const EXPOSURE_TOPIC: Topic = {
  key: "liability_classes",
  label: "Exposure",
  content: ExposureTopic,
  hasData: hasExposure,
};

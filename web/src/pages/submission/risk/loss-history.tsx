/**
 * The Loss runs topic's loss history (docs/screens.md sections 5 and 12): a table for each
 * line, a row for each of the five policy years, newest first, then the five-year total. Two
 * views of the same tables. Developed and trended, the default: the incurred column becomes
 * the year's incurred times the development factor for its age at its loss evaluation date and
 * the loss trend to the effective date, from the pricing actuary's current factor load, which
 * it names; paid and reserved stay as reported. As reported: undeveloped, untrended. The
 * exposure is the year's where its period agrees with the loss run's within 31 days. Never a
 * premium. A year that several loss runs share shows each loss evaluation date, and its hover
 * names each loss run. Every figure comes from the API.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { NativeSelect } from "@/components/ui/native-select";
import { Notice, Tag } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { api, type Developed, type DevelopedCell, type Losses, type SubmissionDetail } from "@/lib/api";
import { formatDate, formatMoney, label, plural } from "@/lib/format";

import { LineMark } from "../lines";
import { Amount } from "./pieces";
import { formatMeasure, measureWords } from "./rows";

export type LossView = "developed" | "reported";
type LossLine = Developed["lines"][number];
type LineTiers = NonNullable<SubmissionDetail["line_tiers"]>;

const NO_LOSS_RUN = "no loss run";
const PERIODS_DIFFER = "periods differ";
const EXPOSURE_REASONS = [PERIODS_DIFFER, "exposure unknown"];
const HEAD = "border-b border-border bg-muted px-4 py-2 type-label";
const CELL = "px-4 py-2 text-right type-value tabular-nums";
const YEAR = "px-4 py-2 text-left font-normal text-body tabular-nums";
const COLUMNS_ALIGNED_ACROSS_LINES = "w-full min-w-[60rem] table-fixed text-sm";

function NotApplicable({ title }: { title?: string }) {
  return (
    <span className="text-faint" title={title}>
      -
    </span>
  );
}

function Exposure({ line, cell, view }: { line: LossLine; cell: DevelopedCell; view: LossView }) {
  const e = cell.exposure;
  if (e) {
    const trended = view === "developed" && !e.as_reported;
    const title = [
      `${e.stated_as.replace("_", " ")}, ${formatDate(e.period_start)} to ${formatDate(e.period_end)}`,
      trended ? `${formatMeasure(e.amount, e.kind)} as given, trended over ${e.trend_years} years` : null,
    ]
      .filter(Boolean)
      .join(" · ");
    return <span title={title}>{formatMeasure(trended ? e.trended : e.amount, e.kind)}</span>;
  }
  if (line.line === "excess") return <NotApplicable title="no exposure of its own" />;
  return <Unknown>{cell.missing.includes(PERIODS_DIFFER) ? PERIODS_DIFFER : "unknown"}</Unknown>;
}

/** The loss evaluation date, or each of them in a year that several loss runs share. */
function LossDates({ cell }: { cell: DevelopedCell }) {
  const dates = cell.loss_runs.length ? cell.loss_runs.map((run) => run.valuation_date) : [cell.valuation_date];
  return [...new Set(dates)].map((date, i) => (
    // Positioned: loose, the sr-only word leaves the table's scroll box and widens the page.
    <span key={date ?? "unknown"} className="relative block">
      {i > 0 && <span className="sr-only">and </span>}
      {date ? formatDate(date) : <Unknown />}
    </span>
  ));
}

const factorWords = (cell: DevelopedCell) => [
  cell.development_factor ? `factor ${cell.development_factor} at ${cell.factor_months} months (${cell.age_months} months old)` : null,
  cell.trend_factor ? `trend ×${cell.trend_factor} over ${cell.trend_years} years` : null,
];

/** A shared year's hover line for one loss run. Its figure is left out: rounded, the lines
 * could add up to a dollar more than the year's. */
const runWords = (run: DevelopedCell) =>
  `${formatDate(run.valuation_date)} (covers ${formatDate(run.period_start)} to ${formatDate(run.period_end)}): ` +
  [`incurred ${formatMoney(run.incurred)}`, ...factorWords(run)].join(" · ");

function DevelopedLoss({ cell, scale }: { cell: DevelopedCell; scale: string | null }) {
  if (cell.developed_trended === null) {
    return (
      <>
        <Unknown />
        {cell.missing
          .filter((m) => !EXPOSURE_REASONS.includes(m))
          .map((m) => (
            <span key={m} className="block text-xs text-faint">
              {m}
            </span>
          ))}
      </>
    );
  }
  const reported = `incurred ${formatMoney(cell.incurred)} as reported`;
  const title = cell.loss_runs.length
    ? [`${reported}, from ${cell.loss_runs.length} loss runs`, ...cell.loss_runs.map(runWords)].join("\n")
    : [reported, ...factorWords(cell), cell.per_unit !== null && scale ? `${formatMoney(cell.per_unit)} ${scale}` : null]
        .filter(Boolean)
        .join(" · ");
  return <span title={title}>{formatMoney(cell.developed_trended)}</span>;
}

function YearRow({ line, cell, view }: { line: LossLine; cell: DevelopedCell; view: LossView }) {
  if (cell.missing.includes(NO_LOSS_RUN)) {
    return (
      <tr className="border-b border-subtle align-top">
        <th scope="row" className={YEAR}>
          {cell.year}
        </th>
        <td colSpan={7} className="px-4 py-2 text-left text-muted-foreground">
          {NO_LOSS_RUN}
          {cell.count ? ` · ${plural(cell.count, "claim")} listed` : ""}
        </td>
      </tr>
    );
  }
  return (
    <tr
      className="border-b border-subtle align-top"
      title={cell.count === null ? "A claim with no date of loss or no line may fall in this year" : undefined}
    >
      <th scope="row" className={YEAR}>
        {cell.year}
      </th>
      <td className={CELL}>
        <Exposure line={line} cell={cell} view={view} />
      </td>
      <td className={CELL}>{cell.open ?? <Unknown />}</td>
      <td className={CELL}>{cell.count ?? <Unknown />}</td>
      <td className={CELL}>
        <Amount value={cell.paid} />
      </td>
      <td className={CELL}>
        <Amount value={cell.reserved} />
      </td>
      <td className={CELL}>
        {view === "developed" ? <DevelopedLoss cell={cell} scale={line.scale} /> : <Amount value={cell.incurred} />}
      </td>
      <td className={CELL}>
        <LossDates cell={cell} />
      </td>
    </tr>
  );
}

function ExposureTotal({ line }: { line: LossLine }) {
  if (line.line === "excess") return <NotApplicable title="no exposure of its own" />;
  const kind = line.cells.find((c) => c.exposure)?.exposure?.kind;
  if (line.reported_exposure_total !== null && kind) return <>{formatMeasure(line.reported_exposure_total, kind)}</>;
  const known = line.exposure_years_known;
  return (
    <>
      <Unknown />
      {known > 0 && (
        <span className="block text-xs text-faint">
          {known} of {plural(line.cells.length, "year")} known
        </span>
      )}
    </>
  );
}

function TotalRow({ line, view }: { line: LossLine; view: LossView }) {
  const t = line.total;
  const uncovered = t.state === "no_loss_run";
  const newest = line.cells.at(-1);
  return (
    <tr className="align-top" title={uncovered ? "A year no loss run covers is among the five" : undefined}>
      <th scope="row" className={YEAR}>
        5 years
      </th>
      <td className={CELL}>{view === "reported" ? <ExposureTotal line={line} /> : <NotApplicable />}</td>
      <td className={CELL}>{uncovered ? <Unknown /> : (t.open ?? <Unknown />)}</td>
      <td className={CELL}>
        {uncovered ? (
          <>
            <Unknown />
            {t.count ? <span className="block text-xs text-faint">{plural(t.count, "claim")} listed</span> : null}
          </>
        ) : (
          (t.count ?? <Unknown />)
        )}
      </td>
      <td className={CELL}>
        <Amount value={t.paid} />
      </td>
      <td className={CELL}>
        <Amount value={t.reserved} />
      </td>
      <td className={CELL}>
        <Amount value={view === "developed" ? line.developed_total : t.incurred} />
      </td>
      <td className={CELL}>
        {view === "developed" ? (
          <NotApplicable />
        ) : newest ? (
          <LossDates cell={newest} />
        ) : (
          <Unknown />
        )}
      </td>
    </tr>
  );
}

function MeasureChoice({ line, name, onMeasure }: {
  line: LossLine;
  name: string;
  onMeasure: (line: string, measure: string) => void;
}) {
  if (line.measures.length > 1) {
    return (
      <NativeSelect
        aria-label={`Set ${name.toLowerCase()} against`}
        value={line.measure ?? ""}
        onChange={(event) => onMeasure(line.line, event.target.value)}
      >
        {line.measures.map((m) => (
          <option key={m} value={m}>
            against {measureWords(m).toLowerCase()}
          </option>
        ))}
      </NativeSelect>
    );
  }
  if (line.measure) return <span className="type-meta">against {measureWords(line.measure).toLowerCase()}</span>;
  if (line.line === "excess") return <span className="type-meta">no exposure of its own</span>;
  return null;
}

function LineTable({ line, tiers, view, onMeasure }: {
  line: LossLine;
  tiers: LineTiers;
  view: LossView;
  onMeasure: (line: string, measure: string) => void;
}) {
  const name = label(line.line);
  const columns = [
    "Exposure",
    "Open claims",
    "Reported claims",
    view === "developed" ? "Paid as reported" : "Paid",
    view === "developed" ? "Reserved as reported" : "Reserved",
    view === "developed" ? "Developed and trended loss" : "Incurred",
    "Loss evaluation date",
  ];
  return (
    <div className="border-t border-subtle">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2">
        <h3 className="type-subheading">
          <LineMark line={line.line} tiers={tiers} />
        </h3>
        <MeasureChoice line={line} name={name} onMeasure={onMeasure} />
      </div>
      <div className="overflow-x-auto">
        <table className={COLUMNS_ALIGNED_ACROSS_LINES} aria-label={`${name} losses by policy year`}>
          <thead>
            <tr>
              <th scope="col" className={`${HEAD} text-left`}>
                Year
              </th>
              {columns.map((c) => (
                <th key={c} scope="col" className={`${HEAD} text-right`}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...line.cells].reverse().map((cell) => (
              <YearRow key={cell.year} line={line} cell={cell} view={view} />
            ))}
            <TotalRow line={line} view={view} />
          </tbody>
        </table>
      </div>
    </div>
  );
}

function FactorTable({ d }: { d: Developed }) {
  if (d.load_number === null) return <>no factor table loaded</>;
  return (
    <>
      factor table {d.load_number}
      {d.load_synthetic && (
        <>
          {" "}
          <Tag>Synthetic</Tag>
        </>
      )}{" "}
      · <Link to="/factors" className="link">the factors</Link>
    </>
  );
}

function leftOut({ excluded, unplaced, outside_years: outside }: Losses): string {
  const one = (n: number, singular: string, many: string) => (n === 1 ? singular : many);
  return [
    excluded > 0 && ` ${plural(excluded, "excluded claim")} ${one(excluded, "is", "are")} left out.`,
    unplaced > 0 &&
      ` ${plural(unplaced, "claim")} ${one(unplaced, "has", "have")} no date of loss or line and ${one(unplaced, "is", "are")} in no year.`,
    outside > 0 && ` ${plural(outside, "claim")} ${one(outside, "is", "are")} dated outside the five years.`,
  ]
    .filter(Boolean)
    .join("");
}

export function LossHistoryCard({ submissionId, lineTiers, losses, view, measures, onMeasure }: {
  submissionId: string;
  lineTiers: LineTiers;
  losses: Losses;
  view: LossView;
  measures: Record<string, string>;
  onMeasure: (line: string, measure: string) => void;
}) {
  const developed = useQuery({
    queryKey: ["developed", submissionId, measures],
    queryFn: () => api.developed(submissionId, measures),
    placeholderData: keepPreviousData,
  });
  if (developed.isPending) return <Loading what="the loss history" />;
  if (developed.isError) return <Failed what="the loss history" error={developed.error} />;
  const d = developed.data;
  if (d.effective_date === null) {
    return (
      <Notice kind="waiting">The effective date is unknown, so the five policy years cannot be set out.</Notice>
    );
  }
  const yearsMissingFigures =
    view === "developed"
      ? d.lines.reduce((n, l) => n + l.cells.filter((c) => c.missing.length > 0 && !c.missing.includes(NO_LOSS_RUN)).length, 0)
      : 0;
  return (
    <Card className="overflow-hidden">
      <CardHeader>
        <CardTitle>{view === "developed" ? "Losses developed and trended" : "Loss history by line"}</CardTitle>
        <p className="type-meta">
          5 policy years before {formatDate(d.effective_date)} ·{" "}
          {view === "developed" ? <FactorTable d={d} /> : "as reported: undeveloped, untrended"}
        </p>
      </CardHeader>
      {d.lines.map((line) => (
        <LineTable key={line.line} line={line} tiers={lineTiers} view={view} onMeasure={onMeasure} />
      ))}
      <CardContent className="space-y-1 border-t border-subtle not-first:pt-3">
        {d.lines.length === 0 && <p className="text-muted-foreground">No lines requested.</p>}
        {view === "developed" && (
          <p className="text-xs text-faint">
            Developed and trended loss: incurred times the development factor for the year's age at its loss
            evaluation date, times the loss trend from the middle of the policy year to {formatDate(d.effective_date)}.
            Paid and reserved are as reported, and a money exposure is trended. It shows losses developed and
            trended, never a premium, and no rule or score reads it.
          </p>
        )}
        {d.lines.some((line) => line.cells.some((cell) => cell.loss_runs.length > 0)) && (
          <p className="text-xs text-faint">
            Where more than one loss run covers a year,{" "}
            {view === "developed" && "each claim is developed and trended from its own loss run, and "}each loss
            evaluation date is shown.
          </p>
        )}
        <p className="text-xs text-faint">
          A year no loss run covers says "no loss run", and a figure that takes in a claim with no amount, or a
          total that takes in a year no loss run covers, says "unknown"; neither is counted as zero. A year's
          exposure is shown only where its period agrees with the loss run's within 31 days; nothing is prorated.
          {leftOut(losses)}
        </p>
        {yearsMissingFigures > 0 && (
          <p className="text-xs text-faint">
            {plural(yearsMissingFigures, "year")} {yearsMissingFigures === 1 ? "says" : "say"} what is missing.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

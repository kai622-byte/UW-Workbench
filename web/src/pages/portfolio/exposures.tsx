/**
 * Exposures: each line's own measures (`exposure-book.tsx`), premium as
 * reported (`premium.tsx`), and the insured's own figures: a measure the reader picks, by
 * governing state and by industry type, as bars with a table beside them. It always says
 * how many submissions lack the measure; a submission with no state or no industry type
 * is counted under "Unknown".
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { BarChart, ShareBar, slotOf, Swatch, type ChartSlot } from "@/components/ui/chart";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  api,
  type ExposureMeasure,
  type ExposureRow,
  type PortfolioExposures,
  type PortfolioQuery,
} from "@/lib/api";
import { formatMoney, formatNumber, label } from "@/lib/format";
import type { useUrlState } from "@/lib/url-state";

import { ExposureBookView } from "./exposure-book";
import { queueLink } from "./filters";
import { CountLink, Section, SyntheticNote } from "./parts";
import { PremiumView } from "./premium";

const INSURED = new Set<string>([
  "submissions", "bound", "annual_revenue", "annual_payroll", "total_insured_value", "vehicles", "premises",
]); // prettier-ignore

const PARTS = [
  { value: "", label: "By measure" },
  { value: "premium", label: "Premium as reported" },
  { value: "insured", label: "The insured's figures" },
] as const;

const MEASURES: { value: ExposureMeasure; label: string }[] = [
  { value: "submissions", label: "Submissions" },
  { value: "bound", label: "Bound policies" },
  { value: "annual_revenue", label: "Annual revenue" },
  { value: "annual_payroll", label: "Annual payroll" },
  { value: "total_insured_value", label: "Total insured value" },
  { value: "vehicles", label: "Vehicles" },
  { value: "premises", label: "Premises" },
];

export function ExposuresView({
  bar,
  url,
}: {
  bar: PortfolioQuery;
  url: ReturnType<typeof useUrlState>;
}) {
  // A view saved before the exposure measures named the insured's measure `measure`, with
  // no `measure_line`: it still opens on the insured's figures.
  const saved = url.get("measure");
  const older = !url.get("x") && !url.get("measure_line") && INSURED.has(saved);
  const part = older ? "insured" : (PARTS.find((p) => p.value === url.get("x"))?.value ?? "");
  return (
    <div className="space-y-6">
      <nav aria-label="Exposures" className="inline-flex gap-1 rounded-md border p-0.5">
        {PARTS.map((p) => (
          <button
            key={p.value}
            type="button"
            aria-current={p.value === part ? "page" : undefined}
            onClick={() => url.update({ x: p.value })}
            className={
              p.value === part
                ? "rounded-sm bg-accent px-3 py-1 font-semibold text-foreground"
                : "rounded-sm px-3 py-1 text-muted-foreground hover:text-foreground"
            }
          >
            {p.label}
          </button>
        ))}
      </nav>
      {part === "" ? (
        <ExposureBookView bar={bar} url={url} />
      ) : part === "premium" ? (
        <PremiumView bar={bar} url={url} />
      ) : (
        <InsuredFigures bar={bar} url={url} />
      )}
    </div>
  );
}

function InsuredFigures({
  bar,
  url,
}: {
  bar: PortfolioQuery;
  url: ReturnType<typeof useUrlState>;
}) {
  // Its own key: "measure" is the exposure measure's (exposure-book.tsx).
  const measure = (url.get("insured_measure") ||
    (INSURED.has(url.get("measure")) && !url.get("measure_line") ? url.get("measure") : "") ||
    "submissions") as ExposureMeasure;
  const exposures = useQuery({
    queryKey: ["portfolio", "exposures", bar, measure],
    queryFn: () => api.portfolioExposures(bar, measure),
    placeholderData: keepPreviousData,
  });
  const e = exposures.data;
  return (
    <div className="space-y-6">
      <label className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground">Measure</span>
        <NativeSelect
          aria-label="Measure"
          value={measure}
          onChange={(event) => url.update({ insured_measure: event.target.value })}
        >
          {MEASURES.map((m) => (
            <option key={m.value} value={m.value}>
              {m.label}
            </option>
          ))}
        </NativeSelect>
      </label>
      {exposures.isError ? (
        <Notice kind="failed" role="alert">
          Could not load the exposures: {exposures.error.message}
        </Notice>
      ) : !e ? (
        <Working>Loading the exposures</Working>
      ) : (
        <>
          <SyntheticNote count={e.synthetic} total={e.submissions} />
          <Summary e={e} bar={bar} />
          <div className="space-y-10">
            <Breakdown title="By industry type" rows={e.by_industry_type} e={e} bar={bar} bySegment />
            <Breakdown title="By governing state" rows={e.by_state} e={e} bar={bar} />
          </div>
          {e.by_state.length > 0 && (
            <p className="text-xs text-faint">
              A submission whose lines are written in more than one state counts under each of
              them, so the states can add up to more than the whole.
            </p>
          )}
        </>
      )}
    </div>
  );
}

function show(e: PortfolioExposures, value: string | null): string {
  if (value === null) return "unknown";
  return e.money ? formatMoney(value) : formatNumber(value);
}

function Summary({ e, bar }: { e: PortfolioExposures; bar: PortfolioQuery }) {
  const lacking = e.lacking;
  const applies = e.submissions - e.not_applicable;
  const parts: string[] = [];
  let lackingWords: ReactNode = null;
  if (e.measure !== "submissions" && e.measure !== "bound") {
    lackingWords =
      lacking === 0 ? (
        "Every submission it applies to has a value. "
      ) : (
        <>
          <CountLink bar={bar} queue={e.lacking_queue} count={lacking} label={`lacking ${e.label.toLowerCase()}`} /> of{" "}
          {formatNumber(applies)} submission{applies === 1 ? "" : "s"} it applies to {lacking === 1 ? "lacks" : "lack"} it, so
          the total is short of the whole.{" "}
        </>
      );
  }
  if (e.applies_to && e.not_applicable > 0) {
    parts.push(
      `${formatNumber(e.not_applicable)} more do not request ${label(e.applies_to).toLowerCase()}, so it does not apply to them.`,
    );
  }
  return (
    <div className="space-y-1">
      <p className="type-metric">
        {e.label}: <span className="tabular-nums">{show(e, e.value)}</span>
        <span className="ml-2 text-sm text-muted-foreground">
          across {formatNumber(e.submissions)} submission{e.submissions === 1 ? "" : "s"}
        </span>
      </p>
      {(lackingWords || parts.length > 0) && (
        <p className="text-sm text-muted-foreground">
          {lackingWords}
          {parts.join(" ")}
        </p>
      )}
    </div>
  );
}

const compactMoney = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
});
const compactNumber = new Intl.NumberFormat("en-US", { notation: "compact", minimumFractionDigits: 0, maximumFractionDigits: 1 });

function compact(e: PortfolioExposures, value: string): string {
  return (e.money ? compactMoney : compactNumber).format(Number(value));
}

/** The chart colour of a row: industry types by their segment, states in one hue. */
function slotFor(e: PortfolioExposures, r: ExposureRow, bySegment: boolean): ChartSlot | null {
  if (r.key === "unknown") return null;
  if (!bySegment) return 1;
  return slotOf(r.segment ? e.segments.indexOf(r.segment) : -1);
}

function Breakdown({
  title,
  rows,
  e,
  bar,
  bySegment = false,
}: {
  title: string;
  rows: ExposureRow[];
  e: PortfolioExposures;
  bar: PortfolioQuery;
  bySegment?: boolean;
}) {
  const counted = e.measure !== "submissions" && e.measure !== "bound";
  const name = title.replace("By ", "");
  const known = rows.filter((r): r is ExposureRow & { value: string } => r.value !== null);
  const shares = bySegment
    ? [
        ...e.segments.map((segment, index) => ({
          label: segment,
          slot: slotOf(index),
          value: known.filter((r) => r.segment === segment).reduce((sum, r) => sum + Number(r.value), 0),
        })),
        {
          label: "Unknown",
          slot: null,
          value: known.filter((r) => r.key === "unknown").reduce((sum, r) => sum + Number(r.value), 0),
        },
      ]
    : [];
  return (
    <Section title={title}>
      {rows.length === 0 ? (
        <p className="text-muted-foreground">No submissions match these filters.</p>
      ) : (
        <div className="flex flex-wrap gap-6">
          <div className="min-w-0 flex-[3_1_420px] space-y-4">
            {known.length === 0 ? (
              <p className="text-muted-foreground">{e.label} unknown</p>
            ) : (
              <>
                {bySegment && <ShareBar label={`${e.label} by segment`} parts={shares} />}
                <BarChart
                  label={`${e.label} ${title.toLowerCase()}`}
                  data={known.map((r) => ({
                    key: r.key,
                    label: r.label,
                    value: Number(r.value),
                    display: compact(e, r.value),
                    slot: slotFor(e, r, bySegment),
                    unknown: r.key === "unknown",
                    href: queueLink(bar, e.measure === "bound" ? { ...r.queue, outcome: "bound" } : r.queue),
                    detail: [
                      `${formatNumber(r.submissions)} submission${r.submissions === 1 ? "" : "s"}`,
                      ...(bySegment && r.segment ? [r.segment] : []),
                      ...(counted && r.lacking ? [`${formatNumber(r.lacking)} lacking it`] : []),
                    ].join(" · "),
                  }))}
                />
              </>
            )}
          </div>
          <div className="min-w-0 flex-[2_1_300px] self-start overflow-hidden rounded-md border border-subtle">
            <Table aria-label={`${e.label} ${title.toLowerCase()}`}>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>{name.replace(/^./, (c) => c.toUpperCase())}</TableHead>
                  <TableHead className="text-right">{e.label}</TableHead>
                  {/* With submissions as the measure, the measure is the count: once. */}
                  {e.measure !== "submissions" && <TableHead className="text-right">Submissions</TableHead>}
                  {counted && <TableHead className="text-right">Lacking it</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.key}>
                    <TableCell className={r.key === "unknown" ? "text-faint" : undefined}>
                      <span className="inline-flex items-center gap-2">
                        {bySegment && <Swatch slot={slotFor(e, r, bySegment)} />}
                        {r.label}
                      </span>
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {e.measure === "bound" ? (
                        <CountLink
                          bar={bar}
                          queue={{ ...r.queue, outcome: "bound" }}
                          count={Number(r.value)}
                          label={`bound policies, ${r.label}`}
                        />
                      ) : e.measure === "submissions" ? (
                        <CountLink bar={bar} queue={r.queue} count={r.submissions} label={`submissions, ${r.label}`} />
                      ) : (
                        show(e, r.value)
                      )}
                    </TableCell>
                    {e.measure !== "submissions" && (
                      <TableCell className="text-right">
                        <CountLink bar={bar} queue={r.queue} count={r.submissions} label={`submissions, ${r.label}`} />
                      </TableCell>
                    )}
                    {counted && (
                      <TableCell className="text-right tabular-nums">
                        {r.lacking ? (
                          <CountLink
                            bar={bar}
                            queue={r.lacking_queue}
                            count={r.lacking}
                            label={`lacking ${e.label.toLowerCase()}, ${r.label}`}
                          />
                        ) : (
                          <span className="text-faint">none</span>
                        )}
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      )}
    </Section>
  );
}

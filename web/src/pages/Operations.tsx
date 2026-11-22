/**
 * Operations (`m5g-portfolio`; depth contract section 5; docs/screens.md section 12): for
 * the chosen period, the working days from received to extracted, cleared, triaged, in
 * review, completed, quoted and closed, as medians and the middle half, with time waiting
 * on the broker taken out and shown apart; by line, industry type, tier, broker, office,
 * underwriter and month; the quote and bind ratios and the indications beside them. Every
 * figure says how many submissions it rests on and how many are unknown, and opens them.
 * Analysis for people: nothing here changes a rule, a weight or a score.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { SpreadBar } from "@/components/ui/chart";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type OperationsBy, type OperationsRow, type PortfolioQuery, type Spread } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

import { FilterBar, useBar } from "./portfolio";
import { CountLink, PerIndication, RatioWords, Section, SyntheticNote } from "./portfolio/parts";

const BY: { value: OperationsBy; label: string }[] = [
  { value: "line", label: "By line" },
  { value: "industry_type", label: "By industry type" },
  { value: "tier", label: "By tier" },
  { value: "broker", label: "By broker" },
  { value: "office", label: "By office" },
  { value: "underwriter", label: "By underwriter" },
  { value: "month", label: "By month of the effective date" },
];

function days(value: string | null): string {
  return value === null ? "" : `${Number(value).toFixed(1)} days`;
}

/** A spread in words: "8.0 days (5.0 to 12.3)", or "unknown". */
function SpreadWords({ spread }: { spread: Spread }) {
  if (spread.median === null) return <span className="text-faint">unknown</span>;
  return (
    <span className="whitespace-nowrap tabular-nums">
      {days(spread.median)}
      {spread.low !== null && spread.high !== null && spread.low !== spread.high && (
        <span className="ml-1 text-xs text-faint">
          ({Number(spread.low).toFixed(1)} to {Number(spread.high).toFixed(1)})
        </span>
      )}
    </span>
  );
}

function RestsOn({ spread, bar, what }: { spread: Spread; bar: PortfolioQuery; what: string }) {
  return (
    <span className="whitespace-nowrap text-sm">
      on <CountLink bar={bar} queue={spread.known.queue} count={spread.known.count} label={`with a time ${what}`} />
      {spread.unknown.count > 0 && (
        <>
          {" "}
          · unknown <CountLink bar={bar} queue={spread.unknown.queue} count={spread.unknown.count} label={`unknown ${what}`} />
        </>
      )}
    </span>
  );
}

function Ratios({ row, bar }: { row: OperationsRow; bar: PortfolioQuery }) {
  const i = row.indications;
  return (
    <dl className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-x-6 gap-y-2">
      {[
        ["Quoted", <CountLink key="q" bar={bar} queue={row.quoted.queue} count={row.quoted.count} label="quoted" />],
        ["Bound", <CountLink key="b" bar={bar} queue={row.bound.queue} count={row.bound.count} label="bound" />],
        ["Quote rate", <RatioWords key="qr" ratio={row.quote_rate} none="no submissions" />],
        ["Bind rate", <RatioWords key="br" ratio={row.bind_rate} none="no quotes" />],
        ["Indicated", <CountLink key="i" bar={bar} queue={i.indicated.queue} count={i.indicated.count} label="indicated" />],
        ["Indicated to quoted", <RatioWords key="iq" ratio={i.to_quoted} none="no indications" opens={{ bar, part: i.indicated_quoted.queue, whole: i.indicated.queue, label: "indicated to quoted" }} />],
        ["Indicated to bound", <RatioWords key="ib" ratio={i.to_bound} none="no indications" opens={{ bar, part: i.indicated_bound.queue, whole: i.indicated.queue, label: "indicated to bound" }} />],
        ["Quoted per indication", <PerIndication key="qpi" bar={bar} indications={i} label="quoted per indication" />],
      ].map(([name, value]) => (
        <div key={String(name)}>
          <dt className="type-label">{name}</dt>
          <dd className="type-value">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function OperationsPage() {
  const url = useUrlState();
  const { bar, ready } = useBar(url);
  const by = (BY.find((b) => b.value === url.get("by"))?.value ?? "line") as OperationsBy;
  const result = useQuery({
    queryKey: ["operations", bar, by],
    queryFn: () => api.operations(bar, by),
    placeholderData: keepPreviousData,
    enabled: ready,
  });
  const o = result.data;
  // A milestone from the address that the page does not offer falls back to quoted.
  const asked = url.get("milestone");
  const milestone = o && o.milestones.slice(1).includes(asked) ? asked : "quoted";
  return (
    <div className="space-y-4">
      <h1 className="type-page-title">Operations</h1>
      <p className="measure text-muted-foreground">
        How long submissions take, from the event record. Days are calendar days, weekends as they fall,
        with time waiting on the broker taken out and shown apart. A time not recorded is unknown and
        counted, never nought. Nothing on this page changes a rule, a weight or a score.
      </p>
      <FilterBar url={url} screen={null} />
      {result.isError ? (
        <Notice kind="failed" role="alert">
          Could not load the operations views: {result.error.message}
        </Notice>
      ) : !o ? (
        <Working>Loading the operations views</Working>
      ) : (
        <div className="space-y-6 animate-enter">
          <SyntheticNote count={o.synthetic} />
          <Section
            title="From received"
            aside={
              <span className="text-sm text-muted-foreground">
                <CountLink bar={bar} queue={o.whole.submissions.queue} count={o.whole.submissions.count} label="submissions" />{" "}
                submissions
              </span>
            }
          >
            <MilestoneTable row={o.whole} labels={o.labels} milestones={o.milestones} bar={bar} />
            <p className="text-sm text-muted-foreground">
              Waited on the broker:{" "}
              <CountLink bar={bar} queue={o.whole.waiting.waited.queue} count={o.whole.waiting.waited.count} label="waited on the broker" />{" "}
              {o.whole.waiting.waited.count === 1 ? "submission" : "submissions"}
              {o.whole.waiting.median !== null && `, for ${days(o.whole.waiting.median)} at the median`}.
            </p>
            <Ratios row={o.whole} bar={bar} />
          </Section>
          <Section title="Step by step">
            <div className="-mx-4">
              <Table aria-label="Step by step">
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>From</TableHead>
                    <TableHead>To</TableHead>
                    <TableHead className="text-right">Median (middle half)</TableHead>
                    <TableHead>Rests on</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {o.steps.map((s) => (
                    <TableRow key={`${s.start}-${s.end}`}>
                      <TableCell>{o.labels[s.start]}</TableCell>
                      <TableCell>{o.labels[s.end]}</TableCell>
                      <TableCell className="text-right">
                        <SpreadWords spread={s.spread} />
                      </TableCell>
                      <TableCell>
                        <RestsOn spread={s.spread} bar={bar} what={`from ${o.labels[s.start]} to ${o.labels[s.end]}`} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </Section>
          <Section
            title={BY.find((b) => b.value === by)!.label}
            aside={
              <span className="flex flex-wrap items-center gap-2">
                <NativeSelect aria-label="Break down" value={by} onChange={(event) => url.update({ by: event.target.value === "line" ? "" : event.target.value })}>
                  {BY.map((b) => (
                    <option key={b.value} value={b.value}>
                      {b.label}
                    </option>
                  ))}
                </NativeSelect>
                <NativeSelect aria-label="Days to" value={milestone} onChange={(event) => url.update({ milestone: event.target.value === "quoted" ? "" : event.target.value })}>
                  {o.milestones.slice(1).map((m) => (
                    <option key={m} value={m}>
                      Days to {o.labels[m]!.toLowerCase()}
                    </option>
                  ))}
                </NativeSelect>
              </span>
            }
          >
            <Breakdown o={o} rows={o.rows} milestone={milestone} bar={bar} />
          </Section>
        </div>
      )}
    </div>
  );
}

function MilestoneTable({
  row,
  labels,
  milestones,
  bar,
}: {
  row: OperationsRow;
  labels: Record<string, string>;
  milestones: string[];
  bar: PortfolioQuery;
}) {
  const max = Math.max(1, ...Object.values(row.times).map((s) => Number(s.high ?? s.median ?? 0)));
  return (
    <div className="-mx-4">
      <Table aria-label="Days from received to each milestone">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>To</TableHead>
            <TableHead className="text-right">Median (middle half)</TableHead>
            <TableHead className="w-1/4">
              <span className="sr-only">The median and the middle half</span>
            </TableHead>
            <TableHead>Rests on</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {milestones.slice(1).map((m) => {
            const s = row.times[m]!;
            return (
              <TableRow key={m}>
                <TableCell>{labels[m]}</TableCell>
                <TableCell className="text-right">
                  <SpreadWords spread={s} />
                </TableCell>
                <TableCell>
                  <SpreadBar
                    median={s.median === null ? null : Number(s.median)}
                    low={s.low === null ? null : Number(s.low)}
                    high={s.high === null ? null : Number(s.high)}
                    max={max}
                  />
                </TableCell>
                <TableCell>
                  <RestsOn spread={s} bar={bar} what={`to ${labels[m]!.toLowerCase()}`} />
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}

function Breakdown({
  o,
  rows,
  milestone,
  bar,
}: {
  o: { labels: Record<string, string> };
  rows: OperationsRow[];
  milestone: string;
  bar: PortfolioQuery;
}) {
  const max = Math.max(1, ...rows.map((r) => Number(r.times[milestone]?.high ?? r.times[milestone]?.median ?? 0)));
  const to = o.labels[milestone]!.toLowerCase();
  return (
    <div className="-mx-4 overflow-x-auto">
      <Table aria-label="Operations breakdown">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead />
            <TableHead className="text-right">Submissions</TableHead>
            <TableHead className="text-right">Days to {to}</TableHead>
            <TableHead className="w-40">
              <span className="sr-only">The median and the middle half</span>
            </TableHead>
            <TableHead>Rests on</TableHead>
            <TableHead className="text-right">Waited on the broker</TableHead>
            <TableHead className="text-right">Quote rate</TableHead>
            <TableHead className="text-right">Bind rate</TableHead>
            <TableHead className="text-right">Indicated</TableHead>
            <TableHead className="text-right">Indicated to quoted</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => {
            const s = r.times[milestone]!;
            return (
              <TableRow key={r.key}>
                <TableCell className={r.key === "unknown" || r.key === "unassigned" ? "text-faint" : undefined}>{r.label}</TableCell>
                <TableCell className="text-right">
                  <CountLink bar={bar} queue={r.submissions.queue} count={r.submissions.count} label={`submissions, ${r.label}`} />
                </TableCell>
                <TableCell className="text-right">
                  <SpreadWords spread={s} />
                </TableCell>
                <TableCell>
                  <SpreadBar
                    median={s.median === null ? null : Number(s.median)}
                    low={s.low === null ? null : Number(s.low)}
                    high={s.high === null ? null : Number(s.high)}
                    max={max}
                  />
                </TableCell>
                <TableCell>
                  <RestsOn spread={s} bar={bar} what={`to ${to}, ${r.label}`} />
                </TableCell>
                <TableCell className="text-right">
                  <CountLink bar={bar} queue={r.waiting.waited.queue} count={r.waiting.waited.count} label={`waited on the broker, ${r.label}`} />
                  {r.waiting.median !== null && <span className="ml-1 text-xs text-faint">({days(r.waiting.median)})</span>}
                </TableCell>
                <TableCell className="text-right">
                  <RatioWords ratio={r.quote_rate} none="no submissions" />
                </TableCell>
                <TableCell className="text-right">
                  <RatioWords ratio={r.bind_rate} none="no quotes" />
                </TableCell>
                <TableCell className="text-right">
                  <CountLink bar={bar} queue={r.indications.indicated.queue} count={r.indications.indicated.count} label={`indicated, ${r.label}`} />
                </TableCell>
                <TableCell className="text-right">
                  <RatioWords
                    ratio={r.indications.to_quoted}
                    none="no indications"
                    opens={{ bar, part: r.indications.indicated_quoted.queue, whole: r.indications.indicated.queue, label: `indicated to quoted, ${r.label}` }}
                  />
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      <p className="px-4 pt-2 text-xs text-faint">
        A submission with several lines is under each line. {formatNumber(rows.length)} rows.
      </p>
    </div>
  );
}

/**
 * Over time (docs/screens.md section 12): the quote rate, the bind rate,
 * the share Preferred and the submissions by month or by quarter of the effective date,
 * with the indications counted on their own beside the quotes. Choosing an underwriter
 * shows that person's series (the roles that read the portfolio may). Every point opens
 * its submissions in the work queue; a period with nothing to divide by is a gap.
 */

import { useQuery } from "@tanstack/react-query";

import { LineChart, type LinePoint } from "@/components/ui/chart";
import { Notice, Working } from "@/components/ui/marks";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type PortfolioCount, type PortfolioQuery, type Ratio, type SeriesPoint } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import type { useUrlState } from "@/lib/url-state";

import { percent, useQueueLink } from "./filters";
import { CountLink, PerIndication, RatioWords, Section, SyntheticNote } from "./parts";

type UrlState = ReturnType<typeof useUrlState>;

/** A rate's points, each opening the submissions the rate rests on (its denominator). */
function ratePoints(
  linkToQueue: ReturnType<typeof useQueueLink>,
  points: SeriesPoint[],
  ratio: (p: SeriesPoint) => Ratio,
  opens: (p: SeriesPoint) => PortfolioCount,
  of: string,
): LinePoint[] {
  return points.map((p) => {
    const r = ratio(p);
    const count = opens(p);
    return {
      key: p.key,
      label: p.label,
      value: r.value === null ? null : Number(r.value),
      display: r.value === null ? `no ${of}` : percent(r.value),
      detail: `${formatNumber(r.part)} of ${formatNumber(r.whole)} ${of}`,
      href: count.count > 0 ? linkToQueue(count.queue) : undefined,
    };
  });
}

export function OverTimeView({ bar, url }: { bar: PortfolioQuery; url: UrlState }) {
  const linkToQueue = useQueueLink(bar);
  const by = url.get("by") === "quarter" ? "quarter" : "month";
  const series = useQuery({
    queryKey: ["portfolio", "over-time", bar, by],
    queryFn: () => api.portfolioOverTime(bar, by),
  });
  const s = series.data;
  const pct = (v: number) => `${Math.round(v * 100)}%`;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <div role="group" aria-label="Periods" className="inline-flex rounded-md border">
          {(["month", "quarter"] as const).map((choice) => (
            <button
              key={choice}
              type="button"
              aria-pressed={by === choice}
              onClick={() => url.update({ by: choice === "month" ? "" : choice })}
              className={
                by === choice
                  ? "bg-accent px-3 py-1.5 font-semibold text-foreground"
                  : "px-3 py-1.5 text-body hover:bg-accent/60"
              }
            >
              By {choice}
            </button>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">By effective date</p>
      </div>
      {series.isError ? (
        <Notice kind="failed" role="alert">
          Could not load the series: {series.error.message}
        </Notice>
      ) : !s ? (
        <Working>Loading the series</Working>
      ) : s.points.length === 0 ? (
        <div className="space-y-1">
          <p className="text-muted-foreground">No submissions with an effective date match these filters.</p>
          <Undated bar={bar} count={s.without_effective_date} />
        </div>
      ) : (
        <>
          <SyntheticNote count={s.synthetic} />
          <div className="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))]">
            <Section title="Quote rate">
              <p className="text-xs text-faint">Share of submissions quoted</p>
              <LineChart
                label="Quote rate by period"
                points={ratePoints(linkToQueue, s.points, (p) => p.quote_rate, (p) => p.submissions, "submissions")}
                max={1}
                format={pct}
              />
            </Section>
            <Section title="Bind rate">
              <p className="text-xs text-faint">Share of quotes bound</p>
              <LineChart
                label="Bind rate by period"
                points={ratePoints(linkToQueue, s.points, (p) => p.bind_rate, (p) => p.quoted, "quoted")}
                max={1}
                format={pct}
              />
            </Section>
            <Section title="Share Preferred">
              <p className="text-xs text-faint">Share of submissions with a recorded tier that are Preferred</p>
              <LineChart
                label="Share Preferred by period"
                points={ratePoints(linkToQueue, s.points, (p) => p.share_preferred, (p) => p.triaged, "with a recorded tier")}
                max={1}
                format={pct}
              />
            </Section>
            <Section title="Submissions">
              <p className="text-xs text-faint">By effective date</p>
              <LineChart
                label="Submissions by period"
                points={s.points.map((p) => ({
                  key: p.key,
                  label: p.label,
                  value: p.submissions.count,
                  display: formatNumber(p.submissions.count),
                  href: p.submissions.count > 0 ? linkToQueue(p.submissions.queue) : undefined,
                }))}
                format={(v) => formatNumber(Math.round(v))}
              />
            </Section>
          </div>
          <Section title="Each period">
            <div className="-mx-4 overflow-x-auto">
              <Table aria-label="Each period's counts">
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>{by === "month" ? "Month" : "Quarter"}</TableHead>
                    <TableHead className="text-right">Submissions</TableHead>
                    <TableHead className="text-right">Tier recorded</TableHead>
                    <TableHead className="text-right">Preferred</TableHead>
                    <TableHead className="text-right">Indicated</TableHead>
                    <TableHead className="text-right">Quoted</TableHead>
                    <TableHead className="text-right">Bound</TableHead>
                    <TableHead className="text-right">Quote rate</TableHead>
                    <TableHead className="text-right">Bind rate</TableHead>
                    <TableHead className="text-right">Indicated to quoted</TableHead>
                    <TableHead className="text-right">Indicated to bound</TableHead>
                    <TableHead className="text-right">Quoted per indication</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {s.points.map((p) => (
                    <TableRow key={p.key}>
                      <TableCell className="whitespace-nowrap">{p.label}</TableCell>
                      {[p.submissions, p.triaged, p.preferred, p.indications.indicated, p.quoted, p.bound].map((c) => (
                        <TableCell key={c.key} className="text-right">
                          <CountLink bar={bar} queue={c.queue} count={c.count} label={`${c.label.toLowerCase()}, ${p.label}`} />
                        </TableCell>
                      ))}
                      <TableCell className="text-right">
                        <RatioWords ratio={p.quote_rate} none="no submissions" />
                      </TableCell>
                      <TableCell className="text-right">
                        <RatioWords ratio={p.bind_rate} none="no quotes" />
                      </TableCell>
                      <TableCell className="text-right">
                        <RatioWords ratio={p.indications.to_quoted} none="no indications" opens={{ bar, part: p.indications.indicated_quoted.queue, whole: p.indications.indicated.queue, label: `indicated to quoted, ${p.label}` }} />
                      </TableCell>
                      <TableCell className="text-right">
                        <RatioWords ratio={p.indications.to_bound} none="no indications" opens={{ bar, part: p.indications.indicated_bound.queue, whole: p.indications.indicated.queue, label: `indicated to bound, ${p.label}` }} />
                      </TableCell>
                      <TableCell className="text-right">
                        <PerIndication bar={bar} indications={p.indications} label={`quoted per indication, ${p.label}`} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            <p className="text-xs text-faint">
              Only recorded quotes count toward quote and bind rates. We count indications separately.
            </p>
            <Undated bar={bar} count={s.without_effective_date} />
          </Section>
        </>
      )}
    </div>
  );
}

/** The submissions that match but have no effective date, so are in no period: counted,
 * and opened in the queue, never left out quietly. They match every filter but the dates
 * (a date range cannot hold them), so the link drops the bar's dates as the count does. */
function Undated({ bar, count }: { bar: PortfolioQuery; count: number }) {
  if (count <= 0) return null;
  return (
    <p className="text-xs text-faint">
      <CountLink bar={bar} queue={{ effective_from: "", effective_to: "", cut: "dated:none" }} count={count} label="no effective date" className="text-xs" /> more
      match the filters but have no effective date, so are in no period.
    </p>
  );
}

/**
 * Targets: the mix by line, industry type and governing state for a year, in counts of
 * submissions and of bound policies, each beside the CUO's target for that year and what
 * the target expects by today: the year's target times the share of the year gone,
 * counted in days (docs/screens.md section 12). The targets are set in the CUO view.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Legend, slotOf, Swatch, type ChartSlot } from "@/components/ui/chart";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type PortfolioMixRow, type PortfolioQuery } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatNumber } from "@/lib/format";
import type { useUrlState } from "@/lib/url-state";

import { percent } from "./filters";
import { Bar, CountLink, Section, SyntheticNote } from "./parts";

const DIMENSIONS = [
  { key: "line", title: "By line" },
  { key: "industry_type", title: "By industry type" },
  { key: "state", title: "By governing state" },
] as const;

export function TargetsView({
  bar,
  url,
}: {
  bar: PortfolioQuery;
  url: ReturnType<typeof useUrlState>;
}) {
  const { user } = useAuth();
  const options = useQuery({ queryKey: ["portfolio", "filters"], queryFn: api.portfolioFilters });
  const thisYear = options.data ? Number(options.data.today.slice(0, 4)) : new Date().getUTCFullYear();
  const year = Number(url.get("year")) || thisYear;
  const mix = useQuery({
    queryKey: ["portfolio", "mix", bar, year],
    queryFn: () => api.portfolioMix(bar, year),
    placeholderData: keepPreviousData,
  });
  const m = mix.data;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2">
          <span className="text-muted-foreground">Year</span>
          <NativeSelect
            aria-label="Year"
            value={String(year)}
            onChange={(event) => url.update({ year: event.target.value })}
          >
            {[thisYear + 1, thisYear, thisYear - 1, thisYear - 2, thisYear - 3].map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </NativeSelect>
        </label>
        <p className="text-sm text-muted-foreground">
          Counted on effective dates in {year}, whatever the period above; the other filters
          apply. In counts, never premium.
          {user?.permissions.includes("config:edit") && (
            <>
              {" "}
              <Link to="/cuo/targets" className="link">
                Set the targets
              </Link>
            </>
          )}
        </p>
      </div>
      {mix.isError ? (
        <Notice kind="failed" role="alert">
          Could not load the mix: {mix.error.message}
        </Notice>
      ) : !m ? (
        <Working>Loading the mix</Working>
      ) : (
        <>
          <p className="type-body">
            As of {formatDate(m.as_of)}: {percent(m.year_gone)} of {m.year} gone ({formatNumber(m.days_gone)} of{" "}
            {formatNumber(m.days_in_year)} days). "Expected by today" is each target times that share.
          </p>
          <SyntheticNote count={m.synthetic} />
          {DIMENSIONS.map((d) => (
            <MixTable
              key={d.key}
              title={d.title}
              rows={m.rows.filter((r) => r.dimension === d.key)}
              bar={bar}
              segments={d.key === "industry_type" ? m.segments : null}
            />
          ))}
          <p className="text-xs text-faint">
            On each bar the dashed line is the target for the year and the short tick what it expects by
            today. A submission with several lines counts under each line, and one written in several states
            under each state.
          </p>
        </>
      )}
    </div>
  );
}

function expectedWords(actual: number, expected: number | null) {
  if (expected === null) return <span className="text-faint">no target</span>;
  return (
    <span className="tabular-nums">
      {formatNumber(expected)}
      <span className="ml-1 text-xs text-faint">
        ({expected > 0 ? `${Math.round((actual / expected) * 100)}%` : "none yet"})
      </span>
    </span>
  );
}

function versus(actual: number, target: number | null) {
  if (target === null) return <span className="text-faint">no target</span>;
  return (
    <span className="tabular-nums">
      {formatNumber(target)}
      <span className="ml-1 text-xs text-faint">
        ({target > 0 ? `${Math.round((actual / target) * 100)}%` : "target 0"})
      </span>
    </span>
  );
}

function MixTable({
  title,
  rows,
  bar,
  segments,
}: {
  title: string;
  rows: PortfolioMixRow[];
  bar: PortfolioQuery;
  /** Colour the rows by segment, in this fixed order; otherwise one hue. */
  segments: string[] | null;
}) {
  const max = Math.max(1, ...rows.map((r) => Math.max(r.submissions, r.target_submissions ?? 0)));
  const slot = (r: PortfolioMixRow): ChartSlot | null =>
    r.key === "unknown" ? null : segments ? slotOf(r.segment ? segments.indexOf(r.segment) : -1) : 1;
  return (
    <Section title={title}>
      {segments && segments.length > 1 && (
        <Legend items={segments.map((segment, index) => ({ label: segment, slot: slotOf(index) }))} />
      )}
      <div className="-mx-4">
        <Table aria-label={`Mix ${title.toLowerCase()}`}>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>{title.replace("By ", "").replace(/^./, (c) => c.toUpperCase())}</TableHead>
              <TableHead className="text-right">Submissions</TableHead>
              <TableHead className="text-right">Target for the year</TableHead>
              <TableHead className="text-right">Expected by today</TableHead>
              <TableHead className="w-1/5">
                <span className="sr-only">Submissions against the target and what it expects by today</span>
              </TableHead>
              <TableHead className="text-right">Bound</TableHead>
              <TableHead className="text-right">Target for the year</TableHead>
              <TableHead className="text-right">Expected by today</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.key}>
                <TableCell className={r.key === "unknown" ? "text-faint" : undefined}>
                  <span className="inline-flex items-center gap-2">
                    {segments && <Swatch slot={slot(r)} />}
                    {r.label}
                  </span>
                </TableCell>
                <TableCell className="text-right">
                  <CountLink bar={bar} queue={r.submissions_queue} count={r.submissions} label={`submissions, ${r.label}`} />
                </TableCell>
                <TableCell className="text-right">{versus(r.submissions, r.target_submissions)}</TableCell>
                <TableCell className="text-right">{expectedWords(r.submissions, r.expected_submissions)}</TableCell>
                <TableCell>
                  <Bar value={r.submissions} max={max} target={r.target_submissions} expected={r.expected_submissions} slot={slot(r)} />
                </TableCell>
                <TableCell className="text-right">
                  <CountLink bar={bar} queue={r.bound_queue} count={r.bound} label={`bound policies, ${r.label}`} />
                </TableCell>
                <TableCell className="text-right">{versus(r.bound, r.target_bound)}</TableCell>
                <TableCell className="text-right">{expectedWords(r.bound, r.expected_bound)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </Section>
  );
}

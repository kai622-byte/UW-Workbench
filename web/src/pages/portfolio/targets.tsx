/**
 * Targets: the mix by line, industry type and governing state for a year, in counts of
 * submissions and of bound policies, each beside the CUO's target for that year and what
 * the target expects by today: the year's target times the share of the year gone,
 * counted in days (docs/screens.md section 12). The targets are set in the CUO view.
 */

import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Legend, slotOf, Swatch, type ChartSlot } from "@/components/ui/chart";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type PortfolioMixRow, type PortfolioQuery } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatNumber } from "@/lib/format";
import type { UrlState } from "@/lib/url-state";

import { percent } from "./filters";
import { Bar, CountLink, Section, SyntheticNote } from "./parts";

const DIMENSIONS = [
  { key: "line", title: "By line" },
  { key: "industry_type", title: "By industry type" },
  { key: "state", title: "By governing state" },
] as const;

function targetYear(url: UrlState, today?: string) {
  const current = today ? Number(today.slice(0, 4)) : new Date().getUTCFullYear();
  const selected = Number(url.get("year"));
  const year = Number.isInteger(selected) && selected >= 2000 && selected <= 2100 ? selected : current;
  return { current, year };
}

export function TargetYear({ url, today }: { url: UrlState; today?: string }) {
  const { current, year } = targetYear(url, today);
  const years = [current + 1, current, current - 1, current - 2, current - 3];
  if (!years.includes(year)) years.push(year);
  return (
    <NativeSelect aria-label="Target year" value={String(year)} onChange={(event) => url.update({ year: event.target.value })}>
      {years.map((y) => (
        <option key={y} value={y}>Target year {y}</option>
      ))}
    </NativeSelect>
  );
}

export function TargetsView({ bar, url }: { bar: PortfolioQuery; url: UrlState }) {
  const { user } = useAuth();
  const options = useQuery({ queryKey: ["portfolio", "filters"], queryFn: api.portfolioFilters });
  const { year } = targetYear(url, options.data?.today);
  // Keep the period in the address for the other tabs. Here the year alone sets the date range.
  const filters = { ...bar };
  delete filters.effective_from;
  delete filters.effective_to;
  const filtered = Object.values(filters).some((v) => v !== undefined);
  const underwriter = options.data?.underwriters.find((u) => u.id === filters.underwriter_id);
  const scope = underwriter ? `${underwriter.name}’s` : filters.unassigned ? "Unassigned" : "Filtered";
  const company = useQuery({
    queryKey: ["portfolio", "mix", {}, year],
    queryFn: () => api.portfolioMix({}, year),
  });
  const selection = useQuery({
    queryKey: ["portfolio", "mix", filters, year],
    queryFn: () => api.portfolioMix(filters, year),
    enabled: filtered,
  });
  const m = company.data;
  const subset = selection.data;
  const error = company.error ?? selection.error;
  if (error) return <Notice kind="failed" role="alert">Could not load targets. {error.message}</Notice>;
  if (!m || (filtered && !subset)) return <Working>Loading targets</Working>;
  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <h2 className="type-section-header">Company targets · Effective Jan 1–Dec 31, {m.year}</h2>
        <p>
          As of {formatDate(m.as_of)}, {percent(m.year_gone)} of {m.year} has passed.
          {filtered && " Company totals include submissions that match your filters."}
          {user?.permissions.includes("config:edit") && (
            <> <Link to="/cuo/targets" className="link">Set the targets</Link></>
          )}
        </p>
        <details>
          <summary className="link cursor-pointer">How to read the targets</summary>
          <p className="measure py-2 text-muted-foreground">
            Expected by today is the share of each annual target for the first {formatNumber(m.days_gone)} of{" "}
            {formatNumber(m.days_in_year)} days. The dashed line marks the full target, the short tick the expected count.
            Percentages compare company totals with each count. Each submission counts once per line and state it covers.
          </p>
        </details>
        <SyntheticNote count={m.synthetic} />
        {filtered && subset && m.synthetic > 0 && (
          <p className="type-meta">{formatNumber(subset.synthetic)} synthetic submissions in your selection</p>
        )}
      </div>
      {DIMENSIONS.map((d) => (
        <MixTable
          key={d.key}
          title={d.title}
          rows={m.rows.filter((r) => r.dimension === d.key)}
          bar={filters}
          scope={scope}
          selected={filtered && subset
            ? new Map(subset.rows.filter((r) => r.dimension === d.key).map((r) => [r.key, r]))
            : undefined}
          segments={d.key === "industry_type" ? m.segments : null}
        />
      ))}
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
  selected,
  scope,
  segments,
}: {
  title: string;
  rows: PortfolioMixRow[];
  selected?: Map<string, PortfolioMixRow>;
  scope: string;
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
              {selected && <TableHead className="text-right whitespace-normal">{scope} submissions</TableHead>}
              <TableHead className="text-right whitespace-normal">Company submissions</TableHead>
              <TableHead className="text-right whitespace-normal">Annual target</TableHead>
              <TableHead className="text-right whitespace-normal">Expected by today</TableHead>
              <TableHead className="w-1/5 min-w-24">
                <span className="sr-only">Submissions against the target and what it expects by today</span>
              </TableHead>
              {selected && <TableHead className="text-right whitespace-normal">{scope} binds</TableHead>}
              <TableHead className="text-right whitespace-normal">Company binds</TableHead>
              <TableHead className="text-right whitespace-normal">Annual target</TableHead>
              <TableHead className="text-right whitespace-normal">Expected by today</TableHead>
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
                {selected && <Contribution row={selected.get(r.key)} bar={bar} measure="submissions" />}
                <TableCell className="text-right">
                  <CountLink bar={{}} queue={r.submissions_queue} count={r.submissions} label={`company submissions, ${r.label}`} />
                </TableCell>
                <TableCell className="text-right">{versus(r.submissions, r.target_submissions)}</TableCell>
                <TableCell className="text-right">{expectedWords(r.submissions, r.expected_submissions)}</TableCell>
                <TableCell>
                  <Bar value={r.submissions} max={max} target={r.target_submissions} expected={r.expected_submissions} slot={slot(r)} />
                </TableCell>
                {selected && <Contribution row={selected.get(r.key)} bar={bar} measure="bound" />}
                <TableCell className="text-right">
                  <CountLink bar={{}} queue={r.bound_queue} count={r.bound} label={`company bound policies, ${r.label}`} />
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

function Contribution({
  row,
  bar,
  measure,
}: {
  row?: PortfolioMixRow;
  bar: PortfolioQuery;
  measure: "submissions" | "bound";
}) {
  return (
    <TableCell className="text-right">
      {row ? (
        <CountLink
          bar={bar}
          queue={row[`${measure}_queue`]}
          count={row[measure]}
          label={`filtered ${measure}, ${row.label}`}
        />
      ) : <span className="text-faint">No matches</span>}
    </TableCell>
  );
}

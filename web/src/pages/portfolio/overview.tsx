/**
 * Overview: the flow from submissions to quoted and bound, where they stand now, and the
 * counts by tier and by state of the score. Premiums appear only as a list of what
 * outcomes recorded, never added up.
 */

import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { Link } from "react-router";

import { Notice, Working } from "@/components/ui/marks";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type PortfolioCount, type PortfolioQuery } from "@/lib/api";
import { formatAsReported, formatDate, formatNumber, label } from "@/lib/format";

import { percent } from "./filters";
import { CountLink, Section, SyntheticNote } from "./parts";

/** A word that stands alone in a cell starts with a capital: "Quoted", "Bound". */
const sentence = (words: string) => words.charAt(0).toUpperCase() + words.slice(1);

export function OverviewView({ bar }: { bar: PortfolioQuery }) {
  const overview = useQuery({
    queryKey: ["portfolio", "overview", bar],
    queryFn: () => api.portfolioOverview(bar),
  });
  if (overview.isError)
    return (
      <Notice kind="failed" role="alert">
        Could not load the overview: {overview.error.message}
      </Notice>
    );
  const o = overview.data;
  if (!o) return <Working>Loading the overview</Working>;
  const received = o.flow.find((s) => s.key === "received");
  const quoted = o.flow.find((s) => s.key === "quoted");
  const bound = o.flow.find((s) => s.key === "bound");
  return (
    <div className="space-y-4">
      <SyntheticNote count={o.synthetic} total={o.total} />
      {o.without_effective_date > 0 && (
        <p className="text-sm text-muted-foreground">
          {formatNumber(o.without_effective_date)} submission
          {o.without_effective_date === 1 ? " is" : "s are"} excluded because the effective date is unknown.
        </p>
      )}

      <section aria-label="From submissions to bound" className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-4">
        {[received, quoted, bound].map((step, index) => {
          if (!step) return null;
          const rate = index === 1 ? o.quote_rate : o.bind_rate;
          const base = index === 1 ? received : quoted;
          const unit = index === 1 ? "submissions" : "quotes";
          return (
            <div key={step.key} className="flex flex-wrap items-center gap-x-3 rounded-lg border bg-card p-4 sm:block">
              <h2 className="type-section-header">{index === 0 ? "Submissions" : step.label}</h2>
              <CountLink bar={bar} queue={step.queue} count={step.count} label={step.label.toLowerCase()} className="type-metric" />
              {index === 0 && (
                <p className="type-meta">
                  {bar.effective_to
                    ? bar.effective_from
                      ? `${formatDate(bar.effective_from)} – ${formatDate(bar.effective_to)}`
                      : `Through ${formatDate(bar.effective_to)}`
                    : "Includes future effective dates"}
                </p>
              )}
              {index > 0 && base && (
                <p className="type-meta">
                  {rate === null ? `No ${unit}` : `${percent(rate)} of ${formatNumber(base.count)} ${unit}`}
                </p>
              )}
            </div>
          );
        })}
      </section>

      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))] items-start gap-4">
        <CountList title="Current status" counts={o.now} bar={bar} />
        <CountList title="Appetite tier" counts={o.by_tier} bar={bar} />
        <CountList title="Score status" counts={o.by_score_state} bar={bar} />
      </div>

      <details className="space-y-2">
        <summary className="link cursor-pointer">Stages reached</summary>
        <ol className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {o.flow.map((step, index) => (
            <li key={step.key} className="inline-flex items-center gap-3">
              {index > 0 && <ChevronRight aria-hidden className="size-3.5 text-faint" />}
              <span>
                <span className="text-muted-foreground">{step.label}</span>{" "}
                <CountLink bar={bar} queue={step.queue} count={step.count} label={`reached ${step.label.toLowerCase()}`} />
                {step.carried !== null && (
                  <span className="ml-1 text-xs text-faint">{percent(step.carried)}</span>
                )}
              </span>
            </li>
          ))}
        </ol>
        <p className="measure text-muted-foreground">
          Each percentage shows the share that advanced from the previous stage.
          A later outcome can show that a file reached triage even when its tier and score are missing.
          {o.synthetic > 0 && " Synthetic history includes final outcomes only."}
        </p>
      </details>

      <details className="space-y-2">
        <summary className="link cursor-pointer">Reported premiums ({formatNumber(o.premiums.length)})</summary>
        {o.premiums.length === 0 ? (
          <p className="text-muted-foreground">No premiums recorded.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border bg-card">
            <Table aria-label="Premiums reported">
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Submission</TableHead>
                  <TableHead>Outcome</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead className="text-right">Premium as reported</TableHead>
                  <TableHead>Recorded by</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {o.premiums.map((p) => (
                  <TableRow key={`${p.submission_id}-${p.kind}`}>
                    <TableCell>
                      <Link to={`/submissions/${p.submission_id}`} className="link">
                        {p.reference}
                      </Link>
                    </TableCell>
                    <TableCell>{sentence(label(p.kind))}</TableCell>
                    <TableCell>{formatDate(p.occurred_on)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatAsReported(p.premium)}</TableCell>
                    <TableCell>
                      {p.recorded_by ?? (p.source === "synthetic_history" ? "Synthetic history" : label(p.source))}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </details>
      <details className="space-y-2">
        <summary className="link cursor-pointer">How we count quotes and binds</summary>
        <p className="measure text-muted-foreground">
          Quote rate is the share of submissions quoted. Bind rate is the share of quotes bound.
          Indications alone and withdrawals before a quote do not count as quotes.
        </p>
      </details>
    </div>
  );
}

function CountList({
  title,
  counts,
  bar,
}: {
  title: string;
  counts: PortfolioCount[];
  bar: PortfolioQuery;
}) {
  return (
    <Section title={title}>
      <dl className="space-y-1">
        {counts.map((c) => (
          <div key={c.key} className="flex items-baseline justify-between gap-4 border-b py-1">
            <dt className="text-muted-foreground">{c.label}</dt>
            <dd>
              <CountLink
                bar={bar}
                queue={c.queue}
                count={c.count}
                label={`${c.label.toLowerCase()}, ${title.toLowerCase()}`}
              />
            </dd>
          </div>
        ))}
      </dl>
    </Section>
  );
}

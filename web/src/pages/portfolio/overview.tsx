/**
 * Overview: the flow from submissions to quoted and bound, where they stand now, and the
 * counts by tier and by state of the score. Premiums appear only as a list of what
 * outcomes recorded, never added up.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { Link } from "react-router";

import { Notice, Working } from "@/components/ui/marks";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type PortfolioCount, type PortfolioQuery } from "@/lib/api";
import { formatDate, formatMoney, formatNumber, label } from "@/lib/format";

import { percent } from "./filters";
import { CountLink, Section, SyntheticNote } from "./parts";

/** A word that stands alone in a cell starts with a capital: "Quoted", "Bound". */
const sentence = (words: string) => words.charAt(0).toUpperCase() + words.slice(1);

export function OverviewView({ bar }: { bar: PortfolioQuery }) {
  const overview = useQuery({
    queryKey: ["portfolio", "overview", bar],
    queryFn: () => api.portfolioOverview(bar),
    placeholderData: keepPreviousData,
  });
  if (overview.isError)
    return (
      <Notice kind="failed" role="alert">
        Could not load the overview: {overview.error.message}
      </Notice>
    );
  const o = overview.data;
  if (!o) return <Working>Loading the overview</Working>;
  const received = o.flow[0];
  const quoted = o.flow.find((s) => s.key === "quoted");
  const bound = o.flow.find((s) => s.key === "bound");
  const stages = o.flow.filter((s) => !["received", "quoted", "bound"].includes(s.key));
  return (
    <div className="space-y-8">
      <SyntheticNote count={o.synthetic} total={o.total} />
      {o.without_effective_date > 0 && (
        <p className="text-sm text-muted-foreground">
          {formatNumber(o.without_effective_date)} submission
          {o.without_effective_date === 1 ? " has" : "s have"} no effective date, so{" "}
          {o.without_effective_date === 1 ? "it is" : "they are"} in no period and not counted
          here.
        </p>
      )}

      <Section title="From submissions to bound">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 type-metric">
          {[received, quoted, bound].map((step, index) =>
            step ? (
              <span key={step.key} className="inline-flex items-center gap-3">
                {index > 0 && <ChevronRight aria-hidden className="size-4 text-faint" />}
                <span>
                  <span className="font-medium text-muted-foreground">{index === 0 ? "Submissions" : step.label}</span>{" "}
                  <CountLink bar={bar} queue={step.queue} count={step.count} label={`${step.label.toLowerCase()}`} />
                  {index > 0 && (index === 1 ? o.quote_rate : o.bind_rate) !== null && (
                    <span className="ml-1 text-sm font-normal text-faint">
                      ({percent(index === 1 ? o.quote_rate : o.bind_rate)}
                      {index === 1 ? " of submissions" : " of quoted"})
                    </span>
                  )}
                </span>
              </span>
            ) : null,
          )}
        </div>
        <p className="text-sm text-muted-foreground">
          Quoted counts submissions with a quoted outcome; a withdrawal before a quote is not
          a quote. Bound of quoted is the hit ratio for these submissions.
        </p>
        <div>
          <h3 className="mb-1 text-sm font-semibold text-foreground">On the way to ready for rating</h3>
          <ol className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {stages.map((step, index) => (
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
          {o.synthetic > 0 && (
            <p className="mt-1 text-xs text-faint">
              The synthetic history records only how each submission ended, so one that ended
              without a quote counts here as received only.
            </p>
          )}
        </div>
      </Section>

      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))] items-start gap-6">
        <CountList title="Where they stand now" counts={o.now} bar={bar} />
        <CountList title="By tier" counts={o.by_tier} bar={bar} />
        <CountList title="By state of the score" counts={o.by_score_state} bar={bar} />
      </div>

      <Section title="Premiums reported">
        {o.premiums.length === 0 ? (
          <p className="text-muted-foreground">
            No outcome here recorded a premium. Premiums appear only as reported on an
            outcome, and are never added up or estimated.
          </p>
        ) : (
          <>
            <p className="text-sm text-muted-foreground">
              As reported on each outcome. Not added up, not estimated.
            </p>
            <div className="-mx-4">
              <Table aria-label="Premiums reported">
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>Submission</TableHead>
                    <TableHead>Outcome</TableHead>
                    <TableHead>On</TableHead>
                    <TableHead>Premium as reported</TableHead>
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
                      <TableCell className="tabular-nums">{formatMoney(p.premium)}</TableCell>
                      <TableCell>
                        {p.recorded_by ?? (p.source === "synthetic_history" ? "Synthetic history" : label(p.source))}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </>
        )}
      </Section>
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

/**
 * Team: each underwriter's submissions, quoted and bound, with the quote rate and the
 * bind rate, each beside the average. A row opens to that underwriter's monthly counts
 * by tier and a link to their submissions.
 */

import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Fragment, useState } from "react";
import { Link } from "react-router";

import { Notice, Working } from "@/components/ui/marks";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type PortfolioQuery, type TeamRow } from "@/lib/api";

import { percent, useQueueLink } from "./filters";
import { CountLink, Rate, SyntheticNote } from "./parts";

export function TeamView({ bar }: { bar: PortfolioQuery }) {
  const team = useQuery({
    queryKey: ["portfolio", "team", bar],
    queryFn: () => api.portfolioTeam(bar),
  });
  const [open, setOpen] = useState<string | null>(null);
  if (team.isError)
    return (
      <Notice kind="failed" role="alert">
        Could not load the team: {team.error.message}
      </Notice>
    );
  const t = team.data;
  if (!t) return <Working>Loading the team</Working>;
  return (
    <div className="space-y-4">
      <SyntheticNote count={t.synthetic} />
      <details>
        <summary className="link cursor-pointer">How rates and averages work</summary>
        <p className="measure py-2 text-muted-foreground">
          Quote rate is the share of submissions quoted. Bind rate is the share of quotes bound.
          Compare each underwriter with the rates for this view and the average number of submissions per named underwriter.
        </p>
      </details>
      <div className="rounded-lg border bg-card">
        <Table aria-label="Underwriters">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Underwriter</TableHead>
              <TableHead className="text-right">Submissions</TableHead>
              <TableHead className="text-right">Quoted</TableHead>
              <TableHead className="text-right">Quote rate</TableHead>
              <TableHead className="text-right">Bound</TableHead>
              <TableHead className="text-right">Bind rate</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {t.rows.map((r) => {
              const key = r.underwriter?.id ?? "unassigned";
              const name = r.underwriter?.name ?? "Unassigned";
              const expanded = open === key;
              return (
                <Fragment key={key}>
                  <TableRow>
                    <TableCell>
                      <button
                        type="button"
                        aria-expanded={expanded}
                        onClick={() => setOpen(expanded ? null : key)}
                        className="inline-flex items-center gap-1 rounded hover:text-foreground"
                      >
                        {expanded ? (
                          <ChevronDown aria-hidden className="size-4" />
                        ) : (
                          <ChevronRight aria-hidden className="size-4" />
                        )}
                        <span className={r.underwriter ? undefined : "text-faint"}>{name}</span>
                      </button>
                    </TableCell>
                    <TableCell className="text-right">
                      <CountLink bar={bar} queue={r.queue} count={r.submissions} label={`submissions for ${name}`} />
                      <Beside value={t.average_submissions} />
                    </TableCell>
                    <TableCell className="text-right">
                      <CountLink bar={bar} queue={r.quoted_queue} count={r.quoted} label={`quoted for ${name}`} />
                    </TableCell>
                    <TableCell className="text-right">
                      <Rate value={r.quote_rate} none="no submissions" />
                      <Beside value={t.average_quote_rate} rate />
                    </TableCell>
                    <TableCell className="text-right">
                      <CountLink bar={bar} queue={r.bound_queue} count={r.bound} label={`bound for ${name}`} />
                    </TableCell>
                    <TableCell className="text-right">
                      <Rate value={r.bind_rate} />
                      <Beside value={t.average_bind_rate} rate />
                    </TableCell>
                  </TableRow>
                  {expanded && (
                    <TableRow className="hover:bg-transparent">
                      <TableCell colSpan={6} className="bg-muted">
                        <Months bar={bar} row={r} name={name} />
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              );
            })}
          </TableBody>
        </Table>
      </div>
      {t.rows.length === 0 && <p className="text-muted-foreground">No submissions match these filters.</p>}
    </div>
  );
}

function Beside({ value, rate = false }: { value: string | null; rate?: boolean }) {
  if (value === null) return null;
  return (
    <span className="ml-2 text-xs text-faint">
      avg {rate ? percent(value) : Number(value).toLocaleString("en-US")}
    </span>
  );
}

function Months({ bar, row, name }: { bar: PortfolioQuery; row: TeamRow; name: string }) {
  const linkToQueue = useQueueLink(bar);
  const own: PortfolioQuery = row.underwriter
    ? { ...bar, unassigned: undefined, underwriter_id: row.underwriter.id }
    : { ...bar, underwriter_id: undefined, unassigned: true };
  const months = useQuery({
    queryKey: ["portfolio", "team", "months", own],
    queryFn: () => api.portfolioTeamMonths(own),
  });
  if (months.isError)
    return (
      <Notice kind="failed" role="alert">
        Could not load the months: {months.error.message}
      </Notice>
    );
  if (!months.data) return <Working>Loading the months</Working>;
  const tiers = months.data[0]?.by_tier.map((c) => ({ key: c.key, label: c.label })) ?? [];
  return (
    <div className="space-y-2 py-1 animate-enter">
      <p>
        <Link to={linkToQueue(row.queue)} className="link">
          Open {name === "Unassigned" ? "the unassigned submissions" : `${name}'s submissions`} in the work queue
        </Link>
      </p>
      {months.data.length === 0 ? (
        <p className="text-muted-foreground">No submissions with an effective date here.</p>
      ) : (
        <Table aria-label={`Monthly counts by tier for ${name}`}>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Effective in</TableHead>
              <TableHead className="text-right">All</TableHead>
              {tiers.map((tier) => (
                <TableHead key={tier.key} className="text-right">
                  {tier.label}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {months.data.map((m) => (
              <TableRow key={m.month}>
                <TableCell className="tabular-nums">{m.month}</TableCell>
                <TableCell className="text-right">
                  <CountLink
                    bar={bar}
                    queue={{ ...row.queue, ...m.queue }}
                    count={m.total}
                    label={`submissions effective in ${m.month} for ${name}`}
                  />
                </TableCell>
                {m.by_tier.map((c) => (
                  <TableCell key={c.key} className="text-right">
                    <CountLink
                      bar={bar}
                      queue={{ ...row.queue, ...c.queue }}
                      count={c.count}
                      label={`${c.label} in ${m.month} for ${name}`}
                    />
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}

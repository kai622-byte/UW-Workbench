/**
 * Premium as reported (exposure research 6.10): the premium of each line
 * of a bound or a quoted outcome, exactly as reported, by line, state and industry type,
 * with how many outcomes lack the line's premium. With a measure chosen, the share of
 * exposure beside the share of premium on the same cut, and the premium for a unit of
 * that measure. Indicated figures are never in it, and there is no loss ratio.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type PortfolioQuery } from "@/lib/api";
import { formatMoney, formatNumber, label as words } from "@/lib/format";
import type { useUrlState } from "@/lib/url-state";

import { percent, placedByInsuredWords } from "./filters";
import { CountLink, Section, SyntheticNote } from "./parts";

type UrlState = ReturnType<typeof useUrlState>;

const BY = [
  { value: "line", label: "By line" },
  { value: "state", label: "By governing state" },
  { value: "industry_type", label: "By industry type" },
] as const;

/** Premium for a unit, for each 1,000 units when a unit's share is small (sales, area). */
function perUnitWords(value: string): string {
  const n = Number(value);
  return n < 1 ? `${formatMoney(String(n * 1000))} for each 1,000 units` : `${formatMoney(value)} for each unit`;
}

export function PremiumView({ bar, url }: { bar: PortfolioQuery; url: UrlState }) {
  const of = url.get("of_outcome") === "quoted" ? "quoted" : "bound";
  const by = (BY.find((b) => b.value === url.get("premium_by"))?.value ?? "line") as "line" | "state" | "industry_type";
  const measureKey = url.get("premium_measure");
  const [premiumLine, measure, ...unit] = measureKey ? measureKey.split("|") : [];
  const choice = {
    of,
    by,
    premium_line: premiumLine || undefined,
    measure: measure || undefined,
    unit: unit.join("|") || undefined,
  };
  // The measures held, for the share of exposure and the premium per unit.
  const book = useQuery({
    queryKey: ["portfolio", "exposure", bar, {}],
    queryFn: () => api.portfolioExposureBook(bar, {}),
    placeholderData: keepPreviousData,
  });
  const result = useQuery({
    queryKey: ["portfolio", "premium", bar, choice],
    queryFn: () => api.portfolioPremium(bar, choice),
    placeholderData: keepPreviousData,
  });
  const p = result.data;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <NativeSelect aria-label="Outcomes" value={of} onChange={(event) => url.update({ of_outcome: event.target.value === "bound" ? "" : event.target.value })}>
          <option value="bound">Bound outcomes</option>
          <option value="quoted">Quoted outcomes</option>
        </NativeSelect>
        <NativeSelect aria-label="Premium by" value={by} onChange={(event) => url.update({ premium_by: event.target.value === "line" ? "" : event.target.value })}>
          {BY.map((b) => (
            <option key={b.value} value={b.value}>
              {b.label}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Beside a measure"
          value={measureKey}
          onChange={(event) => url.update({ premium_measure: event.target.value })}
        >
          <option value="">No measure beside it</option>
          {book.data?.options
            .filter((o) => o.measure !== "vehicles_listed")
            .map((o) => (
              <option key={`${o.line}|${o.measure}|${o.unit}`} value={`${o.line}|${o.measure}|${o.unit}`}>
                {words(o.line)}: {o.label}
              </option>
            ))}
        </NativeSelect>
      </div>
      <p className="text-sm text-muted-foreground">
        Every figure is a premium as reported: by a person, an outcome import or the system of record, on
        a {of} outcome. Indicated figures are never in it, nothing is estimated or split, and a line
        without a reported premium is counted as lacking it, never as zero. No loss ratio: that needs
        premium earned and losses from the system of record.
      </p>
      {result.isError ? (
        <Notice kind="failed" role="alert">
          Could not load the premium: {result.error.message}
        </Notice>
      ) : !p ? (
        <Working>Loading the premium</Working>
      ) : (
        <>
          <SyntheticNote count={p.synthetic} />
          <p className="type-metric">
            {p.premium === null ? "No premium reported" : <>Premium as reported: <span className="tabular-nums">{formatMoney(p.premium)}</span></>}
            <span className="ml-2 text-sm text-muted-foreground">
              {formatNumber(p.reported)} of {formatNumber(p.reported + p.lacking)} lines on {formatNumber(p.outcomes)} {of}{" "}
              outcomes have their premium; {formatNumber(p.lacking)} lack it
            </span>
          </p>
          <Section title={BY.find((b) => b.value === by)!.label}>
            <div className="-mx-4 overflow-x-auto">
              <Table aria-label="Premium as reported">
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>{by === "line" ? "Line" : by === "state" ? "Governing state" : "Industry type"}</TableHead>
                    <TableHead className="text-right">Submissions</TableHead>
                    <TableHead className="text-right">Premium as reported</TableHead>
                    <TableHead className="text-right">Share of premium</TableHead>
                    {p.measure && by !== "line" && <TableHead className="text-right">Share of {p.measure.toLowerCase()}</TableHead>}
                    <TableHead className="text-right">Lacking the line's premium</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {p.rows.map((r) => (
                    <TableRow key={r.key}>
                      <TableCell className={r.key === "unknown" ? "text-faint" : undefined}>{r.label}</TableCell>
                      <TableCell className="text-right">
                        <CountLink bar={bar} queue={r.lines.queue} count={r.lines.count} label={`${of} submissions, ${r.label}`} />
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {r.premium === null ? <span className="text-faint">none reported</span> : formatMoney(r.premium)}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {r.share_of_premium === null ? <span className="text-faint">none</span> : percent(r.share_of_premium)}
                      </TableCell>
                      {p.measure && by !== "line" && (
                        <TableCell className="text-right tabular-nums">
                          {r.share_of_exposure === null ? <span className="text-faint">unknown</span> : percent(r.share_of_exposure)}
                        </TableCell>
                      )}
                      <TableCell className="text-right">
                        {r.lacking.count ? (
                          <CountLink bar={bar} queue={r.lacking.queue} count={r.lacking.count} label={`lacking the line's premium, ${r.label}`} />
                        ) : (
                          <span className="text-faint">none</span>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            {by === "state" && (
              <p className="text-xs text-faint">
                A line's premium is under its governing state; the share of exposure places each exposure row
                under its own state, else its premises' state, else the state of the insured's address.
                {p.measure && placedByInsuredWords(p.exposure_placed_by_insured, p.exposure_rows)
                  ? ` ${placedByInsuredWords(p.exposure_placed_by_insured, p.exposure_rows)}`
                  : ""}
              </p>
            )}
          </Section>
          {p.per_unit && (
            <Section title={`Premium for a unit of ${p.per_unit.measure.toLowerCase()}`}>
              <p className="type-body">
                {p.per_unit.per_unit === null ? (
                  <span className="text-faint">Not known: no {words(p.per_unit.line).toLowerCase()} outcome has both its premium and the measure</span>
                ) : (
                  <>
                    <span className="type-value tabular-nums">{perUnitWords(p.per_unit.per_unit)}</span> of premium as
                    reported, over{" "}
                    <CountLink bar={bar} queue={p.per_unit.rests_on.queue} count={p.per_unit.rests_on.count} label="outcomes it rests on" />{" "}
                    {words(p.per_unit.line).toLowerCase()} outcomes with both
                  </>
                )}
                ; {formatNumber(p.per_unit.left_out)} left out for lacking one or the other.
              </p>
              <p className="text-xs text-faint">
                Observed from what was reported; not a rate, and read by no rule or score.
              </p>
            </Section>
          )}
        </>
      )}
    </div>
  );
}

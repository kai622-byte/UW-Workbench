/**
 * Exposures by measure (exposure research 6.10; `m5g-portfolio`): one measure of one line
 * at a time, so unlike measures are never added. By state as a map beside ranked bars;
 * then by class, class group, hazard group, industry type, quarter, and for vehicles and
 * buildings their own cuts. Every cut shows its "unknown"; a total with a row lacking its
 * amount is "at least". Risks by size band, the bands suggested from the view and
 * movable; the measure on each renewal beside the earlier term. Every figure opens its
 * submissions.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { BarChart } from "@/components/ui/chart";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  api,
  type Amount,
  type BookChart,
  type MeasureBook,
  type MeasureKind,
  type PortfolioQuery,
  type SizeBands,
} from "@/lib/api";
import { formatNumber, label as words } from "@/lib/format";
import type { useUrlState } from "@/lib/url-state";

import { percent, queueLink } from "./filters";
import { CountLink, Section, SyntheticNote } from "./parts";
import { StateMap } from "./state-map";

type UrlState = ReturnType<typeof useUrlState>;

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 1 });
const count = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const UNITS: Record<MeasureKind, string> = { money: "", area: " sq ft", count: "", distance: " miles" };

/** A figure of one measure in words: "$1.2M", "14,000 sq ft". */
export function figure(kind: MeasureKind, value: string | number): string {
  const n = Number(value);
  return kind === "money" ? money.format(n) : `${count.format(n)}${UNITS[kind]}`;
}

/** A sum that may be "at least": its value, "at least" its known part, or "unknown". */
export function AmountWords({ amount, kind }: { amount: Amount; kind: MeasureKind }) {
  if (amount.value !== null) return <span className="tabular-nums">{figure(kind, amount.value)}</span>;
  if (amount.known === null) return <span className="text-faint">unknown</span>;
  return (
    <span className="tabular-nums">
      at least {figure(kind, amount.known)}
      <span className="ml-1 text-xs text-faint">
        ({formatNumber(amount.unknown)} {amount.unknown === 1 ? "row" : "rows"} unknown)
      </span>
    </span>
  );
}

const KIND_WORDS: Record<MeasureKind, string> = {
  money: "A money measure: it rises with prices, so read its growth apart from a count's.",
  area: "An area: it does not rise with prices.",
  count: "A count: it does not rise with prices.",
  distance: "A distance: it does not rise with prices.",
};

function optionKey(o: { line: string; measure: string; unit: string }): string {
  return `${o.line}|${o.measure}|${o.unit}`;
}

export function ExposureBookView({ bar, url }: { bar: PortfolioQuery; url: UrlState }) {
  const choice = {
    measure_line: url.get("measure_line") || undefined,
    measure: url.get("measure") || undefined,
    unit: url.get("unit") || undefined,
    bands: url.get("bands") || undefined,
  };
  const book = useQuery({
    queryKey: ["portfolio", "exposure", bar, choice],
    queryFn: () => api.portfolioExposureBook(bar, choice),
    placeholderData: keepPreviousData,
  });
  const b = book.data;
  if (book.isError)
    return (
      <Notice kind="failed" role="alert">
        Could not load the exposures: {book.error.message}
      </Notice>
    );
  if (!b) return <Working>Loading the exposures</Working>;
  const m = b.measure;
  const lines = [...new Set(b.options.map((o) => o.line))];
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2">
          <span className="text-muted-foreground">Measure</span>
          <NativeSelect
            aria-label="Measure"
            value={m ? optionKey({ line: m.line, measure: m.measure, unit: m.unit }) : ""}
            onChange={(event) => {
              // A unit holds its own "|" (class and unit): the rest, joined again.
              const [line, measure, ...unit] = event.target.value.split("|");
              url.update({ measure_line: line ?? "", measure: measure ?? "", unit: unit.join("|"), bands: "" });
            }}
          >
            {lines.map((line) => (
              <optgroup key={line} label={words(line)}>
                {b.options
                  .filter((o) => o.line === line)
                  .map((o) => (
                    <option key={optionKey(o)} value={optionKey(o)}>
                      {o.label} ({formatNumber(o.risks)} {o.risks === 1 ? "risk" : "risks"})
                    </option>
                  ))}
              </optgroup>
            ))}
          </NativeSelect>
        </label>
        <p className="text-sm text-muted-foreground">One measure of one line at a time: unlike measures are never added.</p>
      </div>
      <SyntheticNote count={b.synthetic} />
      <ul className="space-y-0.5 text-sm text-muted-foreground">
        {b.lines
          .filter((l) => l.nothing_held.count > 0)
          .map((l) => (
            <li key={l.line}>
              <CountLink bar={bar} queue={l.nothing_held.queue} count={l.nothing_held.count} label={`requesting ${words(l.line)} with nothing held`} />{" "}
              of {formatNumber(l.requesting)} submissions requesting {words(l.line).toLowerCase()} hold nothing that measures it.
            </li>
          ))}
      </ul>
      {!m ? (
        <p className="text-muted-foreground">No submission in these filters holds an exposure measure.</p>
      ) : (
        <MeasureView m={m} bar={bar} url={url} />
      )}
    </div>
  );
}

function MeasureView({ m, bar, url }: { m: MeasureBook; bar: PortfolioQuery; url: UrlState }) {
  const states = m.charts.find((c) => c.dim === "state");
  const others = m.charts.filter((c) => c.dim !== "state");
  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <p className="type-metric">
          {words(m.line)}, {m.label.charAt(0).toLowerCase() + m.label.slice(1)}: <AmountWords amount={m.total} kind={m.kind} />
          <span className="ml-2 text-sm text-muted-foreground">
            across{" "}
            <CountLink bar={bar} queue={m.risks.queue} count={m.risks.count} label={`risks holding ${m.label.toLowerCase()}`} />{" "}
            {m.risks.count === 1 ? "risk" : "risks"}
          </span>
        </p>
        <p className="text-sm text-muted-foreground">{KIND_WORDS[m.kind]}</p>
      </div>
      {states && (
        <Section title={`${m.label} by state`}>
          <div className="flex flex-wrap gap-6">
            <div className="min-w-0 flex-[3_1_420px]">
              {states.parts.every((p) => p.key === "unknown" || p.risks === 0) ? (
                <p className="text-muted-foreground">
                  No state is known for any of these rows, so the map has nothing to place. They are under
                  "unknown" beside it.
                </p>
              ) : (
              <StateMap
                label={`${m.label} by state`}
                figures={states.parts
                    .filter((p) => p.key !== "unknown" && p.risks > 0)
                    .map((p) => {
                      // A state with a row lacking its amount is "at least" its known part.
                      const shown =
                        p.amount.value !== null
                          ? figure(m.kind, p.amount.value)
                          : p.amount.known !== null
                            ? `at least ${figure(m.kind, p.amount.known)}`
                            : "unknown";
                      return {
                        state: p.key,
                        display: `${p.key} ${shown}`,
                        words: `${p.label}: ${shown} across ${p.risks} risks${p.amount.unknown ? `, ${p.amount.unknown} without an amount` : ""}`,
                      };
                    })}
              />
              )}
            </div>
            <div className="min-w-0 flex-[2_1_300px]">
              <PartBars chart={states} m={m} bar={bar} />
            </div>
          </div>
        </Section>
      )}
      <div className="columns-[340px] gap-4 space-y-4">
        {others.map((chart) => (
          <div key={chart.dim} className="break-inside-avoid">
            <Section title={chart.title}>
              <PartBars chart={chart} m={m} bar={bar} />
            </Section>
          </div>
        ))}
        {m.bands && (
          <div className="break-inside-avoid">
            <Bands bands={m.bands} m={m} bar={bar} url={url} />
          </div>
        )}
        {m.renewals.length > 0 && (
          <div className="break-inside-avoid">
            <Renewals m={m} />
          </div>
        )}
      </div>
    </div>
  );
}

function PartBars({ chart, m, bar }: { chart: BookChart; m: MeasureBook; bar: PortfolioQuery }) {
  const unknown = chart.parts.find((p) => p.key === "unknown");
  return (
    <div className="space-y-2">
      <BarChart
        label={`${m.label} ${chart.title.toLowerCase()}`}
        data={chart.parts.map((p) => ({
          key: p.key,
          label: p.label,
          value: Number(p.amount.known ?? 0),
          display:
            p.risks === 0
              ? "none"
              : p.amount.value !== null
              ? figure(m.kind, p.amount.value)
              : p.amount.known !== null
                ? `at least ${figure(m.kind, p.amount.known)}`
                : p.risks > 0
                  ? "unknown"
                  : "none",
          slot: p.key === "unknown" ? null : 1,
          unknown: p.key === "unknown",
          href: p.risks > 0 ? queueLink(bar, { cut: p.cut }) : undefined,
          linkable: p.risks > 0,
          detail: [
            `${formatNumber(p.risks)} ${p.risks === 1 ? "risk" : "risks"}`,
            ...(p.share !== null ? [`${percent(p.share)} of the known total`] : []),
            ...(p.amount.unknown ? [`${formatNumber(p.amount.unknown)} without an amount`] : []),
          ].join(" · "),
        }))}
      />
      <p className="text-xs text-faint">
        {unknown && unknown.risks === 0 ? "None unknown. " : ""}
        {chart.folded > 0 ? `${formatNumber(chart.folded)} smaller parts are not shown. ` : ""}
        A risk with rows in several parts is counted in each.
      </p>
    </div>
  );
}

function Bands({ bands, m, bar, url }: { bands: SizeBands; m: MeasureBook; bar: PortfolioQuery; url: UrlState }) {
  const shown = bands.cuts.join(", ");
  const [draft, setDraft] = useState<string | null>(null);
  const range = (low: string | null, high: string | null) => {
    if (low === null && high === null) return "every size";
    if (low === null) return `under ${figure(m.kind, high!)}`;
    if (high === null) return `${figure(m.kind, low)} and over`;
    return `${figure(m.kind, low)} to under ${figure(m.kind, high)}`;
  };
  return (
    <Section title="Risks by size band">
      <p className="text-sm text-muted-foreground">
        {bands.suggested
          ? "Bands suggested from this view: equal shares of its risks, rounded. They move as the book does: keep these bands, then save the view, to compare periods on them."
          : "Bands as chosen, kept in this view's address."}
      </p>
      <div className="-mx-4">
        <Table aria-label="Risks by size band">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Band</TableHead>
              <TableHead className="text-right">Risks</TableHead>
              <TableHead className="text-right">{m.label}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {[...bands.bands, bands.unknown].map((band) => (
              <TableRow key={band.key}>
                <TableCell className={band.key === "unknown" ? "text-faint" : undefined}>
                  {band.key === "unknown" ? "unknown (a row lacks its amount)" : range(band.low, band.high)}
                </TableCell>
                <TableCell className="text-right">
                  <CountLink bar={bar} queue={band.risks.queue} count={band.risks.count} label={`risks, ${range(band.low, band.high)}`} />
                </TableCell>
                <TableCell className="text-right">
                  {band.risks.count ? <AmountWords amount={band.amount} kind={m.kind} /> : <span className="text-faint">none</span>}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          url.update({ bands: (draft ?? shown).replace(/\s+/g, "") });
          setDraft(null);
        }}
      >
        <label className="flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">Cut points</span>
          <Input
            aria-label="Cut points"
            className="h-8 w-60"
            value={draft ?? shown}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="e.g. 1000000, 5000000"
          />
        </label>
        <Button type="submit" size="sm" variant="outline">
          Move the bands
        </Button>
        {bands.suggested ? (
          bands.cuts.length > 0 && (
            <Button type="button" size="sm" variant="ghost" onClick={() => url.update({ bands: bands.cuts.join(",") })}>
              Keep these bands
            </Button>
          )
        ) : (
          <Button type="button" size="sm" variant="ghost" onClick={() => url.update({ bands: "" })}>
            Back to the suggested bands
          </Button>
        )}
      </form>
    </Section>
  );
}

function Renewals({ m }: { m: MeasureBook }) {
  return (
    <Section title="On renewals">
      <p className="text-sm text-muted-foreground">The measure on each renewal beside the term before it.</p>
      <div className="-mx-4">
        <Table aria-label="The measure on renewals">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Renewal</TableHead>
              <TableHead className="text-right">Now</TableHead>
              <TableHead className="text-right">Before</TableHead>
              <TableHead className="text-right">Change</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {m.renewals.map((r) => (
              <TableRow key={r.submission_id}>
                <TableCell>
                  <Link to={`/submissions/${r.submission_id}`} className="link">
                    {r.reference}
                  </Link>
                </TableCell>
                <TableCell className="text-right">
                  <AmountWords amount={r.now} kind={m.kind} />
                </TableCell>
                <TableCell className="text-right">
                  <AmountWords amount={r.earlier} kind={m.kind} />
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {r.change === null ? <span className="text-faint">unknown</span> : `${Number(r.change) >= 0 ? "+" : ""}${percent(r.change)}`}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </Section>
  );
}

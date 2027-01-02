/**
 * The submission file's own topics: the overview and its cards, the first named insured's
 * card, the coverages requested, and the vehicle groups card Casualty exposures draws under
 * Vehicles. Every value shown here was read by intake or entered by a person;
 * stages add their own topics and cards in their own files.
 */

import { FileText } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Marked, NoticeList, Tag } from "@/components/ui/marks";
import { Unknown } from "@/components/ui/states";
import type { Line, SubmissionDetail } from "@/lib/api";
import { formatDate, formatDateTime, formatMoney, label, plural } from "@/lib/format";
import { attentionMark } from "@/lib/status";

import { Field, type OverviewCard, type PanelProps } from "./shared";

export function address(s: SubmissionDetail): string | null {
  const i = s.insured;
  if (!i.street && !i.city) return null;
  return [i.street, [i.city, [i.state, i.postal_code].filter(Boolean).join(" ")].filter(Boolean).join(", ")]
    .filter(Boolean)
    .join(", ");
}

const INDUSTRY_MISSING: Record<NonNullable<SubmissionDetail["industry_missing"]>, string> = {
  no_sic_code: "Unknown: no SIC code",
  not_in_mapping: "Unknown: the SIC code is not in the appetite guide",
  no_appetite_version: "Not known until an appetite guide is approved",
};

/** The industry type the SIC code maps to, with its segment, or why there is none. */
function IndustryWords({ submission: s }: { submission: SubmissionDetail }) {
  if (s.industry_type) {
    return (
      <>
        {s.industry_type.name}
        {s.industry_type.name !== s.industry_type.segment && <span className="text-faint"> · {s.industry_type.segment}</span>}
      </>
    );
  }
  return <span className="text-faint">{INDUSTRY_MISSING[s.industry_missing ?? "no_sic_code"]}</span>;
}

function InsuredFields({ submission: s, children }: { submission: SubmissionDetail; children?: ReactNode }) {
  const where = address(s);
  return (
    <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-x-6 gap-y-4">
      <Field name="Legal name">
        {s.insured.legal_name}
        {s.insured.dba && <span className="block text-xs text-faint">doing business as {s.insured.dba}</span>}
      </Field>
      <Field name="Address">{where ?? <span className="text-faint">Not yet read</span>}</Field>
      <Field name="Industry type">
        <IndustryWords submission={s} />
      </Field>
      <Field name="SIC code">{s.insured.sic_code ?? <Unknown />}</Field>
      <Field name="Nature of business">
        {s.insured.industry_description ?? <Unknown />}
        <span className="block text-xs text-faint">NAICS {s.insured.industry_code ?? "unknown"}</span>
      </Field>
      <Field name="Federal tax ID">{s.insured.tax_id ?? <Unknown />}</Field>
      <Field name="Year established">
        {s.insured.year_established ?? <Unknown />}
      </Field>
      <Field name="Employees">{s.insured.employees ?? <Unknown />}</Field>
      <Field name="Annual revenue">
        {s.insured.annual_revenue ? formatMoney(s.insured.annual_revenue) : <Unknown />}
      </Field>
      <Field name="Annual payroll">
        {s.insured.annual_payroll ? formatMoney(s.insured.annual_payroll) : <Unknown />}
      </Field>
      <Field name="Current carrier">{s.prior_carrier ?? <Unknown />}</Field>
      {children}
    </dl>
  );
}

/** The first named insured's card; `children` are fields drawn after its own. */
export function FirstNamedInsuredCard({ submission, children }: PanelProps & { children?: ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>First named insured</CardTitle>
      </CardHeader>
      <CardContent>
        <InsuredFields submission={submission}>{children}</InsuredFields>
      </CardContent>
    </Card>
  );
}

/** What the broker asked for on one line, in words; "not given" where a value is absent. */
function coverageWords(s: SubmissionDetail, line: Line): string[] {
  const c = s.requested_coverage;
  const money = (value: string | undefined, what: string) =>
    value ? `${formatMoney(value)} ${what}` : null;
  const parts: (string | null)[] =
    line === "general_liability"
      ? [
          money(c.general_liability?.each_occurrence, "each occurrence"),
          money(c.general_liability?.general_aggregate, "aggregate"),
          money(c.general_liability?.products_aggregate, "products"),
          money(c.general_liability?.deductible, "deductible"),
        ]
      : line === "commercial_auto"
        ? [money(c.commercial_auto?.liability_limit, "liability limit")]
        : line === "workers_compensation"
          ? [money(c.workers_compensation?.employers_liability_limit, "employers liability")]
          : line === "excess"
            ? [money(c.excess?.limit, "excess limit")]
            : [
                money(c.property?.deductible, "deductible"),
                c.property?.valuation ? label(c.property.valuation).toLowerCase() : null,
              ];
  return parts.filter((p): p is string => p !== null);
}

function governingState(s: SubmissionDetail, line: Line): string | undefined {
  return s.requested_coverage[line]?.governing_state;
}

/** Each requested line with what the broker asked for on it and its governing state. */
function CoverageList({ submission: s }: { submission: SubmissionDetail }) {
  return (
    <ul className="space-y-3">
      {s.lines.map((line) => {
        const words = coverageWords(s, line);
        const state = governingState(s, line);
        return (
          <li key={line}>
            <p>
              {label(line)}
              <span className="text-faint">
                {" "}
                · governing state {state ?? <span>unknown</span>}
              </span>
            </p>
            <p className="text-muted-foreground">
              {words.length ? words.join(", ") : <span className="text-faint">Limits unknown</span>}
            </p>
          </li>
        );
      })}
    </ul>
  );
}

export function CoveragesTopic({ submission: s }: PanelProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Coverages requested</CardTitle>
        <span className="text-xs text-muted-foreground">
          Effective {formatDate(s.effective_date)} to {formatDate(s.expiration_date)}
        </span>
      </CardHeader>
      <CardContent className="space-y-4">
        <CoverageList submission={s} />
        <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-x-6 gap-y-4 border-t pt-4">
          <Field name="Broker">
            {s.broker.name}
            {!s.broker.appointed && <Tag className="ml-2">Not appointed</Tag>}
          </Field>
          <Field name="Producer">
            {s.producer ? (
              <>
                {s.producer.name}
                <span className="block text-xs text-faint">{s.producer.email}</span>
              </>
            ) : (
              <Unknown />
            )}
          </Field>
          <Field name="Received">{formatDateTime(s.received_at)}</Field>
        </dl>
      </CardContent>
    </Card>
  );
}

// -- the overview's own cards ----------------------------------------------------------

function InsuredCard({ submission: s }: PanelProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>First named insured</CardTitle>
      </CardHeader>
      <CardContent className="space-y-1">
        <p>{s.insured.legal_name}</p>
        <p className="text-muted-foreground">{address(s) ?? "Address not yet read"}</p>
        <p className="text-muted-foreground">
          <IndustryWords submission={s} />
          <span className="text-faint"> · SIC {s.insured.sic_code ?? "unknown"}</span>
        </p>
      </CardContent>
    </Card>
  );
}

/** What the checks across documents found: values that disagree, totals that do not add up. */
function ConflictsCard({ submission: s }: PanelProps) {
  const count = s.conflicts.length;
  const open = s.conflicts.filter((item) => !item.settled).length;
  const more = count - 3;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Conflicts</CardTitle>
        {count > 0 && (
          <Link to={`/submissions/${s.id}/review`} className="link inline-flex items-center gap-1.5">
            <FileText className="size-4" aria-hidden />
            Review conflicts
          </Link>
        )}
      </CardHeader>
      <CardContent className="space-y-2">
        {count === 0 ? (
          <Marked kind="done">No conflicting values found.</Marked>
        ) : (
          <>
            <p>
              {plural(open || count, "conflict")}{open > 0 && " to check"} across the documents
            </p>
            <NoticeList
              aria-label="Conflicts across documents"
              items={s.conflicts.slice(0, 3).map((item) => ({
                kind: attentionMark(item),
                text: item.message,
              }))}
            />
            {more > 0 && (
              <p className="type-meta">{more} more {more === 1 ? "is" : "are"} on the review page.</p>
            )}
          </>
        )}
        <p className="text-xs text-faint">
          {s.fact_counts.proposed} unconfirmed, {s.fact_counts.confirmed} confirmed,{" "}
          {s.fact_counts.overridden} corrected values
        </p>
      </CardContent>
    </Card>
  );
}

/** The vehicle groups as the submission states them: each type, size and radius, with its count. */
export function VehicleGroupsCard({ submission: s }: PanelProps) {
  const total = s.vehicle_groups.reduce((n, g) => n + g.count, 0);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Vehicles</CardTitle>
        <span className="text-xs text-muted-foreground">
          {plural(total, "vehicle")} in {plural(s.vehicle_groups.length, "group")}
        </span>
      </CardHeader>
      <CardContent>
        <ul className="space-y-2">
          {s.vehicle_groups.map((g) => (
            <li key={g.id} className="flex flex-wrap items-baseline justify-between gap-2">
              <span>
                {label(g.vehicle_type)}
                {g.truck_size && <span className="text-muted-foreground"> · {label(g.truck_size)}</span>}
              </span>
              <span className="text-muted-foreground">
                {g.radius ? `${label(g.radius)} radius` : <span className="text-faint">Radius unknown</span>}
                <span className="ml-3 tabular-nums text-foreground">{g.count}</span>
              </span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

/**
 * The overview's cards in order. A lane adds its card with one line in `index.tsx`. What
 * was asked for and the annual revenue are on the Key figures card (depth contract 19, K8);
 * Coverages and Named insureds keep everything.
 */
export const FILE_CARDS: OverviewCard[] = [
  { key: "insured", card: InsuredCard },
  { key: "conflicts", card: ConflictsCard },
];

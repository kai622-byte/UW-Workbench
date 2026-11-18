/**
 * The submission file's own topics: the overview and its cards, the insured, the
 * coverages requested. Every value shown here was read by intake or entered by a person;
 * stages add their own topics and cards in their own files.
 */

import { FileText } from "lucide-react";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Marked, NoticeList, Tag } from "@/components/ui/marks";
import type { Line, SubmissionDetail } from "@/lib/api";
import { formatDate, formatDateTime, formatMoney, label } from "@/lib/format";
import { attentionMark } from "@/lib/status";

import { Field, type OverviewCard, type PanelProps } from "./shared";

/** The address the insured gave, or "Not yet read". */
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
        <span className="text-faint"> · {s.industry_type.segment}</span>
      </>
    );
  }
  return <span className="text-faint">{INDUSTRY_MISSING[s.industry_missing ?? "no_sic_code"]}</span>;
}

function InsuredFields({ submission: s }: { submission: SubmissionDetail }) {
  const where = address(s);
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-3">
      <Field name="Legal name">
        {s.insured.legal_name}
        {s.insured.dba && <span className="block text-xs text-faint">doing business as {s.insured.dba}</span>}
      </Field>
      <Field name="Address">{where ?? <span className="text-faint">Not yet read</span>}</Field>
      <Field name="Industry type">
        <IndustryWords submission={s} />
      </Field>
      <Field name="SIC code">{s.insured.sic_code ?? <span className="text-faint">unknown</span>}</Field>
      <Field name="Nature of business">
        {s.insured.industry_description ?? <span className="text-faint">unknown</span>}
        <span className="block text-xs text-faint">NAICS {s.insured.industry_code ?? "unknown"}</span>
      </Field>
      <Field name="Federal tax ID">{s.insured.tax_id ?? <span className="text-faint">unknown</span>}</Field>
      <Field name="Year established">
        {s.insured.year_established ?? <span className="text-faint">unknown</span>}
      </Field>
      <Field name="Employees">{s.insured.employees ?? <span className="text-faint">unknown</span>}</Field>
      <Field name="Annual revenue">
        {s.insured.annual_revenue ? formatMoney(s.insured.annual_revenue) : <span className="text-faint">unknown</span>}
      </Field>
      <Field name="Annual payroll">
        {s.insured.annual_payroll ? formatMoney(s.insured.annual_payroll) : <span className="text-faint">unknown</span>}
      </Field>
      <Field name="Current carrier">{s.prior_carrier ?? <span className="text-faint">unknown</span>}</Field>
    </dl>
  );
}

export function InsuredTopic({ submission }: PanelProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Insured</CardTitle>
      </CardHeader>
      <CardContent>
        <InsuredFields submission={submission} />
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
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 border-t pt-4 md:grid-cols-3">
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
              <span className="text-faint">unknown</span>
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
        <CardTitle>Insured</CardTitle>
      </CardHeader>
      <CardContent className="space-y-1">
        <p>{s.insured.legal_name}</p>
        <p className="text-muted-foreground">{address(s) ?? "Address not yet read"}</p>
        <p className="text-muted-foreground">
          <IndustryWords submission={s} />
          <span className="text-faint"> · SIC {s.insured.sic_code ?? "unknown"}</span>
        </p>
        <p className="text-muted-foreground">
          Revenue{" "}
          {s.insured.annual_revenue ? formatMoney(s.insured.annual_revenue) : "unknown"}
        </p>
      </CardContent>
    </Card>
  );
}

function CoveragesCard({ submission }: PanelProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Coverages requested</CardTitle>
      </CardHeader>
      <CardContent>
        <CoverageList submission={submission} />
      </CardContent>
    </Card>
  );
}

/** What the checks across documents found: values that disagree, totals that do not add up. */
function ConflictsCard({ submission: s }: PanelProps) {
  const count = s.conflict_count;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Conflicts</CardTitle>
        <Link to={`/submissions/${s.id}/review`} className="link inline-flex items-center gap-1.5">
          <FileText className="size-4" aria-hidden />
          Review them
        </Link>
      </CardHeader>
      <CardContent className="space-y-2">
        {count === 0 ? (
          <Marked kind="done">No values disagree across the documents.</Marked>
        ) : (
          <>
            <p>
              {count} thing{count === 1 ? "" : "s"} to check across the documents
            </p>
            <NoticeList
              aria-label="Conflicts across documents"
              items={s.attention.slice(0, 3).map((item) => ({
                kind: attentionMark(item),
                text: item.message,
              }))}
            />
          </>
        )}
        <p className="text-xs text-faint">
          {s.fact_counts.proposed} proposed, {s.fact_counts.confirmed} confirmed,{" "}
          {s.fact_counts.overridden} corrected values
        </p>
      </CardContent>
    </Card>
  );
}

function InsuredValuesCard({ submission: s }: PanelProps) {
  const buildings = s.locations.reduce((n, l) => n + l.buildings.length, 0);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Insured values</CardTitle>
      </CardHeader>
      <CardContent className="space-y-1">
        {s.total_insured_value !== null ? (
          <p className="text-lg tabular-nums">{formatMoney(s.total_insured_value)}</p>
        ) : (
          <>
            <p className="text-lg">unknown</p>
            {Number(s.known_insured_value) > 0 && (
              <Marked kind="waiting" className="text-muted-foreground">
                At least {formatMoney(s.known_insured_value)}: some values were not given
              </Marked>
            )}
          </>
        )}
        <p className="text-muted-foreground">
          {s.locations.length} premises, {buildings} building{buildings === 1 ? "" : "s"}
        </p>
      </CardContent>
    </Card>
  );
}

export function VehiclesTopic({ submission: s }: PanelProps) {
  const total = s.vehicle_groups.reduce((n, g) => n + g.count, 0);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Vehicles</CardTitle>
        <span className="text-xs text-muted-foreground">
          {total} vehicle{total === 1 ? "" : "s"} in {s.vehicle_groups.length} group
          {s.vehicle_groups.length === 1 ? "" : "s"}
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

/** The overview's cards in order. A lane adds its card with one line in `index.tsx`. */
export const FILE_CARDS: OverviewCard[] = [
  { key: "insured", card: InsuredCard },
  { key: "coverages", card: CoveragesCard },
  { key: "conflicts", card: ConflictsCard },
  { key: "insured_values", card: InsuredValuesCard, shows: (s) => s.lines.includes("property") },
];

/**
 * The submission file's own topics: the overview and its cards, the insured, the
 * coverages requested. Every value shown here was read by intake or entered by a person;
 * stages add their own topics and cards in their own files.
 */

import { FileText } from "lucide-react";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Marked, NoticeList, Tag } from "@/components/ui/marks";
import type { SubmissionDetail } from "@/lib/api";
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

function InsuredFields({ submission: s }: { submission: SubmissionDetail }) {
  const where = address(s);
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-3">
      <Field name="Legal name">
        {s.insured.legal_name}
        {s.insured.dba && <span className="block text-xs text-faint">doing business as {s.insured.dba}</span>}
      </Field>
      <Field name="Address">{where ?? <span className="text-faint">Not yet read</span>}</Field>
      <Field name="Industry">
        {s.insured.industry_description ?? <span className="text-faint">Unknown</span>}
        <span className="block text-xs text-faint">NAICS {s.insured.industry_code ?? "unknown"}</span>
      </Field>
      <Field name="Federal tax ID">{s.insured.tax_id ?? <span className="text-faint">Unknown</span>}</Field>
      <Field name="Year established">
        {s.insured.year_established ?? <span className="text-faint">Unknown</span>}
      </Field>
      <Field name="Employees">{s.insured.employees ?? <span className="text-faint">Unknown</span>}</Field>
      <Field name="Annual revenue">
        {s.insured.annual_revenue ? formatMoney(s.insured.annual_revenue) : <span className="text-faint">Unknown</span>}
      </Field>
      <Field name="Annual payroll">
        {s.insured.annual_payroll ? formatMoney(s.insured.annual_payroll) : <span className="text-faint">Unknown</span>}
      </Field>
      <Field name="Current carrier">{s.prior_carrier ?? <span className="text-faint">Unknown</span>}</Field>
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

/** Each requested line with what the broker asked for on it. */
function CoverageList({ submission: s }: { submission: SubmissionDetail }) {
  const coverage = s.requested_coverage;
  return (
    <ul className="space-y-3">
      {s.lines.map((line) => (
        <li key={line}>
          <p>{label(line)}</p>
          <p className="text-muted-foreground">
            {line === "general_liability" && coverage.general_liability ? (
              <>
                {formatMoney(coverage.general_liability.each_occurrence)} each occurrence,{" "}
                {formatMoney(coverage.general_liability.general_aggregate)} aggregate,{" "}
                {formatMoney(coverage.general_liability.products_aggregate)} products,{" "}
                {formatMoney(coverage.general_liability.deductible)} deductible
              </>
            ) : line === "property" && coverage.property ? (
              <>
                {formatMoney(coverage.property.deductible)} deductible,{" "}
                {label(coverage.property.valuation).toLowerCase()}
              </>
            ) : (
              <span className="text-faint">Limits not yet read</span>
            )}
          </p>
        </li>
      ))}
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
              <span className="text-faint">Unknown</span>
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
          {s.insured.industry_description ?? "Industry unknown"}
          <span className="text-faint"> · NAICS {s.insured.industry_code ?? "unknown"}</span>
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
  const count = s.attention.length;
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
            <p className="text-lg">Unknown</p>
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

/** The overview's cards in order. A lane adds its card with one line in `index.tsx`. */
export const FILE_CARDS: OverviewCard[] = [
  { key: "insured", card: InsuredCard },
  { key: "coverages", card: CoveragesCard },
  { key: "conflicts", card: ConflictsCard },
  { key: "insured_values", card: InsuredValuesCard, shows: (s) => s.lines.includes("property") },
];

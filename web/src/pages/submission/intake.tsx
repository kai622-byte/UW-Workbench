/** Intake and extraction: documents, what was read from them, locations, exposures, losses. */

import { useQuery } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Marked, NoticeList, Tag } from "@/components/ui/marks";
import { Unknown } from "@/components/ui/states";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api } from "@/lib/api";
import { formatMoney, formatNumber, label, plural, readingIssueWords } from "@/lib/format";
import { attentionMark, runMark } from "@/lib/status";

import { numeric, type PanelProps } from "./shared";

// What each measure is called on screen (exposure research 6.1, our own words).
const MEASURE_WORDS: Record<string, string> = {
  payroll: "Payroll",
  sales: "Sales",
  area: "Area (sq ft)",
  subcontracted_cost: "Subcontracted cost",
  admissions: "Admissions",
  units: "Living units",
  each: "Each",
  operating_expenditures: "Operating expenditures",
  employees: "Employees",
  drivers: "Drivers",
  cost_of_hire: "Cost of hire",
  miles: "Miles",
  power_units: "Power units",
  insured_value: "Insured value",
};
// The measures counted in money (exposure research 6.1); the rest are areas and counts.
const MONEY_MEASURES = new Set([
  "payroll",
  "sales",
  "subcontracted_cost",
  "operating_expenditures",
  "cost_of_hire",
  "insured_value",
]);

const documentsQuery = (id: string) => ({
  queryKey: ["documents", id],
  queryFn: () => api.documents(id),
});

export function DocumentsPanel({ submission }: PanelProps) {
  const s = submission;
  const id = s.id;
  const documents = useQuery(documentsQuery(id));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Documents and extracted values</CardTitle>
        <Link
          to={`/submissions/${id}/review`}
          className="link inline-flex items-center gap-1.5"
        >
          <FileText className="size-4" aria-hidden />
          Review values against their source
        </Link>
      </CardHeader>
      <CardContent className="space-y-3">
        <p>
          {s.fact_counts.proposed} proposed, {s.fact_counts.confirmed} confirmed and{" "}
          {s.fact_counts.overridden} corrected values.{" "}
          <span className="text-muted-foreground">
            {s.document_count === 0
              ? "No documents: this submission did not come in through intake."
              : `${plural(s.document_count, "document")}.`}
          </span>
        </p>
        {documents.data && documents.data.length > 0 && (
          <ul className="space-y-1">
            {documents.data.map((document) => {
              const run = document.latest_run;
              const failed = run?.findings.filter((f) => f.severity === "error").length ?? 0;
              return (
                <li key={document.id} className="flex flex-wrap items-center gap-2">
                  <Tag>{label(document.type)}</Tag>
                  <span className="min-w-0 break-all">{document.filename}</span>
                  <span className="text-xs text-muted-foreground">
                    {!run ? (
                      "not read"
                    ) : run.status === "succeeded" ? (
                      `${run.value_count} values read by ${run.provider}`
                    ) : (
                      <Marked kind={runMark(run)}>{readingIssueWords(run)}</Marked>
                    )}
                  </span>
                  {failed > 0 && (
                    <Tag kind="failed">
                      {plural(failed, "check")} failed
                    </Tag>
                  )}
                </li>
              );
            })}
          </ul>
        )}
        {s.attention.length > 0 && (
          <NoticeList
            aria-label="Disagreements between documents"
            className="space-y-0.5"
            items={s.attention.map((item) => ({ kind: attentionMark(item), text: item.message }))}
          />
        )}
      </CardContent>
    </Card>
  );
}

export function ExposuresPanel({ submission }: PanelProps) {
  const s = submission;
  // A removed row stays, struck through; it leaves every total (depth contract DP12).
  const rows = s.exposures;
  if (rows.length === 0) return null;
  // One measure of one line per row; unlike measures are never added (exposure research 6.4).
  return (
    <Card>
      <CardHeader>
        <CardTitle>Exposure</CardTitle>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Line</TableHead>
            <TableHead>Class</TableHead>
            <TableHead>Description</TableHead>
            <TableHead>State</TableHead>
            <TableHead>Measured by</TableHead>
            <TableHead className={numeric}>Amount</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((exposure) => (
            <TableRow
              key={exposure.id}
              className={exposure.removed_at ? "line-through text-muted-foreground" : undefined}
            >
              <TableCell>{label(exposure.line)}</TableCell>
              <TableCell className="tabular-nums">{exposure.class_code ?? "-"}</TableCell>
              <TableCell>
                {/* "-": the row is not by class; a class given without its words is unknown. */}
                {exposure.class_description ??
                  (exposure.class_code === null ? "-" : <Unknown />)}
              </TableCell>
              <TableCell>{exposure.state ?? "-"}</TableCell>
              <TableCell>
                {exposure.measure === "each" && exposure.unit_label
                  ? exposure.unit_label
                  : (MEASURE_WORDS[exposure.measure] ?? label(exposure.measure))}
              </TableCell>
              <TableCell className={numeric}>
                {exposure.amount === null ? (
                  <Unknown />
                ) : MONEY_MEASURES.has(exposure.measure) ? (
                  formatMoney(exposure.amount)
                ) : (
                  formatNumber(exposure.amount)
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}

DocumentsPanel.queries = (id: string) => [documentsQuery(id)];

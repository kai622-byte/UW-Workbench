/** Intake and extraction: documents, what was read from them, locations, exposures, losses. */

import { useQuery } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Marked, NoticeList, Tag } from "@/components/ui/marks";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api } from "@/lib/api";
import { formatMoney, formatNumber, label, plural } from "@/lib/format";
import { attentionMark, runMark } from "@/lib/status";

import { numeric, type PanelProps } from "./shared";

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
                      <Marked kind={runMark(run)}>not read: {run.error}</Marked>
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
  if (s.liability_exposures.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Liability exposures</CardTitle>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Class</TableHead>
            <TableHead>Description</TableHead>
            <TableHead>Exposure basis</TableHead>
            <TableHead className={numeric}>Exposure</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {s.liability_exposures.map((exposure) => (
            <TableRow key={exposure.id}>
              <TableCell className="tabular-nums">{exposure.class_code}</TableCell>
              <TableCell>{exposure.class_description ?? "-"}</TableCell>
              <TableCell>{label(exposure.exposure_basis)}</TableCell>
              <TableCell className={numeric}>
                {exposure.exposure_basis === "area"
                  ? formatNumber(exposure.exposure_amount)
                  : formatMoney(exposure.exposure_amount)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}

DocumentsPanel.queries = (id: string) => [documentsQuery(id)];

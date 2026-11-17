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
import { api, type SubmissionDetail } from "@/lib/api";
import { formatDate, formatMoney, formatNumber, label } from "@/lib/format";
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
              : `${s.document_count} document${s.document_count === 1 ? "" : "s"}.`}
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
                      {failed} check{failed === 1 ? "" : "s"} failed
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

export function LocationsPanel({ submission }: PanelProps) {
  const s = submission;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Locations</CardTitle>
        <span className="text-xs text-muted-foreground">
          {s.locations.length} location{s.locations.length === 1 ? "" : "s"}
        </span>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>#</TableHead>
            <TableHead>Address</TableHead>
            <TableHead>Occupancy</TableHead>
            <TableHead>Construction</TableHead>
            <TableHead className={numeric}>Built</TableHead>
            <TableHead className={numeric}>Sq ft</TableHead>
            <TableHead className={numeric}>Protection class</TableHead>
            <TableHead>Sprinklers</TableHead>
            <TableHead className={numeric}>Building</TableHead>
            <TableHead className={numeric}>Contents</TableHead>
            <TableHead className={numeric}>Business income</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {s.locations.flatMap((location) =>
            location.buildings.map((building) => (
              <TableRow key={building.id}>
                <TableCell className="tabular-nums">
                  {location.number}.{building.number}
                </TableCell>
                <TableCell>
                  {location.street}
                  <span className="block text-xs text-faint">
                    {location.city}, {location.state} {location.postal_code}
                  </span>
                </TableCell>
                <TableCell>{building.occupancy ?? "-"}</TableCell>
                <TableCell>{label(building.construction_type)}</TableCell>
                <TableCell className={numeric}>{building.year_built ?? "-"}</TableCell>
                <TableCell className={numeric}>{formatNumber(building.square_feet)}</TableCell>
                <TableCell className={numeric}>{building.protection_class ?? "-"}</TableCell>
                <TableCell>
                  {building.sprinklered === null ? "-" : building.sprinklered ? "Yes" : "No"}
                </TableCell>
                <TableCell className={numeric}>{formatMoney(building.building_value)}</TableCell>
                <TableCell className={numeric}>{formatMoney(building.contents_value)}</TableCell>
                <TableCell className={numeric}>
                  {formatMoney(building.business_income_value)}
                </TableCell>
              </TableRow>
            )),
          )}
        </TableBody>
      </Table>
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

export function LossesPanel({ submission }: PanelProps) {
  const s = submission;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Loss history</CardTitle>
        <span className="text-xs text-muted-foreground">
          <LossTotal losses={s.losses} />
        </span>
      </CardHeader>
      {s.losses.length > 0 && (
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Date of loss</TableHead>
              <TableHead>Reported</TableHead>
              <TableHead>Line</TableHead>
              <TableHead>Description</TableHead>
              <TableHead>Claim</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className={numeric}>Paid</TableHead>
              <TableHead className={numeric}>Reserved</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {s.losses.map((loss) => (
              <TableRow key={loss.id}>
                <TableCell className="tabular-nums">{formatDate(loss.date_of_loss)}</TableCell>
                <TableCell className="tabular-nums">{formatDate(loss.date_reported)}</TableCell>
                <TableCell>{label(loss.line)}</TableCell>
                <TableCell>{loss.description ?? "-"}</TableCell>
                <TableCell className="tabular-nums">{loss.claim_number ?? "-"}</TableCell>
                <TableCell>{label(loss.status)}</TableCell>
                <TableCell className={numeric}>
                  {loss.paid === null ? <span className="text-faint">unknown</span> : formatMoney(loss.paid)}
                </TableCell>
                <TableCell className={numeric}>
                  {loss.reserved === null ? (
                    <span className="text-faint">unknown</span>
                  ) : (
                    formatMoney(loss.reserved)
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  );
}

/** Claims counted and incurred, leaving out excluded claims; unknown if an amount is. */
function LossTotal({ losses }: { losses: SubmissionDetail["losses"] }) {
  const counted = losses.filter((l) => !l.excluded);
  if (counted.length === 0) return <>No claims in the loss runs received</>;
  const unknown = counted.filter((l) => l.incurred === null).length;
  const incurred = counted.reduce((sum, l) => sum + Number(l.incurred ?? 0), 0);
  const claims = `${counted.length} claim${counted.length === 1 ? "" : "s"}`;
  return unknown > 0 ? (
    <Marked kind="waiting">
      {claims}, incurred unknown: {unknown} without a paid or reserved amount
    </Marked>
  ) : (
    <>
      {claims}, {formatMoney(incurred)} incurred
    </>
  );
}

DocumentsPanel.queries = (id: string) => [documentsQuery(id)];

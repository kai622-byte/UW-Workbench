/**
 * The factor table (`m5d-risk`; depth contract DP13): the development factors by line and
 * maturity, the loss trend by line and the exposure trend by line and money measure, as
 * the pricing actuary loaded them, with every earlier load. Loaded by the pricing actuary
 * alone; everyone who reads a file reads it. It moves no score and never feeds a premium.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { CardBleed, SectionCard } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Notice, Tag, Working } from "@/components/ui/marks";
import { Failed, Loading } from "@/components/ui/states";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type FactorRowInfo } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";

import { numeric } from "./submission/shared";
import { measureWords } from "./submission/risk/rows";

function LoadForm() {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [note, setNote] = useState("");
  const load = useMutation({
    mutationFn: (file: File) => api.loadFactors(file, note),
    onSuccess: (data) => {
      setNote("");
      queryClient.setQueryData(["factors"], data);
    },
  });
  return (
    <div className="space-y-2 rounded-lg border bg-card p-3">
      <p className="type-subheading">Load a factor table</p>
      <div className="flex flex-wrap items-end gap-3">
        <label className="block min-w-64 text-xs">
          <span className="mb-1 block text-faint">Note for the log</span>
          <Input value={note} onChange={(event) => setNote(event.target.value)} maxLength={500} />
        </label>
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          aria-label="Factor table file"
          className="sr-only"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) load.mutate(file);
            event.target.value = "";
          }}
        />
        <Button variant="outline" size="sm" disabled={load.isPending} onClick={() => input.current?.click()}>
          <Upload aria-hidden />
          Load a CSV file
        </Button>
        {load.isPending && <Working>Loading</Working>}
      </div>
      <p className="text-xs text-faint">
        Columns: line, kind (development, loss_trend, exposure_trend), maturity_months, measure, factor, annual_rate
        (a fraction: 0.06 for 6% a year). It becomes the current load and takes the next number.
      </p>
      {load.error && (
        <Notice kind="failed" role="alert" className="whitespace-pre-line">
          {load.error.message}
        </Notice>
      )}
    </div>
  );
}

function rate(value: string | null): string {
  return value === null ? "-" : `${(Number(value) * 100).toFixed(1)}% a year`;
}

/** Development to ultimate: a line in each row, a maturity in each column. */
function DevelopmentGrid({ rows }: { rows: FactorRowInfo[] }) {
  const shown = rows.filter((r) => r.kind === "development");
  if (shown.length === 0) return null;
  const months = [...new Set(shown.map((r) => r.maturity_months ?? 0))].sort((a, b) => a - b);
  const lines = [...new Set(shown.map((r) => r.line))];
  const at = (line: string, m: number) => shown.find((r) => r.line === line && r.maturity_months === m)?.factor;
  return (
    <div className="space-y-1">
      <p className="type-subheading">Development to ultimate, by months of maturity</p>
      <CardBleed>
        <Table aria-label="Development to ultimate">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Line</TableHead>
              {months.map((m) => (
                <TableHead key={m} className={numeric}>
                  {m}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {lines.map((line) => (
              <TableRow key={line}>
                <TableCell>{label(line)}</TableCell>
                {months.map((m) => (
                  <TableCell key={m} className={numeric}>
                    {at(line, m) ?? <span className="text-faint">-</span>}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardBleed>
    </div>
  );
}

function FactorTable({ title, rows, kind }: { title: string; rows: FactorRowInfo[]; kind: FactorRowInfo["kind"] }) {
  const shown = rows.filter((r) => r.kind === kind);
  if (shown.length === 0) return null;
  return (
    <div className="space-y-1">
      <p className="type-subheading">{title}</p>
      <CardBleed>
        <Table aria-label={title}>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Line</TableHead>
              {kind === "development" && <TableHead className={numeric}>Months</TableHead>}
              {kind === "exposure_trend" && <TableHead>Measure</TableHead>}
              <TableHead className={numeric}>{kind === "development" ? "Factor" : "Rate"}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((r, i) => (
              <TableRow key={i}>
                <TableCell>{label(r.line)}</TableCell>
                {kind === "development" && <TableCell className={numeric}>{r.maturity_months}</TableCell>}
                {kind === "exposure_trend" && <TableCell>{r.measure ? measureWords(r.measure) : "-"}</TableCell>}
                <TableCell className={numeric}>{kind === "development" ? r.factor : rate(r.annual_rate)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardBleed>
    </div>
  );
}

export function FactorsPage() {
  const factors = useQuery({ queryKey: ["factors"], queryFn: api.factors });
  if (factors.isPending) return <Loading what="the factor table" />;
  if (factors.isError) return <Failed what="the factor table" error={factors.error} />;
  const { current, rows, loads, can_load } = factors.data;
  return (
    <div className="space-y-4">
      <h1 className="type-page-title">Factor table</h1>
      <p className="measure text-body">
        The development and trend factors the developed and trended view of the loss runs applies. They show losses
        developed and trended; they never feed, adjust or estimate a premium, and no rule or score reads them.
      </p>
      {can_load && <LoadForm />}
      <SectionCard
        title={current ? `Load ${current.number}` : "No factor table loaded"}
        meta={
          current && (
            <>
              {current.synthetic && <Tag>Synthetic</Tag>} {current.filename} · loaded by {current.loaded_by ?? "the seed"},{" "}
              {formatDateTime(current.loaded_at)}
            </>
          )
        }
      >
        {current?.note && <p className="text-body">{current.note}</p>}
        {current ? (
          <div className="space-y-4">
          <DevelopmentGrid rows={rows} />
          <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))] gap-4">
            <FactorTable title="Loss trend" rows={rows} kind="loss_trend" />
            <FactorTable title="Exposure trend" rows={rows} kind="exposure_trend" />
          </div>
          </div>
        ) : (
          <p className="text-muted-foreground">The developed and trended view says so until the pricing actuary loads one.</p>
        )}
      </SectionCard>
      {loads.length > 1 && (
        <SectionCard title="Earlier loads">
          <ul className="space-y-1">
            {loads
              .filter((l) => !l.is_current)
              .map((l) => (
                <li key={l.id} className="text-body">
                  Load {l.number}: {l.filename}, {l.row_count} rows, loaded by {l.loaded_by ?? "the seed"},{" "}
                  {formatDateTime(l.loaded_at)}
                  {l.synthetic ? " (synthetic)" : ""}
                </li>
              ))}
          </ul>
        </SectionCard>
      )}
    </div>
  );
}

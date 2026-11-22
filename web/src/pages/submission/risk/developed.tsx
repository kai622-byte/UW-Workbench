/**
 * The Loss runs topic's second view, "Developed and trended" (`m5d-risk`; exposure research
 * 6.7, docs/screens.md section 12): each year's incurred losses with the development factor
 * for its age and the loss trend to the effective date, from the pricing actuary's current
 * factor load, which it names; set against the year's exposure where the periods agree
 * within 31 days. Never a premium. Every figure comes from the API.
 */

import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { NativeSelect } from "@/components/ui/native-select";
import { Notice, Tag } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { api, type DevelopedCell } from "@/lib/api";
import { formatDate, formatMoney, label, plural } from "@/lib/format";

import { formatMeasure, measureWords } from "./rows";

function Cell({ cell, scale }: { cell: DevelopedCell; scale: string | null }) {
  if (cell.missing.includes("no loss run")) return <span className="text-muted-foreground">no loss run</span>;
  const title = [
    cell.valuation_date ? `valued ${formatDate(cell.valuation_date)}, ${cell.age_months} months` : null,
    cell.development_factor ? `factor ${cell.development_factor} (at ${cell.factor_months} months)` : null,
    cell.trend_factor ? `trend ×${cell.trend_factor} over ${cell.trend_years} years` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <span className="block" title={title}>
      <span className="block tabular-nums">
        {cell.count ?? <Unknown />} · {cell.developed_trended === null ? <Unknown /> : formatMoney(cell.developed_trended)}
      </span>
      {cell.per_unit !== null && scale && (
        <span className="block text-xs text-body tabular-nums">
          {formatMoney(cell.per_unit)} {scale}
        </span>
      )}
      {cell.exposure && cell.per_unit !== null && (
        <span className="block text-xs text-faint">
          against {formatMeasure(cell.exposure.trended, cell.exposure.kind)}
          {cell.exposure.as_reported ? " as reported" : " trended"}, {cell.exposure.stated_as.replace("_", " ")}
        </span>
      )}
      {cell.missing.map((m) => (
        <span key={m} className="block text-xs text-faint">
          {m}
        </span>
      ))}
    </span>
  );
}

export function DevelopedCard({ submissionId, measures, onMeasure }: {
  submissionId: string;
  measures: Record<string, string>;
  onMeasure: (line: string, measure: string) => void;
}) {
  const developed = useQuery({
    queryKey: ["developed", submissionId, measures],
    queryFn: () => api.developed(submissionId, measures),
  });
  if (developed.isPending) return <Loading what="the developed and trended losses" />;
  if (developed.isError) return <Failed what="the developed and trended losses" error={developed.error} />;
  const d = developed.data;
  if (d.effective_date === null) {
    return <Notice kind="waiting">The effective date is unknown, so the policy years cannot be set out.</Notice>;
  }
  return (
    <Card className="overflow-hidden">
      <CardHeader>
        <CardTitle>Losses developed and trended</CardTitle>
        <p className="type-meta">
          {d.load_number !== null ? (
            <>
              factor table {d.load_number}
              {d.load_synthetic && (
                <>
                  {" "}
                  <Tag>Synthetic</Tag>
                </>
              )}{" "}
              · <Link to="/factors" className="link">the factors</Link>
            </>
          ) : (
            "no factor table loaded"
          )}
        </p>
      </CardHeader>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label="Losses developed and trended by line and policy year">
          <thead>
            <tr>
              <th scope="col" className="border-b border-border bg-muted px-4 py-2 type-label whitespace-nowrap text-left">
                Line
              </th>
              {d.years.map((year) => (
                <th key={year} scope="col" className="border-b border-border bg-muted px-4 py-2 type-label whitespace-nowrap text-right">
                  {year}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.lines.map((line) => (
              <tr key={line.line} className="border-b border-subtle align-top last:border-b-0">
                <th scope="row" className="px-4 py-2 text-left font-normal text-body">
                  {label(line.line)}
                  {line.measures.length > 1 ? (
                    <label className="mt-1 block text-xs">
                      <span className="sr-only">Set {label(line.line).toLowerCase()} against</span>
                      <NativeSelect
                        value={line.measure ?? ""}
                        onChange={(event) => onMeasure(line.line, event.target.value)}
                      >
                        {line.measures.map((m) => (
                          <option key={m} value={m}>
                            against {measureWords(m).toLowerCase()}
                          </option>
                        ))}
                      </NativeSelect>
                    </label>
                  ) : line.measure ? (
                    <span className="block text-xs text-faint">against {measureWords(line.measure).toLowerCase()}</span>
                  ) : line.line === "excess" ? (
                    <span className="block text-xs text-faint">no exposure of its own</span>
                  ) : null}
                </th>
                {line.cells.map((cell) => (
                  <td key={cell.year} className="px-4 py-2 text-right type-value">
                    <Cell cell={cell} scale={line.scale} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <CardContent className="space-y-1 border-t border-subtle not-first:pt-3">
        <p className="text-xs text-faint">
          Claims · incurred times the development factor for the year's age at its valuation date, times the loss
          trend from the middle of the policy year to {formatDate(d.effective_date)}. A rate is set against the
          year's exposure only where their periods agree within 31 days; nothing is prorated. It shows losses
          developed and trended, never a premium, and no rule or score reads it.
        </p>
        {d.lines.some((l) => l.cells.some((c) => c.missing.length > 0 && !c.missing.includes("no loss run"))) && (
          <p className="text-xs text-faint">
            {plural(
              d.lines.reduce((n, l) => n + l.cells.filter((c) => c.missing.length > 0 && !c.missing.includes("no loss run")).length, 0),
              "year",
            )}{" "}
            say what is missing.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

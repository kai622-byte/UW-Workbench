/** The Loss runs topic: the grid of line by policy year and the panel around the claims table. */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router";

import { ColumnChooser, DataTable, ExportButton, Pager, SavedViews, useDataTable } from "@/components/DataTable";
import { matchingRows } from "@/components/table-export";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { TabNav } from "@/components/ui/tab-nav";
import { Notice } from "@/components/ui/marks";
import { Failed, Loading } from "@/components/ui/states";
import { api, type Claim, type ClaimSort, type LossGridCell, type Losses } from "@/lib/api";
import { formatDate, formatMoney, label, plural } from "@/lib/format";
import { useUrlSearch, useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import type { PanelProps } from "../shared";
import { AddClaimForm, ClaimSourcePanel, CLAIMS_PAGE, claimColumns, NO_CLAIMS, SORTS } from "./claims";
import { DevelopedCard } from "./developed";
import { Amount, ReasonForm } from "./pieces";

// -- the loss grid ---------------------------------------------------------------------------

/** Reported and open: "2 claims, 1 open"; the open count is "unknown" when a status is not stated. */
function claimCounts(count: number, open: number | null): string {
  return `${plural(count, "claim")}, ${open === null ? "open unknown" : `${open} open`}`;
}

/** Every cell has two lines: the incurred amount (or why there is none) over the claims. */
function Stacked({ top, bottom, title, className }: {
  top: ReactNode;
  bottom: string;
  title?: string;
  className?: string;
}) {
  return (
    <span className={cn("tabular-nums", className)} title={title}>
      {top}
      <span className="block type-meta whitespace-nowrap">{bottom}</span>
    </span>
  );
}

/**
 * One cell: "$48,000" over "2 claims, 1 open"; "$0" over "0 claims, 0 open"; "unknown"
 * over the claims when an amount is missing; "no loss run" over the claims listed.
 */
function GridCell({ cell }: { cell: LossGridCell | undefined }) {
  if (!cell) return <span className="text-faint">-</span>;
  if (cell.state === "no_loss_run") {
    return (
      <Stacked
        className="text-muted-foreground"
        top="no loss run"
        bottom={cell.count ? `${plural(cell.count, "claim")} listed` : "claims unknown"}
      />
    );
  }
  if (cell.count === null) {
    return (
      <Stacked
        className="text-faint"
        title="A claim with no date of loss or no line may fall here"
        top="unknown"
        bottom="claims unknown"
      />
    );
  }
  const title =
    cell.state === "unknown"
      ? `Paid ${cell.paid === null ? "unknown" : formatMoney(cell.paid)}, reserved ${
          cell.reserved === null ? "unknown" : formatMoney(cell.reserved)
        }: a claim has no amount`
      : `Paid ${formatMoney(cell.paid)}, reserved ${formatMoney(cell.reserved)}`;
  return (
    <Stacked
      title={title}
      top={<Amount value={cell.incurred} />}
      bottom={claimCounts(cell.count, cell.open)}
    />
  );
}

function LossGridCard({ losses }: { losses: Losses }) {
  const grid = losses.grid;
  if (!grid) {
    return (
      <Notice kind="waiting">
        The effective date is unknown, so the five policy years cannot be set out.
      </Notice>
    );
  }
  return (
    <Card className="overflow-hidden">
      <CardHeader>
        <CardTitle>Loss history by line</CardTitle>
        <p className="type-meta">
          5 policy years before {formatDate(losses.effective_date)} · incurred, claims reported and open · undeveloped, untrended
        </p>
      </CardHeader>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label="Losses by line and policy year">
          <thead>
            <tr>
              <th scope="col" className="border-b border-border bg-muted px-4 py-2 type-label whitespace-nowrap text-left">
                Line
              </th>
              {grid.years.map((year) => (
                <th key={year} scope="col" className="border-b border-border bg-muted px-4 py-2 type-label whitespace-nowrap text-right">
                  {year}
                </th>
              ))}
              <th scope="col" className="border-b border-border bg-muted px-4 py-2 type-label whitespace-nowrap text-right">
                5 years
              </th>
            </tr>
          </thead>
          <tbody>
            {grid.lines.map((line) => (
              <tr key={line} className="border-b border-subtle align-top last:border-b-0">
                <th scope="row" className="px-4 py-2 text-left font-normal text-body">
                  {label(line)}
                </th>
                {grid.years.map((year) => (
                  <td key={year} className="px-4 py-2 text-right type-value">
                    <GridCell cell={grid.cells[line]?.[String(year)]} />
                  </td>
                ))}
                <td className="px-4 py-2 text-right type-value">
                  <GridCell cell={losses.totals[line]} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <CardContent className="space-y-2 border-t border-subtle not-first:pt-3">
        {grid.lines.length === 0 && <p className="text-muted-foreground">No lines requested.</p>}
        <p className="text-xs text-faint">
          A year no loss run covers says "no loss run", and a total with a claim that has no
          amount says "unknown"; neither is counted as zero.
          {losses.excluded > 0 &&
            ` ${losses.excluded} excluded claim${losses.excluded === 1 ? " is" : "s are"} left out.`}
          {losses.unplaced > 0 &&
            ` ${losses.unplaced} claim${losses.unplaced === 1 ? " has" : "s have"} no date of loss or line and ${
              losses.unplaced === 1 ? "is" : "are"
            } in no year.`}
          {losses.outside_years > 0 &&
            ` ${losses.outside_years} claim${losses.outside_years === 1 ? " is" : "s are"} dated outside the five years.`}
        </p>
      </CardContent>
    </Card>
  );
}

// -- the loss runs panel ---------------------------------------------------------------------

export function LossRunsPanel({ submission: s, can, onChanged }: PanelProps) {
  const url = useUrlState();
  const { get, update } = url;
  const queryClient = useQueryClient();
  // The box follows the address (a saved view shows its search), under this topic's keys.
  const { q, text: search, type: onSearch } = useUrlSearch(url);
  const sortAsked = get("sort") as ClaimSort;
  const sort: ClaimSort = SORTS.includes(sortAsked) ? sortAsked : "date_of_loss";
  const order = get("order") === "asc" ? "asc" : "desc";
  const page = Math.max(1, Number(get("page")) || 1);
  const query = { q, sort, order, page, page_size: CLAIMS_PAGE } as const;
  const losses = useQuery({
    queryKey: ["losses", s.id, query],
    queryFn: () => api.losses(s.id, query),
    placeholderData: keepPreviousData,
  });

  // The second view: developed and trended, against the measures chosen.
  const view = get("view") === "developed" ? "developed" : "reported";
  const measures = Object.fromEntries(
    get("against")
      .split(",")
      .filter((part) => part.includes(":"))
      .map((part) => part.split(":", 2) as [string, string]),
  );
  const selected = get("claim");
  const [excluding, setExcluding] = useState<Claim | null>(null);
  const [adding, setAdding] = useState(false);
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["losses", s.id] });
    void queryClient.invalidateQueries({ queryKey: ["findings", s.id] });
    void queryClient.invalidateQueries({ queryKey: ["triage", s.id] });
    void queryClient.invalidateQueries({ queryKey: ["submission", s.id] });
    onChanged();
  };
  const exclude = useMutation({
    mutationFn: (args: { claim: Claim; reason: string }) =>
      api.excludeClaim(s.id, args.claim.id, !args.claim.excluded, args.reason),
    onSuccess: () => {
      setExcluding(null);
      refresh();
    },
  });

  const canExclude = can("exclude_claim");
  const table = useDataTable({
    columns: claimColumns(selected, (id) => update({ claim: id }), canExclude, (claim) => {
      exclude.reset();
      setExcluding(claim);
    }),
    data: losses.data?.claims ?? NO_CLAIMS,
    url,
    defaultSort: "date_of_loss",
  });
  const chosen = losses.data?.claims.find((c) => c.id === selected) ?? null;

  const exportRows = () =>
    matchingRows({
      pageSize: 500,
      page: async (next, page_size) => {
        const found = await api.losses(s.id, { ...query, page: next, page_size });
        return { rows: found.claims, matching: found.matched };
      },
      header: ["Claim", "Line", "Date of loss", "Status", "Paid", "Reserved", "Incurred", "Description",
        "Source", "Excluded", "Reason"], // prettier-ignore
      cells: (c) => [
        c.claim_number ?? "unknown",
        c.line ? label(c.line) : "unknown",
        c.date_of_loss ?? "unknown",
        c.status ?? "unknown",
        c.paid ?? "unknown",
        c.reserved ?? "unknown",
        c.incurred ?? "unknown",
        c.description ?? "",
        c.source.label,
        c.excluded ? "yes" : "no",
        c.excluded_reason ?? "",
      ],
    });

  if (losses.isError) {
    return <Failed what="the loss runs" error={losses.error} />;
  }
  if (!losses.data) {
    return <Loading what="the loss runs" />;
  }
  const data = losses.data;
  // While a new search, sort or page is on its way, the claims before it stay in the table,
  // but their count and pages are not shown as its answer: the pager would also move a page
  // beyond them back to their last.
  const answering = losses.isPlaceholderData;

  return (
    <div className="space-y-4">
      <TabNav
        label="Loss runs view"
        items={[
          { key: "reported", label: "As reported: undeveloped, untrended" },
          { key: "developed", label: "Developed and trended" },
        ]}
        current={view}
        onSelect={(key) => update({ view: key === "reported" ? "" : key })}
      />
      {view === "developed" ? (
        <DevelopedCard
          submissionId={s.id}
          measures={measures}
          onMeasure={(line, measure) =>
            update({ against: Object.entries({ ...measures, [line]: measure }).map(([l, m]) => `${l}:${m}`).join(",") })
          }
        />
      ) : (
        <LossGridCard losses={data} />
      )}

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <Search
            aria-hidden
            className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            aria-label="Search claims"
            placeholder="Search claims"
            className="pl-8"
            value={search}
            onChange={(event) => onSearch(event.target.value)}
          />
        </div>
        {can("add_claim") && !adding && (
          <Button variant="outline" size="sm" onClick={() => setAdding(true)}>
            <Plus aria-hidden />
            Add a claim
          </Button>
        )}
        <Link to={`/submissions/${s.id}/review`} className="link text-xs">
          Correct a value on the review screen
        </Link>
        {answering && <Loading what="the claims" className="text-xs" />}
        <span className="ml-auto inline-flex flex-wrap items-center gap-2">
          <SavedViews screen="loss_runs" url={url} />
          <ColumnChooser table={table} />
          <ExportButton filename={`${s.reference}-claims.csv`} load={exportRows} />
        </span>
      </div>

      {adding && (
        <AddClaimForm
          submission={s}
          onCancel={() => setAdding(false)}
          onDone={() => {
            setAdding(false);
            refresh();
          }}
        />
      )}

      {excluding && (
        <div className="space-y-2">
          <ReasonForm
            label={
              excluding.excluded
                ? `Include claim ${excluding.claim_number ?? ""} again`
                : `Exclude claim ${excluding.claim_number ?? ""} from the loss history`
            }
            confirm={excluding.excluded ? "Include" : "Exclude"}
            pending={exclude.isPending}
            onSubmit={(reason) => exclude.mutate({ claim: excluding, reason })}
            onCancel={() => setExcluding(null)}
          />
          {exclude.error && (
            <Notice kind="failed" role="alert">
              {exclude.error.message}
            </Notice>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-start gap-6">
        <div className="min-w-0 flex-[3_1_420px] space-y-2">
          <DataTable
            table={table}
            label="Claims"
            empty={
              answering
                ? undefined
                : data.total === 0
                  ? "No claims. A loss run with no claims still says which years it covers."
                  : "No claim matches this search."
            }
          />
          {!answering && (
            <>
              <Pager
                page={page}
                pageSize={data.page_size}
                total={data.matched}
                onPage={(next) => update({ page: next === 1 ? "" : String(next) })}
                className="text-muted-foreground"
              />
              <p className="text-xs text-muted-foreground">
                {data.matched === data.total
                  ? `${plural(data.total, "claim")}`
                  : `${data.matched} of ${data.total} claims match`}
                . An excluded claim stays listed and leaves every total. Pick a source to see where
                a claim was read.
              </p>
            </>
          )}
        </div>
        {chosen && (
          <div className="min-w-0 flex-[2_1_300px]">
            <ClaimSourcePanel key={chosen.id} claim={chosen} submissionId={s.id} />
          </div>
        )}
      </div>
    </div>
  );
}
const FIRST_PAGE = { q: "", sort: "date_of_loss", order: "desc", page: 1, page_size: 25 } as const;
LossRunsPanel.queries = (id: string) => [
  { queryKey: ["losses", id, FIRST_PAGE], queryFn: () => api.losses(id, FIRST_PAGE) },
];

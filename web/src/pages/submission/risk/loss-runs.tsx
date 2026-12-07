/** The Loss runs topic: the loss history of each line by policy year, and the claims table. */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { ColumnChooser, DataTable, ExportButton, Pager, SavedViews, useDataTable } from "@/components/DataTable";
import { matchingRows } from "@/components/table-export";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TabNav } from "@/components/ui/tab-nav";
import { Notice } from "@/components/ui/marks";
import { Failed, Loading } from "@/components/ui/states";
import { api, type Claim, type ClaimSort } from "@/lib/api";
import { label, plural } from "@/lib/format";
import { useUrlSearch, useUrlState } from "@/lib/url-state";

import type { PanelProps } from "../shared";
import { AddClaimForm, ClaimSourcePanel, CLAIMS_PAGE, claimColumns, NO_CLAIMS, SORTS } from "./claims";
import { LossHistoryCard, type LossView } from "./loss-history";
import { ReasonForm } from "./pieces";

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

  // Developed and trended unless the address asks for the losses as reported; each line is
  // set against the measure chosen for it.
  const view: LossView = get("view") === "reported" ? "reported" : "developed";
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
          { key: "developed", label: "Developed and trended" },
          { key: "reported", label: "As reported: undeveloped, untrended" },
        ]}
        current={view}
        onSelect={(key) => update({ view: key === "developed" ? "" : key })}
      />
      <LossHistoryCard
        submissionId={s.id}
        losses={data}
        view={view}
        measures={measures}
        onMeasure={(line, measure) =>
          update({ against: Object.entries({ ...measures, [line]: measure }).map(([l, m]) => `${l}:${m}`).join(",") })
        }
      />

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
  { queryKey: ["developed", id, {}], queryFn: () => api.developed(id, {}) },
];

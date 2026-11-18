/**
 * Risk analysis in the submission file (`m2d-risk`, docs/screens.md sections 3 and 5):
 * the Loss runs topic (the grid of line by policy year, the claims table beside the
 * loss run each claim was read from), the Findings topic (what the rules found, notes,
 * what is missing, documents that have not arrived, waiting on the broker), and the
 * Workplace safety topic. Every figure and every word about a rule comes from the API;
 * every action is the API's to allow.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  Pager,
  SavedViews,
  useDataTable,
} from "@/components/DataTable";
import { DocumentView } from "@/components/DocumentView";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { FeedbackControl } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Marked, Notice, NoticeList, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type Claim,
  type ClaimInput,
  type ClaimSort,
  type FindingWithFeedback,
  type FiredRule,
  type LossGridCell,
  type Losses,
  type SubmissionDetail,
  type WorkplaceSafety,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, formatMoney, label } from "@/lib/format";
import { TIER_MARK } from "@/lib/status";
import { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import type { OverviewCard, PanelProps, Topic } from "./shared";

// -- small pieces ----------------------------------------------------------------------------

/** An amount, or "unknown" when the loss run did not give it: never zero. */
function Amount({ value }: { value: string | null }) {
  return value === null ? <span className="text-faint">unknown</span> : <>{formatMoney(value)}</>;
}

/** A fixed value in words, or "unknown" when it was not given. */
function Known({ value }: { value: string | null }) {
  return value === null ? <span className="text-faint">unknown</span> : <>{label(value)}</>;
}

/** A decision that needs a reason: a field and a button. */
function ReasonForm({
  label: what,
  confirm,
  placeholder = "Why, for the log",
  pending,
  onSubmit,
  onCancel,
}: {
  label: string;
  confirm: string;
  placeholder?: string;
  pending: boolean;
  onSubmit: (reason: string) => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    if (reason.trim()) onSubmit(reason.trim());
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2 animate-enter" aria-label={what}>
      <label className="block min-w-64 flex-1 text-xs">
        <span className="mb-1 block text-faint">{what} (required)</span>
        <Input
          autoFocus
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder={placeholder}
          maxLength={500}
        />
      </label>
      <Button type="submit" variant="outline" disabled={!reason.trim() || pending}>
        {confirm}
      </Button>
      <Button type="button" variant="ghost" onClick={onCancel}>
        Cancel
      </Button>
      {pending && <Working>Saving</Working>}
    </form>
  );
}

/** Long text cut short, with a way to read the whole. */
function Clipped({ text, length = 30 }: { text: string | null; length?: number }) {
  const [open, setOpen] = useState(false);
  if (!text) return <span className="text-faint">unknown</span>;
  if (text.length <= length) return <span className="block min-w-32">{text}</span>;
  return (
    <span className="block min-w-32">
      {open ? text : `${text.slice(0, length).trimEnd()}…`}{" "}
      <button type="button" className="link text-xs" onClick={() => setOpen(!open)}>
        {open ? "less" : "more"}
      </button>
    </span>
  );
}

// -- the loss grid ---------------------------------------------------------------------------

/** One cell: "0", "2 · $48,000", "1 · unknown", or "no loss run" with any claims listed
 * shown as "at least" their incurred. */
function GridCell({ cell }: { cell: LossGridCell | undefined }) {
  if (!cell) return <span className="text-faint">-</span>;
  if (cell.state === "no_loss_run") {
    return (
      <span className="text-muted-foreground">
        no loss run
        {cell.count ? (
          <span className="block text-xs text-faint">
            {cell.count} claim{cell.count === 1 ? "" : "s"} listed
            {cell.incurred === null ? (
              " · incurred unknown"
            ) : (
              <>
                {" · at least "}
                <Amount value={cell.incurred} />
              </>
            )}
          </span>
        ) : null}
      </span>
    );
  }
  if (cell.count === null) {
    return (
      <span className="text-faint" title="A claim with no date of loss or no line may fall here">
        unknown
      </span>
    );
  }
  if (cell.count === 0) return <span className="tabular-nums">0</span>;
  const title =
    cell.state === "unknown"
      ? `Paid ${cell.paid === null ? "unknown" : formatMoney(cell.paid)}, reserved ${
          cell.reserved === null ? "unknown" : formatMoney(cell.reserved)
        }: a claim has no amount`
      : `Paid ${formatMoney(cell.paid)}, reserved ${formatMoney(cell.reserved)}`;
  return (
    <span className="tabular-nums" title={title}>
      {cell.count} · <Amount value={cell.incurred} />
    </span>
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
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
        <CardTitle>Loss history by line</CardTitle>
        <p className="text-muted-foreground">
          5 policy years before {formatDate(losses.effective_date)} · claims and incurred · undeveloped, untrended
        </p>
      </CardHeader>
      <CardContent className="space-y-2">
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-label="Losses by line and policy year">
            <thead>
              <tr className="text-left text-xs text-faint">
                <th scope="col" className="py-1 pr-4">
                  Line
                </th>
                {grid.years.map((year) => (
                  <th key={year} scope="col" className="py-1 pr-4">
                    {year}
                  </th>
                ))}
                <th scope="col" className="py-1 pr-4">
                  5 years
                </th>
              </tr>
            </thead>
            <tbody>
              {grid.lines.map((line) => (
                <tr key={line} className="border-t align-top">
                  <th scope="row" className="py-1.5 pr-4 text-left">
                    {label(line)}
                  </th>
                  {grid.years.map((year) => (
                    <td key={year} className="py-1.5 pr-4">
                      <GridCell cell={grid.cells[line]?.[String(year)]} />
                    </td>
                  ))}
                  <td className="py-1.5 pr-4">
                    <GridCell cell={losses.totals[line]} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {grid.lines.length === 0 && <p className="text-muted-foreground">No lines requested.</p>}
        <p className="text-xs text-faint">
          A year no loss run covers says "no loss run", and a total with a claim that has no
          amount says "unknown"; neither is counted as zero. Claims listed in a year no loss
          run covers are shown as "at least": that year may hold claims not listed.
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

// -- the claims table ------------------------------------------------------------------------

const claimHelper = columnHelper<Claim>();

function claimColumns(selected: string, onSelect: (id: string) => void, canExclude: boolean,
  onExclude: (claim: Claim) => void) {
  return claimHelper.columns([
    claimHelper.accessor("claim_number", {
      header: "Claim",
      enableHiding: false,
      cell: ({ row }) => {
        const c = row.original;
        return (
          <span className="block min-w-28 space-y-0.5">
            <span className={cn("block whitespace-nowrap", c.excluded && "text-muted-foreground line-through")}>
              {c.claim_number ?? <span className="text-faint">unknown</span>}
            </span>
            {c.excluded ? (
              <span className="block max-w-52 text-xs text-muted-foreground">
                Excluded: {c.excluded_reason}
                {c.excluded_by ? ` (${c.excluded_by})` : ""}
              </span>
            ) : (
              c.proposed.length > 0 && (
                // Routine: every value read from a loss run starts proposed. Plain words, so
                // the ochre stays for what needs a person (Step 3b).
                <span className="block text-xs whitespace-nowrap text-faint">{c.proposed.length} unconfirmed</span>
              )
            )}
            {canExclude && (
              <Button variant="link" size="sm" className="block h-auto px-0 text-xs" onClick={() => onExclude(c)}>
                {c.excluded ? "Include" : "Exclude"}
              </Button>
            )}
          </span>
        );
      },
    }),
    claimHelper.accessor("line", { header: "Line", cell: ({ getValue }) => <Known value={getValue()} /> }),
    claimHelper.accessor("date_of_loss", {
      header: "Loss date",
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap tabular-nums">
          {getValue() === null ? <span className="text-faint">unknown</span> : formatDate(getValue())}
        </span>
      ),
    }),
    claimHelper.accessor("status", { header: "Status", cell: ({ getValue }) => <Known value={getValue()} /> }),
    claimHelper.accessor("paid", {
      header: "Paid",
      cell: ({ getValue }) => <span className="whitespace-nowrap tabular-nums"><Amount value={getValue()} /></span>,
    }),
    claimHelper.accessor("reserved", {
      header: "Reserved",
      cell: ({ getValue }) => <span className="whitespace-nowrap tabular-nums"><Amount value={getValue()} /></span>,
    }),
    claimHelper.accessor("incurred", {
      header: "Incurred",
      cell: ({ getValue }) => <span className="whitespace-nowrap tabular-nums"><Amount value={getValue()} /></span>,
    }),
    claimHelper.accessor("description", {
      header: "Description",
      cell: ({ getValue }) => <Clipped text={getValue()} />,
    }),
    claimHelper.accessor((c) => c.source.label, {
      id: "source",
      header: "Source",
      cell: ({ row }) => {
        const c = row.original;
        const current = selected === c.id;
        return (
          <button
            type="button"
            aria-pressed={current}
            onClick={() => onSelect(current ? "" : c.id)}
            className={cn("link text-left", current && "rounded-sm bg-accent px-1")}
            title="Show where this claim came from"
          >
            {c.source.label}
          </button>
        );
      },
    }),
  ]);
}

const NO_CLAIMS: Claim[] = [];
const CLAIMS_PAGE = 25;
const SORTS: ClaimSort[] = [
  "claim_number", "line", "date_of_loss", "status", "paid", "reserved", "incurred", "source",
  "description",
]; // prettier-ignore

/** The place a claim was read from, beside the table. */
function ClaimSourcePanel({ claim, submissionId }: { claim: Claim; submissionId: string }) {
  const documents = useQuery({
    queryKey: ["documents", submissionId],
    queryFn: () => api.documents(submissionId),
    enabled: claim.source.kind === "document",
  });
  const source = claim.source;
  const document = documents.data?.find((d) => d.id === source.document_id);
  const place = useRef<HTMLElement>(null);
  // Beside the table on a wide screen, below it otherwise: bring it into view.
  useEffect(() => {
    void place.current?.scrollIntoView({ block: "nearest" });
  }, []);
  return (
    <aside
      ref={place}
      aria-label="Where the claim came from"
      className={cn("flex flex-col rounded-lg border bg-card animate-enter", source.kind === "document" && "min-h-80")}
    >
      <div className="border-b px-3 py-2">
        <p>
          Claim {claim.claim_number ?? "(no number)"}{" "}
          <span className="text-muted-foreground">· {source.label}</span>
        </p>
        {source.quote && (
          <p className="text-xs text-faint">
            Read as "{source.quote}"{source.page ? ` on page ${source.page}` : ""}
            {source.cell ? ` in ${source.cell}` : ""}
          </p>
        )}
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        {source.kind === "document" ? (
          document ? (
            <DocumentView
              document={document}
              place={{ page: source.page, quote: source.quote, cell: source.cell }}
              anchors={source.anchors}
            />
          ) : documents.isError ? (
            <Notice kind="failed" role="alert" className="p-4">
              {documents.error.message}
            </Notice>
          ) : (
            <p className="p-4 text-muted-foreground">
              <Working>Loading the loss run…</Working>
            </p>
          )
        ) : (
          <p className="p-4 text-muted-foreground">
            {source.kind === "person"
              ? `${source.label}: there is no document behind it.`
              : source.kind === "provider"
                ? `${source.label}: not read from a loss run, so there is no page to show.`
                : `${source.label}: there is no page to show.`}
          </p>
        )}
      </div>
    </aside>
  );
}

function AddClaimForm({
  submission: s,
  onDone,
  onCancel,
}: {
  submission: SubmissionDetail;
  onDone: (losses: Losses) => void;
  onCancel: () => void;
}) {
  const [claim, setClaim] = useState<ClaimInput>({ claim_number: "", line: s.lines[0] ?? null });
  const add = useMutation({ mutationFn: () => api.addClaim(s.id, clean(claim)), onSuccess: onDone });
  const set = (key: keyof ClaimInput) => (event: { target: { value: string } }) =>
    setClaim({ ...claim, [key]: event.target.value });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (claim.claim_number.trim()) add.mutate();
  }
  const field = "block text-xs";
  const caption = "mb-1 block text-faint";
  return (
    <form onSubmit={submit} aria-label="Add a claim" className="space-y-3 rounded-lg border bg-card p-3 animate-enter">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className={field}>
          <span className={caption}>Claim number (required)</span>
          <Input value={claim.claim_number} onChange={set("claim_number")} autoFocus maxLength={60} />
        </label>
        <label className={field}>
          <span className={caption}>Line</span>
          <NativeSelect value={claim.line ?? ""} onChange={set("line")}>
            <option value="">Not stated</option>
            {["general_liability", "commercial_auto", "workers_compensation", "excess", "property"].map(
              (line) => (
                <option key={line} value={line}>
                  {label(line)}
                </option>
              ),
            )}
          </NativeSelect>
        </label>
        <label className={field}>
          <span className={caption}>Date of loss</span>
          <Input type="date" value={claim.date_of_loss ?? ""} onChange={set("date_of_loss")} />
        </label>
        <label className={field}>
          <span className={caption}>Status</span>
          <NativeSelect value={claim.status ?? ""} onChange={set("status")}>
            <option value="">Not stated</option>
            {["open", "closed", "reopened"].map((status) => (
              <option key={status} value={status}>
                {label(status)}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className={field}>
          <span className={caption}>Paid (empty if not known)</span>
          <Input inputMode="decimal" value={claim.paid ?? ""} onChange={set("paid")} />
        </label>
        <label className={field}>
          <span className={caption}>Reserved (empty if not known)</span>
          <Input inputMode="decimal" value={claim.reserved ?? ""} onChange={set("reserved")} />
        </label>
        <label className={cn(field, "sm:col-span-2")}>
          <span className={caption}>Description</span>
          <Input value={claim.description ?? ""} onChange={set("description")} maxLength={500} />
        </label>
      </div>
      <p className="text-xs text-faint">
        An amount left empty is unknown, not zero. The claim is recorded as given by you.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" variant="outline" disabled={!claim.claim_number.trim() || add.isPending}>
          Add the claim
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        {add.isPending && <Working>Saving</Working>}
      </div>
      {add.error && (
        <Notice kind="failed" role="alert">
          {add.error.message}
        </Notice>
      )}
    </form>
  );
}

function clean(claim: ClaimInput): ClaimInput {
  const kept = Object.entries(claim).filter(([, v]) => v !== null && v !== undefined && String(v).trim() !== "");
  return Object.fromEntries(kept.map(([k, v]) => [k, String(v).trim()])) as unknown as ClaimInput;
}

function LossRunsPanel({ submission: s, can, onChanged }: PanelProps) {
  const url = useUrlState();
  const { get, update } = url;
  const queryClient = useQueryClient();
  const q = get("q");
  const sortAsked = get("sort") as ClaimSort;
  const sort: ClaimSort = SORTS.includes(sortAsked) ? sortAsked : "date_of_loss";
  const order = get("order") === "asc" ? "asc" : "desc";
  const page = Math.max(1, Number(get("page")) || 1);
  const query = { q, sort, order, page, page_size: CLAIMS_PAGE } as const;
  const losses = useQuery({
    queryKey: ["losses", s.id, query],
    queryFn: () => api.losses(s.id, query),
  });

  const [search, setSearch] = useState(q);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  function onSearch(value: string) {
    setSearch(value);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => update({ q: value.trim(), page: "" }), 250);
  }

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

  async function exportRows(): Promise<string[][]> {
    // Every claim that matches, page by page.
    const claims: Claim[] = [];
    for (let next = 1; ; next++) {
      const found = await api.losses(s.id, { ...query, page: next, page_size: 500 });
      claims.push(...found.claims);
      if (claims.length >= found.matched || found.claims.length === 0) break;
    }
    return [
      ["Claim", "Line", "Date of loss", "Status", "Paid", "Reserved", "Incurred", "Description",
        "Source", "Excluded", "Reason"], // prettier-ignore
      ...claims.map((c) => [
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
      ]),
    ];
  }

  if (losses.isError) {
    return (
      <Notice kind="failed" role="alert">
        Could not load the loss runs: {losses.error.message}
      </Notice>
    );
  }
  if (!losses.data) {
    return (
      <p className="text-muted-foreground">
        <Working>Loading the loss runs…</Working>
      </p>
    );
  }
  const data = losses.data;

  return (
    <div className="space-y-4">
      <LossGridCard losses={data} />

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

      <div className={cn("grid gap-4", chosen && "2xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]")}>
        <div className="min-w-0 space-y-2">
          <DataTable
            table={table}
            label="Claims"
            empty={
              data.total === 0
                ? "No claims. A loss run with no claims still says which years it covers."
                : "No claim matches this search."
            }
          />
          <Pager
            page={page}
            pageSize={data.page_size}
            total={data.matched}
            onPage={(next) => update({ page: next === 1 ? "" : String(next) })}
          />
          <p className="text-xs text-faint">
            {data.matched === data.total
              ? `${data.total} claim${data.total === 1 ? "" : "s"}`
              : `${data.matched} of ${data.total} claims match`}
            . An excluded claim stays listed and leaves every total. Pick a source to see where a
            claim was read.
          </p>
        </div>
        {chosen && <ClaimSourcePanel key={chosen.id} claim={chosen} submissionId={s.id} />}
      </div>
    </div>
  );
}
const FIRST_PAGE = { q: "", sort: "date_of_loss", order: "desc", page: 1, page_size: 25 } as const;
LossRunsPanel.queries = (id: string) => [
  { queryKey: ["losses", id, FIRST_PAGE], queryFn: () => api.losses(id, FIRST_PAGE) },
];

// -- findings --------------------------------------------------------------------------------

function RuleItem({ rule }: { rule: FiredRule }) {
  return (
    <li className="space-y-0.5 border-t py-2 first:border-t-0">
      <p className="flex flex-wrap items-baseline gap-x-2">
        <Marked kind={TIER_MARK[rule.tier] ?? null}>{rule.word}</Marked>
        <span>{rule.name}</span>
        {rule.lines.length > 0 && <span className="text-xs text-faint">{rule.lines.join(", ")}</span>}
      </p>
      {rule.message && <p className="text-muted-foreground">{rule.message}</p>}
      {rule.wording && <p className="text-xs text-faint">{rule.wording}</p>}
      {rule.passage && (
        <p className="text-xs text-faint">
          {/* A rules file names a cell and has no text of its own: the text is the cell's
              name, so it is said once. */}
          {rule.passage.locator && rule.passage.locator !== rule.passage.text
            ? `${rule.passage.locator}: “${rule.passage.text}”`
            : `Passage ${rule.passage.locator ?? `“${rule.passage.text}”`}`}
        </p>
      )}
    </li>
  );
}

function WaitingControl({ submission: s, can, onChanged }: PanelProps) {
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const done = (updated: SubmissionDetail) => {
    setOpen(false);
    void queryClient.invalidateQueries({ queryKey: ["findings", s.id] });
    onChanged(updated);
  };
  const wait = useMutation({ mutationFn: (reason: string) => api.markWaiting(s.id, reason), onSuccess: done });
  const replied = useMutation({ mutationFn: () => api.markReplied(s.id), onSuccess: done });
  const error = wait.error ?? replied.error;
  if (s.waiting_on_broker_since) {
    return (
      <div className="space-y-2">
        <p className="flex flex-wrap items-center gap-3">
          <Marked kind="waiting">
            Asked the broker on {formatDate(s.waiting_on_broker_since)}
            {s.waiting_reason ? `: ${s.waiting_reason}` : ""}
          </Marked>
          {can("mark_replied") && (
            <Button variant="outline" size="sm" onClick={() => replied.mutate()} disabled={replied.isPending}>
              Mark replied
            </Button>
          )}
        </p>
        <p className="text-xs text-faint">A follow-up email from the broker also clears this.</p>
        {error && (
          <Notice kind="failed" role="alert">
            {error.message}
          </Notice>
        )}
      </div>
    );
  }
  if (!can("mark_waiting")) return null;
  return (
    <div className="space-y-2">
      {open ? (
        <ReasonForm
          label="What was asked of the broker"
          confirm="Mark as waiting"
          placeholder="For example: loss runs for 2026"
          pending={wait.isPending}
          onSubmit={(reason) => wait.mutate(reason)}
          onCancel={() => setOpen(false)}
        />
      ) : (
        <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
          Mark as waiting on the broker
        </Button>
      )}
      <p className="text-xs text-faint">
        Ask the broker in your own mail; the workbench sends nothing.
      </p>
      {error && (
        <Notice kind="failed" role="alert">
          {error.message}
        </Notice>
      )}
    </div>
  );
}

function FindingsPanel(props: PanelProps) {
  const s = props.submission;
  const findings = useQuery({ queryKey: ["findings", s.id], queryFn: () => loadFindings(s.id) });
  if (findings.isError) {
    return (
      <Notice kind="failed" role="alert">
        Could not load the findings: {findings.error.message}
      </Notice>
    );
  }
  if (!findings.data) {
    return (
      <p className="text-muted-foreground">
        <Working>Loading the findings…</Working>
      </p>
    );
  }
  const f = findings.data;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle>Waiting on the broker</CardTitle>
        </CardHeader>
        <CardContent>
          <WaitingControl {...props} />
          {!props.can("mark_waiting") && !s.waiting_on_broker_since && (
            <p className="text-muted-foreground">Not waiting on the broker.</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
          <CardTitle>What the appetite rules found</CardTitle>
          {f.appetite_version !== null && (
            <span className="text-xs text-faint">Appetite guide version {f.appetite_version}</span>
          )}
        </CardHeader>
        <CardContent>
          {!f.triaged ? (
            <p className="text-muted-foreground">Not triaged yet: no rule has been run.</p>
          ) : f.rules.length === 0 ? (
            <p className="text-muted-foreground">No appetite rule fired.</p>
          ) : (
            <ul>
              {f.rules.map((rule) => (
                <RuleItem key={rule.rule_id} rule={rule} />
              ))}
            </ul>
          )}
          {f.unevaluated.length > 0 && (
            <div className="mt-3 space-y-1">
              <p className="text-xs text-faint">Could not be evaluated</p>
              <NoticeList
                items={f.unevaluated.map((u) => ({
                  kind: "waiting" as const,
                  text: (
                    <>
                      {u.name} <span className="text-muted-foreground">({u.word})</span>: missing{" "}
                      {u.missing_labels.join(", ").toLowerCase()}
                    </>
                  ),
                }))}
              />
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Notes and class commentary</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {f.notes.length === 0 && f.comments.length === 0 && (
            <p className="text-muted-foreground">No notes or class commentary for this submission.</p>
          )}
          {f.notes.length > 0 && (
            <div className="space-y-1">
              <p className="text-xs text-faint">The appetite guide's notes: these need a person</p>
              <NoticeList
                items={f.notes.map((n) => ({
                  kind: "waiting" as const,
                  text: (
                    <>
                      {n.text}
                      {n.passage?.locator && <span className="text-xs text-faint"> · {n.passage.locator}</span>}
                    </>
                  ),
                }))}
              />
            </div>
          )}
          {f.comments.length > 0 && (
            <div>
              <p className="text-xs text-faint">Class commentary and notes on lines, for reading</p>
              <ul>
                {f.comments.map((rule) => (
                  <RuleItem key={rule.rule_id} rule={rule} />
                ))}
              </ul>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>What is missing</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {f.missing.length === 0 ? (
            <Marked kind="done" className="text-muted-foreground">
              Nothing the rules or the loss history need is missing.
            </Marked>
          ) : (
            <NoticeList items={f.missing.map((m) => ({ kind: "waiting" as const, text: m.label }))} />
          )}
          {f.proposed_total > 0 && (
            <p className="text-xs text-muted-foreground">
              {f.proposed_total} value{f.proposed_total === 1 ? " is" : "s are"} proposed and not yet
              confirmed.{" "}
              <Link to={`/submissions/${s.id}/review`} className="link">
                Review them
              </Link>
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Documents not received</CardTitle>
        </CardHeader>
        <CardContent>
          {f.documents.length === 0 ? (
            <Marked kind="done" className="text-muted-foreground">
              Every document a submission normally carries for its lines has arrived.
            </Marked>
          ) : (
            <NoticeList items={f.documents.map((d) => ({ kind: "waiting" as const, text: d.label }))} />
          )}
          <p className="mt-2 text-xs text-faint">
            Expected: an application, loss runs for each line, and for property a statement of
            values.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
FindingsPanel.queries = (id: string) => [
  { queryKey: ["findings", id], queryFn: () => loadFindings(id) },
];

// -- workplace safety ------------------------------------------------------------------------

function FindingItem({
  submissionId,
  finding,
  canHide,
  canGiveFeedback,
  onChanged,
}: {
  submissionId: string;
  finding: FindingWithFeedback;
  canHide: boolean;
  canGiveFeedback: boolean;
  onChanged: (next: WorkplaceSafety) => void;
}) {
  const [open, setOpen] = useState(false);
  const hide = useMutation({
    mutationFn: (reason: string) => api.hideFinding(submissionId, finding.id, !finding.hidden, reason),
    onSuccess: (next) => {
      setOpen(false);
      onChanged(next);
    },
  });
  const details = finding.details as { city?: string | null; state?: string | null };
  return (
    <li className={cn("space-y-1 border-t py-3 first:border-t-0", finding.hidden && "text-muted-foreground")}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="tabular-nums text-muted-foreground">{formatDate(finding.occurred_on)}</span>
        <span>{finding.summary}</span>
        {finding.hidden && <Tag>Hidden</Tag>}
      </div>
      <p className="text-xs text-faint">
        {finding.source_reference ?? "No reference"} · matched to {finding.matched_name ?? "no name"}
        {details.city ? `, ${details.city}` : ""}
        {details.state ? ` ${details.state}` : ""}
      </p>
      {!finding.matched_is_insured && !finding.hidden && (
        <Marked kind="waiting" className="text-xs text-muted-foreground">
          Matched to a similar name: check it is this insured
        </Marked>
      )}
      {finding.hidden && (
        <p className="text-xs">
          Hidden{finding.hidden_by ? ` by ${finding.hidden_by}` : ""}: {finding.hidden_reason}
        </p>
      )}
      <div className="flex flex-wrap items-start gap-3">
        {canGiveFeedback && (
          <FeedbackControl subjectType="finding" subjectId={finding.id} given={finding.my_feedback} />
        )}
        {canHide && !open && (
          <Button variant="ghost" size="sm" onClick={() => setOpen(true)}>
            {finding.hidden ? "Show again" : "Hide: not this insured"}
          </Button>
        )}
      </div>
      {open && (
        <ReasonForm
          label={finding.hidden ? "Why show it again" : "Why hide this finding"}
          confirm={finding.hidden ? "Show" : "Hide"}
          pending={hide.isPending}
          onSubmit={(reason) => hide.mutate(reason)}
          onCancel={() => setOpen(false)}
        />
      )}
      {hide.error && (
        <Notice kind="failed" role="alert">
          {hide.error.message}
        </Notice>
      )}
    </li>
  );
}

function WorkplaceSafetyPanel({ submission: s, can }: PanelProps) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const safety = useQuery({
    queryKey: ["workplace-safety", s.id],
    queryFn: () => loadWorkplaceSafety(s.id),
  });
  const set = (next: WorkplaceSafety) => {
    known.set(`safety:${s.id}`, next.result !== null);
    queryClient.setQueryData(["workplace-safety", s.id], next);
    void queryClient.invalidateQueries({ queryKey: ["activity", s.id] });
  };
  const fetch = useMutation({ mutationFn: () => api.requestWorkplaceSafety(s.id), onSuccess: set });
  if (safety.isError) {
    return (
      <Notice kind="failed" role="alert">
        Could not load workplace safety: {safety.error.message}
      </Notice>
    );
  }
  if (!safety.data) {
    return (
      <p className="text-muted-foreground">
        <Working>Loading workplace safety…</Working>
      </p>
    );
  }
  const data = safety.data;
  const result = data.result;
  const shown = data.findings.filter((f) => !f.hidden);
  const hidden = data.findings.length - shown.length;
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
        <div className="space-y-1">
          <CardTitle>Workplace safety inspections</CardTitle>
          <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            {data.synthetic && <Tag>Synthetic</Tag>}
            {result ? (
              <span>
                Fetched {formatDateTime(result.requested_at)}
                {data.requested_by ? ` by ${data.requested_by}` : ""} from {result.connector}
                {data.fetches > 1 ? ` · asked ${data.fetches} times` : ""}
              </span>
            ) : (
              <span>Not looked up yet</span>
            )}
          </p>
        </div>
        {can("request_outside_data") && (
          <span className="inline-flex items-center gap-2">
            {fetch.isPending && <Working>Asking</Working>}
            <Button variant="outline" size="sm" onClick={() => fetch.mutate()} disabled={fetch.isPending}>
              {result ? "Refresh" : "Look up"}
            </Button>
          </span>
        )}
      </CardHeader>
      <CardContent className="space-y-3">
        {fetch.error && (
          <Notice kind="failed" role="alert">
            {fetch.error.message}
          </Notice>
        )}
        {data.synthetic && (
          <p className="text-xs text-faint">
            Synthetic: a stand-in for an outside register, answering from the invented world.
          </p>
        )}
        {!result ? (
          <p className="text-muted-foreground">Nothing has been fetched for this insured.</p>
        ) : result.status === "no_match" ? (
          <p className="text-muted-foreground">
            The register found no business matching {s.insured.legal_name}.
          </p>
        ) : result.status === "failed" ? (
          <Notice kind="failed">The source did not answer. Try again later.</Notice>
        ) : data.findings.length === 0 ? (
          <p className="text-muted-foreground">
            The register knows {s.insured.legal_name} and lists no inspection.
          </p>
        ) : (
          <>
            <p className="text-muted-foreground">
              {shown.length} inspection{shown.length === 1 ? "" : "s"}
              {hidden > 0 ? `, and ${hidden} hidden as not this insured` : ""}.
            </p>
            <ul>
              {data.findings.map((finding) => (
                <FindingItem
                  key={finding.id}
                  submissionId={s.id}
                  finding={finding}
                  canHide={can("hide_finding")}
                  canGiveFeedback={user?.permissions.includes("feedback:give") ?? false}
                  onChanged={set}
                />
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  );
}
WorkplaceSafetyPanel.queries = (id: string) => [
  { queryKey: ["workplace-safety", id], queryFn: () => loadWorkplaceSafety(id) },
];

// -- the overview card while waiting ---------------------------------------------------------

function WaitingCard(props: PanelProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Waiting on the broker</CardTitle>
      </CardHeader>
      <CardContent>
        <WaitingControl {...props} />
      </CardContent>
    </Card>
  );
}

export const WAITING_CARD: OverviewCard = {
  key: "waiting",
  card: WaitingCard,
  shows: (s) => s.waiting_on_broker_since !== null,
};

// -- the topics ------------------------------------------------------------------------------

/**
 * What the topics' own answers said, by submission, for the topic list: whether
 * workplace safety has been fetched, and what the Findings topic asks a person to look
 * at. Filled as the page loads each topic's data (`queries` below).
 */
const known = new Map<string, boolean | number>();

async function loadFindings(id: string) {
  const found = await api.findings(id);
  known.set(`findings:${id}`, found.needs_attention);
  return found;
}

async function loadWorkplaceSafety(id: string) {
  const found = await api.workplaceSafety(id);
  known.set(`safety:${id}`, found.result !== null);
  return found;
}

/** Whether the API offers this action on the submission now, to anyone. */
const offered = (s: SubmissionDetail, name: string) => s.allowed_actions.some((a) => a.name === name);

export const RISK_TOPICS: Topic[] = [
  {
    key: "loss_runs",
    label: "Loss runs",
    content: LossRunsPanel,
    // A loss run with no claims still says which years are covered.
    hasData: (s) => s.losses.length > 0 || s.loss_periods.length > 0 || offered(s, "add_claim"),
  },
  {
    key: "findings",
    label: "Findings",
    content: FindingsPanel,
    attention: (s) => {
      if (s.waiting_on_broker_since) {
        return `Waiting on the broker${s.waiting_reason ? `: ${s.waiting_reason}` : ""}`;
      }
      const count = known.get(`findings:${s.id}`);
      return typeof count === "number" && count > 0
        ? `${count} thing${count === 1 ? "" : "s"} for a person to look at`
        : null;
    },
  },
  {
    key: "workplace_safety",
    label: "Workplace safety",
    content: WorkplaceSafetyPanel,
    // Greyed until something has been fetched, unless it can be looked up now.
    hasData: (s) => offered(s, "request_outside_data") || known.get(`safety:${s.id}`) === true,
  },
];

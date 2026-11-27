import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, SlidersHorizontal, X } from "lucide-react";
import { useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  NONE_HIDDEN,
  Pager,
  SavedViews,
  useDataTable,
  type StatedKey,
} from "@/components/DataTable";
import { StageBadge } from "@/components/StageBadge";
import { matchingRows } from "@/components/table-export";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { isFilledTier, LineTierMark, Marked, Notice, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { TabNav } from "@/components/ui/tab-nav";
import { api, type QueueQuery, type QueueTab, type SubmissionListItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDuration, label, lineCode, plural } from "@/lib/format";
import { useUrlSearch, useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { cutWords } from "./portfolio/cuts";
import { EARLIER, linesExportText, scoreExportText } from "./queue-score";
import { NotReadYet, ReasonLists, ScoreWords, STATE_WORDS, TIER_WORDS, TierWords } from "./submission/triage";

/** Filters a portfolio count brings with it; shown in words, cleared
 * with the others. */
const PORTFOLIO_KEYS = [
  "effective_from", "effective_to", "producer", "segment", "state", "triaged", "open",
  "outcome", "reached", "stage", "and_line", "and_state", "lacking", "cut",
] as const; // prettier-ignore

function portfolioWords(key: (typeof PORTFOLIO_KEYS)[number], value: string): string {
  switch (key) {
    case "effective_from":
      return `Effective from ${formatDate(value)}`;
    case "effective_to":
      return `Effective to ${formatDate(value)}`;
    case "producer":
      return "One producer";
    case "segment":
      return `Segment: ${value}`;
    case "state":
      return value === "unknown" ? "Governing state unknown" : `Governing state ${value}`;
    case "triaged":
      return value === "false" ? "Not yet triaged" : "Triaged";
    case "open":
      return "Open";
    case "outcome":
      return `With ${/^[aeiou]/i.test(value) ? "an" : "a"} ${label(value).toLowerCase()} outcome`;
    case "reached":
      return `Reached ${label(value).toLowerCase()}`;
    case "stage":
      return `Stage: ${label(value).toLowerCase()}`;
    case "and_line":
      return `Also requests ${label(value).toLowerCase()}`;
    case "and_state":
      return value === "unknown" ? "Governing state unknown" : `Also written in ${value}`;
    case "lacking":
      return `Lacking ${label(value).toLowerCase()}`;
    case "cut":
      return cutWords(value);
  }
}

const helper = columnHelper<SubmissionListItem>();
const NO_ROWS: SubmissionListItem[] = [];
const PAGE_SIZE = 50;
/** An underwriter's home: what is ready to be worked. When it is empty, the queue opens
 * on the first tab, in this order, that has something in it. */
const DEFAULT_TAB: QueueTab = "to_work";
/** Tabs whose rows wait on a person (the file marks them the same way). */
const WAITING_TABS: QueueTab[] = ["arriving", "waiting"];
const OPENING_ORDER: QueueTab[] = [
  "to_work", "in_review", "arriving", "waiting", "ready_for_rating", "bound", "closed",
]; // prettier-ignore

function EarlierStructure() {
  return <span className="ml-1.5 whitespace-nowrap text-xs text-muted-foreground">{EARLIER}</span>;
}

/**
 * The score, or the state in its place, with "not read yet" beside a score no reading of
 * the documents stands behind; hovering or focusing it shows its reasons, every line's for
 * a suggested decline. The panel is drawn over the page (a portal), since the table scrolls.
 */
function ScoreCell({ row }: { row: SubmissionListItem }) {
  const anchor = useRef<HTMLSpanElement>(null);
  const [at, setAt] = useState<{ top: number; left: number } | null>(null);
  if (row.score_state === null) return <span className="text-faint">Not scored</span>;
  const show = () => {
    const box = anchor.current?.getBoundingClientRect();
    if (box) setAt({ top: box.bottom + 6, left: Math.min(box.left, window.innerWidth - 400) });
  };
  const hasReasons = row.reasons.length > 0;
  return (
    <>
      <span
        ref={anchor}
        tabIndex={hasReasons ? 0 : undefined}
        aria-describedby={hasReasons ? `reasons-${row.id}` : undefined}
        onMouseEnter={hasReasons ? show : undefined}
        onMouseLeave={() => setAt(null)}
        onFocus={hasReasons ? show : undefined}
        onBlur={() => setAt(null)}
        className="cursor-default rounded-sm"
      >
        {/* Short words in the column; the reasons panel, or the hover, gives the full ones. */}
        <ScoreWords state={row.score_state} value={row.score} figure="type-value" short hint={!hasReasons} />
      </span>
      {row.score_state === "scored" && row.flags_read === false && <NotReadYet className="ml-1.5 whitespace-nowrap" />}
      {row.structure === 1 && <EarlierStructure />}
      {hasReasons && (
        <span id={`reasons-${row.id}`} className="sr-only">
          {row.reasons.map((r) => r.text).join(". ")}
        </span>
      )}
      {at &&
        createPortal(
          <div
            role="tooltip"
            style={{ top: at.top, left: at.left }}
            className="pointer-events-none fixed z-50 w-96 space-y-2 rounded-md border bg-card p-3 text-xs animate-enter"
          >
            {row.score_state !== "scored" && <p className="type-value">{STATE_WORDS[row.score_state]}</p>}
            {row.score_state === "decline_suggested" && row.reasons.some((r) => r.decline) ? (
              <ul className="space-y-0.5" aria-label="Every decline suggested">
                {row.reasons
                  .filter((r) => r.decline)
                  .map((r, index) => (
                    <li key={index}>{r.text}</li>
                  ))}
              </ul>
            ) : (
              <ReasonLists reasons={row.reasons} />
            )}
          </div>,
          document.body,
        )}
    </>
  );
}

// Column ids are the API's sort keys. The API sorts; the table only shows the result.
const columns = helper.columns([
  helper.accessor("score", {
    // Sorting by score is sorting by priority: scored by score, then needs information,
    // then decline suggested (the API's order).
    id: "priority",
    header: "Score",
    sortDescFirst: true,
    cell: ({ row }) => <ScoreCell row={row.original} />,
  }),
  helper.accessor("tier", {
    header: "Tier",
    enableSorting: false,
    cell: ({ getValue }) => {
      const tier = getValue();
      return tier ? <TierWords tier={tier} className="whitespace-nowrap" /> : <span className="text-faint">-</span>;
    },
  }),
  helper.accessor("likelihood_to_bind", {
    header: "Likelihood to bind",
    enableSorting: false,
    cell: ({ row }) => {
      const { likelihood_to_bind, likelihood_to_bind_words: words, score_state: state, structure } = row.original;
      if (state === null || structure !== 2) return <span className="text-faint">-</span>;
      return likelihood_to_bind ? (
        <span className="whitespace-nowrap" title={words ?? undefined}>
          {likelihood_to_bind}
        </span>
      ) : (
        <span className="text-faint">unknown</span>
      );
    },
  }),
  helper.accessor((row) => row.insured.legal_name, {
    id: "insured",
    header: "Insured",
    enableHiding: false,
    // The fixed columns (score, tier, every line's code, dates) take only what their words need; the
    // three cut-short columns share the rest, weighted by how long their values run
    // (broker names run long), each keeping a readable floor before the table scrolls.
    meta: { className: "max-w-0 min-w-36 w-[30%]" },
    // One line: the name cut short if it must be, the whole name and the reference under
    // it on hover. Screen readers hear the reference after the link, whose name stays
    // the insured's.
    cell: ({ row }) => (
      <div
        className="flex min-w-0 items-center gap-2 overflow-hidden"
        title={`${row.original.insured.legal_name}\n${row.original.reference}`}
      >
        <Link to={`/submissions/${row.original.id}`} className="link min-w-0 truncate">
          {row.original.insured.legal_name}
        </Link>
        <span className="sr-only">{row.original.reference}</span>
        {row.original.is_renewal && <Tag className="shrink-0">Renewal</Tag>}
        {/* A demonstration case naming a real business (A20): a routine state, plain words. */}
        {row.original.simulated && <span className="shrink-0 text-muted-foreground">Simulated</span>}
      </div>
    ),
  }),
  helper.accessor((row) => row.broker.name, {
    id: "broker",
    header: "Broker",
    meta: { className: "max-w-0 min-w-36 w-[26%]" },
    cell: ({ getValue }) => <OneLine value={getValue()} />,
  }),
  helper.accessor((row) => row.office?.name ?? "", {
    id: "office",
    header: "Office",
    cell: ({ row }) =>
      row.original.office ? (
        <span className="whitespace-nowrap">{row.original.office.name}</span>
      ) : (
        <span className="text-faint">unknown</span>
      ),
  }),
  helper.accessor("lines", {
    header: "Lines",
    enableSorting: false,
    // As wide as its codes and no wider: the cut-short columns take what is left.
    meta: { className: "w-px" },
    cell: ({ row }) => <Lines lines={row.original.lines} tiers={row.original.line_tiers ?? []} />,
  }),
  helper.accessor((row) => row.industry_type?.name ?? "", {
    id: "industry_type",
    header: "Industry type",
    enableSorting: false,
    meta: { className: "max-w-0 min-w-24 w-[22%]" },
    cell: ({ row }) =>
      row.original.industry_type ? (
        <OneLine value={row.original.industry_type.name} />
      ) : (
        <OneLine
          className="text-faint"
          value={row.original.industry_missing === "no_sic_code" ? "unknown: no SIC code" : "unknown"}
        />
      ),
  }),
  helper.accessor("sic_code", {
    header: "SIC code",
    cell: ({ getValue }) =>
      getValue() ? (
        <span className="whitespace-nowrap tabular-nums">{getValue()}</span>
      ) : (
        <span className="text-faint">unknown</span>
      ),
  }),
  helper.accessor("effective_date", {
    header: "Effective",
    cell: ({ getValue }) => (
      <span className="whitespace-nowrap tabular-nums">{formatDate(getValue())}</span>
    ),
  }),
  helper.accessor("stage", {
    header: "Stage",
    cell: ({ row }) => (
      <div className="flex items-center gap-2 whitespace-nowrap">
        <StageBadge stage={row.original.stage} label={row.original.stage_label} />
        {row.original.waiting_on_broker_since && (
          <Marked kind="waiting" className="text-xs text-muted-foreground">
            Waiting on broker
          </Marked>
        )}
      </div>
    ),
  }),
  helper.accessor((row) => row.assigned_underwriter?.name ?? "", {
    id: "underwriter",
    header: "Assigned to",
    cell: ({ getValue }) => (
      <span className="whitespace-nowrap">{getValue() || <span className="text-faint">Unassigned</span>}</span>
    ),
  }),
  helper.accessor("stage_entered_at", {
    id: "time_in_stage",
    header: "Time in stage",
    // First click shows the longest-waiting work.
    sortDescFirst: true,
    cell: ({ getValue }) => (
      <span className="whitespace-nowrap tabular-nums">{formatDuration(getValue())}</span>
    ),
  }),
]);

/** Columns the queue opens without; each is still in the column chooser. An underwriter
 * also sees the office the work came from. */
const HIDDEN_BY_DEFAULT = ["office", "underwriter", "time_in_stage"];
const HIDDEN_FOR_UNDERWRITERS = ["underwriter", "time_in_stage"];
/** `underwriter` in the address when an underwriter chooses everyone's work over their own. */
const ANYONE = "anyone";
/**
 * When columns were first hidden by default: #74 reached the main link at this moment. A
 * view saved before it without `hide` showed every column; one saved after, the three.
 */
const HIDE_DEFAULTS_FROM = "2026-11-21T12:47:23Z";

/** A value on one line, cut short if the column is narrow, the whole of it on hover. */
function OneLine({ value, className }: { value: string; className?: string }) {
  return (
    <div className={cn("min-w-0 truncate", className)} title={value}>
      {value}
    </div>
  );
}

/**
 * Every line as its short code, on one line, on its tier's colour once triage has given it
 * one, the tier's word on hover and for a screen reader; every line in full on hover. The
 * cut-short columns give way.
 */
function Lines({ lines, tiers }: { lines: SubmissionListItem["lines"]; tiers: NonNullable<SubmissionListItem["line_tiers"]> }) {
  const tierOf = (line: string) => tiers.find((t) => t.line === line);
  const words = lines.map((line) => {
    const found = tierOf(line);
    if (!found) return label(line);
    return `${label(line)}: ${found.tier === "none" ? "tier unknown" : TIER_WORDS[found.tier]}`;
  });
  return (
    <ul aria-label="Lines" className="flex gap-1 whitespace-nowrap" title={words.join(", ")}>
      {lines.map((line, index) => {
        const tier = tierOf(line)?.tier;
        if (tier && (isFilledTier(tier) || tier === "none")) {
          return (
            <li key={line}>
              <LineTierMark tier={tier} code={lineCode(line)} name={label(line)} />
            </li>
          );
        }
        return (
          <li key={line} aria-label={words[index]}>
            {tier ? <TierWords tier={tier} label={lineCode(line)} /> : <Tag>{lineCode(line)}</Tag>}
          </li>
        );
      })}
    </ul>
  );
}

/** The same rows laid out by stage: a column per stage, a card per submission. */
function Board({ rows }: { rows: SubmissionListItem[] }) {
  const stages: { label: string; rows: SubmissionListItem[] }[] = [];
  for (const row of rows) {
    const found = stages.find((s) => s.label === row.stage_label);
    if (found) found.rows.push(row);
    else stages.push({ label: row.stage_label, rows: [row] });
  }
  if (rows.length === 0) return <p className="text-faint">Nothing here right now.</p>;
  return (
    <div className="flex gap-4 overflow-x-auto pb-2" aria-label="Board by stage">
      {stages.map((stage) => (
        <section key={stage.label} aria-label={stage.label} className="w-72 shrink-0 space-y-2">
          <h2 className="type-section-header">
            {stage.label} <span className="tabular-nums text-faint">{stage.rows.length}</span>
          </h2>
          <ul className="space-y-2">
            {stage.rows.map((row) => (
              <li key={row.id} className="space-y-1 rounded-md border p-3 animate-enter">
                <Link to={`/submissions/${row.id}`} className="link">
                  {row.insured.legal_name}
                </Link>
                <p className="text-xs text-faint">
                  {row.reference} · {row.broker.name}
                </p>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  {row.score_state ? (
                    <ScoreWords state={row.score_state} value={row.score} />
                  ) : (
                    <span className="text-faint">Not scored</span>
                  )}
                  {row.tier && <TierWords tier={row.tier} />}
                </div>
                <p className="text-xs text-muted-foreground">
                  {row.assigned_underwriter?.name ?? "Unassigned"} · {formatDuration(row.stage_entered_at)} in stage
                </p>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

/** Assign the chosen rows at once (`submission:assign`); each is logged as one
 * assignment, guarded by the version its row was drawn from. Rows that could not be
 * assigned stay chosen, with the reason. */
function BulkAssign({
  chosen,
  underwriters,
  onDone,
}: {
  chosen: SubmissionListItem[];
  underwriters: { id: string; name: string }[];
  onDone: (stillChosen: string[]) => void;
}) {
  const queryClient = useQueryClient();
  const [to, setTo] = useState("");
  const assign = useMutation({
    mutationFn: async () => {
      const failed: { id: string; reason: string }[] = [];
      for (const row of chosen) {
        try {
          await api.assignAtVersion(row.id, to === "nobody" ? null : to, row.version);
        } catch (error) {
          failed.push({ id: row.id, reason: error instanceof Error ? error.message : String(error) });
        }
      }
      return failed;
    },
    onSuccess: (failed) => {
      void queryClient.invalidateQueries({ queryKey: ["submissions"] });
      onDone(failed.map((f) => f.id));
    },
  });
  const failed = assign.data ?? [];
  if (chosen.length === 0 && failed.length === 0) return null;
  return (
    <div className="space-y-2 rounded-md border px-3 py-2 animate-enter" role="group" aria-label="Assign the chosen submissions">
      <div className="flex flex-wrap items-center gap-2">
        <span>{plural(chosen.length, "submission")} chosen</span>
        <NativeSelect aria-label="Assign the chosen to" value={to} onChange={(e) => setTo(e.target.value)}>
          <option value="">Assign to…</option>
          {underwriters.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
          <option value="nobody">Nobody (remove the assignment)</option>
        </NativeSelect>
        <Button
          variant="outline"
          size="sm"
          disabled={!to || chosen.length === 0 || assign.isPending}
          onClick={() => assign.mutate()}
        >
          Assign
        </Button>
        {assign.isPending && <Working>Assigning</Working>}
      </div>
      {failed.length > 0 && (
        <Notice kind="failed" plain role="alert">
          {plural(failed.length, "submission")} not assigned, still chosen: {failed[0]!.reason}
        </Notice>
      )}
      {assign.error && (
        <Notice kind="failed" plain role="alert">
          {assign.error.message}
        </Notice>
      )}
    </div>
  );
}

/** Filters behind "More filters": the button counts those in use. */
const MORE_FILTER_KEYS = ["industry_type", "score_state", "renewal", "broker", "office", "sic"] as const;
const FILTER_KEYS = [
  "line", "broker", "office", "sic", "underwriter", "q", "score_state", "tier", "industry_type",
  "renewal", ...PORTFOLIO_KEYS,
] as const; // prettier-ignore
/** "To work" is ordered by priority; every other tab by time in stage (docs/screens.md). */
const defaultSortFor = (tab: QueueTab | "all") => (tab === "to_work" ? "priority" : "time_in_stage");

export function WorkQueuePage() {
  const { user } = useAuth();
  // Tab, filters, sorting, columns and page live in the address bar.
  const url = useUrlState();
  const { get, update } = url;
  // "all" is every tab at once: where a portfolio count opens.
  const chosenTab = get("tab") as QueueTab | "all" | "";
  const page = Math.max(1, Number(get("page")) || 1);

  // The search box updates the address a moment after typing stops; a saved view applied
  // meanwhile wins, and a saved view or a cleared filter shows its search in the box.
  const { q, text: search, type: onSearch, clear: clearSearch } = useUrlSearch(url);
  // Any change of filter starts again from the first page.
  const filter = (changes: Record<string, string>) => update({ ...changes, page: "" });

  // An underwriter's queue opens on their own work. Who is an
  // underwriter is the API's to say: the queue's filters list them.
  const filters = useQuery({ queryKey: ["queue-filters"], queryFn: api.queueFilters });
  const isUnderwriter = Boolean(user && filters.data?.underwriters.some((u) => u.id === user.id));
  const chosenUnderwriter = get("underwriter");
  const underwriter =
    chosenUnderwriter === ANYONE ? "" : chosenUnderwriter || (isUnderwriter && user ? user.id : "");
  const filtersOnly: QueueQuery = {
    line: get("line"),
    broker_id: get("broker"),
    office_id: get("office"),
    sic_code: get("sic"),
    underwriter_id: underwriter === "unassigned" ? "" : underwriter,
    unassigned: underwriter === "unassigned",
    q,
    score_state: get("score_state"),
    tier: get("tier"),
    industry_type: get("industry_type"),
    renewal: get("renewal"),
    effective_from: get("effective_from"),
    effective_to: get("effective_to"),
    producer_id: get("producer"),
    segment: get("segment"),
    state: get("state"),
    triaged: get("triaged"),
    open: get("open") === "true",
    outcome: get("outcome"),
    reached: get("reached"),
    stage: get("stage"),
    and_line: get("and_line"),
    and_state: get("and_state"),
    lacking: get("lacking"),
    cut: get("cut"),
  };
  const industries = useQuery({ queryKey: ["industry-types"], queryFn: api.industryTypes });
  const tabs = useQuery({
    queryKey: ["submissions", "tabs", filtersOnly],
    queryFn: () => api.queueTabs(filtersOnly),
    placeholderData: keepPreviousData,
    // The default "Assigned to" waits on the list of underwriters; if that list cannot
    // be had, the queue goes ahead without the default and says so.
    enabled: !filters.isPending,
  });
  const opening =
    OPENING_ORDER.find((key) => (tabs.data?.find((t) => t.key === key)?.count ?? 0) > 0) ??
    DEFAULT_TAB;
  const tab: QueueTab | "all" = chosenTab || opening;
  const query: QueueQuery = {
    ...filtersOnly,
    tab: tab === "all" ? undefined : tab,
    sort: get("sort") || defaultSortFor(tab),
    order: get("order") === "asc" ? "asc" : "desc",
    page,
    page_size: PAGE_SIZE,
  };
  const queue = useQuery({
    queryKey: ["submissions", query],
    queryFn: () => api.submissions(query),
    placeholderData: keepPreviousData,
    // Without a tab in the address, wait for the counts to know which tab to open.
    enabled: !filters.isPending && (Boolean(chosenTab) || tabs.isSuccess),
  });

  // Bulk assigning: a person who may assign chooses rows, then an underwriter.
  const canAssign = user?.permissions.includes("submission:assign") ?? false;
  const [chosen, setChosen] = useState<string[]>([]);
  const rows = queue.data?.items ?? NO_ROWS;
  const withChoice = !canAssign
    ? columns
    : [
        helper.display({
      id: "choose",
      enableHiding: false,
      header: () => (
        <input
          type="checkbox"
          aria-label="Choose every row on this page"
          checked={rows.length > 0 && rows.every((r) => chosen.includes(r.id))}
          onChange={(e) => setChosen(e.target.checked ? rows.map((r) => r.id) : [])}
        />
      ),
      cell: ({ row }) => (
        <input
          type="checkbox"
          aria-label={`Choose ${row.original.reference}`}
          checked={chosen.includes(row.original.id)}
          onChange={(e) =>
            setChosen((now) =>
              e.target.checked ? [...now, row.original.id] : now.filter((id) => id !== row.original.id),
            )
          }
        />
      ),
        }),
        ...columns,
      ];
  const board = get("layout") === "board";

  const defaultHidden = isUnderwriter ? HIDDEN_FOR_UNDERWRITERS : HIDDEN_BY_DEFAULT;
  const table = useDataTable({
    columns: withChoice,
    data: rows,
    url,
    defaultSort: defaultSortFor(tab),
    defaultHidden,
  });
  // A saved view states whose work and which columns it shows: views saved before these
  // had defaults left them out, meaning anyone's work and every column.
  const statedKeys: StatedKey[] = [
    { key: "underwriter", now: chosenUnderwriter || underwriter || ANYONE, before: ANYONE },
    {
      key: "hide",
      now: get("hide") || defaultHidden.join(","),
      before: (view) =>
        Date.parse(view.created_at) < Date.parse(HIDE_DEFAULTS_FROM) ? NONE_HIDDEN : HIDDEN_BY_DEFAULT.join(","),
    },
  ];

  const filtered = FILTER_KEYS.some((key) => get(key));
  const hiddenActive = MORE_FILTER_KEYS.filter((key) => get(key)).length;
  const [moreOpen, setMoreOpen] = useState(false);
  // An address that arrives with hidden filters in use (a portfolio count, a saved view,
  // a shared link) opens the panel, so what is applied is in view, not only counted.
  const hiddenValues = MORE_FILTER_KEYS.map((key) => get(key)).join("|");
  const [seenValues, setSeenValues] = useState("");
  if (hiddenValues !== seenValues) {
    setSeenValues(hiddenValues);
    if (hiddenActive > 0) setMoreOpen(true);
  }
  const total = queue.data?.total;
  const tabLabel =
    tab === "all" ? "All" : (tabs.data?.find((t) => t.key === tab)?.label ?? "");
  const allCount = tabs.data?.reduce((sum, t) => sum + t.count, 0);
  const portfolioFilters = PORTFOLIO_KEYS.filter((key) => get(key));

  const exportRows = () =>
    matchingRows({
      pageSize: 200,
      page: async (next, page_size) => {
        const result = await api.submissions({ ...query, page: next, page_size });
        return { rows: result.items, matching: result.total };
      },
      header: [
        "Score", "Tier", "Likelihood to bind", "Reference", "Insured", "Broker", "Office", "Lines", "Industry type",
        "SIC code", "Effective", "Stage", "Assigned to", "In stage since",
      ], // prettier-ignore
      cells: (r) => [
        scoreExportText(r),
        r.tier ? TIER_WORDS[r.tier] : "",
        r.likelihood_to_bind ?? "",
        r.reference,
        r.insured.legal_name,
        r.broker.name,
        r.office?.name ?? "unknown",
        linesExportText(r),
        r.industry_type?.name ?? "unknown",
        r.sic_code ?? "unknown",
        r.effective_date ?? "",
        r.stage_label,
        r.assigned_underwriter?.name ?? "",
        r.stage_entered_at,
      ],
    });

  return (
    <div>
      <header className="flex items-baseline justify-between gap-4">
        <h1 className="type-page-title">Work queue</h1>
        <p className="text-muted-foreground" aria-live="polite">
          {total === undefined
            ? "Loading…"
            : `${plural(total, "submission")}${filtered ? " match" : ""}`}
        </p>
      </header>

      {tabs.data && (
        <TabNav
          label="Queue tabs"
          className="mt-4"
          current={tab}
          onSelect={(key) => update({ tab: key, page: "" })}
          items={[
            ...tabs.data.map((t) => ({ ...t, waiting: WAITING_TABS.includes(t.key) })),
            { key: "all", label: "All", count: allCount },
          ]}
        />
      )}
      {portfolioFilters.length > 0 && (
        <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          <span>From the portfolio:</span>
          {portfolioFilters.map((key) => (
            <Tag key={key}>{portfolioWords(key, get(key))}</Tag>
          ))}
        </p>
      )}

      {filters.isError && (
        <Notice kind="failed" role="alert" className="mt-3">
          Could not load the filters
          {chosenUnderwriter ? "" : ", so the queue shows everyone\u2019s work"}: {filters.error.message}
        </Notice>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <Search
            aria-hidden
            className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            aria-label="Search insured or reference"
            placeholder="Search insured or reference"
            className="pl-8"
            value={search}
            onChange={(event) => onSearch(event.target.value)}
          />
        </div>
        <NativeSelect
          aria-label="Line of business"
          value={get("line")}
          onChange={(event) => filter({ line: event.target.value })}
        >
          <option value="">All lines</option>
          {filters.data?.lines.map((line) => (
            <option key={line} value={line}>
              {label(line)}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Tier"
          value={get("tier")}
          onChange={(event) => filter({ tier: event.target.value })}
        >
          <option value="">Any tier</option>
          {(["preferred", "considered", "na", "undesirable", "none"] as const).map((tier) => (
            <option key={tier} value={tier}>
              {TIER_WORDS[tier]}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Assigned to"
          value={underwriter || ANYONE}
          // The default (an underwriter's own work) needs no word in the address.
          onChange={(event) => {
            const chosen = event.target.value;
            const isDefault = isUnderwriter ? chosen === user?.id : chosen === ANYONE;
            filter({ underwriter: isDefault ? "" : chosen });
          }}
        >
          <option value={ANYONE}>Anyone</option>
          {isUnderwriter && user && <option value={user.id}>Assigned to me</option>}
          <option value="unassigned">Unassigned</option>
          {filters.data?.underwriters
            .filter((u) => !(isUnderwriter && u.id === user?.id))
            .map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
        </NativeSelect>
        <Button
          variant="outline"
          size="sm"
          aria-expanded={moreOpen}
          aria-controls="more-filters"
          onClick={() => setMoreOpen((open) => !open)}
        >
          <SlidersHorizontal aria-hidden />
          More filters
          {hiddenActive > 0 && (
            <>
              <span aria-hidden className="tabular-nums text-muted-foreground">
                {hiddenActive}
              </span>
              <span className="sr-only">, {hiddenActive} in use</span>
            </>
          )}
        </Button>
        {filtered && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              clearSearch();
              filter(Object.fromEntries(FILTER_KEYS.map((key) => [key, ""])));
            }}
          >
            <X aria-hidden />
            Clear filters
          </Button>
        )}
        <span className="ml-auto inline-flex flex-wrap items-center gap-2">
          <NativeSelect
            aria-label="Layout"
            value={board ? "board" : "table"}
            onChange={(event) => update({ layout: event.target.value === "board" ? "board" : "" })}
          >
            <option value="table">Table</option>
            <option value="board">Board by stage</option>
          </NativeSelect>
          <SavedViews screen="queue" url={url} statedKeys={statedKeys} />
          <ColumnChooser table={table} />
          <ExportButton filename="work-queue.csv" load={exportRows} />
        </span>
      </div>
      {/* Always rendered, so the button's aria-controls names a real element. */}
      <div
        id="more-filters"
        role="group"
        aria-label="More filters"
        hidden={!moreOpen}
        className="mt-2 flex flex-wrap items-center gap-2 animate-enter"
      >
        <NativeSelect
          aria-label="Industry type"
          value={get("industry_type")}
          onChange={(event) => filter({ industry_type: event.target.value })}
        >
          <option value="">All industry types</option>
          {industries.data?.items.map((industry) => (
            <option key={industry.key} value={industry.key}>
              {industry.name}
            </option>
          ))}
          <option value="unknown">Unknown industry type</option>
        </NativeSelect>
        <NativeSelect
          aria-label="Score"
          value={get("score_state")}
          onChange={(event) => filter({ score_state: event.target.value })}
        >
          <option value="">Any score</option>
          <option value="scored">Scored</option>
          <option value="needs_information">Needs information</option>
          <option value="decline_suggested">Decline suggested</option>
        </NativeSelect>
        <NativeSelect
          aria-label="Renewal"
          value={get("renewal")}
          onChange={(event) => filter({ renewal: event.target.value })}
        >
          <option value="">New and renewal</option>
          <option value="true">Renewals</option>
          <option value="false">New business</option>
        </NativeSelect>
        <NativeSelect
          aria-label="Broker"
          value={get("broker")}
          onChange={(event) => filter({ broker: event.target.value })}
        >
          <option value="">All brokers</option>
          {filters.data?.brokers.map((broker) => (
            <option key={broker.id} value={broker.id}>
              {broker.name}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Office"
          value={get("office")}
          onChange={(event) => filter({ office: event.target.value })}
        >
          <option value="">All offices</option>
          {filters.data?.offices.map((office) => (
            <option key={office.id} value={office.id}>
              {office.name}
              {office.state ? `, ${office.state}` : ""}
            </option>
          ))}
        </NativeSelect>
        <Input
          aria-label="SIC code"
          placeholder="SIC code"
          inputMode="numeric"
          maxLength={4}
          className="w-28"
          value={get("sic")}
          onChange={(event) => filter({ sic: event.target.value.replace(/\D/g, "") })}
        />
      </div>

      <div className="mt-4 space-y-3">
        {canAssign && !board && (
          <BulkAssign
            chosen={rows.filter((r) => chosen.includes(r.id))}
            underwriters={filters.data?.underwriters ?? []}
            onDone={setChosen}
          />
        )}
        {board && queue.isError && (
          <Notice kind="failed" role="alert">
            Could not load the queue: {queue.error.message}
          </Notice>
        )}
        {board ? (
          !queue.isError && <Board rows={rows} />
        ) : (
          <DataTable
            table={table}
            label={tabLabel ? `Work queue: ${tabLabel}` : "Work queue"}
            error={queue.isError ? `Could not load the queue: ${queue.error.message}` : null}
            empty={
              filtered
                ? "No submissions match these filters."
                : `Nothing ${tabLabel ? `in ${tabLabel.toLowerCase()}` : "here"} right now.`
            }
          />
        )}
        {total !== undefined && (
          <Pager
            page={page}
            pageSize={PAGE_SIZE}
            total={total}
            onPage={(next) => update({ page: next === 1 ? "" : String(next) })}
          />
        )}
      </div>
    </div>
  );
}

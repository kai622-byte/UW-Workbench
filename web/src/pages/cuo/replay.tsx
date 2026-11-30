/**
 * The replays panel of the CUO view: run a chosen version of the appetite
 * rules, the playbook, the score settings or the likelihood model over the open book or
 * the closed history, and see how tiers and order would differ, each row opening its
 * submission. A replay is never current and changes no score. Below, the weekly
 * calibration memo, written by code: how tiers and the likelihood to bind compared with
 * recorded outcomes, every figure with its counts.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { columnHelper, DataTable, Pager, useDataTable } from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Notice, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type ReplayRow, type ReplayRun, type ReplayVersion } from "@/lib/api";
import { formatDate, formatDateTime, plural, VERSION_STATUS_WORDS } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

import { ScoreWords, TierWords } from "../submission/triage";

const KINDS: { kind: ReplayVersion["kind"]; label: string }[] = [
  { kind: "appetite_rules", label: "Appetite rules" },
  { kind: "playbook", label: "Playbook" },
  { kind: "score_settings", label: "Score settings" },
  { kind: "bind_model", label: "Likelihood model" },
];
const PAGE_SIZE = 50;
const NO_ROWS: ReplayRow[] = [];
const TIERS = ["preferred", "considered", "na", "undesirable", "none"] as const;
/** A score kept from the earlier structure keeps its words: listed only where held. */
const EARLIER_TIERS = ["attractive", "caution", "adverse"] as const;

const helper = columnHelper<ReplayRow>();
const columns = helper.columns([
  helper.accessor("reference", {
    header: "Submission",
    enableHiding: false,
    cell: ({ row }) => (
      <div className="min-w-40">
        <Link to={`/submissions/${row.original.submission_id}?topic=triage`} className="link">
          {row.original.insured}
        </Link>
        <div className="text-xs text-faint">{row.original.reference}</div>
      </div>
    ),
  }),
  helper.accessor("current_rank", {
    header: "Rank now",
    cell: ({ row }) => {
      const r = row.original;
      if (!r.current_state) return <span className="text-faint">nothing to compare</span>;
      // A score kept from the earlier structure is set beside by its order, never its number.
      if (r.current_kept)
        return (
          <span className="tabular-nums">
            {r.current_rank} <span className="text-muted-foreground">(kept, earlier structure)</span>
          </span>
        );
      return (
        <span className="tabular-nums">
          {r.current_rank}{" "}
          <span className="text-muted-foreground">
            (<ScoreWords state={r.current_state} value={r.current_value} />)
          </span>
        </span>
      );
    },
  }),
  helper.accessor("rank", {
    header: "Rank replayed",
    cell: ({ row }) => (
      <span className="tabular-nums">
        {row.original.rank}{" "}
        <span className="text-muted-foreground">
          (<ScoreWords state={row.original.state} value={row.original.value} />)
        </span>
      </span>
    ),
  }),
  helper.accessor((row) => row.current_rank - row.rank, {
    id: "moved",
    header: "Moved",
    cell: ({ row, getValue }) => {
      const by = getValue();
      if (!row.original.current_state) return <span className="text-faint">-</span>;
      return by === 0 ? (
        <span className="text-faint">no change</span>
      ) : (
        <span className="tabular-nums">{by > 0 ? `up ${by}` : `down ${-by}`}</span>
      );
    },
  }),
  helper.accessor("tier", {
    header: "Tier",
    enableSorting: false,
    cell: ({ row }) => {
      const { tier, current_tier: now } = row.original;
      if (!now || tier === now) return <TierWords tier={tier} />;
      return (
        <span className="inline-flex flex-wrap items-center gap-1">
          <TierWords tier={now} /> <span className="text-faint">→</span> <TierWords tier={tier} />
        </span>
      );
    },
  }),
  helper.accessor("outcome", {
    header: "Outcome",
    enableSorting: false,
    cell: ({ getValue }) => getValue() ?? <span className="text-faint">open</span>,
  }),
]);

function runWords(run: ReplayRun): string {
  const versions = run.versions.map((v) => `${v.kind_words} v${v.number} (${VERSION_STATUS_WORDS[v.status]})`).join(", ");
  return `${versions} over the ${run.scope === "open_book" ? "open book" : "closed history"}`;
}

function RunForm({
  replayable,
  preselected,
  onRan,
}: {
  replayable: ReplayVersion[];
  preselected: ReplayVersion | null;
  onRan: (run: ReplayRun) => void;
}) {
  const queryClient = useQueryClient();
  const [chosen, setChosen] = useState<Record<string, string>>(
    preselected ? { [preselected.kind]: preselected.id } : {},
  );
  const [scope, setScope] = useState<ReplayRun["scope"]>("closed_history");
  const run = useMutation({
    mutationFn: () => api.runReplay(Object.fromEntries(Object.entries(chosen).filter(([, v]) => v)), scope),
    onSuccess: (made) => {
      void queryClient.invalidateQueries({ queryKey: ["config", "replays"] });
      onRan(made);
    },
  });
  const any = Object.values(chosen).some(Boolean);
  return (
    <div className="space-y-2 rounded-md border p-4">
      <p className="text-muted-foreground">
        Choose the versions to try; the rest stay as approved today. Each submission is scored both ways on the same
        day; nothing is kept as a score.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {KINDS.map(({ kind, label }) => (
          <NativeSelect
            key={kind}
            aria-label={label}
            value={chosen[kind] ?? ""}
            onChange={(e) => setChosen((c) => ({ ...c, [kind]: e.target.value }))}
          >
            <option value="">{label}: as approved</option>
            {replayable
              .filter((v) => v.kind === kind)
              .map((v) => (
                <option key={v.id} value={v.id}>
                  {label} v{v.number} ({VERSION_STATUS_WORDS[v.status]})
                </option>
              ))}
          </NativeSelect>
        ))}
        <NativeSelect aria-label="Over" value={scope} onChange={(e) => setScope(e.target.value as ReplayRun["scope"])}>
          <option value="closed_history">over the closed history</option>
          <option value="open_book">over the open book</option>
        </NativeSelect>
        <Button size="sm" disabled={!any || run.isPending} onClick={() => run.mutate()}>
          Run the replay
        </Button>
        {run.isPending && <Working>Starting</Working>}
      </div>
      {run.error && (
        <Notice kind="failed" role="alert">
          {run.error.message}
        </Notice>
      )}
    </div>
  );
}

export function Counts({ run }: { run: ReplayRun }) {
  const c = run.counts;
  if (run.status === "running") return <Working>Replaying</Working>;
  if (run.status === "failed") return <Notice kind="failed">The replay failed.</Notice>;
  const held = (t: string) =>
    Boolean(c.tiers?.current[t] || c.tiers?.replayed[t] || c.outcomes_by_tier?.current[t] || c.outcomes_by_tier?.replayed[t]);
  const tiers = [...TIERS, ...EARLIER_TIERS.filter(held)];
  const alone = c.compared_with === "nothing";
  return (
    <div className="space-y-2">
      {alone ? (
        <p>
          {plural(c.submissions ?? 0, "submission")}, the chosen side alone: no score is kept to set beside it here.
        </p>
      ) : (
        <p>
          {plural(c.submissions ?? 0, "submission")}:{" "}
          {c.tier_changed !== null && c.tier_changed !== undefined && `${c.tier_changed} change tier, `}
          {c.moved_up ?? 0} move up, {c.moved_down ?? 0} move down.
        </p>
      )}
      {c.compared_with === "kept" && (
        <p className="text-muted-foreground">
          Set beside each submission&apos;s score as kept from the earlier structure, by order and its earlier tier
          only: the two structures&apos; numbers do not measure the same thing.
        </p>
      )}
      <table className="text-left">
        <caption className="sr-only">Tiers now and replayed</caption>
        <thead>
          <tr className="border-b">
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Tier</th>
            {!alone && <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Now</th>}
            <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Replayed</th>
            {c.outcomes_by_tier && !alone && <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Bound of quoted, now</th>}
            {c.outcomes_by_tier && <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Bound of quoted, replayed</th>}
          </tr>
        </thead>
        <tbody>
          {tiers.map((t) => (
            <tr key={t} className="border-b border-subtle last:border-0">
              <td className="px-4 py-2.5">
                <TierWords tier={t} />
              </td>
              {!alone && <td className="px-4 py-2.5 text-right tabular-nums">{c.tiers?.current[t] ?? 0}</td>}
              <td className="px-4 py-2.5 text-right tabular-nums">{c.tiers?.replayed[t] ?? 0}</td>
              {c.outcomes_by_tier && !alone && (
                <td className="px-4 py-2.5 text-right tabular-nums">
                  {c.outcomes_by_tier.current[t]
                    ? `${c.outcomes_by_tier.current[t].bound} of ${c.outcomes_by_tier.current[t].quoted}`
                    : "none quoted"}
                </td>
              )}
              {c.outcomes_by_tier && (
                <td className="px-4 py-2.5 text-right tabular-nums">
                  {c.outcomes_by_tier.replayed[t]
                    ? `${c.outcomes_by_tier.replayed[t].bound} of ${c.outcomes_by_tier.replayed[t].quoted}`
                    : "none quoted"}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RunRows({ run }: { run: ReplayRun }) {
  const url = useUrlState();
  const page = Math.max(1, Number(url.get("page")) || 1);
  // With nothing to compare (the closed history against scores of the earlier structure),
  // nothing changes, so there is no change to show alone.
  const comparable = run.counts.compared_with !== "nothing";
  const changed = comparable && url.get("changed") === "true";
  const query = {
    sort: url.get("sort") || "moved",
    order: (url.get("order") === "asc" ? "asc" : "desc") as "asc" | "desc",
    changed,
    page,
    page_size: PAGE_SIZE,
  };
  const rows = useQuery({
    queryKey: ["config", "replay", run.id, query],
    queryFn: () => api.replay(run.id, query),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => (q.state.data?.run.status === "running" ? 2000 : false),
  });
  const table = useDataTable({ columns, data: rows.data?.items ?? NO_ROWS, url, defaultSort: "moved" });
  const shown = rows.data?.run ?? run;
  return (
    <div className="space-y-3">
      <Counts run={shown} />
      {comparable && (
        <label className="inline-flex items-center gap-2">
          <input
            type="checkbox"
            checked={changed}
            onChange={(e) => url.update({ changed: e.target.checked ? "true" : "", page: "" })}
          />
          Only those that change
        </label>
      )}
      <DataTable
        table={table}
        label="Replayed submissions"
        error={rows.isError ? `Could not load the replay: ${rows.error.message}` : null}
        empty={shown.status === "running" ? "Replaying…" : rows.isPending ? "Loading…" : "Nothing changes."}
      />
      {rows.data && (
        <Pager page={page} pageSize={PAGE_SIZE} total={rows.data.total} onPage={(next) => url.update({ page: String(next) })} />
      )}
    </div>
  );
}

function Memo() {
  const memo = useQuery({ queryKey: ["config", "calibration-memo"], queryFn: api.calibrationMemo });
  if (memo.isPending) return <Working>Loading the memo</Working>;
  if (memo.isError) return <Notice kind="failed">Could not load the memo: {memo.error.message}</Notice>;
  if (!memo.data)
    return <p className="text-faint">No calibration memo yet: the tick writes one each week.</p>;
  const synthetic = memo.data.sections.find((x) => x.key === "book")?.rows[0]?.synthetic ?? 0;
  return (
    <div className="space-y-3">
      <p className="text-muted-foreground">
        Week of {formatDate(memo.data.for_week)}, written {formatDateTime(memo.data.written_at)} by code. It changes no
        point and no weight.
        {synthetic > 0 && <Tag className="ml-2">{synthetic} of the quotes synthetic</Tag>}
      </p>
      {memo.data.sections
        .filter((s) => s.rows.length > 0)
        .map((s) => (
          <div key={s.key} className="space-y-1">
            <p className="text-xs text-faint">{s.title}</p>
            <ul className="space-y-0.5">
              {s.rows.map((r) => (
                <li key={r.label} className="tabular-nums">
                  {r.label}: bound {r.bound} of {r.quoted} quoted
                  {r.ratio !== null && ` (${Math.round(Number(r.ratio) * 100)}%)`}
                </li>
              ))}
            </ul>
          </div>
        ))}
    </div>
  );
}

export function ReplayPanel() {
  const url = useUrlState();
  const replays = useQuery({
    queryKey: ["config", "replays"],
    queryFn: api.replays,
    refetchInterval: (q) => (q.state.data?.runs.some((r) => r.status === "running") ? 2000 : false),
  });
  if (replays.isPending) return <Working>Loading the replays…</Working>;
  if (replays.isError) return <Notice kind="failed">Could not load the replays: {replays.error.message}</Notice>;
  const data = replays.data;
  const chosen = data.runs.find((r) => r.id === url.get("run")) ?? data.runs[0];
  const asked = url.get("score_settings");
  const preselected = data.replayable.find((v) => v.kind === "score_settings" && v.id === asked) ?? null;
  return (
    <div className="space-y-6">
      <div>
        <h2 className="type-section-header">Replays</h2>
        <p className="measure text-muted-foreground">
          How tiers and order would differ under another version, before anyone approves it. A replay is never
          current: it changes no score.
        </p>
      </div>
      {data.can_run && (
        <RunForm
          key={preselected?.id ?? ""}
          replayable={data.replayable}
          preselected={preselected}
          onRan={(run) => url.update({ run: run.id, page: "" })}
        />
      )}
      {data.runs.length === 0 ? (
        <p className="text-faint">No replays yet.</p>
      ) : (
        <section className="space-y-3" aria-label="A replay">
          <NativeSelect
            aria-label="Replay"
            value={chosen?.id ?? ""}
            onChange={(e) => url.update({ run: e.target.value, page: "" })}
          >
            {data.runs.map((r) => (
              <option key={r.id} value={r.id}>
                {formatDateTime(r.ran_at)}: {runWords(r)}
                {r.requested_by ? ` · ${r.requested_by.name}` : " · weekly"}
              </option>
            ))}
          </NativeSelect>
          {chosen && <RunRows key={chosen.id} run={chosen} />}
        </section>
      )}
      <section className="space-y-2" aria-label="Calibration memo">
        <h3 className="type-section-header">Calibration memo</h3>
        <Memo />
      </section>
    </div>
  );
}

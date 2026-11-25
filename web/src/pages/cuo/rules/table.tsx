// The rules table of a version: its columns, search and filters, export, and opening
// the form for a rule by hand.

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  Pager,
  SavedViews,
  useDataTable,
} from "@/components/DataTable";
import { matchingRows } from "@/components/table-export";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type Decision,
  type Line,
  type RuleOutcome,
  type RuleQuery,
  type RuleRow,
  type VersionDetail,
} from "@/lib/api";
import { label, plural } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

import { RuleForm } from "./form";
import { DecisionButtons, DecisionTag } from "./version";
import {
  APPETITE_OUTCOMES,
  LINES,
  OUTCOME_MARK,
  OUTCOME_WORDS,
  outcomeWords,
  versionName,
} from "./words";

const PAGE_SIZE = 50;
const NO_RULES: RuleRow[] = [];

// -- the rules table ------------------------------------------------------------------

const helper = columnHelper<RuleRow>();

function useRuleColumns(version: VersionDetail, canEdit: boolean, onEdit: (rule: RuleRow) => void) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["config"] });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: Decision }) =>
      api.decideRule(id, decision),
    onSuccess: refresh,
  });
  const remove = useMutation({ mutationFn: api.removeRule, onSuccess: refresh });
  const current = version.status === "approved";
  return helper.columns([
    helper.accessor("name", {
      header: "Name",
      enableHiding: false,
      cell: ({ row }) => (
        <div className="min-w-32">
          {row.original.name}
          {row.original.origin === "manual" && <div className="text-xs text-faint">By hand</div>}
          {row.original.edited && <div className="text-xs text-faint">Edited</div>}
        </div>
      ),
    }),
    helper.accessor("rule_set", {
      header: "Set",
    }),
    helper.accessor("line", {
      header: "Line",
      cell: ({ getValue }) => {
        const line = getValue();
        return line ? label(line) : <span className="text-faint">Any</span>;
      },
    }),
    helper.accessor("wording", {
      header: "In plain words",
      enableSorting: false,
      // The widest column: the rule itself (Step 3b: it was squeezed to a few words).
      cell: ({ getValue }) => <span className="block min-w-56 max-w-xl">{getValue()}</span>,
    }),
    helper.accessor("outcome", {
      header: "Result",
      cell: ({ row }) => (
        <Marked kind={OUTCOME_MARK[row.original.outcome]} className="whitespace-nowrap">
          {outcomeWords(row.original)}
        </Marked>
      ),
    }),
    helper.accessor("points", {
      header: "Points",
      cell: ({ row }) => {
        const { points, outcome } = row.original;
        if (outcome === "comment" || outcome === "recommend") return <span className="text-faint">None</span>;
        if (points === null) return <span className="text-faint">Default</span>;
        const value = Number(points).toString();
        return `${value} ${outcome === "prefer" ? "added" : "off"}`;
      },
    }),
    ...(current
      ? [
          helper.accessor("fired_on", {
            header: "Fired on",
            sortDescFirst: true,
            cell: ({ getValue }) => <span className="tabular-nums">{getValue() ?? 0}</span>,
          }),
        ]
      : []),
    helper.accessor("decision", {
      header: "Decision",
      cell: ({ row }) => (
        <div className="flex flex-wrap items-center gap-1">
          <DecisionTag decision={row.original.decision} />
          {canEdit && (
            <>
              <DecisionButtons
                decision={row.original.decision}
                busy={decide.isPending}
                onDecide={(decision) => decide.mutate({ id: row.original.id, decision })}
              />
              <Button variant="ghost" size="sm" onClick={() => onEdit(row.original)}>
                Edit
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={remove.isPending}
                onClick={() => remove.mutate(row.original.id)}
              >
                Remove
              </Button>
            </>
          )}
        </div>
      ),
    }),
  ]);
}

const FILTER_KEYS = ["q", "rule_set", "outcome", "line"] as const;

export function RulesTable({ version, canEdit }: { version: VersionDetail; canEdit: boolean }) {
  const url = useUrlState();
  const { get, update } = url;
  const page = Math.max(1, Number(get("page")) || 1);
  const [editing, setEditing] = useState<RuleRow | "new" | null>(null);

  const q = get("q");
  const [search, setSearch] = useState(q);
  const [shownQ, setShownQ] = useState(q);
  if (q !== shownQ) {
    setShownQ(q);
    setSearch(q);
  }
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  function onSearch(value: string) {
    setSearch(value);
    clearTimeout(timer.current);
    const replacedAt = url.replacements();
    timer.current = setTimeout(() => {
      if (url.replacements() === replacedAt) update({ q: value.trim(), page: "" });
    }, 250);
  }
  const filter = (changes: Record<string, string>) => update({ ...changes, page: "" });

  const query: RuleQuery = {
    q,
    rule_set: get("rule_set"),
    outcome: get("outcome") as RuleOutcome | "",
    line: get("line") as Line | "",
    sort: get("sort") || "ordinal",
    order: get("order") === "desc" ? "desc" : "asc",
    page,
    page_size: PAGE_SIZE,
  };
  const rules = useQuery({
    queryKey: ["config", "rules", version.id, query],
    queryFn: () => api.rules(version.id, query),
    placeholderData: keepPreviousData,
  });
  const columns = useRuleColumns(version, canEdit, (rule) => setEditing(rule));
  const table = useDataTable({
    columns,
    data: rules.data?.items ?? NO_RULES,
    url,
    defaultSort: "ordinal",
  });
  const filtered = FILTER_KEYS.some((key) => get(key));
  const total = rules.data?.total;

  const exportRows = () =>
    matchingRows({
      pageSize: 500,
      page: async (next, page_size) => {
        const result = await api.rules(version.id, { ...query, page: next, page_size });
        return { rows: result.items, matching: result.total };
      },
      header: ["Name", "Set", "Line", "In plain words", "Result", "Points", "Decision", "Fired on"],
      cells: (r) => [
        r.name,
        r.rule_set,
        r.line ? label(r.line) : "Any",
        r.wording,
        outcomeWords(r),
        r.points ?? "",
        r.decision,
        r.fired_on === null ? "" : String(r.fired_on),
      ],
    });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <Search
            aria-hidden
            className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            aria-label="Search rules"
            placeholder="Search rules"
            className="pl-8"
            value={search}
            onChange={(event) => onSearch(event.target.value)}
          />
        </div>
        <NativeSelect
          aria-label="Set"
          value={get("rule_set")}
          onChange={(event) => filter({ rule_set: event.target.value })}
        >
          <option value="">All sets</option>
          {rules.data?.sets.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Result"
          value={get("outcome")}
          onChange={(event) => filter({ outcome: event.target.value })}
        >
          <option value="">Every result</option>
          {APPETITE_OUTCOMES.map((o) => (
            <option key={o} value={o}>
              {OUTCOME_WORDS[o]}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Line"
          value={get("line")}
          onChange={(event) => filter({ line: event.target.value })}
        >
          <option value="">All lines</option>
          {LINES.map((line) => (
            <option key={line} value={line}>
              {label(line)}
            </option>
          ))}
        </NativeSelect>
        {filtered && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              clearTimeout(timer.current);
              setSearch("");
              filter(Object.fromEntries(FILTER_KEYS.map((key) => [key, ""])));
            }}
          >
            <X aria-hidden />
            Clear filters
          </Button>
        )}
        <span className="ml-auto inline-flex flex-wrap items-center gap-2">
          <span className="text-muted-foreground" aria-live="polite">
            {total === undefined ? "Loading…" : `${plural(total, "rule")}`}
          </span>
          <SavedViews screen="rules" url={url} />
          <ColumnChooser table={table} />
          <ExportButton filename={`rules-v${version.number}.csv`} load={exportRows} />
          {canEdit && (
            <Button variant="outline" size="sm" onClick={() => setEditing("new")}>
              <Plus aria-hidden />
              Add a rule
            </Button>
          )}
        </span>
      </div>
      {editing && (
        <RuleForm
          key={editing === "new" ? "new" : editing.id}
          version={version}
          rule={editing === "new" ? null : editing}
          onDone={() => setEditing(null)}
        />
      )}
      <DataTable
        table={table}
        label={`Rules of ${versionName(version)}`}
        error={rules.isError ? `Could not load the rules: ${rules.error.message}` : null}
        empty={filtered ? "No rules match these filters." : "This version has no rules."}
      />
      {total !== undefined && (
        <Pager
          page={page}
          pageSize={PAGE_SIZE}
          total={total}
          onPage={(next) => update({ page: next === 1 ? "" : String(next) })}
        />
      )}
    </div>
  );
}

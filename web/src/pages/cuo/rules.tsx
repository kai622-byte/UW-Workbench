/**
 * The appetite rules panel (docs/screens.md, section 8; `m2b-rules`): versions of the
 * appetite rules, loading a rules file, the rules table, a rule by hand in a draft,
 * deciding rules and notes, and submitting a draft for approval.
 *
 * Every rule is worded by the API from the rule itself; which fields a rule may test,
 * and how, comes from the API's catalogue. The screen only lays them out.
 */

import {
  keepPreviousData,
  type QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { Plus, Search, Upload, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  Pager,
  SavedViews,
  useDataTable,
} from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice, NoticeList, Tag, type MarkKind } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type Condition,
  type Decision,
  type Line,
  type RuleInput,
  type RuleOutcome,
  type RuleQuery,
  type RuleRow,
  type RuleSubject,
  type SicMappingRow,
  type VersionDetail,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, label } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

const PAGE_SIZE = 50;
const NO_RULES: RuleRow[] = [];

// The workbench's own words for what a rule says (docs/screens.md, "The words").
const OUTCOME_WORDS: Record<RuleOutcome, string> = {
  prefer: "Attractive",
  flag: "Caution",
  decline: "Adverse",
  comment: "Note",
  recommend: "Recommend",
};
// A tier carries a mark only when it asks for attention.
const OUTCOME_MARK: Partial<Record<RuleOutcome, MarkKind>> = { flag: "waiting", decline: "held" };
const APPETITE_OUTCOMES: RuleOutcome[] = ["prefer", "flag", "decline", "comment"];

const LINES: Line[] = [
  "general_liability",
  "commercial_auto",
  "workers_compensation",
  "excess",
  "property",
];
const SUBJECTS: { value: RuleSubject; words: string; line?: Line }[] = [
  { value: "submission", words: "The submission" },
  { value: "line", words: "A requested line" },
  { value: "vehicle_group", words: "Each group of vehicles", line: "commercial_auto" },
  { value: "liability_exposure", words: "Each liability classification", line: "general_liability" },
  { value: "location", words: "Each location", line: "property" },
  { value: "building", words: "Each building", line: "property" },
  { value: "claim", words: "Each claim" },
];
const COMPARISON_WORDS: Record<string, string> = {
  equals: "is",
  is_not: "is not",
  is_one_of: "is one of",
  is_not_one_of: "is not one of",
  greater_than: "is more than",
  less_than: "is less than",
  is_missing: "is missing",
};
const STATUS_MARK: Partial<Record<VersionDetail["status"], MarkKind>> = {
  draft: "waiting",
  submitted: "waiting",
  approved: "done",
};
const STATUS_WORDS: Record<VersionDetail["status"], string> = {
  draft: "Draft",
  submitted: "Waiting for approval",
  approved: "Current",
  superseded: "Superseded",
  discarded: "Discarded",
};

export function outcomeWords(rule: Pick<RuleRow, "outcome" | "applies_to">): string {
  if (rule.outcome === "decline" && rule.applies_to === "submission") return "Decline suggested";
  return OUTCOME_WORDS[rule.outcome];
}

export function versionName(version: Pick<VersionDetail, "kind" | "number">): string {
  const kind = { appetite_rules: "Appetite rules", endorsement_rules: "Endorsement rules",
    score_settings: "Score settings" }[version.kind]; // prettier-ignore
  return `${kind} v${version.number}`;
}

const VERSIONS_KEY = ["config", "versions", "appetite_rules"];

/** Put a version the API just returned into the list at once, then re-read the rest:
 * the screen shows the change without waiting on the re-read, which a slow link can
 * delay well past the click. */
function keepVersion(queryClient: QueryClient, version: VersionDetail) {
  queryClient.setQueryData<VersionDetail[]>(VERSIONS_KEY, (all) =>
    !all
      ? [version]
      : all.some((v) => v.id === version.id)
        ? all.map((v) => (v.id === version.id ? version : v))
        : [version, ...all],
  );
  void queryClient.invalidateQueries({ queryKey: ["config"] });
}

/** Which version to open: the one in the address, else a draft, else the current one. */
function chosenVersion(versions: VersionDetail[], wanted: string): VersionDetail | undefined {
  return (
    versions.find((v) => v.id === wanted) ??
    versions.find((v) => v.status === "draft") ??
    versions.find((v) => v.status === "submitted") ??
    versions.find((v) => v.status === "approved") ??
    versions[0]
  );
}

export function RulesPanel() {
  const { user } = useAuth();
  const url = useUrlState();
  const canEdit = user?.permissions.includes("config:edit") ?? false;
  const versions = useQuery({
    queryKey: VERSIONS_KEY,
    queryFn: () => api.versions("appetite_rules"),
  });
  const version = chosenVersion(versions.data ?? [], url.get("version"));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg">Appetite rules</h2>
        {versions.data && versions.data.length > 1 && (
          <NativeSelect
            aria-label="Version"
            value={version?.id ?? ""}
            onChange={(event) =>
              url.update({ version: event.target.value, page: "", q: "", rule_set: "" })
            }
          >
            {versions.data.map((v) => (
              <option key={v.id} value={v.id}>
                {versionName(v)}: {STATUS_WORDS[v.status].toLowerCase()}
              </option>
            ))}
          </NativeSelect>
        )}
        {canEdit && <LoadRulesFile onLoaded={(id) => url.update({ version: id, page: "" })} />}
      </div>
      {versions.isError && (
        <Notice kind="failed" role="alert">
          Could not load the versions: {versions.error.message}
        </Notice>
      )}
      {versions.data && !version && (
        <p className="text-muted-foreground">No appetite rules yet. Load a rules file to start.</p>
      )}
      {version && (
        <>
          <VersionSummary
            version={version}
            canEdit={canEdit}
            based={versions.data?.find((v) => v.id === version.based_on_version_id)}
          />
          {version.note_count > 0 && <Notes version={version} canEdit={canEdit} />}
          <RulesTable version={version} canEdit={canEdit && version.status === "draft"} />
        </>
      )}
    </div>
  );
}

function LoadRulesFile({ onLoaded }: { onLoaded: (versionId: string) => void }) {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const load = useMutation({
    mutationFn: (file: File) => api.loadRulesFile(file, "appetite_rules"),
    onSuccess: (version) => {
      keepVersion(queryClient, version);
      onLoaded(version.id);
    },
  });
  return (
    <span className="ml-auto inline-flex flex-col items-end gap-1">
      <input
        ref={input}
        type="file"
        accept=".xlsx"
        aria-label="Rules file"
        className="sr-only"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) load.mutate(file);
          event.target.value = "";
        }}
      />
      <Button
        variant="outline"
        size="sm"
        disabled={load.isPending}
        onClick={() => input.current?.click()}
      >
        <Upload aria-hidden />
        {load.isPending ? "Loading…" : "Load a rules file"}
      </Button>
      {load.error && (
        <div role="alert" className="max-w-xl text-left">
          {load.error.message.split("\n").map((line, index) => (
            <Notice key={index} kind={index === 0 ? "failed" : "waiting"} className="text-sm">
              {line}
            </Notice>
          ))}
        </div>
      )}
    </span>
  );
}

function VersionSummary({
  version,
  canEdit,
  based,
}: {
  version: VersionDetail;
  canEdit: boolean;
  based: VersionDetail | undefined;
}) {
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const act = useMutation({
    mutationFn: (what: "confirm" | "submit" | "discard") =>
      what === "confirm"
        ? api.decideAll(version.id, "confirmed")
        : what === "submit"
          ? api.submitVersion(version.id, note)
          : api.discardVersion(version.id),
    onSuccess: (changed) => {
      setNote("");
      keepVersion(queryClient, changed);
    },
  });
  const draft = version.status === "draft";
  const lastRound = version.approvals.at(-1);
  return (
    <div className="space-y-3 rounded-lg border p-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p className="text-base">{versionName(version)}</p>
        <Tag kind={STATUS_MARK[version.status]}>{STATUS_WORDS[version.status]}</Tag>
        {based && (
          <span className="text-muted-foreground">
            based on v{based.number} ({STATUS_WORDS[based.status].toLowerCase()})
          </span>
        )}
        <span className="text-faint">
          {version.created_by ? `by ${version.created_by.name}, ` : ""}
          {formatDate(version.created_at)}
        </span>
      </div>
      <p className="text-muted-foreground">
        {version.rule_count} rules · undecided {version.undecided} · rejected {version.rejected}
        {version.note_count > 0 && ` · notes ${version.note_count}`}
        {version.sic_codes > 0 &&
          ` · ${version.industry_types} industry types, ${version.sic_codes} SIC codes`}
      </p>
      {version.sic_codes > 0 && <SicCodes version={version} />}
      {lastRound && (
        <p className="text-muted-foreground">
          Round {lastRound.round}: submitted by {lastRound.submitted_by.name}{" "}
          {formatDate(lastRound.submitted_at)}
          {lastRound.decided_by &&
            `; ${lastRound.decision} by ${lastRound.decided_by.name} ${formatDate(lastRound.decided_at)}`}
          {lastRound.comment && <>: “{lastRound.comment}”</>}
        </p>
      )}
      {draft && lastRound?.decision === "returned" && (
        <Notice kind="waiting">Returned with a comment. Change what it asks, then submit again.</Notice>
      )}
      {draft && version.blockers.length > 0 && (
        <NoticeList
          aria-label="Before it can be submitted"
          items={version.blockers.map((text) => ({ kind: "waiting", text }))}
        />
      )}
      {draft && canEdit && (
        <div className="flex flex-wrap items-center gap-2">
          {version.undecided > 0 && (
            <Button variant="outline" disabled={act.isPending} onClick={() => act.mutate("confirm")}>
              Confirm all undecided
            </Button>
          )}
          <Input
            aria-label="Note for the approver"
            placeholder="Note for the approver (optional)"
            className="w-72"
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          <Button
            disabled={act.isPending || version.blockers.length > 0}
            onClick={() => act.mutate("submit")}
          >
            Submit for approval
          </Button>
          <Button variant="ghost" disabled={act.isPending} onClick={() => act.mutate("discard")}>
            Discard draft
          </Button>
        </div>
      )}
      {act.error && (
        <Notice kind="failed" role="alert">
          {act.error.message}
        </Notice>
      )}
    </div>
  );
}

// -- the version's SIC mapping: which industry type each code belongs to ------------

const mappingHelper = columnHelper<SicMappingRow & { name: string; segment: string }>();
const mappingColumns = mappingHelper.columns([
  mappingHelper.accessor("sic_code", { header: "SIC code", enableSorting: false }),
  mappingHelper.accessor("description", {
    header: "Description",
    enableSorting: false,
    cell: ({ getValue }) => getValue() ?? <span className="text-faint">None given</span>,
  }),
  mappingHelper.accessor("name", { header: "Industry type", enableSorting: false }),
  mappingHelper.accessor("segment", { header: "Segment", enableSorting: false }),
]);
const NO_CODES: (SicMappingRow & { name: string; segment: string })[] = [];

function SicCodes({ version }: { version: VersionDetail }) {
  const [open, setOpen] = useState(false);
  const url = useUrlState();
  const mapping = useQuery({
    queryKey: ["config", "mapping", version.id],
    queryFn: () => api.mapping(version.id),
    enabled: open,
  });
  const names = new Map(mapping.data?.industry_types.map((i) => [i.key, i]));
  const rows =
    mapping.data?.sic_codes.map((code) => ({
      ...code,
      name: names.get(code.industry_type_key)?.name ?? code.industry_type_key,
      segment: names.get(code.industry_type_key)?.segment ?? "",
    })) ?? NO_CODES;
  const table = useDataTable({ columns: mappingColumns, data: rows, url, defaultSort: "sic_code" });
  return (
    <div className="space-y-2">
      <Button variant="ghost" size="sm" onClick={() => setOpen(!open)}>
        {open ? "Hide the SIC codes" : "Show the SIC codes"}
      </Button>
      {open && (
        <DataTable
          table={table}
          label={`SIC codes of ${versionName(version)}`}
          error={mapping.isError ? `Could not load the SIC codes: ${mapping.error.message}` : null}
          empty={mapping.isLoading ? "Loading…" : "No SIC codes."}
        />
      )}
    </div>
  );
}

function Notes({ version, canEdit }: { version: VersionDetail; canEdit: boolean }) {
  const queryClient = useQueryClient();
  const notes = useQuery({
    queryKey: ["config", "notes", version.id],
    queryFn: () => api.notes(version.id),
  });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: Decision }) =>
      api.decideNote(id, decision),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["config"] }),
  });
  return (
    <div className="space-y-2">
      <h3>Notes that need a person</h3>
      <ul className="space-y-2">
        {notes.data?.map((note) => (
          <li key={note.id} className="flex flex-wrap items-start gap-2 rounded-md border p-3">
            <span className="min-w-0 flex-1">{note.text}</span>
            <DecisionTag decision={note.decision} />
            {canEdit && version.status === "draft" && (
              <DecisionButtons
                decision={note.decision}
                busy={decide.isPending}
                onDecide={(decision) => decide.mutate({ id: note.id, decision })}
              />
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function DecisionTag({ decision }: { decision: Decision }) {
  if (decision === "undecided") return <Tag kind="waiting">Undecided</Tag>;
  return decision === "confirmed" ? <Tag kind="done">Confirmed</Tag> : <Tag>Rejected</Tag>;
}

export function DecisionButtons({
  decision,
  busy,
  onDecide,
}: {
  decision: Decision;
  busy: boolean;
  onDecide: (decision: Decision) => void;
}) {
  return (
    <span className="inline-flex gap-1">
      {decision !== "confirmed" && (
        <Button variant="outline" size="sm" disabled={busy} onClick={() => onDecide("confirmed")}>
          Confirm
        </Button>
      )}
      {decision !== "rejected" && (
        <Button variant="ghost" size="sm" disabled={busy} onClick={() => onDecide("rejected")}>
          Reject
        </Button>
      )}
    </span>
  );
}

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

function RulesTable({ version, canEdit }: { version: VersionDetail; canEdit: boolean }) {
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

  async function exportRows(): Promise<string[][]> {
    const all = await api.rules(version.id, { ...query, page: 1, page_size: 500 });
    return [
      ["Name", "Set", "Line", "In plain words", "Result", "Points", "Decision", "Fired on"],
      ...all.items.map((r) => [
        r.name,
        r.rule_set,
        r.line ? label(r.line) : "Any",
        r.wording,
        outcomeWords(r),
        r.points ?? "",
        r.decision,
        r.fired_on === null ? "" : String(r.fired_on),
      ]),
    ];
  }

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
            {total === undefined ? "Loading…" : `${total} rule${total === 1 ? "" : "s"}`}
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

// -- a rule by hand ---------------------------------------------------------------------

interface ConditionDraft {
  field: string;
  is: string;
  value: string | string[];
}

function toDraft(condition: Condition): ConditionDraft {
  const value = condition.value;
  return {
    field: condition.field,
    is: condition.is,
    value: Array.isArray(value)
      ? value.map(String)
      : value === null || value === undefined
        ? ""
        : typeof value === "boolean"
          ? (value ? "yes" : "no")
          : String(value),
  };
}

export function RuleForm({
  version,
  rule,
  passageId,
  onDone,
}: {
  version: VersionDetail;
  rule: Omit<RuleRow, "fired_on"> | null;
  /** The guide passage a new rule stands for (the walk-through, `m2h-appetite-upload`). */
  passageId?: string | null;
  onDone: () => void;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(rule?.name ?? "");
  const [ruleSet, setRuleSet] = useState(rule?.rule_set ?? "My rules");
  const [appliesTo, setAppliesTo] = useState<RuleSubject>(rule?.applies_to ?? "line");
  const [line, setLine] = useState<Line | "">(rule?.line ?? "");
  const [conditions, setConditions] = useState<ConditionDraft[]>(
    rule ? rule.conditions.map(toDraft) : [{ field: "", is: "", value: "" }],
  );
  const [outcome, setOutcome] = useState<RuleOutcome>(rule?.outcome ?? "flag");
  const [message, setMessage] = useState(rule?.message ?? "");
  const [points, setPoints] = useState(rule?.points ? Number(rule.points).toString() : "");

  const subject = SUBJECTS.find((s) => s.value === appliesTo);
  const fixedLine = subject?.line;
  const ruleLine: Line | null = fixedLine ?? (line || null);
  const catalogue = useQuery({
    queryKey: ["config", "catalogue", version.id, appliesTo, ruleLine],
    queryFn: () => api.catalogue({ version_id: version.id, applies_to: appliesTo, line: ruleLine }),
    placeholderData: keepPreviousData,
  });
  const fields = catalogue.data?.fields ?? [];

  const save = useMutation({
    mutationFn: () => {
      const body: RuleInput = {
        name,
        rule_set: ruleSet,
        applies_to: appliesTo,
        line: appliesTo === "submission" ? null : ruleLine,
        conditions: conditions
          .filter((c) => c.field)
          .map((c) => ({
            field: c.field,
            is: c.is,
            value:
              c.is === "is_missing"
                ? null
                : fields.find((f) => f.key === c.field)?.kind === "yes_no"
                  ? c.value === "yes"
                  : c.value,
          })),
        outcome,
        message,
        // A note does not move the score, so it has no points.
        points: outcome === "comment" ? null : points.trim() || null,
        passage_id: rule ? rule.passage_id : (passageId ?? null),
      };
      return rule ? api.editRule(rule.id, body) : api.addRule(version.id, body);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["config"] });
      onDone();
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }
  const setCondition = (index: number, change: Partial<ConditionDraft>) =>
    setConditions((all) => all.map((c, i) => (i === index ? { ...c, ...change } : c)));

  return (
    <form
      onSubmit={submit}
      aria-label={rule ? `Edit the rule ${rule.name}` : "Add a rule"}
      className="space-y-3 rounded-lg border p-4 animate-enter"
    >
      <p className="text-base">{rule ? `Edit “${rule.name}”` : "Add a rule"}</p>
      <div className="flex flex-wrap items-end gap-3">
        <Labelled text="Name">
          <Input aria-label="Name" value={name} onChange={(e) => setName(e.target.value)} />
        </Labelled>
        <Labelled text="Set">
          <Input aria-label="Set" value={ruleSet} onChange={(e) => setRuleSet(e.target.value)} />
        </Labelled>
        <Labelled text="Applies to">
          <NativeSelect
            aria-label="Applies to"
            value={appliesTo}
            onChange={(e) => {
              setAppliesTo(e.target.value as RuleSubject);
              setLine("");
            }}
          >
            {SUBJECTS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.words}
              </option>
            ))}
          </NativeSelect>
        </Labelled>
        {appliesTo !== "submission" && (
          <Labelled text="Line">
            {fixedLine ? (
              <p className="h-9 py-2 text-muted-foreground">{label(fixedLine)}</p>
            ) : (
              <NativeSelect
                aria-label="Line"
                value={line}
                onChange={(e) => setLine(e.target.value as Line | "")}
              >
                <option value="">{appliesTo === "claim" ? "Any line" : "Every requested line"}</option>
                {LINES.map((l) => (
                  <option key={l} value={l}>
                    {label(l)}
                  </option>
                ))}
              </NativeSelect>
            )}
          </Labelled>
        )}
      </div>

      <fieldset className="space-y-2">
        <legend className="text-muted-foreground">When (all conditions must hold)</legend>
        {conditions.map((condition, index) => {
          const field = fields.find((f) => f.key === condition.field);
          return (
            <div key={index} className="flex flex-wrap items-center gap-2">
              <NativeSelect
                aria-label={`Field ${index + 1}`}
                value={condition.field}
                onChange={(e) => setCondition(index, { field: e.target.value, is: "", value: "" })}
              >
                <option value="">Choose a field</option>
                {fields.map((f) => (
                  <option key={f.key} value={f.key}>
                    {f.label}
                    {f.added ? " (added)" : ""}
                  </option>
                ))}
              </NativeSelect>
              <NativeSelect
                aria-label={`Comparison ${index + 1}`}
                value={condition.is}
                disabled={!field}
                onChange={(e) =>
                  setCondition(index, {
                    is: e.target.value,
                    value: e.target.value.endsWith("one_of") ? [] : "",
                  })
                }
              >
                <option value="">Comparison</option>
                {field?.comparisons.map((c) => (
                  <option key={c} value={c}>
                    {COMPARISON_WORDS[c] ?? c}
                  </option>
                ))}
              </NativeSelect>
              {field && condition.is && condition.is !== "is_missing" && (
                <ValueInput
                  index={index}
                  field={field}
                  many={condition.is.endsWith("one_of")}
                  industries={catalogue.data?.industry_types ?? []}
                  value={condition.value}
                  onChange={(value) => setCondition(index, { value })}
                />
              )}
              {conditions.length > 1 && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  aria-label={`Remove condition ${index + 1}`}
                  onClick={() => setConditions((all) => all.filter((_, i) => i !== index))}
                >
                  <X aria-hidden />
                </Button>
              )}
            </div>
          );
        })}
        {conditions.length < 4 && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setConditions((all) => [...all, { field: "", is: "", value: "" }])}
          >
            <Plus aria-hidden />
            Condition
          </Button>
        )}
      </fieldset>

      <div className="flex flex-wrap items-end gap-3">
        <Labelled text="Then">
          <NativeSelect
            aria-label="Then"
            value={outcome}
            onChange={(e) => setOutcome(e.target.value as RuleOutcome)}
          >
            {APPETITE_OUTCOMES.map((o) => (
              <option key={o} value={o}>
                {o === "decline" && appliesTo === "submission" ? "Decline suggested" : OUTCOME_WORDS[o]}
              </option>
            ))}
          </NativeSelect>
        </Labelled>
        <Labelled text="Message" className="min-w-64 flex-1">
          <Input aria-label="Message" value={message} onChange={(e) => setMessage(e.target.value)} />
        </Labelled>
        {outcome !== "comment" && (
          <Labelled text="Points">
            <Input
              aria-label="Points"
              type="number"
              min={0}
              step="any"
              placeholder="Default"
              className="w-28"
              value={points}
              onChange={(e) => setPoints(e.target.value)}
            />
          </Labelled>
        )}
      </div>
      {save.error && (
        <Notice kind="failed" role="alert">
          {save.error.message}
        </Notice>
      )}
      <div className="flex gap-2">
        <Button type="submit" variant="outline" disabled={save.isPending}>
          {rule ? "Save the rule" : "Add the rule"}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Labelled({
  text,
  className,
  children,
}: {
  text: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={className}>
      <span aria-hidden className="mb-1 block text-xs text-faint">
        {text}
      </span>
      {children}
    </div>
  );
}

function ValueInput({
  index,
  field,
  many,
  industries,
  value,
  onChange,
}: {
  index: number;
  field: { key: string; label: string; kind: string; choices: string[] };
  many: boolean;
  industries: { key: string; name: string }[];
  value: string | string[];
  onChange: (value: string | string[]) => void;
}) {
  const name = `Value ${index + 1}`;
  const options: { value: string; words: string }[] =
    field.key === "industry_type"
      ? industries.map((i) => ({ value: i.key, words: i.name }))
      : field.kind === "yes_no"
        ? [
            { value: "yes", words: "Yes" },
            { value: "no", words: "No" },
          ]
        : field.choices.map((c) => ({ value: c, words: label(c) }));
  if (options.length > 0 && many) {
    const chosen = Array.isArray(value) ? value : [];
    return (
      <fieldset aria-label={name} className="flex max-w-xl flex-wrap gap-x-3 gap-y-1">
        {options.map((o) => (
          <label key={o.value} className="inline-flex items-center gap-1.5">
            <input
              type="checkbox"
              className="accent-foreground"
              checked={chosen.includes(o.value)}
              onChange={(e) =>
                onChange(e.target.checked ? [...chosen, o.value] : chosen.filter((x) => x !== o.value))
              }
            />
            {o.words}
          </label>
        ))}
      </fieldset>
    );
  }
  if (options.length > 0) {
    return (
      <NativeSelect aria-label={name} value={String(value)} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.words}
          </option>
        ))}
      </NativeSelect>
    );
  }
  return (
    <Input
      aria-label={name}
      className="w-48"
      type={field.kind === "date" ? "date" : "text"}
      inputMode={field.kind === "number" || field.kind === "money" ? "decimal" : undefined}
      placeholder={many ? "Values, separated by commas" : field.kind === "money" ? "Amount" : "Value"}
      value={Array.isArray(value) ? value.join(", ") : value}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

// A version of the appetite rules: loading a rules file, the version's summary and its
// actions, its SIC codes, its notes, and the decision tag and buttons rules and notes share.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useRef, useState } from "react";

import { columnHelper, DataTable, useDataTable } from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, NoticeList, Tag } from "@/components/ui/marks";
import { api, type Decision, type SicMappingRow, type VersionDetail } from "@/lib/api";
import { formatDate, VERSION_STATUS_WORDS } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

import { keepVersion, STATUS_MARK, versionName } from "./words";

export function LoadRulesFile({ onLoaded }: { onLoaded: (versionId: string) => void }) {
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

export function VersionSummary({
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
        <p className="type-section-header">{versionName(version)}</p>
        <Tag kind={STATUS_MARK[version.status]}>{VERSION_STATUS_WORDS[version.status]}</Tag>
        {based && (
          <span className="text-muted-foreground">
            based on v{based.number} ({VERSION_STATUS_WORDS[based.status].toLowerCase()})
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

export function Notes({ version, canEdit }: { version: VersionDetail; canEdit: boolean }) {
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
      <h3 className="type-subheading">Notes that need a person</h3>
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

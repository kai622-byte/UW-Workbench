/**
 * The endorsement rules panel of the CUO view (`m2e-handoff`, docs/screens.md section 8):
 * a version of the endorsement rules as a grid of industry type by line, each cell the
 * endorsements recommended there, by number (their titles are loaded at work). The CUO
 * loads a rules file, confirms its rules and submits it through `m2b-rules`' calls with
 * the kind `endorsement_rules`; the head of the profit centre approves it on the
 * Approvals page. A draft recommends nothing: only the approved version runs.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, NoticeList, Tag, Working, type MarkKind } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type VersionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

const KIND = "endorsement_rules";
const VERSIONS_KEY = ["config", "versions", KIND];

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

function chosen(versions: VersionDetail[], wanted: string): VersionDetail | undefined {
  return (
    versions.find((v) => v.id === wanted) ??
    versions.find((v) => v.status === "draft") ??
    versions.find((v) => v.status === "submitted") ??
    versions.find((v) => v.status === "approved") ??
    versions[0]
  );
}

function LoadFile({ onLoaded }: { onLoaded: (id: string) => void }) {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const load = useMutation({
    mutationFn: (file: File) => api.loadRulesFile(file, KIND),
    onSuccess: (version) => {
      void queryClient.invalidateQueries({ queryKey: ["config"] });
      onLoaded(version.id);
    },
  });
  return (
    <span className="ml-auto inline-flex flex-col items-end gap-1">
      <input
        ref={input}
        type="file"
        accept=".xlsx"
        aria-label="Endorsement rules file"
        className="sr-only"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) load.mutate(file);
          event.target.value = "";
        }}
      />
      <Button variant="outline" size="sm" disabled={load.isPending} onClick={() => input.current?.click()}>
        <Upload aria-hidden />
        {load.isPending ? "Loading…" : "Load an endorsement rules file"}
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

function Summary({ version, canEdit }: { version: VersionDetail; canEdit: boolean }) {
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const act = useMutation({
    mutationFn: (what: "confirm" | "submit" | "discard") =>
      what === "confirm"
        ? api.decideAll(version.id, "confirmed")
        : what === "submit"
          ? api.submitVersion(version.id, note)
          : api.discardVersion(version.id),
    onSuccess: () => {
      setNote("");
      void queryClient.invalidateQueries({ queryKey: ["config"] });
      void queryClient.invalidateQueries({ queryKey: ["handoff"] });
    },
  });
  const draft = version.status === "draft";
  const lastRound = version.approvals.at(-1);
  return (
    <div className="space-y-3 rounded-lg border p-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p className="type-section-header">Endorsement rules v{version.number}</p>
        <Tag kind={STATUS_MARK[version.status]}>{STATUS_WORDS[version.status]}</Tag>
        <span className="text-faint">
          {version.created_by ? `by ${version.created_by.name}, ` : ""}
          {formatDate(version.created_at)}
        </span>
      </div>
      <p className="text-muted-foreground">
        {version.rule_count} rules · undecided {version.undecided} · rejected {version.rejected}
      </p>
      {lastRound && (
        <p className="text-muted-foreground">
          Round {lastRound.round}: submitted by {lastRound.submitted_by.name} {formatDate(lastRound.submitted_at)}
          {lastRound.decided_by &&
            `; ${lastRound.decision} by ${lastRound.decided_by.name} ${formatDate(lastRound.decided_at)}`}
          {lastRound.comment && <>: “{lastRound.comment}”</>}
        </p>
      )}
      {version.status === "submitted" && (
        <p className="text-muted-foreground">Waits on the Approvals page. Until it is approved it recommends nothing.</p>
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
          <Button disabled={act.isPending || version.blockers.length > 0} onClick={() => act.mutate("submit")}>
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

function Grid({ versionId }: { versionId: string }) {
  const grid = useQuery({
    queryKey: ["config", "endorsement-grid", versionId],
    queryFn: () => api.endorsementGrid(versionId),
  });
  if (grid.isPending) return <Working>Loading the grid…</Working>;
  if (grid.isError)
    return (
      <Notice kind="failed" role="alert">
        {grid.error.message}
      </Notice>
    );
  const g = grid.data;
  return (
    <div className="space-y-3">
      <Table aria-label="Endorsements by industry type and line">
        <TableHeader>
          <TableRow>
            <TableHead>Industry type</TableHead>
            {g.lines.map((line) => (
              <TableHead key={line}>{g.line_labels[line]}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {g.rows.map((row) => (
            <TableRow key={row.industry_type}>
              <TableCell>
                {row.name}
                {row.segment && <span className="block text-xs text-faint">{row.segment}</span>}
              </TableCell>
              {row.cells.map((cell) => (
                <TableCell key={cell.line} className="tabular-nums">
                  {cell.codes.length ? cell.codes.join(", ") : <span className="text-faint">none</span>}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {g.other_rules > 0 && (
        <p className="text-muted-foreground">
          {g.other_rules} rule{g.other_rules === 1 ? "" : "s"} test more than the industry type and are not shown in
          the grid.
        </p>
      )}
      <details>
        <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
          Catalogue ({g.catalogue.length} endorsements)
        </summary>
        <ul className="mt-2 columns-2 gap-6 sm:columns-3">
          {g.catalogue.map((e) => (
            <li key={e.id}>
              {e.title ? (
                <>
                  {e.code}: {e.title}
                </>
              ) : (
                <>
                  Endorsement {e.code} <span className="text-faint">no title loaded</span>
                </>
              )}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

export function EndorsementRulesPanel() {
  const { user } = useAuth();
  const url = useUrlState();
  const canEdit = user?.permissions.includes("config:edit") ?? false;
  const versions = useQuery({ queryKey: VERSIONS_KEY, queryFn: () => api.versions(KIND) });
  const version = chosen(versions.data ?? [], url.get("version"));
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="type-section-header">Endorsement rules</h2>
        {versions.data && versions.data.length > 1 && (
          <NativeSelect
            aria-label="Version"
            value={version?.id ?? ""}
            onChange={(event) => url.update({ version: event.target.value })}
          >
            {versions.data.map((v) => (
              <option key={v.id} value={v.id}>
                v{v.number}: {STATUS_WORDS[v.status].toLowerCase()}
              </option>
            ))}
          </NativeSelect>
        )}
        {canEdit && <LoadFile onLoaded={(id) => url.update({ version: id })} />}
      </div>
      <p className="text-muted-foreground">
        Each cell lists the endorsements recommended for that industry type on that line. A recommendation is advice;
        the underwriter adds or removes endorsements with a reason.
      </p>
      {versions.isError && (
        <Notice kind="failed" role="alert">
          Could not load the versions: {versions.error.message}
        </Notice>
      )}
      {versions.data && !version && (
        <p className="text-muted-foreground">No endorsement rules yet. Load a rules file to start.</p>
      )}
      {version && (
        <>
          <Summary version={version} canEdit={canEdit} />
          <Grid versionId={version.id} />
        </>
      )}
    </div>
  );
}

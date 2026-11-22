/**
 * Outcome imports (`m5e-handoff`; depth contract DP8): outcomes from another system, in
 * the workbench's own layout (docs/contracts/outcome-import.md). A person who may load
 * them loads a CSV file; its matched rows land as outcomes, through the same rules as a
 * person's; the rows that match no submission, or more than one, or that the rules refuse,
 * wait here to be settled one by one (by the submission's reference) or dismissed with a
 * reason. Nothing is guessed, and the same file twice lands nothing twice.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { SectionCard } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Marked, Notice, Tag, WaitingCount, Working } from "@/components/ui/marks";
import { Failed, Loading } from "@/components/ui/states";
import { api, type ImportLoaded, type ImportRow, type OutcomeImport } from "@/lib/api";
import { formatDateTime, plural } from "@/lib/format";

const KEY = ["outcome-imports"] as const;

const PROBLEM_WORDS: Record<ImportRow["problem"], string> = {
  unmatched: "Matches no submission",
  ambiguous: "Matches more than one submission",
  refused: "Refused by the outcome rules",
};

function LoadForm() {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [last, setLast] = useState<ImportLoaded | null>(null);
  const load = useMutation({
    mutationFn: (file: File) => api.loadOutcomeImport(file),
    onSuccess: (data) => {
      setLast(data);
      void queryClient.invalidateQueries({ queryKey: KEY });
    },
  });
  return (
    <div className="space-y-2 rounded-lg border bg-card p-3">
      <p className="type-subheading">Load an outcome file</p>
      <div className="flex flex-wrap items-end gap-3">
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          aria-label="Outcome file"
          className="sr-only"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) load.mutate(file);
            event.target.value = "";
          }}
        />
        <Button variant="outline" size="sm" disabled={load.isPending} onClick={() => input.current?.click()}>
          <Upload aria-hidden />
          Load a CSV file
        </Button>
        {load.isPending && <Working>Loading</Working>}
      </div>
      {last && (
        <p className="text-body" role="status">
          {last.already_loaded
            ? `This file was loaded before (${last.outcome_import.filename}); nothing landed twice.`
            : `${plural(last.landed, "row")} landed, ${last.held + last.replaced} already held` +
              (last.replaced ? ` (${plural(last.replaced, "line premium report")} from the system of record)` : "") +
              `, ${plural(last.outcome_import.waiting, "row")} waiting for a person.`}
        </p>
      )}
      {load.error && (
        <Notice kind="failed" role="alert" className="whitespace-pre-line">
          {load.error.message}
        </Notice>
      )}
    </div>
  );
}

function RowValues({ row }: { row: ImportRow["row"] }) {
  const shown = Object.entries(row);
  return (
    <dl className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
      {shown.map(([key, value]) => (
        <div key={key} className="flex gap-1">
          <dt className="text-faint">{key}</dt>
          <dd className="tabular-nums text-body">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function WaitingRow({ outcomeImport, row }: { outcomeImport: OutcomeImport; row: ImportRow }) {
  const queryClient = useQueryClient();
  const [reference, setReference] = useState(row.candidates.length === 1 ? row.candidates[0]!.reference : "");
  const [reason, setReason] = useState("");
  const done = () => void queryClient.invalidateQueries({ queryKey: KEY });
  const settle = useMutation({
    mutationFn: () => api.settleImportRow(outcomeImport.id, row.line, reference.trim()),
    onSuccess: done,
  });
  const dismiss = useMutation({
    mutationFn: () => api.dismissImportRow(outcomeImport.id, row.line, reason.trim()),
    onSuccess: done,
  });
  const error = settle.error ?? dismiss.error;
  return (
    <li className="animate-enter space-y-2 rounded-lg border p-3" data-import-row={row.line}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="type-label">Line {row.line}</span>
        <Marked kind="waiting">{PROBLEM_WORDS[row.problem]}</Marked>
        <span className="text-body">{row.reason}</span>
      </div>
      <RowValues row={row.row} />
      {row.candidates.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {row.problem === "refused" ? "Matched: " : "Could be: "}
          {row.candidates.map((c, index) => (
            <span key={c.submission_id}>
              {index > 0 && ", "}
              <Link className="text-link underline" to={`/submissions/${c.submission_id}`}>
                {c.reference}
              </Link>{" "}
              ({c.insured}
              {c.effective_date ? `, effective ${c.effective_date}` : ""})
            </span>
          ))}
        </p>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <form
          aria-label={`Settle line ${row.line}`}
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            if (reference.trim()) settle.mutate();
          }}
        >
          <label className="block text-xs">
            <span className="mb-1 block text-faint">The submission's reference</span>
            <Input aria-label="Reference" value={reference} onChange={(e) => setReference(e.target.value)} className="w-40" maxLength={60} />
          </label>
          <Button type="submit" variant="outline" size="sm" disabled={!reference.trim() || settle.isPending}>
            Land it there
          </Button>
        </form>
        <form
          aria-label={`Dismiss line ${row.line}`}
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            if (reason.trim()) dismiss.mutate();
          }}
        >
          <label className="block text-xs">
            <span className="mb-1 block text-faint">Why it is dismissed</span>
            <Input aria-label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} className="w-64" maxLength={2000} />
          </label>
          <Button type="submit" variant="outline" size="sm" disabled={!reason.trim() || dismiss.isPending}>
            Dismiss
          </Button>
        </form>
        {(settle.isPending || dismiss.isPending) && <Working>Saving</Working>}
      </div>
      {error && (
        <Notice kind="failed" role="alert">
          {error.message}
        </Notice>
      )}
    </li>
  );
}

function SettledRow({ row }: { row: ImportRow }) {
  return (
    <li className="text-body">
      Line {row.line}:{" "}
      {row.state === "landed" ? (
        <>
          landed on {row.reference}
          {row.settled_by ? ` by ${row.settled_by}` : ""}
        </>
      ) : (
        <>
          dismissed{row.settled_by ? ` by ${row.settled_by}` : ""}: {row.dismiss_reason}
        </>
      )}
      {row.settled_at ? <span className="text-xs text-faint"> · {formatDateTime(row.settled_at)}</span> : null}
    </li>
  );
}

function ImportCard({ outcomeImport: first }: { outcomeImport: OutcomeImport }) {
  // The waiting rows a page at a time: the list brings the first page, the rest on asking.
  const [offset, setOffset] = useState(0);
  const page = useQuery({
    queryKey: [...KEY, first.id, offset],
    queryFn: () => api.outcomeImport(first.id, offset),
    enabled: offset > 0,
  });
  const i = offset > 0 && page.data ? page.data : first;
  const waiting = i.rows.filter((r) => r.state === "waiting");
  const settled = i.rows.filter((r) => r.state !== "waiting");
  const from = i.waiting === 0 ? 0 : i.offset + 1;
  const to = i.offset + waiting.length;
  // Loaded by no person: the seed's synthetic history, standing in for an outcome import.
  const synthetic = i.loaded_by === null;
  return (
    <div data-import={i.id}>
    <SectionCard
      level={3}
      title={i.filename}
      meta={
        <>
          {synthetic && <Tag>Synthetic</Tag>} {plural(i.row_count, "row")}, {i.matched} matched · loaded by{" "}
          {i.loaded_by ?? "the seed"}, {formatDateTime(i.loaded_at)}
        </>
      }
    >
      {waiting.length > 0 ? (
        <div className="space-y-2">
          <p className="type-subheading">
            Waiting for a person <WaitingCount count={i.waiting} />
          </p>
          {i.waiting > i.page_size && (
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              Rows {from} to {to} of {i.waiting}
              <Button variant="outline" size="sm" disabled={i.offset === 0} onClick={() => setOffset(Math.max(0, i.offset - i.page_size))}>
                Previous
              </Button>
              <Button variant="outline" size="sm" disabled={to >= i.waiting} onClick={() => setOffset(i.offset + i.page_size)}>
                Next
              </Button>
              {page.isFetching && <Working>Loading</Working>}
            </div>
          )}
          <ul className="space-y-2">
            {waiting.map((row) => (
              <WaitingRow key={row.line} outcomeImport={i} row={row} />
            ))}
          </ul>
        </div>
      ) : (
        <p className="text-muted-foreground">Every row landed or was settled.</p>
      )}
      {settled.length > 0 && (
        <div className="mt-3 space-y-1">
          <p className="type-subheading">
            Settled by a person{i.settled > settled.length ? ` (the latest ${settled.length} of ${i.settled})` : ""}
          </p>
          <ul className="space-y-1">
            {settled.map((row) => (
              <SettledRow key={row.line} row={row} />
            ))}
          </ul>
        </div>
      )}
    </SectionCard>
    </div>
  );
}

export function OutcomeImportsPage() {
  const found = useQuery({ queryKey: KEY, queryFn: api.outcomeImports });
  if (found.isPending) return <Loading what="the outcome imports" />;
  if (found.isError) return <Failed what="the outcome imports" error={found.error} />;
  const { imports, columns } = found.data;
  return (
    <div className="space-y-4">
      <h1 className="type-page-title">Outcome imports</h1>
      <p className="measure text-body">
        Outcomes recorded in another system, loaded as a file in the workbench's own layout. Each row lands as an
        outcome through the same rules as one a person records. A row that matches no submission, or more than one, or
        that the rules refuse, waits here for you to settle or dismiss: nothing is guessed. The premiums are kept
        exactly as reported, and never calculated, summed or split.
      </p>
      <LoadForm />
      <p className="measure text-xs text-faint">Columns: {columns.join(", ")}.</p>
      {imports.length === 0 ? (
        <p className="text-muted-foreground">No outcome file loaded yet.</p>
      ) : (
        imports.map((i) => <ImportCard key={i.id} outcomeImport={i} />)
      )}
    </div>
  );
}

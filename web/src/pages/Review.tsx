import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Pencil, RefreshCw, TriangleAlert } from "lucide-react";
import { lazy, Suspense, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";

import { SheetViewer } from "@/components/review/SheetViewer";
import { StageBadge } from "@/components/StageBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type DocumentInfo,
  type DocumentType,
  type Fact,
  type FactList,
  type FactValue,
  type Finding,
} from "@/lib/api";
import { CONFIDENCE_HELP, lowNote, percent, SLOT_NAMES } from "@/lib/confidence";
import { formatDateTime, formatValue, label } from "@/lib/format";
import { cn } from "@/lib/utils";

// The PDF renderer is large; load it only when a PDF is opened.
const PdfViewer = lazy(() =>
  import("@/components/review/PdfViewer").then((module) => ({ default: module.PdfViewer })),
);

type Filter = "all" | "attention" | "document";
const DOCUMENT_TYPES: DocumentType[] = ["application", "statement_of_values", "loss_run", "other"];

const needsAttention = (fact: Fact) =>
  fact.status === "proposed" &&
  (fact.flags.length > 0 || (fact.source_type === "document" && fact.evidence !== "verified"));
const isClean = (fact: Fact) =>
  fact.status === "proposed" && fact.evidence === "verified" && fact.flags.length === 0;

/** The document beside its extracted values: click a value to see where it was read. */
export function ReviewPage() {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [documentId, setDocumentId] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  // While a document is being read again, keep asking until its run changes.
  const [waitingFor, setWaitingFor] = useState<{ document: string; run: string | null } | null>(
    null,
  );

  const submission = useQuery({ queryKey: ["submission", id], queryFn: () => api.submission(id) });
  // A run that differs from the one before the request means the reading has finished.
  const stillReading = (list: DocumentInfo[] | undefined) => {
    if (!waitingFor) return false;
    const document = list?.find((d) => d.id === waitingFor.document);
    return !document || (document.latest_run?.id ?? null) === waitingFor.run;
  };
  const documents = useQuery({
    queryKey: ["documents", id],
    queryFn: () => api.documents(id),
    refetchInterval: (query) => (stillReading(query.state.data) ? 2000 : false),
  });
  const reading = stillReading(documents.data);
  const facts = useQuery({ queryKey: ["facts", id], queryFn: () => api.facts(id) });
  const finished = waitingFor !== null && !reading;
  useEffect(() => {
    // The new run's values and the submission's stage are now out of date.
    if (!finished) return;
    void queryClient.invalidateQueries({ queryKey: ["facts", id] });
    void queryClient.invalidateQueries({ queryKey: ["submission", id] });
  }, [finished, id, queryClient]);

  function reviewed(updated: FactList) {
    queryClient.setQueryData(["facts", id], updated);
    void queryClient.invalidateQueries({ queryKey: ["submission", id] });
    void queryClient.invalidateQueries({ queryKey: ["activity", id] });
  }
  const confirmAll = useMutation({
    mutationFn: (ids: string[]) => api.confirmFacts(id, ids),
    onSuccess: reviewed,
  });

  const all = useMemo(() => facts.data?.facts ?? [], [facts.data]);
  const selected = all.find((fact) => fact.id === selectedId) ?? null;
  const active =
    documents.data?.find((d) => d.id === documentId) ??
    documents.data?.find((d) => d.id === selected?.document_id) ??
    documents.data?.[0] ??
    null;

  const shown = useMemo(
    () =>
      all.filter((fact) =>
        filter === "attention"
          ? needsAttention(fact)
          : filter === "document"
            ? fact.document_id === active?.id
            : true,
      ),
    [all, filter, active?.id],
  );
  const groups = useMemo(() => {
    const grouped: { name: string; facts: Fact[] }[] = [];
    for (const fact of shown) {
      const last = grouped.at(-1);
      if (last && last.name === fact.subject_label) last.facts.push(fact);
      else grouped.push({ name: fact.subject_label, facts: [fact] });
    }
    return grouped;
  }, [shown]);

  // The other values of the selected record help find a repeated quote on the page.
  const anchors = useMemo(
    () =>
      selected
        ? all
            .filter(
              (fact) =>
                fact.id !== selected.id &&
                fact.subject_id === selected.subject_id &&
                fact.document_id === selected.document_id &&
                fact.page === selected.page &&
                fact.quote,
            )
            .map((fact) => fact.quote!)
        : [],
    [all, selected],
  );

  if (submission.isPending || documents.isPending || facts.isPending) {
    return <p className="text-muted-foreground">Loading…</p>;
  }
  const failed = submission.error ?? documents.error ?? facts.error;
  if (failed || !submission.data || !documents.data || !facts.data) {
    return (
      <p role="alert" className="text-destructive">
        {failed?.message ?? "Could not load the submission"}
      </p>
    );
  }

  const s = submission.data;
  // The API says what this user may do; the screen only reflects it.
  const can = (name: string) => s.allowed_actions.some((a) => a.name === name && a.allowed);
  const clean = all.filter(isClean);
  const pointsAtActive = selected && selected.document_id === active?.id ? selected : null;

  function select(fact: Fact) {
    setSelectedId(fact.id === selectedId ? null : fact.id);
    if (fact.document_id) setDocumentId(fact.document_id);
  }

  return (
    <div className="flex h-[calc(100vh-2.5rem)] flex-col gap-3">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            to={`/submissions/${id}`}
            className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="size-3.5" aria-hidden />
            {s.reference}
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-semibold tracking-tight">
              Documents and extracted values: {s.insured.legal_name}
            </h1>
            <StageBadge stage={s.stage} label={s.stage_label} />
          </div>
        </div>
        <div className="text-right text-xs text-muted-foreground">
          <p aria-label="Review progress">
            {facts.data.counts.confirmed + facts.data.counts.overridden} of {all.length} values
            reviewed · {facts.data.needs_attention} need attention
          </p>
          {facts.data.confidence.length > 0 && (
            <ul aria-label="Extraction confidence" title={CONFIDENCE_HELP} className="mt-0.5">
              {facts.data.confidence.map((c) => (
                <li key={c.slot}>
                  {SLOT_NAMES[c.slot]}:{" "}
                  <span className="font-medium text-foreground">{percent(c.confidence)}</span>{" "}
                  confidence · {c.values} value{c.values === 1 ? "" : "s"}, {lowNote(c.low)}
                </li>
              ))}
            </ul>
          )}
        </div>
      </header>

      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] gap-3">
        <section
          aria-label="Document"
          className="flex min-h-0 flex-col rounded-lg border bg-muted/40"
        >
          {documents.data.length === 0 ? (
            <p className="p-4 text-muted-foreground">
              This submission has no documents. Its values were not read from files.
            </p>
          ) : (
            <>
              <div role="tablist" aria-label="Documents" className="flex flex-wrap gap-1 p-2">
                {documents.data.map((document) => (
                  <button
                    key={document.id}
                    role="tab"
                    type="button"
                    aria-selected={document.id === active?.id}
                    onClick={() => setDocumentId(document.id)}
                    className={cn(
                      "rounded-md border px-2.5 py-1.5 text-left text-xs",
                      document.id === active?.id
                        ? "border-primary bg-card shadow-xs"
                        : "border-transparent hover:bg-card",
                    )}
                  >
                    <span className="block font-medium">{label(document.type)}</span>
                    <span className="block max-w-56 truncate text-muted-foreground">
                      {document.filename}
                    </span>
                  </button>
                ))}
              </div>
              {active && (
                <DocumentBar
                  key={active.id}
                  document={active}
                  canManage={can("manage_documents")}
                  busy={reading && waitingFor?.document === active.id}
                  onChanged={(run) => {
                    setWaitingFor({ document: active.id, run });
                    void queryClient.invalidateQueries({ queryKey: ["documents", id] });
                  }}
                />
              )}
              <div className="min-h-0 flex-1 overflow-auto border-t">
                {active && (
                  <DocumentBody
                    key={active.id}
                    document={active}
                    fact={pointsAtActive}
                    anchors={anchors}
                  />
                )}
              </div>
            </>
          )}
        </section>

        <section
          aria-label="Extracted values"
          className="flex min-h-0 flex-col rounded-lg border bg-card"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2">
            <div role="group" aria-label="Show" className="flex gap-1">
              {(
                [
                  ["all", `All (${all.length})`],
                  ["attention", `Needs attention (${facts.data.needs_attention})`],
                  ["document", "This document"],
                ] as const
              ).map(([value, text]) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={filter === value}
                  onClick={() => setFilter(value)}
                  className={cn(
                    "rounded-md px-2 py-1 text-xs",
                    filter === value
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-accent",
                  )}
                >
                  {text}
                </button>
              ))}
            </div>
            {can("review_facts") && clean.length > 0 && (
              <Button
                size="sm"
                variant="outline"
                disabled={confirmAll.isPending}
                onClick={() => confirmAll.mutate(clean.map((fact) => fact.id))}
                title="Values whose quoted source was found and that no check flagged"
              >
                <Check aria-hidden />
                Confirm {clean.length} verified, unflagged
              </Button>
            )}
          </div>
          {confirmAll.error && (
            <p role="alert" className="px-3 py-2 text-destructive">
              {confirmAll.error.message}
            </p>
          )}
          <div className="min-h-0 flex-1 overflow-auto">
            {s.attention.length > 0 && <Findings title="Across documents" items={s.attention} />}
            {groups.length === 0 && (
              <p className="p-4 text-muted-foreground">
                {all.length === 0 ? "Nothing has been extracted yet." : "No values match."}
              </p>
            )}
            {groups.map((group, index) => (
              <div key={`${group.name}-${index}`}>
                <h2 className="sticky top-0 z-10 border-b bg-muted px-3 py-1.5 text-xs font-semibold">
                  {group.name}
                </h2>
                <ul>
                  {group.facts.map((fact) => (
                    <FactRow
                      key={fact.id}
                      fact={fact}
                      open={fact.id === selectedId}
                      canReview={can("review_facts")}
                      document={documents.data.find((d) => d.id === fact.document_id) ?? null}
                      onSelect={() => select(fact)}
                      onReviewed={reviewed}
                    />
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}

function Findings({ title, items }: { title: string; items: Finding[] }) {
  return (
    <div className="border-b bg-destructive/5 px-3 py-2">
      <p className="flex items-center gap-1.5 text-xs font-semibold text-destructive">
        <TriangleAlert className="size-3.5" aria-hidden />
        {title}
      </p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs">
        {items.map((item, index) => (
          <li key={index}>{item.message}</li>
        ))}
      </ul>
    </div>
  );
}

function DocumentBar(props: {
  document: DocumentInfo;
  canManage: boolean;
  busy: boolean;
  onChanged: (previousRun: string | null) => void;
}) {
  const { document, canManage, busy } = props;
  const run = document.latest_run;
  const changed = () => props.onChanged(run?.id ?? null);
  const reread = useMutation({
    mutationFn: () => api.rereadDocument(document.id),
    onSuccess: changed,
  });
  const retype = useMutation({
    mutationFn: (type: DocumentType) => api.setDocumentType(document.id, type),
    onSuccess: changed,
  });
  const problems = run?.findings.filter((finding) => finding.severity !== "info") ?? [];
  const error = reread.error ?? retype.error;
  return (
    <div className="space-y-2 border-t px-3 py-2 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-muted-foreground">
          {busy ? (
            "Reading the document…"
          ) : !run ? (
            document.type === "unknown" ? (
              "Not classified yet, so not read."
            ) : (
              "Not read: documents of this type are kept but no values are taken from them."
            )
          ) : run.status === "succeeded" ? (
            <>
              Read by <span className="font-medium text-foreground">{run.provider}</span>{" "}
              {run.provider_version} · {run.value_count} values ·{" "}
              {formatDateTime(run.finished_at)}
            </>
          ) : (
            <span className="text-destructive">
              Not read by {run.provider}: {run.error}
            </span>
          )}
        </p>
        {canManage && (
          <div className="flex items-center gap-2">
            <NativeSelect
              aria-label="Document type"
              className="w-44"
              value={document.type}
              disabled={retype.isPending || busy}
              onChange={(event) => retype.mutate(event.target.value as DocumentType)}
            >
              {document.type === "unknown" && <option value="unknown">Not classified</option>}
              {DOCUMENT_TYPES.map((type) => (
                <option key={type} value={type}>
                  {label(type)}
                </option>
              ))}
            </NativeSelect>
            {document.latest_run && (
              <Button
                size="sm"
                variant="outline"
                disabled={reread.isPending || busy}
                onClick={() => reread.mutate()}
              >
                <RefreshCw aria-hidden />
                Read again
              </Button>
            )}
          </div>
        )}
      </div>
      {error && (
        <p role="alert" className="text-destructive">
          {error.message}
        </p>
      )}
      {problems.length > 0 && (
        <ul aria-label="Check results" className="space-y-0.5">
          {problems.map((finding, index) => (
            <li
              key={index}
              className={finding.severity === "error" ? "text-destructive" : "text-warning"}
            >
              <TriangleAlert className="mr-1 inline size-3.5" aria-hidden />
              {finding.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function DocumentBody(props: { document: DocumentInfo; fact: Fact | null; anchors: string[] }) {
  const { document, fact, anchors } = props;
  const content = useQuery({
    queryKey: ["document-content", document.id],
    queryFn: () => api.documentContent(document.id),
    enabled: document.format === "pdf",
    staleTime: Infinity,
  });
  const sheets = useQuery({
    queryKey: ["document-sheets", document.id],
    queryFn: () => api.documentSheets(document.id),
    enabled: document.format === "spreadsheet",
    staleTime: Infinity,
  });
  const highlight = useMemo(
    () =>
      fact?.page && fact.quote ? { page: fact.page, quote: fact.quote, anchors } : null,
    [fact, anchors],
  );
  const error = content.error ?? sheets.error;
  if (error) {
    return (
      <p role="alert" className="p-4 text-destructive">
        {error.message}
      </p>
    );
  }
  if (document.format === "pdf") {
    if (!content.data) return <p className="p-4 text-muted-foreground">Loading document…</p>;
    return (
      <Suspense fallback={<p className="p-4 text-muted-foreground">Loading document…</p>}>
        <PdfViewer data={content.data} highlight={highlight} />
      </Suspense>
    );
  }
  if (document.format === "spreadsheet") {
    if (!sheets.data) return <p className="p-4 text-muted-foreground">Loading workbook…</p>;
    return <SheetViewer sheets={sheets.data} cell={fact?.cell ?? null} />;
  }
  return (
    <p className="p-4 text-muted-foreground">
      {document.filename} is stored unchanged, but files of this kind cannot be shown here.
    </p>
  );
}

function StatusBadge({ fact }: { fact: Fact }) {
  if (fact.status === "confirmed") return <Badge variant="success">Confirmed</Badge>;
  if (fact.status === "overridden") return <Badge variant="secondary">Corrected</Badge>;
  if (fact.evidence === "not_found") return <Badge variant="danger">Source not found</Badge>;
  if (fact.flags.length > 0) return <Badge variant="warning">Check</Badge>;
  if (fact.evidence === "unevidenced") return <Badge variant="warning">No source given</Badge>;
  return <Badge variant="outline">Proposed</Badge>;
}

function FactRow(props: {
  fact: Fact;
  open: boolean;
  canReview: boolean;
  document: DocumentInfo | null;
  onSelect: () => void;
  onReviewed: (facts: FactList) => void;
}) {
  const { fact, open, canReview, document } = props;
  const [editing, setEditing] = useState(false);
  const confirm = useMutation({
    mutationFn: () => api.confirmFact(fact.id),
    onSuccess: props.onReviewed,
  });
  const where = fact.cell
    ? `cell ${fact.cell}`
    : fact.page
      ? `page ${fact.page}`
      : fact.source_type === "document"
        ? "no page given"
        : null;
  return (
    <li className={cn("border-b", open && "bg-accent/50")}>
      <button
        type="button"
        aria-expanded={open}
        onClick={props.onSelect}
        className="flex w-full items-center justify-between gap-3 px-3 py-1.5 text-left hover:bg-accent/60"
      >
        <span className="min-w-0">
          <span className="block text-xs text-muted-foreground">{fact.label}</span>
          <span className="block truncate font-medium">
            {formatValue(fact.value, fact.value_type)}
          </span>
        </span>
        <StatusBadge fact={fact} />
      </button>
      {open && (
        <div className="space-y-2 px-3 pb-3 text-xs">
          {fact.flags.length > 0 && (
            <ul aria-label="Flags" className="space-y-0.5 text-warning">
              {fact.flags.map((flag, index) => (
                <li key={index}>
                  <TriangleAlert className="mr-1 inline size-3.5" aria-hidden />
                  {flag}
                </li>
              ))}
            </ul>
          )}
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
            <dt className="text-muted-foreground">Source</dt>
            <dd>
              {fact.source_type === "document"
                ? `${document?.filename ?? "A document"}, ${where}`
                : fact.source_type === "user"
                  ? "Entered by a person"
                  : "Not read from a document"}
            </dd>
            {fact.quote && (
              <>
                <dt className="text-muted-foreground">Quote</dt>
                <dd>
                  <q className="rounded-sm bg-highlight/45 px-1">{fact.quote}</q>
                </dd>
              </>
            )}
            <dt className="text-muted-foreground">Read by</dt>
            <dd>
              {fact.provider ?? "-"} {fact.provider_version} · confidence{" "}
              {Math.round(Number(fact.confidence) * 100)}%
            </dd>
            {fact.status === "overridden" && (
              <>
                <dt className="text-muted-foreground">Was</dt>
                <dd>
                  {formatValue(fact.original_value, fact.value_type)}
                  <span className="text-muted-foreground"> · {fact.override_reason}</span>
                </dd>
              </>
            )}
            {fact.reviewed_by && fact.reviewed_at && (
              <>
                <dt className="text-muted-foreground">Reviewed</dt>
                <dd>
                  {fact.reviewed_by}, {formatDateTime(fact.reviewed_at)}
                </dd>
              </>
            )}
          </dl>
          {canReview && !editing && (
            <div className="flex gap-2">
              {fact.status === "proposed" && (
                <Button size="sm" disabled={confirm.isPending} onClick={() => confirm.mutate()}>
                  <Check aria-hidden />
                  Confirm
                </Button>
              )}
              <Button size="sm" variant="outline" onClick={() => setEditing(true)}>
                <Pencil aria-hidden />
                Correct
              </Button>
            </div>
          )}
          {confirm.error && (
            <p role="alert" className="text-destructive">
              {confirm.error.message}
            </p>
          )}
          {editing && (
            <OverrideForm
              fact={fact}
              onCancel={() => setEditing(false)}
              onDone={(facts) => {
                setEditing(false);
                props.onReviewed(facts);
              }}
            />
          )}
        </div>
      )}
    </li>
  );
}

function OverrideForm(props: {
  fact: Fact;
  onCancel: () => void;
  onDone: (facts: FactList) => void;
}) {
  const { fact } = props;
  const [value, setValue] = useState<FactValue>(fact.value);
  const [reason, setReason] = useState("");
  const override = useMutation({
    mutationFn: () => api.overrideFact(fact.id, value, reason.trim()),
    onSuccess: props.onDone,
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (reason.trim().length >= 3) override.mutate();
  }
  const text = Array.isArray(value) ? "" : String(value ?? "");
  return (
    <form onSubmit={submit} aria-label={`Correct ${fact.label}`} className="space-y-2">
      {fact.value_type === "choice" ? (
        <NativeSelect
          aria-label="Correct value"
          value={text}
          onChange={(event) => setValue(event.target.value)}
        >
          {fact.choices.map((choice) => (
            <option key={choice} value={choice}>
              {label(choice)}
            </option>
          ))}
        </NativeSelect>
      ) : fact.value_type === "boolean" ? (
        <NativeSelect
          aria-label="Correct value"
          value={value === true ? "true" : "false"}
          onChange={(event) => setValue(event.target.value === "true")}
        >
          <option value="true">Yes</option>
          <option value="false">No</option>
        </NativeSelect>
      ) : fact.value_type === "lines" ? (
        <fieldset className="flex gap-4">
          <legend className="sr-only">Correct value</legend>
          {fact.choices.map((choice) => {
            const chosen = Array.isArray(value) ? value : [];
            return (
              <label key={choice} className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={chosen.includes(choice)}
                  onChange={(event) =>
                    setValue(
                      event.target.checked
                        ? [...chosen, choice]
                        : chosen.filter((item) => item !== choice),
                    )
                  }
                />
                {label(choice)}
              </label>
            );
          })}
        </fieldset>
      ) : (
        <Input
          aria-label="Correct value"
          type={fact.value_type === "date" ? "date" : "text"}
          inputMode={
            fact.value_type === "money" || fact.value_type === "integer" ? "decimal" : undefined
          }
          value={text}
          onChange={(event) => setValue(event.target.value)}
        />
      )}
      <Input
        aria-label="Reason for the correction"
        placeholder="Why is the extracted value wrong? (required)"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
      />
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={reason.trim().length < 3 || override.isPending}>
          Save correction
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={props.onCancel}>
          Cancel
        </Button>
      </div>
      {override.error && (
        <p role="alert" className="text-destructive">
          {override.error.message}
        </p>
      )}
    </form>
  );
}

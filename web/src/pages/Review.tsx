import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Pencil, RefreshCw } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { DocumentView } from "@/components/DocumentView";
import { Marks, Unsaved, WhatChanged } from "@/components/what-changed";
import { useChange } from "@/lib/use-change";
import { fullStop, pair, useLastChange } from "@/lib/what-changed";
import { Next, nextLink } from "@/components/next";
import { StageBadge } from "@/components/StageBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { AiMark, Marked, MarkIcon, Notice, NoticeList, rowTint, Tag, Working } from "@/components/ui/marks";
import { Failed } from "@/components/ui/states";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  ApiError,
  type DocumentInfo,
  type DocumentType,
  type Fact,
  type FactList,
  type FactValue,
  type Finding,
} from "@/lib/api";
import { CONFIDENCE_HELP, lowNote, percent, SLOT_NAMES } from "@/lib/confidence";
import { formatAsReported, formatDate, formatDateTime, formatValue, label, plural, readingIssueWords } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import { whose } from "@/lib/next-step";
import { useOpenFile } from "@/lib/open-file";
import { attentionMark, findingMark, runMark } from "@/lib/status";
import { cn } from "@/lib/utils";

import { AiCheckWatch } from "./submission/ai-check";
import { PremiumEntries } from "./submission/triage";

const confirmed = (list: FactList) => list.counts.confirmed + list.counts.overridden;
const shown = (value: FactValue, type: string) => type === "money" && value != null && value !== ""
  ? formatAsReported(String(value)) : formatValue(value, type);
/** What another document says is written as the value above it. It is stored as the program holds it. */
function remark(flag: string, type: Fact["value_type"]) {
  if (type === "date") return flag.replace(/(?<= says )\d{4}-\d\d-\d\d/g, (day) => Date.parse(day) ? formatDate(day) : day);
  const [, who, said] = /^(.+\) says )(.+)$/s.exec(flag) ?? [];
  if (!said || type === "text") return flag;
  if (type === "boolean") return who + shown(said === "True", type);
  return who + (type === "lines" && said.startsWith("[") ? said.match(/\w+/g)!.map(label).join(", ") : shown(said, type));
}
const valueOf = (fact: Fact) => shown(fact.value, fact.value_type) + (fact.estimated ? ", estimated" : "");
const savedFact = (list: FactList, fact: Fact) => list.facts.find((f) => f.id === fact.id)!;
const NOT_SCORED = " This file is handed off, so the score is not worked out again.";
const IN_RATING = "If the rating uses this value, change it in the rating system too.";
/** What a saved value moves: the score, unless the file is handed off. */
const follows = (list: FactList, handed: boolean, more = "") =>
  handed ? [NOT_SCORED + more] : list.score_failed ? "unscored" as const : true;

type Filter = "all" | "attention" | "document";
const DOCUMENT_TYPES: DocumentType[] = [
  "application",
  "statement_of_values",
  "loss_run",
  "named_insured_schedule",
  "vehicle_schedule",
  "broker_of_record_letter",
  "other",
];

const needsAttention = (fact: Fact) => fact.contradicted || (
  fact.status === "proposed" &&
  (fact.flags.length > 0 || (fact.source_type === "document" && fact.evidence !== "verified")));
const isClean = (fact: Fact) =>
  fact.status === "proposed" && fact.evidence === "verified" && fact.flags.length === 0;

/** The document beside its extracted values: click a value to see where it was read. */
export function ReviewPage() {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  // `?subjects=<id>,<id>`: the records a link came for (a premises and its buildings). Their
  // values are marked, and the list opens at the first of them.
  const [params] = useSearchParams();
  const { user } = useAuth();
  const field = params.get("field");
  const files = params.get("files");
  const back = `/submissions/${id}${files ? "?files=" + encodeURIComponent(files) : ""}`;
  const focus = useMemo(
    () => new Set((params.get("subjects") ?? "").split(",").filter(Boolean)),
    [params],
  );
  const listRef = useRef<HTMLDivElement>(null);
  const scrolledTo = useRef<string | null>(null);
  const [choice, setChoice] = useState<{ field: string | null; id: string | null; fromLink: boolean }>();
  const [done, setDone] = useState<{ id: string; words: string }>();
  const [documentId, setDocumentId] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  // While a document is being read again, keep asking until its run changes.
  const [waitingFor, setWaitingFor] = useState<{ document: string; run: string | null } | null>(
    null,
  );

  const submission = useQuery({ queryKey: ["submission", id], queryFn: () => api.submission(id) });
  useOpenFile(id, submission);
  const handed = submission.data?.stage === "ready_for_rating";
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
  const triage = useQuery({ queryKey: ["triage", id], queryFn: () => api.triage(id) });
  const finished = waitingFor !== null && !reading;
  useEffect(() => {
    // The new run's values and the submission's stage are now out of date.
    if (!finished) return;
    void queryClient.invalidateQueries({ queryKey: ["facts", id] });
    void queryClient.invalidateQueries({ queryKey: ["submission", id] });
    void queryClient.invalidateQueries({ queryKey: ["findings", id] });
    void queryClient.invalidateQueries({ queryKey: ["ask", id] });
    void queryClient.invalidateQueries({ queryKey: ["submissions"] });
  }, [finished, id, queryClient]);

  function reviewed(updated: FactList) {
    if (confirmAll.isError) confirmAll.reset();
    queryClient.setQueryData(["facts", id], updated);
    void queryClient.invalidateQueries({ queryKey: ["submission", id] });
    // A stale finding would offer the value just checked while the next one loads.
    queryClient.removeQueries({ queryKey: ["findings", id], exact: true, type: "inactive" });
    queryClient.removeQueries({ queryKey: ["looked", id, "values"] });
    void queryClient.invalidateQueries({ queryKey: ["ask", id] });
    void queryClient.invalidateQueries({ queryKey: ["activity", id] });
  }
  const change = useLastChange(id);
  const count = facts.data && confirmed(facts.data);
  const confirmAll = useChange(id, {
    send: (ids: string[]) => api.confirmFacts(id, ids),
    read: () => api.facts(id), entry: /^fact\.confirmed$/, done: reviewed,
    shows: (answer, ids) => ids.every((key) => answer.facts.some((f) => f.id === key && f.status === "confirmed")),
    saved: (answer) => {
      const now = confirmed(answer);
      const mark = pair(count!, now);
      return { at: "review/all", marks: { confirmed: mark }, follows: follows(answer, handed),
        did: [`You confirmed ${plural(now - count!, "value")}. Confirmed by a person: `, mark, "."] };
    },
  });

  const all = useMemo(() => facts.data?.facts ?? [], [facts.data]);
  // After a hand-off a link leads to a value somebody has changed, whatever its state.
  const linked = field ? all.find((f) => f.field === field && (!focus.size || focus.has(f.subject_id))
    && (handed || f.contradicted || f.status === "proposed")) : null;
  const selection = choice?.field === field ? choice : linked && { id: linked.id, fromLink: true };
  const selectedId = selection?.id;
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
      if (last && last.name === fact.subject_label && last.facts[0]?.subject_id === fact.subject_id) {
        last.facts.push(fact);
      } else grouped.push({ name: fact.subject_label, facts: [fact] });
    }
    return grouped;
  }, [shown]);
  const focused = (group: { facts: Fact[] }) => group.facts.some((f) => focus.has(f.subject_id));
  const firstFocused = groups.findIndex(focused);
  useEffect(() => {
    // Once per address: a person who then scrolls is not pulled back.
    const key = params.get("subjects");
    const address = field + "/" + key;
    if (scrolledTo.current === address) return;
    if (field && linked && !choice) {
      const row = listRef.current?.querySelector<HTMLElement>("button[aria-expanded=true]");
      if (!row) return;
      scrolledTo.current = address;
      row.focus({ preventScroll: true });
      row.scrollIntoView({ block: "center" });
      return;
    }
    if (!key || firstFocused < 0) return;
    // The list is not drawn until the submission, documents and values have all loaded.
    const list = listRef.current;
    const target = list?.querySelector<HTMLElement>(`[data-group="${firstFocused}"]`);
    if (!list || !target) return;
    scrolledTo.current = address;
    // Only the list scrolls; the page and its header stay where they are.
    list.scrollTo({ top: target.offsetTop });
  });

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
    return (
      <p className="text-muted-foreground">
        <Working>Loading…</Working>
      </p>
    );
  }
  const failed = submission.error ?? documents.error ?? facts.error;
  const retry = () => {
    for (const read of [submission, documents, facts]) if (read.error) void read.refetch();
  };
  const problem = failed && <Failed what="the values" error={failed} retry={retry} />;
  if (!submission.data || !documents.data || !facts.data ||
      (failed instanceof ApiError && [403, 404].includes(failed.status))) {
    return <div className="space-y-3">{problem}<Link className="link" to={back}>Back to the file</Link></div>;
  }

  const s = submission.data;
  // The API says what this user may do; the screen only reflects it.
  const can = (name: string) => s.allowed_actions.some((a) => a.name === name && a.allowed);
  const who = whose(s, user?.id);
  const leadBack = handed ? s.assigned_underwriter?.id === user?.id : ["triaged", "in_review"].includes(s.stage) && (
    ["yours", "open", "take", "role"].includes(who) ||
    !s.allowed_actions.some((a) => ["decline", "adjust_endorsements"].includes(a.name) && a.role_allows)
  );
  const guide = leadBack && !!selection?.fromLink && !failed;
  const clean = all.filter(isClean);
  const place = selectedId && shown.includes(selected!) ? "review/" + selectedId : null;
  const pointsAtActive = selected && selected.document_id === active?.id ? selected : null;

  function select(fact: Fact) {
    setChoice({ field, id: fact.id === selectedId ? null : fact.id, fromLink: false });
    setDone(undefined);
    if (fact.document_id) setDocumentId(fact.document_id);
  }

  return (
    <div className="flex flex-col gap-3 lg:h-[calc(100vh-2.5rem)]">
      {problem}
      <AiCheckWatch key={id} submission={s} shown="review" />
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            to={back}
            className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="size-3.5" aria-hidden />
            {s.reference}
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="type-page-title">
              Documents and extracted values: {s.insured.legal_name}
            </h1>
            <StageBadge stage={s.stage} label={s.stage_label} />
          </div>
        </div>
        <div className="text-xs text-muted-foreground lg:text-right">
          <p aria-label="Review progress">
            {all.length} values · {facts.data.needs_attention} flagged ·{" "}
            <Marks file={id} of="confirmed" now={String(count)} /> confirmed by a person
          </p>
          {facts.data.confidence.length > 0 && (
            <ul aria-label="Extraction confidence" title={CONFIDENCE_HELP} className="mt-0.5">
              {facts.data.confidence.map((c) => (
                <li key={c.slot}>
                  {/* A reading with values under 70% is held for a closer look. */}
                  <Marked kind={c.low > 0 ? "held" : null}>
                    {SLOT_NAMES[c.slot]}:{" "}
                    <span className="text-foreground">{percent(c.confidence)}</span> confidence
                    · {plural(c.values, "value")}, {lowNote(c.low)}
                  </Marked>
                </li>
              ))}
            </ul>
          )}
        </div>
      </header>

      {documents.data.length === 0 && (
        // Nothing to show beside the values: they take the whole width.
        <p className="text-muted-foreground">
          This submission has no documents. Its values were not read from files.
        </p>
      )}
      <div
        className={cn(
          "grid gap-3 lg:min-h-0 lg:flex-1",
          documents.data.length > 0 && "lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]",
        )}
      >
        {documents.data.length > 0 && (
          <section
            aria-label="Document"
            className="flex h-[75vh] min-h-0 min-w-0 flex-col rounded-lg border bg-muted lg:h-auto"
          >
            <div role="tablist" aria-label="Documents" className="flex flex-wrap gap-1 p-2">
              {documents.data.map((document) => (
                <button
                  key={document.id}
                  role="tab"
                  type="button"
                  aria-selected={document.id === active?.id}
                  onClick={() => setDocumentId(document.id)}
                  className={cn(
                    "rounded-md px-2.5 py-1.5 text-left text-xs",
                    document.id === active?.id ? "bg-accent" : "hover:bg-accent/60",
                  )}
                >
                  <span className="block">{label(document.type)}</span>
                  <span className="block max-w-56 truncate text-muted-foreground">
                    {document.filename}
                  </span>
                  {document.received && <span className="block text-muted-foreground">{document.received}</span>}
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
            <div
              className="min-h-0 flex-1 overflow-auto border-t"
              data-linked-source={selection?.fromLink ? "" : undefined}
            >
              {active && (
                <DocumentView
                  key={active.id}
                  document={active}
                  place={pointsAtActive}
                  anchors={anchors}
                />
              )}
            </div>
          </section>
        )}

        <section
          aria-label="Extracted values"
          className="flex h-[75vh] min-h-0 min-w-0 flex-col rounded-lg border bg-card lg:h-auto"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2">
            <div role="group" aria-label="Show" className="flex flex-wrap gap-1">
              {(
                [
                  ["all", `All (${all.length})`],
                  ["attention", `Needs attention (${facts.data.needs_attention})`],
                  ["document", "This document"],
                ] as const
              )
                // With no documents there is no "this document" to show.
                .filter(([value]) => value !== "document" || documents.data.length > 0)
                .map(([value, text]) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={filter === value}
                  onClick={() => setFilter(value)}
                  className={cn(
                    "rounded-md px-2 py-1 text-xs",
                    filter === value
                      ? "bg-accent text-foreground"
                      : "text-muted-foreground hover:bg-accent/60",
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
          <Unsaved error={confirmAll.error} />
          {change?.at.startsWith("review/") && change.at !== place && (
            <div className="px-3 py-2"><WhatChanged file={id} at={change.at} /></div>
          )}
          {/* The result of a click arrives after the link below it has the focus: two long names take seven lines on a phone. */}
          <div ref={listRef} className={cn("relative min-h-0 flex-1 overflow-auto", done && "pb-48")}>
            {s.attention.length > 0 && <Findings title="Across documents" items={s.attention} />}
            <PremiumEntries submission={s} triage={triage.data} can={can} className="border-b px-3 py-2" />
            {groups.length === 0 && (
              <p className="p-4 text-muted-foreground">
                {all.length === 0 ? "Nothing has been extracted yet." : "No values match."}
              </p>
            )}
            {groups.map((group, index) => (
              <div key={`${group.name}-${index}`} data-group={index}>
                <h2
                  aria-current={focused(group) ? "true" : undefined}
                  className={cn(
                    "sticky top-0 z-10 border-b px-3 py-1.5 text-xs font-semibold text-foreground",
                    focused(group) ? "bg-accent" : "bg-muted",
                  )}
                >
                  {group.name}
                </h2>
                <ul>
                  {group.facts.map((fact) => (
                    <FactRow
                      key={fact.id}
                      file={id}
                      count={count!}
                      handed={handed}
                      fact={fact}
                      open={fact.id === selectedId}
                      guide={guide && !handed && !done && !confirmAll.isPending}
                      canReview={can("review_facts")}
                      document={documents.data.find((d) => d.id === fact.document_id) ?? null}
                      onSelect={() => select(fact)}
                      onReviewed={(updated, words) => {
                        setChoice({ field, id: fact.id, fromLink: !!selection?.fromLink });
                        setDone({ id: fact.id, words });
                        reviewed(updated);
                      }}
                      next={leadBack && (done?.id === fact.id || (handed && guide && fact.id === selectedId)) ? (
                        <div className="flex flex-wrap items-center gap-2" ref={focusLink}>
                          <Next on={guide || handed} bar={{ sentence: done?.words ?? IN_RATING }}>
                            {({ tag, thing }) => (
                              <Link to={back} className={cn(nextLink, "scroll-mb-48")} {...thing}>
                                {tag}{s.stage === "in_review" ? "Back to the review" : "Back to the file"}
                              </Link>
                            )}
                          </Next>
                        </div>
                      ) : null}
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
    <div className="border-b bg-muted px-3 py-2">
      <p className="text-xs text-muted-foreground">{title}</p>
      <NoticeList
        className="mt-1 space-y-0.5 text-xs"
        items={items.map((item) => ({ kind: attentionMark(item), text: item.message }))}
      />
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
  const coverage = useQuery({
    queryKey: ["reading-coverage", document.id],
    queryFn: () => api.documentCoverage(document.id),
    enabled: false,
    retry: false,
  });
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
            <Working>Reading the document…</Working>
          ) : !run ? (
            // Documents come by email or with an outside delivery: one with no email was delivered.
            document.inbound_email_id === null ? (
              "Delivered with its values by an outside product; the workbench's own reader does not read it."
            ) : document.type === "unknown" ? (
              "Not classified yet, so not read."
            ) : (
              "Not read: documents of this type are kept but no values are taken from them."
            )
          ) : run.status === "succeeded" ? (
            <>
              Read by <span className="text-foreground">{run.provider}</span>{" "}
              {run.provider_version} · {run.value_count} values ·{" "}
              {formatDateTime(run.finished_at)}
            </>
          ) : (
            <Marked kind={runMark(run)} className="text-foreground">
              {readingIssueWords(run)}
            </Marked>
          )}
        </p>
        {canManage && (
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor={`type-${document.id}`} className="text-muted-foreground">
              Read this document as
            </label>
            <NativeSelect
              id={`type-${document.id}`}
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
            {/* Only a read that failed is tried again; one already read is not read twice. */}
            {document.latest_run && !document.already_read && (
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
      <Button size="sm" variant="outline" disabled={coverage.isFetching} onClick={() => void coverage.refetch()}>
        Check source coverage
      </Button>
      {coverage.isFetching && <Working>Checking the stored source</Working>}
      {coverage.isError && <Notice kind="failed">Could not check this source.</Notice>}
      {coverage.data && !coverage.isError && (
        <div className="max-h-36 space-y-1 overflow-y-auto" aria-label="Source coverage" role="region">
          {coverage.data.complete
            ? <p>All supported text matches the stored source.</p>
            : <Notice kind="held">Reading incomplete. Check the original before relying on it.</Notice>}
          {coverage.data.portions.map((part) => (
            <p key={part.number ?? "file"}>
              {part.number === null ? "File" : label(coverage.data.unit) + " " + part.number}
              {part.through && part.through !== part.number ? "–" + part.through : ""}
              {" · "}{label(part.status)}
              {part.missing > 0 && ` · ${part.missing} cells to check (${part.cells.join(", ")}${part.missing > part.cells.length ? ", …" : ""})`}
            </p>
          ))}
        </div>
      )}
      {document.type_set_by_user_id && document.classified_as && document.classified_as !== document.type && (
        <p className="text-faint">
          Set by a person; the model read it as {label(document.classified_as).toLowerCase()}.
        </p>
      )}
      {error && (
        <Notice kind="failed" role="alert">
          {error.message}
        </Notice>
      )}
      {problems.length > 0 && (
        <NoticeList
          aria-label="Check results"
          className="space-y-0.5"
          items={problems.map((finding) => ({ kind: findingMark(finding), text: finding.message }))}
        />
      )}
    </div>
  );
}

/**
 * A value's state beside it. What a reader read stands as the default with the small AI
 * mark, not a chip to confirm; only an exception takes a
 * chip: a source not found, no source, a check. A person's word takes a small check.
 */
function StatusBadge({ fact }: { fact: Fact }) {
  if (fact.contradicted) return <Tag kind="waiting">Check</Tag>;
  if (fact.status === "confirmed" || fact.status === "overridden") {
    const words = fact.status === "confirmed" ? "Confirmed by a person" : "Corrected by a person";
    return (
      <span title={words} className="inline-flex shrink-0">
        <MarkIcon kind="done" />
        <span className="sr-only">{words}</span>
      </span>
    );
  }
  if (fact.evidence === "not_found") return <Tag kind="failed">Source not found</Tag>;
  // An unevidenced value always carries the checks' flag saying so: name what it lacks.
  if (fact.evidence === "unevidenced") return <Tag kind="waiting">No source given</Tag>;
  if (fact.flags.length > 0) return <Tag kind="waiting">Check</Tag>;
  return <AiMark />;
}

function focusLink(row: HTMLDivElement | null) {
  const link = row?.querySelector("a");
  link?.focus({ preventScroll: true });
  // No further than its room needs: a plain focus puts it in the middle, and the value above it out of sight.
  link?.scrollIntoView({ block: "nearest" });
}

function FactRow(props: {
  file: string;
  count: number;
  handed: boolean;
  guide: boolean;
  fact: Fact;
  open: boolean;
  canReview: boolean;
  document: DocumentInfo | null;
  onSelect: () => void;
  next: ReactNode;
  onReviewed: (facts: FactList, words: string) => void;
}) {
  const { fact, open, canReview, document } = props;
  const [editing, setEditing] = useState(false);
  const at = "review/" + fact.id;
  const confirm = useChange<void, FactList>(props.file, {
    send: () => api.confirmFact(fact.id), read: () => api.facts(props.file), entry: /^fact\.confirmed$/,
    shows: (list) => savedFact(list, fact).reviewed_at !== fact.reviewed_at,
    done: (updated) => props.onReviewed(updated, "Confirmed by you."),
    saved: (list) => {
      const value = valueOf(savedFact(list, fact));
      const was = fact.contradicted ? "Needs attention" : "Unconfirmed";
      return { at, follows: follows(list, props.handed), marks: { confirmed: pair(props.count, confirmed(list)) },
        did: [pair(was, "Confirmed by you"), `. ${fact.label} is still ${value}${fullStop(value)}`] };
    },
  });
  const asks = fact.status === "proposed" || !!fact.contradicted;
  const frame = props.guide && asks;
  const source = document && document.filename + (document.received ? ", " + document.received : "");
  const where = fact.cell
    ? `cell ${fact.cell}`
    : fact.page
      ? `page ${fact.page}`
      : fact.source_type === "document"
        ? "no page given"
        : null;
  return (
    // A value a check flagged, or whose source was not found, is itself the exception until
    // a person has given their word on it.
    <li
      className={cn(
        "border-b border-subtle",
        open ? "bg-accent" : rowTint(!asks ? null : fact.evidence === "not_found" ? "failed" : fact.flags.length > 0 ? "waiting" : null),
      )}
    >
      <button
        type="button"
        aria-expanded={open}
        onClick={props.onSelect}
        className="flex w-full items-center justify-between gap-3 px-3 py-1.5 text-left hover:bg-accent/60"
      >
        <span className="min-w-0">
          <span className="block text-xs text-muted-foreground">{fact.label}</span>
          <span className="block truncate font-medium text-foreground">
            {shown(fact.value, fact.value_type)}
            {fact.estimated && <span className="font-normal text-muted-foreground"> estimated</span>}
          </span>
        </span>
        <StatusBadge fact={fact} />
      </button>
      {open && (
        <div className="animate-enter space-y-2 px-3 pb-3 text-xs">
          {fact.flags.length > 0 && (
            <NoticeList
              aria-label="Flags"
              className="space-y-0.5"
              items={fact.flags.map((flag) => ({ kind: asks ? "waiting" : null, text: remark(flag, fact.value_type) }))}
            />
          )}
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
            <dt className="text-faint">Source</dt>
            <dd>
              {fact.source_type === "document"
                ? `${source ?? "A document"}, ${where}`
                : fact.source_type === "delivery"
                  ? source
                    ? `Delivered with ${source}, ${where ?? "no page given"}`
                    : "Delivered without a document"
                  : fact.source_type === "user"
                    ? "Entered by a person"
                    : "Not read from a document"}
            </dd>
            {fact.quote && (
              <>
                <dt className="text-faint">Quote</dt>
                <dd>
                  <q className="rounded-sm bg-highlight/45 px-1">{fact.quote}</q>
                </dd>
              </>
            )}
            <dt className="text-faint">{fact.source_type === "delivery" ? "Delivered by" : "Read by"}</dt>
            <dd>
              {fact.provider ?? "-"} {fact.provider_version} · confidence{" "}
              {Math.round(Number(fact.confidence) * 100)}%
            </dd>
            {fact.status === "overridden" && (
              <>
                <dt className="text-faint">Was</dt>
                <dd>
                  {shown(fact.original_value, fact.value_type)}
                  <span className="text-muted-foreground"> · {fact.override_reason}</span>
                </dd>
              </>
            )}
            {fact.reviewed_by && fact.reviewed_at && (
              <>
                <dt className="text-faint">Reviewed</dt>
                <dd>
                  {fact.reviewed_by}, {formatDateTime(fact.reviewed_at)}
                </dd>
              </>
            )}
          </dl>
          {canReview && !editing && (
            <Next on={frame && !confirm.isPending} reserve={frame}
              bar={{ sentence: "Confirm the value or correct it.", go: "Go to " + fact.label }}>
              {({ tag, thing }) => (
                <div className="flex items-center gap-2">
                  {tag}
                  <div {...thing} role="group" aria-label="Confirm or correct"
                    className={cn("flex min-w-0 flex-wrap gap-2", frame && "rounded-lg border border-input p-2")}>
                    {asks && (
                      <Button size="sm" variant="outline" disabled={confirm.isPending} onClick={() => confirm.mutate()}>
                        <Check aria-hidden />
                        Confirm
                      </Button>
                    )}
                    <Button size="sm" variant="outline" onClick={() => { confirm.reset(); setEditing(true); }}>
                      <Pencil aria-hidden />
                      Correct
                    </Button>
                  </div>
                </div>
              )}
            </Next>
          )}
          <WhatChanged file={props.file} at={at} />
          {props.next}
          <Unsaved error={confirm.error} />
          {editing && (
            <OverrideForm
              file={props.file}
              handed={props.handed}
              count={props.count}
              fact={fact}
              onCancel={() => setEditing(false)}
              onDone={(facts) => {
                setEditing(false);
                props.onReviewed(facts, "Corrected by you.");
              }}
            />
          )}
        </div>
      )}
    </li>
  );
}

function OverrideForm(props: {
  file: string;
  count: number;
  handed: boolean;
  fact: Fact;
  onCancel: () => void;
  onDone: (facts: FactList) => void;
}) {
  const { fact } = props;
  const [value, setValue] = useState<FactValue>(fact.value);
  const [reason, setReason] = useState("");
  const [estimated, setEstimated] = useState(fact.estimated ?? false);
  const override = useChange<void, FactList>(props.file, {
    read: () => api.facts(props.file), entry: /^fact\.overridden$/,
    shows: (list) => savedFact(list, fact).reviewed_at !== fact.reviewed_at,
    saved: (list) => {
      const now = valueOf(savedFact(list, fact));
      return { at: "review/" + fact.id, marks: { confirmed: pair(props.count, confirmed(list)) },
        follows: follows(list, props.handed, " " + IN_RATING),
        did: [fact.label + ": ", pair(valueOf(fact), now), fullStop(now)] };
    },
    send: () =>
      api.overrideFact(fact.id, value, reason.trim(), fact.may_be_estimated ? estimated : undefined),
    done: props.onDone,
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
      {fact.may_be_estimated && (
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={estimated} onChange={(event) => setEstimated(event.target.checked)} />
          Estimated
        </label>
      )}
      <Input
        aria-label="Reason for the correction"
        placeholder="Why is the extracted value wrong? (required)"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
      />
      <div className="flex gap-2">
        <Button type="submit" variant="outline" size="sm" disabled={reason.trim().length < 3 || override.isPending}>
          Save correction
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={props.onCancel}>
          Cancel
        </Button>
      </div>
      <Unsaved error={override.error} />
    </form>
  );
}

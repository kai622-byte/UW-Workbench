/**
 * The Underwriter agent topic (docs/screens.md section 12, depth contract
 * section 17): for each agent the lines call for, its latest run and its earlier ones,
 * the six steps, and what the run found. A finding is worded by code from its sides; the
 * agent's own sentence sits under it as written by AI. The run is offered only as the API
 * allows it. Steps 3, 5 and 6 are not available yet and do nothing.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router";

import { DocumentView } from "@/components/DocumentView";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { FeedbackControl } from "@/components/ui/feedback";
import { NativeSelect } from "@/components/ui/native-select";
import { AiMark, Marked, Notice, Tag, Working } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { Switch } from "@/components/ui/switch";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import {
  api,
  type AgentFinding,
  type AgentKind,
  type AgentRun,
  type AgentSection,
  type AgentSide,
  type AgentStep,
  type AgentView,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, label, plural } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ReasonForm } from "./risk/pieces";
import { offered, refusedHere, type PanelProps, type Topic } from "./shared";

const KIND_WORDS: Record<string, string> = {
  disagreement: "Values that disagree",
  term_change: "Changed since the earlier term",
  left_out: "Left out of the application",
  outside_discrepancy: "Against an outside source",
  other: "Other",
};

const STATUS_WORDS: Record<AgentRun["status"], string> = {
  working: "Working",
  finished: "Finished",
  failed: "Failed",
  stopped_at_cap: "Limit reached",
};

/** The stages before a run can be started: no run exists there. */
const BEFORE_TRIAGE = ["received", "extracted", "cleared"];

/** Whether a run has been seen for the submission. */
const seen = new Map<string, boolean>();

async function loadAgent(id: string): Promise<AgentView> {
  const view = await api.agentView(id);
  seen.set(id, view.has_runs);
  return view;
}

function working(view: AgentView | undefined) {
  return !!view?.agents.some((a) => a.runs.some((r) => r.status === "working"));
}

// -- the steps -------------------------------------------------------------------------------

function StepState({ step, number }: { step: AgentStep; number: string }) {
  if (step.state === "not_available") {
    return (
      <span className="inline-flex items-center gap-2">
        {number === "6" && (
          <Switch checked={false} onCheckedChange={() => undefined} disabled aria-label="Schedule modification criteria" />
        )}
        <span className="text-faint">Not available yet</span>
      </span>
    );
  }
  if (step.state === "working") return <Working>Working</Working>;
  if (step.state === "not_started") return <span className="text-muted-foreground">Not started</span>;
  if (step.state === "not_done") return <span className="text-muted-foreground">Not completed: {step.reason}</span>;
  return <span>Done</span>;
}

function stepCounts(step: AgentStep): string | null {
  const c = step.counts;
  if (!c || step.state === "not_started") return null;
  if ("flags_spotted" in c) {
    return c.flags_spotted === undefined ? null : `${plural(c.flags_spotted, "flag")} spotted, not yet confirmed`;
  }
  if (c.findings === undefined) return null;
  const parts = [plural(c.findings, "finding")];
  if (c.web) parts.push(`${c.web} from the web`);
  if (c.source_not_found) parts.push(`${c.source_not_found} source not found`);
  return parts.join(" · ");
}

function Steps({ run }: { run: AgentRun }) {
  return (
    <ol className="divide-y divide-subtle rounded-md border" aria-label="The six steps">
      {Object.entries(run.steps)
        .sort(([a], [b]) => Number(a) - Number(b))
        .map(([number, step]) => (
          <li key={number} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 px-3 py-2">
            <span className="w-4 tabular-nums text-faint">{number}</span>
            <span className={cn("min-w-56", step.state === "not_available" && "text-faint")}>{step.title}</span>
            <StepState step={step} number={number} />
            {stepCounts(step) && <span className="text-xs text-muted-foreground">{stepCounts(step)}</span>}
          </li>
        ))}
    </ol>
  );
}

// -- a finding ---------------------------------------------------------------------------------

/** A web page the agent cited: a link only when its words checked and it is an http(s) address. */
function PageLink({ url, title, evidence }: { url: string | null; title: string | null; evidence: string | null }) {
  if (!url) return <Unknown />;
  const safe = /^https?:\/\//i.test(url);
  if (!safe || evidence !== "verified") return <span>{title ?? url}</span>;
  return (
    <a className="text-link underline" href={url} target="_blank" rel="noreferrer noopener">
      {title ?? url}
    </a>
  );
}

/** "Nothing found" and "not reached", worded by code: apart from what a page said. */
function WebAnswers({ answers }: { answers: { words: string }[] }) {
  if (answers.length === 0) return null;
  return (
    <div className="space-y-1 border-t pt-2">
      <p className="type-label">Searched, with nothing to record</p>
      <ul className="space-y-1 text-sm text-muted-foreground">
        {answers.map((a, i) => (
          <li key={i}>{a.words}</li>
        ))}
      </ul>
    </div>
  );
}

function shown(value: unknown) {
  return value === null || value === undefined || value === "" ? <Unknown /> : String(value);
}

function SideItem({ side, submissionId }: { side: AgentSide; submissionId: string }) {
  const [open, setOpen] = useState(false);
  const link = side.source.link;
  return (
    <li className="space-y-1">
      {/* The label is the agent's own words; the value is the source's as code read it. */}
      <span className="font-medium">{side.label}</span> <AiMark />: {shown(side.value)}{" "}
      <span className="text-xs text-muted-foreground">
        (
        {link?.document_id ? (
          <button type="button" className="text-link underline" onClick={() => setOpen((o) => !o)}>
            {side.source_words}
          </button>
        ) : link?.topic ? (
          <Link className="text-link underline" to={`?topic=${link.topic}`}>
            {side.source_words}
          </Link>
        ) : (
          side.source_words
        )}
        )
      </span>
      {side.evidence !== "verified" && (
        <Marked kind="waiting" className="text-xs text-muted-foreground">
          Source not found{side.why ? `: ${side.why}` : ""}
        </Marked>
      )}
      {open && link?.document_id && (
        <SidePage submissionId={submissionId} documentId={link.document_id} page={link.page ?? null} quote={String(side.source.quote ?? "")} />
      )}
    </li>
  );
}

function SidePage({ submissionId, documentId, page, quote }: { submissionId: string; documentId: string; page: number | null; quote: string }) {
  const documents = useQuery({ queryKey: ["documents", submissionId], queryFn: () => api.documents(submissionId) });
  const document = documents.data?.find((d) => d.id === documentId);
  if (documents.isError) return <Notice kind="failed">{documents.error.message}</Notice>;
  if (!document) return <Working>Loading the document</Working>;
  return (
    <div aria-label="The source" className="min-h-80 overflow-auto rounded-md border">
      <DocumentView document={document} place={{ page, quote, cell: null }} />
    </div>
  );
}

function FindingItem({
  finding,
  model,
  submissionId,
  canHide,
  canGiveFeedback,
  onChanged,
}: {
  finding: AgentFinding;
  model: string;
  submissionId: string;
  canHide: boolean;
  canGiveFeedback: boolean;
  onChanged: (next: AgentView) => void;
}) {
  const [open, setOpen] = useState(false);
  const hide = useMutation({
    mutationFn: (reason: string) => api.hideAgentFinding(submissionId, finding.id, !finding.hidden, reason),
    onSuccess: (next) => {
      setOpen(false);
      onChanged(next);
    },
  });
  return (
    <li className={cn("space-y-2 border-t py-3 first:border-t-0", finding.hidden && "text-muted-foreground")}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="type-label">{KIND_WORDS[finding.kind] ?? label(finding.kind)}</span>
        {finding.line && <span className="text-xs text-muted-foreground">{label(finding.line)}</span>}
        {finding.as_reported && <Tag>Premium, as the submission reports it</Tag>}
        {finding.hidden && <Tag>Hidden</Tag>}
        {!finding.is_current && <Tag>Not current</Tag>}
        {finding.stale_since && (
          <Marked kind="waiting" className="text-xs">
            Out of date: a value it cites changed {formatDateTime(finding.stale_since)}
          </Marked>
        )}
      </div>
      <ul className="space-y-1 text-sm">
        {finding.sides.map((side, i) => (
          <SideItem key={i} side={side} submissionId={submissionId} />
        ))}
      </ul>
      <WrittenByAI model={model} writtenAt={finding.created_at} className="rounded-md border p-2">
        <p className="measure">{finding.statement}</p>
      </WrittenByAI>
      {finding.hidden && <p className="text-xs">Hidden{finding.hidden_by ? ` by ${finding.hidden_by.name}` : ""}: {finding.hidden_reason}</p>}
      <div className="flex flex-wrap items-start gap-3">
        {canGiveFeedback && <FeedbackControl subjectType="agent_finding" subjectId={finding.id} given={finding.my_feedback} />}
        {canHide && !open && (
          <Button variant="ghost" size="sm" onClick={() => setOpen(true)}>
            {finding.hidden ? "Show again" : "Hide"}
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

/** The agent's findings other than the playbook's flags (depth contract T14). */
const OUTSIDE_THE_PLAYBOOK = "Additional findings outside the playbook";

function Findings({
  run,
  submissionId,
  canHide,
  canGiveFeedback,
  onChanged,
}: {
  run: AgentRun;
  submissionId: string;
  canHide: boolean;
  canGiveFeedback: boolean;
  onChanged: (next: AgentView) => void;
}) {
  const [kind, setKind] = useState("");
  const [line, setLine] = useState("");
  const model = run.definition?.model ?? "the agent";
  const filtered = run.findings.filter((f) => (!kind || f.kind === kind) && (!line || f.line === line));
  const counted = filtered.filter((f) => f.evidence === "verified");
  const apart = filtered.filter((f) => f.evidence !== "verified");
  const kinds = [...new Set(run.findings.map((f) => f.kind))];
  const lines = [...new Set(run.findings.map((f) => f.line).filter((l): l is string => !!l))];
  const item = (f: AgentFinding) => (
    <FindingItem
      key={f.id}
      finding={f}
      model={model}
      submissionId={submissionId}
      canHide={canHide}
      canGiveFeedback={canGiveFeedback}
      onChanged={onChanged}
    />
  );
  if (run.findings.length === 0 && run.web_findings.length === 0 && run.web_answers.length === 0) {
    return <p className="text-muted-foreground">No findings recorded.</p>;
  }
  return (
    <section className="space-y-3" aria-label={OUTSIDE_THE_PLAYBOOK}>
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="type-subheading">{OUTSIDE_THE_PLAYBOOK}</h3>
        <NativeSelect aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">Every kind</option>
          {kinds.map((k) => (
            <option key={k} value={k}>
              {KIND_WORDS[k] ?? label(k)}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect aria-label="Line" value={line} onChange={(e) => setLine(e.target.value)}>
          <option value="">Every line</option>
          {lines.map((l) => (
            <option key={l} value={l}>
              {label(l)}
            </option>
          ))}
        </NativeSelect>
      </div>
      <p className="text-muted-foreground">
        They move nothing in the tier or the score: each is left to the underwriter. Only what the playbook&apos;s
        reading spots counts as a flag.
      </p>
      {counted.length > 0 && <ul>{counted.map(item)}</ul>}
      {(run.web_findings.length > 0 || run.web_answers.length > 0) && (
        <div className="space-y-1">
          <h4 className="type-label">From the web</h4>
          <ul className="space-y-2 text-sm">
            {run.web_findings.map((w) => (
              <li key={w.id} className={cn("space-y-1", w.hidden && "text-muted-foreground")}>
                <p>
                  <PageLink url={w.url} title={w.title} evidence={w.evidence} />{" "}
                  {w.hidden && <Tag className="mr-1">Hidden</Tag>}
                  <span className="text-xs text-muted-foreground">
                    about {w.matched_name ?? <Unknown />}
                    {w.matched_is_insured ? ", the insured" : ", not the insured"} <AiMark />
                  </span>
                </p>
                {w.hidden && <p className="text-xs">Hidden: {w.hidden_reason ?? <Unknown />}</p>}
                {w.quote && <p className="text-xs text-muted-foreground">“{w.quote}”</p>}
                {w.evidence !== "verified" && (
                  <Marked kind="waiting" className="text-xs">
                    Source not found{w.why ? `: ${w.why}` : ""}
                  </Marked>
                )}
                <WrittenByAI model={model} writtenAt={run.requested_at}>
                  <p className="measure">{w.statement}</p>
                </WrittenByAI>
              </li>
            ))}
          </ul>
          <WebAnswers answers={run.web_answers} />
        </div>
      )}
      {apart.length > 0 && (
        <div className="space-y-1">
          <h4 className="type-label">Source not found ({apart.length})</h4>
          <p className="text-xs text-faint">Kept, and counts for nothing.</p>
          <ul>{apart.map(item)}</ul>
        </div>
      )}
    </section>
  );
}

// -- a run ---------------------------------------------------------------------------------------

/** A run's cost or cap at list prices: dollars and cents, since a run costs cents. */
const dollars = (value: string) => "$" + Number(value).toFixed(2);

function RunMeta({ run }: { run: AgentRun }) {
  const d = run.definition;
  return (
    <p className="text-xs text-muted-foreground">
      Started by {run.requested_by?.name ?? <Unknown />} {formatDateTime(run.requested_at)}
      {run.seconds !== null ? ` · took ${plural(run.seconds, "second")}` : ""} · cost{" "}
      {run.list_cost === null ? <Unknown /> : dollars(run.list_cost)} of a {dollars(run.run_cap)} cap · skill files
      version {run.skill_files_version ?? <Unknown />}
      {d ? ` · ${d.version}, ${d.model} at ${d.effort} effort, web ${d.web ? "on" : "off"}` : ""}
    </p>
  );
}

/** A sentence ending in one full stop, whether or not the API's words end in one. */
const sentence = (words: string) => words.replace(/[.\s]+$/, "") + ".";

/**
 * What went wrong with a run, in the API's words: a run that failed or stopped at its cap,
 * and also a finished run whose record of events could not be stored, which is never
 * silent. Only the latest run's notice is announced; an earlier one is read when opened.
 */
function RunNotice({ run, latest }: { run: AgentRun; latest: boolean }) {
  const ended = run.status === "failed" || run.status === "stopped_at_cap";
  if (!ended && !run.failure) return null;
  return (
    <Notice kind="failed" role={latest ? "alert" : undefined}>
      {sentence(run.failure ?? STATUS_WORDS[run.status])}
      {ended && run.findings.length > 0 && " Its earlier findings are kept."}
    </Notice>
  );
}

function RunCard({
  run,
  latest = false,
  submissionId,
  canHide,
  canGiveFeedback,
  onChanged,
}: {
  run: AgentRun;
  latest?: boolean;
  submissionId: string;
  canHide: boolean;
  canGiveFeedback: boolean;
  onChanged: (next: AgentView) => void;
}) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {run.status === "working" ? <Working>Working</Working> : <span className="type-label">{run.needs_review ? "Awaiting review" : STATUS_WORDS[run.status]}</span>}
      </div>
      <RunMeta run={run} />
      <RunNotice run={run} latest={latest} />
      <Steps run={run} />
      <Findings run={run} submissionId={submissionId} canHide={canHide} canGiveFeedback={canGiveFeedback} onChanged={onChanged} />
    </div>
  );
}

function SectionCard({
  section,
  reviewedVersion,
  refreshing,
  submissionId,
  canRun,
  canHide,
  canGiveFeedback,
  onRun,
  pending,
  onChanged,
}: {
  section: AgentSection;
  reviewedVersion: number;
  refreshing: boolean;
  submissionId: string;
  canRun: boolean;
  canHide: boolean;
  canGiveFeedback: boolean;
  onRun: (agent: AgentKind) => void;
  pending: boolean;
  onChanged: (next: AgentView) => void;
}) {
  const [latest, ...earlier] = section.runs;
  const review = useMutation({
    mutationFn: (decision: "accept" | "cancel") => {
      if (!latest) throw new Error("Review not available");
      return api.reviewRun(submissionId, latest.id, decision, reviewedVersion);
    },
    onSuccess: onChanged,
  });
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
        <div className="space-y-1">
          <CardTitle>{section.label}</CardTitle>
          <p className="text-xs text-muted-foreground">{section.lines.map(label).join(", ") || "No line of its kind now"}</p>
        </div>
        {canRun && latest && latest.status !== "working" && (
          <Button variant="outline" size="sm" disabled={pending} onClick={() => onRun(section.agent)}>
            Run {section.label.toLowerCase()} again
          </Button>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {latest ? (
          <RunCard run={latest} latest submissionId={submissionId} canHide={canHide} canGiveFeedback={canGiveFeedback} onChanged={onChanged} />
        ) : (
          <p className="text-muted-foreground">Not run yet.</p>
        )}
        {latest?.needs_review && (
          <Notice kind="waiting">Review the sources and line of each finding before replacing earlier evidence.</Notice>
        )}
        {canRun && (latest?.needs_review || latest?.can_stop) && (
          <Button variant="outline" size="sm" disabled={review.isPending || (latest.needs_review && refreshing)}
            onClick={() => review.mutate(latest.can_stop ? "cancel" : "accept")}>
            {latest.can_stop ? "Stop review" : "Accept reviewed evidence"}
          </Button>
        )}
        {review.error && <Notice kind="failed">{review.error.message}</Notice>}
        {earlier.length > 0 && (
          <details className="space-y-3">
            <summary className="cursor-pointer text-sm text-link underline">{plural(earlier.length, "earlier run")}</summary>
            {earlier.map((run) => (
              <div key={run.id} className="border-t pt-3">
                <RunCard run={run} submissionId={submissionId} canHide={canHide} canGiveFeedback={canGiveFeedback} onChanged={onChanged} />
              </div>
            ))}
          </details>
        )}
      </CardContent>
    </Card>
  );
}

function runLabel(sections: AgentSection[]): string {
  if (sections.length === 2) return "Run both agents";
  return `Run ${sections[0]?.label.toLowerCase() ?? "the underwriter agent"}`;
}

export function AgentPanel({ submission: s, can }: PanelProps) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const view = useQuery({
    queryKey: ["agent", s.id],
    queryFn: () => loadAgent(s.id),
    refetchInterval: (query) => (working(query.state.data) ? 3000 : false),
  });
  const reviewedVersion = view.data?.submission_version;
  const awaiting = view.data?.agents.some((a) => a.runs[0]?.needs_review);
  useEffect(() => {
    if (!awaiting || reviewedVersion === undefined || reviewedVersion === s.version) return;
    // Completion is recorded by a worker. Fetch the older half of the screen before
    // asking the person to decide. A subsequent edit still meets the version guard.
    const key = reviewedVersion > s.version ? "submission" : "agent";
    void queryClient.invalidateQueries({ queryKey: [key, s.id] });
  }, [awaiting, reviewedVersion, s.version, s.id, queryClient]);
  const set = (next: AgentView) => {
    seen.set(s.id, next.has_runs);
    queryClient.setQueryData(["agent", s.id], next);
    void queryClient.invalidateQueries({ queryKey: ["activity", s.id] });
  };
  const run = useMutation({ mutationFn: (agent?: AgentKind) => api.runAgent(s.id, agent), onSuccess: set });
  if (view.isError) return <Failed what="the underwriter agent" error={view.error} />;
  if (!view.data) return <Loading what="the underwriter agent" />;
  const data = view.data;
  const canRun = can("run_agent");
  const canHide = can("hide_agent_finding");
  const canGiveFeedback = user?.permissions.includes("feedback:give") ?? false;
  const refused = refusedHere(s, ["run_agent"]);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        {canRun && (
          <Button onClick={() => run.mutate(undefined)} disabled={run.isPending || working(data)}>
            {runLabel(data.agents)}
          </Button>
        )}
        {run.isPending && <Working>Starting</Working>}
        {refused && <span className="text-sm text-muted-foreground">{refused}</span>}
        <span className="text-xs text-muted-foreground">The agent reads, reconciles and records findings. It decides nothing and changes no value.</span>
      </div>
      {run.error && (
        <Notice kind="failed" role="alert">
          {run.error.message}
        </Notice>
      )}
      {data.not_started.map((n) => (
        <Notice key={n.agent} kind="held">
          {label(n.agent)} agent not started: {n.reason}
        </Notice>
      ))}
      <div className={cn(data.agents.length > 1 && "columns-[560px] gap-4", "[&>*]:mb-4 [&>*]:break-inside-avoid")}>
        {data.agents.map((section) => (
          <SectionCard
            key={section.agent}
            section={section}
            reviewedVersion={data.submission_version}
            refreshing={s.version !== data.submission_version}
            submissionId={s.id}
            canRun={canRun}
            canHide={canHide}
            canGiveFeedback={canGiveFeedback}
            onRun={(agent) => run.mutate(agent)}
            pending={run.isPending}
            onChanged={set}
          />
        ))}
      </div>
    </div>
  );
}

AgentPanel.queries = (id: string) => [{ queryKey: ["agent", id] as const, queryFn: () => loadAgent(id) }];

export const AGENT_TOPIC: Topic = {
  key: "agent",
  label: "Underwriter agent",
  content: AgentPanel,
  // Greyed until a run can exist: a run is started only once triaged, so a file still
  // before triage has none. After that the topic stays open, for the runs it holds or
  // the run it offers (a reload knows nothing of what was seen before).
  hasData: (s) => offered(s, "run_agent") || seen.get(s.id) === true || !BEFORE_TRIAGE.includes(s.stage),
};

// -- the web, in the Findings topic ------------------------------------------------------------

/**
 * The web findings of the agents' current runs, for the Findings topic's "Web" group: the
 * page's address and title, the name it was matched to and whether that is the insured,
 * and "nothing found" as such. Hidden as any outside finding is.
 */
export function WebFindingsCard({ submission: s, can }: PanelProps) {
  const queryClient = useQueryClient();
  const view = useQuery({ queryKey: ["agent", s.id], queryFn: () => loadAgent(s.id) });
  const [hiding, setHiding] = useState<string | null>(null);
  const hide = useMutation({
    mutationFn: ({ id, hidden, reason }: { id: string; hidden: boolean; reason: string }) =>
      api.hideFinding(s.id, id, hidden, reason),
    onSuccess: () => {
      setHiding(null);
      void queryClient.invalidateQueries({ queryKey: ["agent", s.id] });
    },
  });
  const current = (view.data?.agents ?? []).flatMap((a) => a.runs.filter((r) => r.is_current));
  const found = current.flatMap((r) =>
    r.web_findings.map((w) => ({ ...w, model: r.definition?.model ?? "the agent", writtenAt: r.requested_at })),
  );
  const answers = current.flatMap((r) => r.web_answers);
  if (!view.data || (found.length === 0 && answers.length === 0)) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Web</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-xs text-faint">Found by the underwriter agent's web search. Never a fact.</p>
        <ul className="space-y-3 text-sm">
          {found.map((w) => (
            <li key={w.id} className={cn("space-y-1", w.hidden && "text-muted-foreground")}>
              <p>
                <PageLink url={w.url} title={w.title} evidence={w.evidence} />
                {w.hidden && <Tag className="ml-2">Hidden</Tag>}
              </p>
              <p className="text-xs text-muted-foreground">
                {/* With no title the link already reads as its address. */}
                {w.title && w.url ? `${w.url} · ` : ""}matched to {w.matched_name ?? <Unknown />}
                {w.matched_is_insured ? " (the insured)" : " (not the insured)"} <AiMark />
              </p>
              {w.evidence !== "verified" && (
                <Marked kind="waiting" className="text-xs">
                  Source not found{w.why ? `: ${w.why}` : ""}: counts for nothing
                </Marked>
              )}
              <WrittenByAI model={w.model} writtenAt={w.writtenAt}>
                <p className="measure">{w.statement}</p>
              </WrittenByAI>
              {w.hidden && <p className="text-xs">Hidden: {w.hidden_reason}</p>}
              {can("hide_finding") && hiding !== w.id && (
                <Button variant="ghost" size="sm" onClick={() => setHiding(w.id)}>
                  {w.hidden ? "Show again" : "Hide: not this insured"}
                </Button>
              )}
              {hiding === w.id && (
                <ReasonForm
                  label={w.hidden ? "Why show it again" : "Why hide this finding"}
                  confirm={w.hidden ? "Show" : "Hide"}
                  pending={hide.isPending}
                  onSubmit={(reason) => hide.mutate({ id: w.id, hidden: !w.hidden, reason })}
                  onCancel={() => setHiding(null)}
                />
              )}
            </li>
          ))}
        </ul>
        <WebAnswers answers={answers} />
        {hide.error && (
          <Notice kind="failed" role="alert">
            {hide.error.message}
          </Notice>
        )}
      </CardContent>
    </Card>
  );
}

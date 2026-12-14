/**
 * The summary card at the top of the overview (docs/screens.md section 3):
 * text a model wrote, inside the "Written by AI" label with the model and the time.
 * Every sentence shown passed the API's checks (its sources exist and its figures equal
 * theirs) and opens the sources it cites. With no model configured it says so and shows
 * nothing else.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { FeedbackControl } from "@/components/ui/feedback";
import { Notice, Working } from "@/components/ui/marks";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import {
  api,
  type SubmissionDetail,
  type SummarySection,
  type SummarySections,
  type SummarySentence,
  type SummarySource,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, label, plural } from "@/lib/format";
import { topicSearch } from "@/lib/url-state";

import type { OverviewCard, PanelProps } from "./shared";

const SECTION_WORDS: Record<SummarySection, string> = {
  exposure: "Exposure",
  financials: "Financials",
  claims: "Claims",
  flags: "Flags",
};

/** Where a cited source is shown in the submission file. */
function sourceLink(submissionId: string, source: SummarySource): string {
  const file = `/submissions/${submissionId}`;
  switch (source.kind) {
    case "fact":
      return `${file}/review`;
    case "claim":
      return `${file}${topicSearch("loss_runs", { claim: String(source.ref.loss_id ?? "") })}`;
    case "grid":
      return `${file}?topic=loss_runs`;
    case "score":
    case "rule":
    case "note":
      return `${file}?topic=triage`;
    case "finding":
      return `${file}?topic=workplace_safety`;
    case "missing":
      return `${file}?topic=findings`;
    case "exposure":
      return `${file}?topic=liability_classes`;
    case "flag": // a flag a model spotted for the playbook
      return `${file}?topic=triage`;
  }
}

/**
 * A sentence's text with every number the API's check matched to a cited source set apart
 * in the figure role (depth contract 19, K10 and K11): the positions come with the
 * sentence; the screen never looks for numbers itself. Dates, names and references are
 * not numbers to the check and stay plain. Emphasis a model wrote of its own is plain text.
 */
export function SentenceText({ sentence }: { sentence: SummarySentence }) {
  // The API counts positions in characters (code points), not UTF-16 units: a character
  // outside the basic plane before a number must not shift it.
  const chars = Array.from(sentence.text);
  const slice = (from: number, to?: number) => chars.slice(from, to).join("");
  const parts: ReactNode[] = [];
  let at = 0;
  for (const { start, end } of sentence.numbers ?? []) {
    // Positions out of order or outside the text are not drawn (never a guess).
    if (start < at || end > chars.length || start >= end) continue;
    parts.push(slice(at, start));
    parts.push(
      <span key={start} className="type-figure">
        {slice(start, end)}
      </span>,
    );
    at = end;
  }
  parts.push(slice(at));
  return <span>{parts}</span>;
}

function Sentence({
  sentence,
  sources,
  submissionId,
}: {
  sentence: SummarySentence;
  sources: SummarySections["sources"];
  submissionId: string;
}) {
  const [open, setOpen] = useState(false);
  const cited = sentence.cites.map((id) => [id, sources[id]] as const).filter(([, s]) => s);
  return (
    <li>
      <SentenceText sentence={sentence} />{" "}
      <button
        type="button"
        className="link text-xs text-muted-foreground"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {open ? "hide sources" : `${plural(cited.length, "source")}`}
      </button>
      {open && (
        <ul className="mt-1 mb-2 space-y-0.5 border-l pl-3 text-xs text-muted-foreground animate-enter">
          {cited.map(([id, source]) => (
            <li key={id}>
              <Link to={sourceLink(submissionId, source!)} className="link">
                {source!.kind === "note" ? "Appetite guide note · Needs review" : source!.label}
              </Link>
              : {source!.text}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function Sentences({
  items,
  sections,
  submissionId,
}: {
  items: SummarySentence[];
  sections: SummarySections;
  submissionId: string;
}) {
  return (
    <ul className="space-y-1">
      {items.map((sentence, index) => (
        <Sentence key={index} sentence={sentence} sources={sections.sources} submissionId={submissionId} />
      ))}
    </ul>
  );
}

function SummaryBody({ sections, submissionId }: { sections: SummarySections; submissionId: string }) {
  const [chosen, setLine] = useState("");
  // After the summary is written again its lines may differ: fall back to the first.
  const line = sections.lines.some((l) => l.line === chosen) ? chosen : (sections.lines[0]?.line ?? "");
  const shown = sections.lines.find((l) => l.line === line);
  return (
    <div className="space-y-3">
      <Sentences items={sections.opening} sections={sections} submissionId={submissionId} />
      {sections.lines.length > 0 && (
        <div className="space-y-2">
          <div role="group" aria-label="By line" className="flex flex-wrap gap-1">
            {sections.lines.map((l) => (
              <Button
                key={l.line}
                variant="ghost"
                size="sm"
                aria-pressed={l.line === line}
                className={l.line === line ? "bg-accent" : undefined}
                onClick={() => setLine(l.line)}
              >
                {label(l.line)}
              </Button>
            ))}
          </div>
          {shown && (
            <dl className="space-y-2 animate-enter" key={shown.line}>
              {(Object.keys(SECTION_WORDS) as SummarySection[])
                .filter((key) => shown[key].length > 0)
                .map((key) => (
                  <div key={key}>
                    <dt className="text-xs text-faint">{SECTION_WORDS[key]}</dt>
                    <dd>
                      <Sentences items={shown[key]} sections={sections} submissionId={submissionId} />
                    </dd>
                  </div>
                ))}
            </dl>
          )}
        </div>
      )}
      {sections.missing.length > 0 && (
        <div>
          <p className="text-xs text-faint">Missing</p>
          <Sentences items={sections.missing} sections={sections} submissionId={submissionId} />
        </div>
      )}
    </div>
  );
}

function SummaryCard({ submission: s, can }: PanelProps) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const view = useQuery({ queryKey: ["summary", s.id], queryFn: () => api.summary(s.id) });
  const write = useMutation({
    mutationFn: () => api.writeSummary(s.id),
    onSuccess: (next) => {
      queryClient.setQueryData(["summary", s.id], next);
      void queryClient.invalidateQueries({ queryKey: ["activity", s.id] });
    },
  });
  const data = view.data;
  const summary = data?.summary ?? null;
  const sections = summary?.sections as SummarySections | undefined;
  const canWrite = can("write_summary") && data?.model_configured;

  return (
    // Two columns wide only when there is a summary to read; otherwise one line of words
    // in a box as tall as the score beside it (Step 3b).
    <Card className={summary ? "md:col-span-2" : "self-start"}>
      <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
        <CardTitle>Summary</CardTitle>
        {canWrite && (
          <span className="inline-flex items-center gap-2">
            {write.isPending && <Working>Writing</Working>}
            <Button variant="outline" size="sm" onClick={() => write.mutate()} disabled={write.isPending}>
              {summary ? "Write it again" : "Write the summary"}
            </Button>
          </span>
        )}
      </CardHeader>
      <CardContent className="space-y-3">
        {view.isError && (
          <Notice kind="failed" role="alert">
            Could not load the summary: {view.error.message}
          </Notice>
        )}
        {write.error && (
          <Notice kind="failed" role="alert">
            {write.error.message}
          </Notice>
        )}
        {!data ? (
          !view.isError && (
            <p className="text-muted-foreground">
              <Working>Loading…</Working>
            </p>
          )
        ) : !summary || !sections ? (
          <p className="text-muted-foreground">
            {data.model_configured
              ? "No summary has been written yet."
              : "AI summary unavailable here. See Key figures and Findings."}
          </p>
        ) : (
          <>
            {summary.stale_since && (
              <Notice kind="waiting">
                A value it cites has changed since it was written ({formatDateTime(summary.stale_since)}).
                {canWrite ? " Write it again to bring it up to date." : ""}
              </Notice>
            )}
            {sections.rewritten && (
              // written again by the scheduled work after a cited value changed; never silently.
              <p className="text-xs text-faint">
                Updated automatically after a cited value changed ({formatDateTime(sections.rewritten.after)}).
              </p>
            )}
            <WrittenByAI model={summary.model} writtenAt={summary.written_at}>
              <div className="measure">
                <SummaryBody sections={sections} submissionId={s.id} />
              </div>
            </WrittenByAI>
            <details className="type-meta">
              <summary className="link w-fit cursor-pointer">
                About this summary
                {sections.dropped > 0 && ` · ${sections.dropped} sentence${sections.dropped === 1 ? " was" : "s were"} dropped`}
              </summary>
              <p>{data.requested_by ? `Requested by ${data.requested_by}.` : "Written when review began."} Each
                sentence cites a source and its figures match the source.
                {sections.limited && " Each section has a length limit."}
              </p>
            </details>
            {user?.permissions.includes("feedback:give") && (
              <FeedbackControl subjectType="summary" subjectId={summary.id} given={data.my_feedback} key={summary.id} />
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}
SummaryCard.queries = (id: string) => [{ queryKey: ["summary", id], queryFn: () => api.summary(id) }];

const REVIEWED_STAGES = new Set(["in_review", "ready_for_rating", "bound", "lost", "withdrawn", "declined"]);

/** Shown from review on: the summary is written on entering review. */
export const SUMMARY_CARD: OverviewCard = {
  key: "summary",
  card: SummaryCard,
  shows: (s: SubmissionDetail) => REVIEWED_STAGES.has(s.stage),
};

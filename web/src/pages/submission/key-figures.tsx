/**
 * The Key figures card on the overview (depth contract 19, K5 to K9;
 * docs/screens.md section 12): the figures that matter to triage and to the decision,
 * read before the summary's sentences. First the submission's own three, then one row
 * group for each line asked for: what was asked for, the exposure and the losses over
 * five policy years. Every cell is stacked, the figure over a small line of its label and
 * counts.
 *
 * Every figure, its words, what is unknown and what is out of line come from the API;
 * this card formats them and works out nothing. A value not supplied reads "unknown" and
 * is counted in the head. Highlighting is rank and place, not colour: the only signal is
 * a figure read by an appetite rule that fired Undesirable or a playbook rule that raised a
 * red flag, drawn as the out-of-line number with the rule's word, opening the rule. Each figure opens the topic it lives in.
 */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";

import { Card, CardBleed, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { AiMark, HotNumber, Notice, RuleMark, Working } from "@/components/ui/marks";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  api,
  type AmountSum,
  type KeyFigure,
  type KeyFigureOutOfLine,
  type KeyFigureUnit,
  type KeyFigures,
  type SubmissionDetail,
} from "@/lib/api";
import { plural } from "@/lib/format";
import { topicSearch } from "@/lib/url-state";

import { EXPOSURE_TOPIC } from "./exposure";
import { PROPERTY_EXPOSURES_TOPIC } from "./property";
import { RISK_TOPICS } from "./risk";
import { formatMeasure } from "./risk/rows";
import { hasDataFor, type OverviewCard, type PanelProps, type Topic } from "./shared";

// The topics a figure opens that may have nothing for a file (greyed, not on the page),
// with their parts, which a figure may open as it opens a topic. Coverages and Named
// insureds are always there.
const MAY_BE_EMPTY = [EXPOSURE_TOPIC, ...RISK_TOPICS, PROPERTY_EXPOSURES_TOPIC].flatMap((topic: Topic) => [
  topic,
  ...(topic.parts ?? []),
]);

/** Whether the topic or part a figure opens is on this file's page, so the link leads somewhere. */
function opens(topic: string, submission: SubmissionDetail): boolean {
  const found = MAY_BE_EMPTY.find((x) => x.key === topic);
  return !found || hasDataFor(found, submission);
}

const keyFiguresQuery = (id: string) => ({
  queryKey: ["key-figures", id],
  queryFn: () => api.keyFigures(id),
  // Read again whenever the overview is drawn again: a value confirmed or a row removed
  // on a topic changes the figures.
  staleTime: 0,
});

// The answers a figure is read from. When one of them is read again after a change (a
// value confirmed, a row removed, a re-score), the card is read again too.
const READ_FROM = new Set(["submission", "triage", "exposure", "losses", "property", "named-insureds"]);

function useReadAgainWithItsSources(id: string) {
  const queryClient = useQueryClient();
  useEffect(() => {
    // Several answers are read again together after one change: the card once for all.
    let pending: ReturnType<typeof setTimeout> | undefined;
    const unsubscribe = queryClient.getQueryCache().subscribe((event) => {
      if (event.type !== "updated" || event.action.type !== "success") return;
      const [kind, of] = event.query.queryKey as [string, unknown];
      // Only a read again, not the first read of the page.
      if (of !== id || !READ_FROM.has(kind) || event.query.state.dataUpdateCount < 2) return;
      clearTimeout(pending);
      pending = setTimeout(
        () => void queryClient.invalidateQueries({ queryKey: ["key-figures", id] }, { cancelRefetch: false }),
        250,
      );
    });
    return () => {
      clearTimeout(pending);
      unsubscribe();
    };
  }, [queryClient, id]);
}

/** An amount in its unit's words: the Exposure topic's own for its measures. */
function formatAmount(value: string, unit: KeyFigureUnit): string {
  if (unit === "days") return plural(Number(value), "day");
  if (unit === "years") return plural(Number(value), "year");
  return formatMeasure(value, unit);
}

/** Nothing known: no value and no known part. */
function isUnknown(amount: AmountSum): boolean {
  return amount.value === null && amount.known === null;
}

/** One amount as written in the cell: the value, "at least" the known part, or unknown. */
function amountText(amount: AmountSum, unit: KeyFigureUnit): string {
  if (amount.value !== null) return formatAmount(amount.value, unit);
  if (amount.known !== null) return `at least ${formatAmount(amount.known, unit)}`;
  return "unknown";
}

/** Where the Triage topic shows what put a figure out of line: a red flag under its playbook passage. */
function ruleAnchor(out: KeyFigureOutOfLine): string {
  if (out.kind === "playbook") return out.passage_id ? `playbook-${out.passage_id}` : "score";
  return `rule-${out.rule_id}`;
}

/** The rule that put a figure out of line: its tier's word, opening the rule and its passage. */
function RuleTag({ figure, submissionId }: { figure: KeyFigure; submissionId: string }) {
  const out = figure.out_of_line!;
  const gave = {
    outcome: out.tier,
    tier: out.kind === "appetite" && out.tier === "decline" ? "undesirable" : null,
    on_submission: out.on_submission ?? false,
    word: out.word,
  };
  return (
    <Link
      to={`/submissions/${submissionId}?topic=triage#${ruleAnchor(out)}`}
      title={`${out.rule_name}: ${out.words}`}
      aria-label={`${out.word}: ${out.rule_name}. ${out.words} Open the rule`}
    >
      <RuleMark rule={gave} chip />
    </Link>
  );
}

/** The figure, opening its topic; plain when the topic has nothing for this file. */
function FigureLink({ to, children }: { to: string | null; children: ReactNode }) {
  if (to === null) return <span className="type-metric">{children}</span>;
  return (
    <Link to={to} className="type-metric hover:underline">
      {children}
    </Link>
  );
}

/**
 * One figure, stacked: the figure in the metric role over its label and counts. `meta`
 * replaces the label where the column's head already names it (the losses).
 */
export function Figure({
  figure,
  submission,
  meta,
}: {
  figure: KeyFigure;
  submission: SubmissionDetail;
  meta?: string;
}) {
  const submissionId = submission.id;
  const unknown = figure.amounts.every(isUnknown);
  const pieces = figure.amounts.map((a) => amountText(a, figure.unit));
  const mark = figure.unconfirmed && !unknown ? <AiMark className="ml-1" /> : null;
  // Each amount whole on its line; a pair may wrap after its slash. The AI mark stays
  // with the last amount.
  const amounts = pieces.map((piece, i) => (
    <Fragment key={i}>
      {i > 0 && " "}
      <span className="whitespace-nowrap">
        {piece}
        {i < pieces.length - 1 ? " /" : mark}
      </span>
    </Fragment>
  ));
  // Rows whose amount is unknown in an "at least" total: said with the label (K5).
  const missing = figure.amounts.reduce((n, a) => n + (a.value === null && a.known !== null ? a.unknown : 0), 0);
  const words = [meta ?? figure.label, missing > 0 ? `${missing} unknown` : null, meta === undefined ? figure.note : null]
    .filter(Boolean)
    .join(", ");
  return (
    <div className="min-w-0" data-figure={figure.key}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <FigureLink to={opens(figure.topic, submission) ? `/submissions/${submissionId}${topicSearch(figure.topic)}` : null}>
          {unknown ? (
            // Unknown stays unknown, in the faint ink, even when a rule read it.
            <span className="text-faint">unknown</span>
          ) : figure.out_of_line ? (
            <>
              <HotNumber>{pieces.join(" / ")}</HotNumber>
              {mark}
            </>
          ) : (
            amounts
          )}
        </FigureLink>
        {figure.out_of_line && <RuleTag figure={figure} submissionId={submissionId} />}
      </div>
      <p className="type-meta">{words}</p>
    </div>
  );
}

function Figures({ figures, submission }: { figures: KeyFigure[]; submission: SubmissionDetail }) {
  return (
    <div className="flex flex-wrap gap-x-6 gap-y-3">
      {figures.map((f) => (
        <Figure key={f.key} figure={f} submission={submission} />
      ))}
    </div>
  );
}

function LinesTable({ data, submission }: { data: KeyFigures; submission: SubmissionDetail }) {
  const [expanded, setExpanded] = useState(false);
  const exceptions = data.lines.some((line) =>
    [...line.asked_for, ...line.exposure].some((f) =>
      f.out_of_line || f.amounts.some((amount) => amount.value === null || amount.unknown > 0),
    ),
  );
  // An exception must never disappear behind the disclosure, including after a refresh.
  const show = expanded || exceptions;
  return (
    <>
      {!exceptions && (
        <button type="button" className="link" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          {expanded ? "Hide" : "Show"} limits and exposures
        </button>
      )}
      <CardBleed>
        <Table aria-label="Key figures by line">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              {show ? (
                <>
                  <TableHead className="whitespace-normal">Asked for</TableHead>
                  <TableHead className="whitespace-normal">Exposure</TableHead>
                </>
              ) : <TableHead>Line</TableHead>}
              <TableHead className="whitespace-normal">Losses, 5 policy years</TableHead>
            </TableRow>
          </TableHeader>
          {data.lines.map((line) => (
            <TableBody key={line.line} aria-label={line.label}>
              {show && (
                <TableRow className="border-0 hover:bg-transparent">
                  <th colSpan={3} scope="rowgroup" className="px-4 pt-3 text-left type-value">
                    {line.label}
                  </th>
                </TableRow>
              )}
              <TableRow className="hover:bg-transparent">
                {show ? (
                  <>
                    <TableCell className="pt-1">
                      <Figures figures={line.asked_for} submission={submission} />
                    </TableCell>
                    <TableCell className="pt-1">
                      <Figures figures={line.exposure} submission={submission} />
                    </TableCell>
                  </>
                ) : <th scope="row" className="px-4 text-left type-value">{line.label}</th>}
                <TableCell className={show ? "pt-1" : undefined}>
                  <Figure figure={line.losses} submission={submission} meta={line.losses.note ?? ""} />
                </TableCell>
              </TableRow>
            </TableBody>
          ))}
        </Table>
      </CardBleed>
    </>
  );
}

function KeyFiguresCard({ submission: s, openedWithFigures }: PanelProps) {
  const found = useQuery({ ...keyFiguresQuery(s.id), refetchOnMount: !openedWithFigures });
  useReadAgainWithItsSources(s.id);
  const data = found.data;
  return (
    <Card aria-labelledby="key-figures-title">
      <CardHeader>
        <CardTitle id="key-figures-title">Key figures</CardTitle>
        {data && (
          <span className="type-meta">
            {data.unknown > 0 && `${data.unknown} unknown · `}
            {data.losses_basis}
          </span>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {found.isPending && <Working>Loading…</Working>}
        {found.isError && <Notice kind="failed">Could not load the key figures: {found.error.message}</Notice>}
        {data && <Figures figures={data.submission} submission={s} />}
        {data && data.lines.length > 0 && <LinesTable data={data} submission={s} />}
      </CardContent>
    </Card>
  );
}
KeyFiguresCard.queries = (id: string) => [keyFiguresQuery(id)];

/** After the Score card and before the Summary (K7), on every file: it holds what was asked for. */
export const KEY_FIGURES_CARD: OverviewCard = { key: "key_figures", card: KeyFiguresCard };

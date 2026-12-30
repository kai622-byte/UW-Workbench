/**
 * Triage in the submission file (docs/screens.md sections 3 and 4): the Triage topic,
 * with the three readings apart (depth contract section 20): the appetite tier as the
 * average of the lines' tiers, the score from 50, and the likelihood to bind; the decisions at
 * triage, the missing values a person can give, and how the score is worked out; and the
 * score card on the overview. Every word about a rule or a reason comes from the API,
 * worded by code; every decision is the API's to allow.
 */

import { Marks, Unsaved, WhatChanged } from "@/components/what-changed";
import { fromScoring, useChange } from "@/lib/use-change";
import { BelowScore, ScoreLabel, StopsCheck } from "./ai-check";
import { fullStop, pair, scoreText, tierText, useLastChange, type Words } from "@/lib/what-changed";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { Fragment, useEffect, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation } from "react-router";

import { Next } from "@/components/next";
import { Button } from "@/components/ui/button";
import { Card, CardBleed, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { FeedbackControl } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import {
  isFilledTier,
  LineTierMark,
  LineTierWord,
  Marked,
  Notice,
  RuleMark,
  Tag,
  TierMark,
  Working,
  type FilledTier,
} from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type Enterable,
  type FlagScore,
  type GroupRecord,
  type Line,
  type ModelPart,
  type Reason,
  type ReasonMark,
  type RuleApplied,
  type ScoreComponent,
  type ScoreState,
  type SubmissionDetail,
  type Tier,
  type TierReading,
  type Triage,
  type TriageLine,
  type LikelihoodToBind,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { firstLower, formatAsReported, formatDate, formatDateTime, lineCode, plural } from "@/lib/format";
import { SCORE_STATE_MARK, TIER_MARK } from "@/lib/status";
import { useTopicLink } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { Failed } from "@/components/ui/states";
import { BROKER_REQUESTS, goesOn, missingNames, triageWords, waitsOnOthers, whose } from "@/lib/next-step";

import { useDecision } from "./decide";
import { Ended, Way } from "./first-card";
import { waitingQuery } from "./risk/waiting";
import { FlagsHint, openPart, SpottedFlags, useReading } from "./flags";
import { refusedHere, type OverviewCard, type PanelProps, type Topic } from "./shared";

// -- words and marks, shared with the work queue -------------------------------------------

export const TIER_WORDS: Record<Tier, string> = {
  preferred: "Preferred",
  considered: "Considered",
  undesirable: "Undesirable",
  na: "N/A",
  attractive: "Attractive",
  caution: "Caution",
  adverse: "Adverse",
  none: "Unknown",
};

export const STATE_WORDS: Record<ScoreState, string> = {
  scored: "Scored",
  needs_information: "Needs information",
  decline_suggested: "Decline suggested",
};

/** A score as people read it: a whole number. */
export function wholeScore(value: string | null): string {
  return value === null ? "unknown" : String(Math.round(Number(value)));
}

/**
 * The submission's tier with its word: the appetite guide's four in their own fills,
 * unknown plainly; a score kept from the earlier structure keeps its word and its earlier
 * chip. A line's tier is `LineTierWord`.
 */
export function TierWords({ tier, className }: { tier: Tier; className?: string }) {
  if (isFilledTier(tier) || tier === "none") return <TierMark tier={tier} className={className} />;
  return (
    <Tag kind={TIER_MARK[tier]} className={className}>
      {TIER_WORDS[tier]}
    </Tag>
  );
}

/** A state in fewer words, for a narrow column; the full words stay for screen readers. */
const STATE_SHORT: Record<ScoreState, string> = {
  scored: "Scored",
  needs_information: "Needs info",
  decline_suggested: "Decline?",
};

/**
 * The number, or "Needs information" / "Decline suggested" in its place. `figure` is the
 * number's type role; `className` goes on whichever is shown. `short` words the chip for
 * a narrow column, with the full words on hover (unless `hint` is false, where the caller
 * shows them itself) and for screen readers.
 */
export function ScoreWords({
  state,
  value,
  figure,
  className,
  short = false,
  hint = true,
}: {
  state: ScoreState;
  value: string | null;
  figure?: "type-score" | "type-metric" | "type-value";
  className?: string;
  short?: boolean;
  hint?: boolean;
}) {
  if (state === "scored") return <span className={cn("tabular-nums", figure, className)}>{wholeScore(value)}</span>;
  const full = STATE_WORDS[state];
  const words = short ? STATE_SHORT[state] : full;
  if (words === full) return <Tag kind={SCORE_STATE_MARK[state]} className={className}>{full}</Tag>;
  return (
    <Tag kind={SCORE_STATE_MARK[state]} className={className} title={hint ? full : undefined}>
      <span aria-hidden>{words}</span>
      <span className="sr-only">{full}</span>
    </Tag>
  );
}

/** Thumbs up or down on a score, for the roles that may give feedback. */
function ScoreFeedback({ scoreId, given }: { scoreId: string; given: Triage["my_feedback"] }) {
  const { user } = useAuth();
  if (!user?.permissions.includes("feedback:give")) return null;
  return <FeedbackControl subjectType="score" subjectId={scoreId} given={given} className="ml-auto" key={scoreId} />;
}

/** Where a reason's evidence is on the Triage topic. */
export function reasonAnchor(link: string | null): string | null {
  if (!link) return null;
  const [kind, target] = link.split(":");
  if (kind === "rule" && target) return `rule-${target}`;
  if (kind === "profitability" && target) return `line-${target}`;
  if (kind === "broker") return "likelihood_to_bind";
  if (kind === "playbook" && target) return `playbook-${target}`;
  if (kind === "component" && target) return `component-${target}`;
  if (kind === "tier") return "tier";
  if (kind === "missing") return "missing";
  return null;
}



const SIGN = (helps: boolean | null) => (helps === true ? "+" : helps === false ? "−" : "·");

const REASON_PARTS: [string, (factor: string) => boolean][] = [
  ["Appetite tier", (f) => f === "tier" || f === "appetite"],
  ["Score", (f) => f === "flags" || f === "hit_ratio" || f === "profitability"],
  ["Likelihood to bind", (f) => f === "likelihood_to_bind"],
];

type DrawnMark = { start: number; end: number; tier: FilledTier; line: string | null };

/**
 * A reason's marks when every one can be drawn: in order, apart, inside the text and of a
 * tier with a fill. One that cannot leaves the reason its plain sentence, whole.
 */
function drawable(chars: string[], marks: ReasonMark[] | undefined): DrawnMark[] {
  const drawn: DrawnMark[] = [];
  let at = 0;
  for (const { start, end, tier, line } of marks ?? []) {
    if (!Number.isInteger(start) || !Number.isInteger(end) || start < at || end <= start || end > chars.length) return [];
    if (!isFilledTier(tier)) return [];
    drawn.push({ start, end, tier, line: line ?? null });
    at = end;
  }
  return drawn;
}

/**
 * A reason's sentence with each tier the API marked in it drawn: a line's tier as the line's
 * short name and the tier's word in the tier's colour, the submission's tier as its filled
 * mark. The hover text and the name a screen reader gives are the words each stands for, so
 * the line's full name is one hover away and the sentence reads as written. The positions
 * come with the reason; the screen never looks for a tier's word.
 */
function ReasonText({ reason }: { reason: Reason }) {
  const chars = Array.from(reason.text);
  const marks = drawable(chars, reason.marks);
  if (marks.length === 0) return <>{reason.text}</>;
  const slice = (from: number, to?: number) => chars.slice(from, to).join("");
  const parts: ReactNode[] = [];
  let at = 0;
  for (const mark of marks) {
    const words = slice(mark.start, mark.end);
    parts.push(slice(at, mark.start));
    parts.push(
      mark.line ? (
        <LineTierWord
          key={mark.start}
          tier={mark.tier}
          label={lineCode(mark.line)}
          role="img"
          aria-label={words}
          title={words}
        />
      ) : (
        <TierMark key={mark.start} tier={mark.tier} role="img" aria-label={words} title={words} inText />
      ),
    );
    at = mark.end;
  }
  parts.push(slice(at));
  return <>{parts}</>;
}

/**
 * Reasons in short lists, one for each reading: the appetite tier, the score and the
 * likelihood to bind. Each leads to its evidence on the Triage topic when `submissionId` is given.
 * `marked` draws the tiers the API marked in a reason as tier marks: the overview's Score
 * card alone (plan section 14, point 72); everywhere else a reason is its plain sentence.
 */
export function ReasonLists({
  reasons,
  submissionId,
  marked = false,
  className,
}: {
  reasons: Reason[];
  submissionId?: string;
  marked?: boolean;
  className?: string;
}) {
  const parts: [string, Reason[]][] = REASON_PARTS.map(([title, test]) => [title, reasons.filter((r) => test(r.factor))]);
  const other = reasons.filter((r) => !REASON_PARTS.some(([, test]) => test(r.factor)));
  if (other.length > 0) parts.push(["Other", other]);
  return (
    <div className={cn("space-y-2", className)}>
      {parts
        .filter(([, items]) => items.length > 0)
        .map(([title, items]) => (
          <div key={title}>
            <p className="text-xs text-faint">{title}</p>
            <ul className="mt-0.5 space-y-0.5">
              {items.map((reason, index) => {
                const anchor = reasonAnchor(reason.link);
                return (
                  <li key={index} className="flex gap-1.5">
                    <span aria-hidden className="w-2 shrink-0 text-center text-muted-foreground">
                      {SIGN(reason.helps)}
                    </span>
                    {submissionId && anchor ? (
                      <Link
                        to={{ pathname: `/submissions/${submissionId}`, search: "?topic=triage", hash: anchor }}
                        className="link"
                      >
                        {marked ? <ReasonText reason={reason} /> : reason.text}
                      </Link>
                    ) : (
                      <span>{marked ? <ReasonText reason={reason} /> : reason.text}</span>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
    </div>
  );
}

// -- the decisions ------------------------------------------------------------------------------

/** A decision that needs a reason: a field and a button, opened from the action. */
function ReasonForm({
  guide = false,
  label,
  confirm,
  pending,
  onSubmit,
  onCancel,
  children,
}: {
  guide?: boolean;
  children?: ReactNode;
  label: string;
  confirm: string;
  pending: boolean;
  onSubmit?: (reason: string) => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState("");
  const ready = !!reason.trim();
  function submit(event: FormEvent) {
    event.preventDefault();
    if (reason.trim() && !pending) onSubmit?.(reason.trim());
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2 animate-enter" aria-label={label}>
      {children}
      <label className="block min-w-0 basis-56 flex-1 text-xs">
        <span className="mb-1 block text-muted-foreground">{label} (required)</span>
        <Next on={guide && !pending && !ready} still reserve={guide}>
          {({ tag, thing }) => (
            <span className="flex items-center gap-2">
              {tag}
              <Input {...thing} autoFocus value={reason} onChange={(event) => setReason(event.target.value)}
                placeholder="Why, for the log" maxLength={4000} />
            </span>
          )}
        </Next>
      </label>
      {onSubmit && (
        <Next on={guide && !pending && ready} still reserve={guide}>
          {({ tag, thing }) => (
            <span className="inline-flex items-center gap-2">
              {tag}
              <Button {...thing} type="submit" variant="outline" disabled={!ready || pending}>{confirm}</Button>
            </span>
          )}
        </Next>
      )}
      <Button type="button" variant="ghost" disabled={pending} onClick={onCancel}>
        Cancel
      </Button>
      {pending && <Working>Saving</Working>}
    </form>
  );
}

const FORMS = {
  send_on: { action: "send_on_to_review", label: "Reason to send it on without the missing information", confirm: "Send on to review" },
  decline: { action: "decline", label: "Reason for declining", confirm: "Decline" },
  withdraw: { action: "withdraw", label: "Reason for withdrawing", confirm: "Withdraw" },
};
type Form = keyof typeof FORMS;
const STARTS = "lets the endorsement rules run. No AI runs and nothing is charged.";

function DecisionWords(props: PanelProps & { ask: boolean; still: boolean }) {
  const { submission: s, can, claim } = props;
  const { user } = useAuth();
  const waiting = useQuery(waitingQuery(s.id));
  const wait = waitsOnOthers(waiting.data);
  if (s.stage === "declined" || s.stage === "withdrawn") return <Ended {...props} triage />;
  const problem = waiting.isError && (
    <Failed verb="check" what="whether this file waits on somebody" error={waiting.error} retry={waiting.refetch} />
  );
  if (s.stage === "in_review") {
    return (
      <>
        <p className="type-value">In review since {formatDateTime(s.stage_entered_at)}</p>
        {problem}
        {wait && <p>{wait}</p>}
      </>
    );
  }
  if (s.stage !== "triaged") return null;
  const words = triageWords(s, user?.id);
  const who = whose(s, user?.id);
  const refusal = who === "nobody" && refusedHere(s, ["decline"]);
  const right = can("move_to_review") || can("decline") || can("send_on_to_review");
  return (
    <>
      {problem}
      {wait && right && <p>{wait} You can decide now anyway.</p>}
      {words && <p>{words}</p>}
      {refusal && <p className="type-meta">{refusal}</p>}
      {who === "take" && claim?.(words!)}
      {!words && can("move_to_review") && <p className="type-value">Your decision: review this file, decline it or withdraw it.</p>}
      {can("decline") && !can("move_to_review") && !can("send_on_to_review") && (
        <p className="flex flex-wrap items-center gap-x-4 gap-y-2">
          Ask the broker for it, or enter it below if you know it. A person who can send files on can do so without it.
          <Way link={BROKER_REQUESTS} sentence={props.ask && !wait && !waiting.isPending ? "Ask the broker for it." : undefined} still={props.still} />
        </p>
      )}
    </>
  );
}

function Decisions(props: PanelProps & { failure?: ReactNode }) {
  const { submission: s, can, onChanged } = props;
  const client = useQueryClient();
  const [open, setOpen] = useState<Form | null>(null);
  function refresh(updated?: SubmissionDetail) {
    for (const key of ["triage", "findings", "ask", "waiting"]) void client.invalidateQueries({ queryKey: [key, s.id] });
    if (!updated) void client.invalidateQueries({ queryKey: ["submission", s.id] });
    onChanged(updated);
  }
  const act = useDecision({ ...props, onChanged: refresh });
  const [cancelled, setCancelled] = useState(false);
  const rescore = useChange<void, Triage>(s.id, {
    send: () => api.rescore(s.id), read: () => api.triage(s.id), entry: /^triage\.scored$/,
    matches: (e) => e.details.trigger === "rescore",
    shows: (answer, _, before) => {
      const previous = before.triage?.score;
      return !!answer.score && previous !== undefined && (!previous || (answer.score.id !== previous.id
        && answer.earlier.some((old) => old.id === previous.id)));
    },
    done: () => { onChanged(); void client.invalidateQueries({ queryKey: ["submission", s.id] }); },
    saved: (answer, _, before) => {
      const did: Words = ["The file was scored again."];
      const from = before.triage?.appetite_version, to = answer.appetite_version;
      if (from != null && to != null && from !== to) did.push(" Appetite guide: ", pair("v" + from, "v" + to), ".");
      return { at: "triage/score", did, follows: true };
    },
  });
  function decide(what: Form | "start", words?: string) {
    rescore.reset();
    act.mutate({ what, words });
  }
  const pending = act.isPending || rescore.isPending;
  const forms = (Object.keys(FORMS) as Form[]).filter((name) => can(FORMS[name].action));
  const start = can("move_to_review");
  const send = can("send_on_to_review");
  const error = act.error ?? rescore.error;
  const { user } = useAuth();
  const mine = s.stage === "triaged" && goesOn(whose(s, user?.id));
  const frame = mine && (start || send);
  const inForm = !!open && forms.includes(open);
  const { onTriageForm } = props;
  useLayoutEffect(() => {
    if (!inForm || !onTriageForm) return;
    onTriageForm(true);
    return () => onTriageForm(false);
  }, [inForm, onTriageForm]);
  const point = !pending && !inForm;
  return (
    <div className="space-y-2">
      <WhatChanged file={s.id} page="triage" at="triage/decisions" />
      {props.failure ?? <DecisionWords {...props} ask={mine && point} still={cancelled || !!error} />}
      {!props.failure && (start || forms.length > 0 || can("rescore")) && (
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          {(start || forms.length > 0) && (
            <Next on={frame && point} reserve={frame} still={cancelled || !!error}
              bar={{ sentence: "Review this file, decline it or withdraw it.", go: "Go to your decision" }}>
              {({ tag, thing }) => (
                <div className="flex min-w-0 items-center gap-2">
                  {tag}
                  <div {...thing} role="group" aria-label="Triage decisions"
                    className={cn("flex min-w-0 flex-wrap items-center gap-2", frame && "rounded-lg border border-input p-2")}>
                    {start && (
                      <Button variant="outline" size="sm" disabled={pending} onClick={() => decide("start")}>
                        Start risk review
                      </Button>
                    )}
                    {forms.map((name) => (
                      <Button key={name} variant="outline" size="sm" disabled={pending} onClick={() => setOpen(name)}>
                        {FORMS[name].confirm}…
                      </Button>
                    ))}
                  </div>
                </div>
              )}
            </Next>
          )}
          {can("rescore") && (
            <Button variant="outline" size="sm" disabled={pending} onClick={() => { act.reset(); rescore.mutate(); }}>Re-score</Button>
          )}
          {pending && <Working>Working</Working>}
        </div>
      )}
      {!props.failure && s.stage === "triaged" && (start || send || can("decline")) && (
        <div className="type-meta text-muted-foreground">
          {start && <p>Start risk review records your decision to continue and {STARTS} Open items stay open. Cannot be undone.</p>}
          {send ? <p>{can("decline") ? "All three ask for a reason first." : "Send on asks for a reason first."}</p>
            : can("decline") && <p>Decline and Withdraw ask for a reason first.</p>}
        </div>
      )}
      {open && (forms.includes(open) || act.isPending || act.isError) && (
        <ReasonForm
          key={open}
          guide={mine && inForm && !props.failure}
          label={FORMS[open].label}
          confirm={FORMS[open].confirm}
          pending={pending}
          onSubmit={!props.failure && forms.includes(open) ? (words) => decide(open, words) : undefined}
          onCancel={() => { setOpen(null); setCancelled(true); }}
        >
          {open !== "send_on" && <StopsCheck file={s.id} action={open === "decline" ? "Declining" : "Withdrawing"} />}
          {open === "send_on" && <p className="w-full type-meta">Sending on {STARTS} Cannot be undone.</p>}
        </ReasonForm>
      )}
      <Unsaved error={error} />
      <WhatChanged file={s.id} at="triage/score" />
    </div>
  );
}

// -- dropping a line (DP10) -----------------------------------------------------------------

/** Lines a person dropped, each with its reason and a way back; and the form to drop one. */
function DroppedLines({ submission: s, can, onChanged, triage: t }: PanelProps & { triage: Triage }) {
  const queryClient = useQueryClient();
  const [line, setLine] = useState("");
  const [open, setOpen] = useState(false);
  const done = () => {
    setOpen(false);
    setLine("");
    void queryClient.invalidateQueries({ queryKey: ["triage", s.id] });
    void queryClient.invalidateQueries({ queryKey: ["findings", s.id] });
    void queryClient.invalidateQueries({ queryKey: ["ask", s.id] });
    void queryClient.invalidateQueries({ queryKey: ["submission", s.id] });
    onChanged();
  };
  const drop = useChange(s.id, {
    send: ({ which, reason }: { which: Line; reason?: string }) =>
      reason ? api.dropLine(s.id, which, reason) : api.restoreLine(s.id, which),
    entry: /^submission\.line_(dropped|restored)$/, consequence: () => fromScoring, read: () => api.triage(s.id), done,
    shows: (now, { which, reason }) => now.dropped.some((d) => d.line === which) === !!reason,
    saved: (now, { which, reason }) => {
      const name = [...t.lines, ...t.dropped].find((l) => l.line === which)!.label.toLowerCase();
      return { at: "triage/lines", follows: true, did: [
        `You ${reason ? "dropped" : "restored"} ${name}. Lines: `, pair(t.lines.length, now.lines.length), ".",
      ] };
    },
  });
  const remaining = t.lines.map((l) => l.line);
  if (t.dropped.length === 0 && !can("drop_line")) return null;
  return (
    <div className="space-y-2" aria-label="Dropped lines" role="group">
      {t.dropped.length > 0 && (
        <ul className="space-y-1">
          {t.dropped.map((d) => (
            <li key={d.line} className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span>
                {d.label}: <span className="text-muted-foreground">dropped</span>
              </span>
              <span className="text-muted-foreground">
                {d.reason}
                {d.user && ` · ${d.user}`}
                {d.at && `, ${formatDateTime(d.at)}`}
              </span>
              <span className="text-xs text-faint">Not in the tier, the score or what is missing.</span>
              {can("restore_line") && (
                <Button variant="outline" size="sm" disabled={drop.isPending} onClick={() => drop.mutate({ which: d.line })}>
                  Restore {d.label.toLowerCase()}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {can("drop_line") && !open && (
        <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
          Drop a line…
        </Button>
      )}
      {open && (
        <div className="space-y-2 animate-enter">
          <label className="block w-64 text-xs">
            <span className="mb-1 block text-faint">Line to drop</span>
            <NativeSelect value={line} onChange={(event) => setLine(event.target.value)} aria-label="Line to drop">
              <option value="">Choose a line</option>
              {remaining.map((l) => (
                <option key={l} value={l}>
                  {t.lines.find((x) => x.line === l)?.label ?? l}
                </option>
              ))}
            </NativeSelect>
          </label>
          {line && (
            <ReasonForm
              label="Reason for dropping the line"
              confirm="Drop the line"
              pending={drop.isPending}
              onSubmit={(reason) => drop.mutate({ which: line as Line, reason })}
              onCancel={() => setOpen(false)}
            />
          )}
          {!line && (
            <Button variant="ghost" size="sm" onClick={() => setOpen(false)}>
              Cancel
            </Button>
          )}
        </div>
      )}
      <Unsaved error={drop.error} />
    </div>
  );
}

const LEVEL_WORDS: Record<string, string> = {
  low: "Low",
  below_average: "Below average",
  average: "Average",
  above_average: "Above average",
  high: "High",
};

const percent = (value: string | null) => (value === null ? "unknown" : `${Math.round(Number(value) * 100)}%`);

/** The broker's, the office's and the industry type's records, each with its counts. */
export function RecordsTable({ records, caption }: { records: GroupRecord[]; caption?: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr className="border-b">
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">By</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Name</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Bound of quoted</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Ratio</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Adjusted</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Level</th>
          </tr>
        </thead>
        <tbody>
          {records.map((r, index) => (
            <tr key={`${r.by}-${r.key ?? r.name ?? index}`} className="border-b border-subtle last:border-0">
              <td className="px-4 py-2.5 text-muted-foreground">{r.label}</td>
              <td className="px-4 py-2.5">{r.name ?? <span className="text-faint">unknown</span>}</td>
              <td className="px-4 py-2.5 text-right tabular-nums">
                {r.unknown && !r.quotes ? <span className="text-faint">unknown</span> : `${r.binds} of ${r.quotes}`}
              </td>
              <td className="px-4 py-2.5 text-right tabular-nums">{percent(r.ratio)}</td>
              <td className="px-4 py-2.5 text-right tabular-nums">{percent(r.adjusted_ratio)}</td>
              <td className="px-4 py-2.5">
                {r.level ? LEVEL_WORDS[r.level] : <span className="text-faint">Not enough history</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The likelihood model's part: each input with its value and what it did, or why the
 * model could not be evaluated. Worded by code. */
function ModelInputs({ model }: { model: ModelPart }) {
  const synthetic = model.synthetic ? ", fitted on synthetic outcomes" : "";
  if (!model.evaluated) {
    return (
      <div className="space-y-1">
        <p className="text-muted-foreground">
          The likelihood model (version {model.number}
          {synthetic}) could not be evaluated, so the broker&apos;s adjusted ratio stands. Missing:
        </p>
        <ul className="list-inside list-disc text-muted-foreground">
          {(model.missing ?? []).map((m) => (
            <li key={m.name}>
              {m.label}: {m.why}
            </li>
          ))}
        </ul>
      </div>
    );
  }
  return (
    <div className="space-y-1">
      <p className="text-xs text-faint">
        Likelihood model version {model.number}
        {synthetic}: {Math.round(Number(model.probability) * 100)}% against a book average of{" "}
        {Math.round(Number(model.book_average) * 100)}%, factor {wholeScore(model.factor ?? null)}
        {model.capped && ` (held from ${wholeScore(model.factor_before_cap ?? null)})`}
      </p>
      <table className="w-full text-left">
        <caption className="sr-only">The likelihood model's inputs</caption>
        <thead>
          <tr className="border-b">
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Input</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Value</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Used as</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Effect</th>
          </tr>
        </thead>
        <tbody>
          {model.inputs.map((i) => (
            <tr key={i.name} className="border-b border-subtle last:border-0">
              <td className="px-4 py-2.5">{i.label}</td>
              <td className="px-4 py-2.5 tabular-nums">{i.value === null ? "unknown" : String(i.value)}</td>
              <td className="px-4 py-2.5 tabular-nums">
                {/* No "used as" means the input did not enter the model: its value was
                    missing (unknown), or the model has no term for it (not used). */}
                {i.used ?? <span className="text-faint">{i.value === null ? "unknown" : "not used"}</span>}
              </td>
              <td className="px-4 py-2.5 tabular-nums text-muted-foreground">
                {i.direction === "raises" ? "raises" : i.direction === "lowers" ? "lowers" : "no effect"}
                {i.term && i.direction !== "none" ? ` (${i.term})` : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// -- the pieces of the topic ---------------------------------------------------------------------

/** A field's key in words: "sic_code" is "SIC code". */
function fieldWords(field: string): string {
  const words = field.replaceAll("_", " ").replace(/\b(sic|naics|fein|tiv)\b/gi, (w) => w.toUpperCase());
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/**
 * Where a rule comes from and what it read, as one line of meta cut short; opened, the
 * whole passage with its context and each value read with whether it is proposed or
 * confirmed.
 */
function RuleSource({ rule }: { rule: RuleApplied }) {
  const { passage, facts } = rule;
  const where = passage ? `Passage ${passage.locator ?? passage.text}` : null;
  const short = facts.length ? `Based on ${facts.map((f) => fieldWords(f.field)).join(", ")}` : "Rule and source";
  return (
    <details className="group type-meta">
      {/* The summary is the toggle: one line, cut short (the table sizes its cell from
          it, so it is capped). The details sit below it, selectable without closing. */}
      <summary className="flex max-w-[60ch] cursor-pointer list-none items-start gap-1 rounded-sm hover:text-muted-foreground [&::-webkit-details-marker]:hidden">
        <ChevronRight aria-hidden className="mt-0.5 size-3 shrink-0 transition-transform group-open:rotate-90" />
        <span className="min-w-0 truncate">{short}</span>
      </summary>
      <div className="space-y-0.5 pl-4">
        <p>{rule.wording}</p>
        {where && (
          <p>
            {where}
            {passage?.context ? ` (${passage.context})` : ""}
          </p>
        )}
        {passage?.locator && passage.text !== passage.locator && <p>{passage.text}</p>}
        {facts.length > 0 && (
          <p>Read: {facts.map((f) => `${fieldWords(f.field)} (${f.status ?? "proposed"})`).join(", ")}</p>
        )}
      </div>
    </details>
  );
}

function RuleLine({ rule, beside }: { rule: RuleApplied; beside?: TriageLine["tier"] }) {
  const comment = rule.outcome === "comment";
  const mark = !comment && rule.tier !== beside;
  const message = comment ? `“${rule.message}”`
    : rule.outcome === "decline" && !rule.on_submission ? "Suggested: decline this line"
    : rule.message !== rule.word ? rule.message : null;
  return (
    <li id={`rule-${rule.rule_id}`} className="scroll-mt-20 space-y-0.5">
      <p className="flex flex-wrap items-baseline gap-x-2">
        {mark && <RuleMark rule={rule} />}
        {message && <span>{message}</span>}
        <span className="text-muted-foreground">{(mark || message) && "· "}{rule.name}</span>
      </p>
      <RuleSource rule={rule} />
    </li>
  );
}

/** A line's expiring premium as held, "estimated" when a person gave it as an estimate. */
function PremiumHeld({ line }: { line: TriageLine }) {
  if (!line.premium) return <span className="text-faint">unknown</span>;
  return (
    <span>
      <span className="tabular-nums">{formatAsReported(line.premium.amount)}</span>
      {line.premium.estimated && <span className="text-muted-foreground"> estimated</span>}
      {line.premium.source && <span className="block text-xs text-faint">{line.premium.source}</span>}
    </span>
  );
}

function LineRow({ line, weighted, entry, submission, can }: {
  line: TriageLine;
  weighted: boolean;
  entry: Enterable | undefined;
  submission: SubmissionDetail;
  can: PanelProps["can"];
}) {
  return (
    <tr id={`line-${line.line}`} className="scroll-mt-20 border-b border-subtle align-top last:border-b-0">
      <td className="px-4 py-2.5 whitespace-nowrap">
        <LineTierMark tier={line.tier} code={lineCode(line.line)} name={line.label} />
        <span className="mt-1 block text-xs text-faint">Governing state {line.governing_state ?? "unknown"}</span>
      </td>
      <td className="px-4 py-2.5 whitespace-nowrap">
        <LineTierWord tier={line.tier} />
      </td>
      <td className="px-4 py-2.5">
        {line.rules.length === 0 ? (
          <span className="text-faint">No appetite rule fired on this line</span>
        ) : (
          <ul className="space-y-2">
            {line.rules.map((rule) => (
              <RuleLine key={rule.rule_id} rule={rule} beside={line.tier} />
            ))}
          </ul>
        )}
      </td>
      <td className="px-4 py-2.5 whitespace-nowrap">
        {line.left_out ? (
          <span className="text-muted-foreground">left out: {line.left_out}</span>
        ) : (
          <span className="tabular-nums">
            value {line.value === null ? "unknown" : Number(line.value)}
            <span className="block text-muted-foreground">
              weight {line.weight === null ? "unknown" : weighted ? formatAsReported(line.weight) : Number(line.weight)}
            </span>
          </span>
        )}
      </td>
      <td id={`premium-${line.line}`} className="px-4 py-2.5 min-w-48 space-y-2">
        <PremiumHeld line={line} />
        {entry && <EnterValue submission={submission} item={entry} can={can} />}
      </td>
    </tr>
  );
}

/** Whether the average is weighted by the lines' premiums, and how many are estimates. */
function weightWords(tier: TierReading): string {
  if (tier.weighted) {
    const estimates = tier.estimates === 1 ? "One premium is estimated." : `${tier.estimates} premiums are estimated.`;
    return "Each line is weighted by its expiring premium." + (tier.estimates > 0 ? ` ${estimates}` : "");
  }
  return tier.why_not_weighted
    ? `The lines have equal weight because ${tier.why_not_weighted}.`
    : "The lines have equal weight.";
}

function EnterValue({ submission, item, can }: { submission: SubmissionDetail; item: Enterable; can: PanelProps["can"] }) {
  const queryClient = useQueryClient();
  const [value, setValue] = useState("");
  const [estimated, setEstimated] = useState(false);
  const { user } = useAuth();
  const review = useLocation().pathname.endsWith("/review");
  const enter = useChange<void, Triage>(submission.id, {
    entry: /^fact\.entered$/, consequence: () => fromScoring, read: () => api.triage(submission.id),
    shows: (t) => !t.enterable.some((e) => e.path === item.path && !e.has_value),
    saved: (t) => {
      const missing = missingNames(t);
      const canStart = submission.stage === "triaged" && t.score?.state === "scored" && goesOn(whose(submission, user?.id));
      const typed = value.trim();
      const entered = item.may_be_estimated ? formatAsReported(typed.replace(/[$,]/g, "")) + (estimated ? ", estimated" : "") : typed;
      const end = item.may_be_estimated ? "" : missing ? ` Still missing: ${missing}${fullStop(missing)}` : canStart ? " You can start the review now." : "";
      return { at: review ? "review/premium" : item.may_be_estimated ? "triage/premium" : "triage/missing",
        follows: true, did: [item.label + ": ", pair("unknown", entered), fullStop(entered) + end] };
    },
    send: () =>
      api.enterValue(submission.id, item.path, value.trim(), item.may_be_estimated ? estimated : undefined),
    done: (triage) => {
      queryClient.setQueryData(["triage", submission.id], triage);
      void queryClient.invalidateQueries({ queryKey: ["submission", submission.id] });
      void queryClient.invalidateQueries({ queryKey: ["facts", submission.id] });
      void queryClient.invalidateQueries({ queryKey: ["findings", submission.id] });
      void queryClient.invalidateQueries({ queryKey: ["ask", submission.id] });
      void queryClient.invalidateQueries({ queryKey: ["submissions"] });
      void queryClient.invalidateQueries({ queryKey: ["activity", submission.id] });
      setValue("");
      setEstimated(false);
    },
  });
  if (item.has_value) {
    return (
      <p>
        {item.label} is {item.value ?? "given"}, which the appetite guide does not map.{" "}
        <Link to={`/submissions/${submission.id}/review`} className="link">
          Correct it on the review screen
        </Link>
      </p>
    );
  }
  // A line's expiring premium is offered only to whom may give it; other values follow the action.
  if (!item.may_be_estimated && !can("enter_value")) return <p>{item.label}: unknown</p>;
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      aria-label={item.label}
      onSubmit={(event) => {
        event.preventDefault();
        if (value.trim()) enter.mutate();
      }}
    >
      <label className="block text-xs">
        <span className="mb-1 block text-muted-foreground">
          {item.label}
          {item.hint ? `, ${item.hint}` : ""}
        </span>
        <Input
          value={value}
          inputMode={item.kind === "money" ? "decimal" : undefined}
          onChange={(event) => setValue(event.target.value)}
          className="w-48"
        />
      </label>
      {item.may_be_estimated && (
        <label className="flex h-9 items-center gap-1.5">
          <input type="checkbox" checked={estimated} onChange={(event) => setEstimated(event.target.checked)} />
          Estimated
        </label>
      )}
      <Button type="submit" variant="outline" size="sm" disabled={!value.trim() || enter.isPending}>
        Enter
      </Button>
      {enter.isPending && <Working>Saving</Working>}
      <Unsaved error={enter.error} />
    </form>
  );
}

function Detail({ id, title, hint, children }: {
  id: string;
  title: string;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <details id={id} data-detail open={id === "missing"} className="rounded-lg border bg-card">
      <summary className="cursor-pointer rounded-lg px-4 py-3">
        <h4 className="inline type-subheading">{title}</h4>{" "}
        {hint && <span className="ml-3 type-meta text-muted-foreground">{hint}</span>}
      </summary>
      <div className="space-y-3 px-4 pb-4">{children}</div>
    </details>
  );
}

const TRIGGER_WORDS: Record<string, string> = {
  triage: "triaged",
  fact_changed: "a value changed",
  rescore: "re-scored",
  review_started: "review started",
};

/** The entry for a line's expiring premium, when the person may give it. */
const premiumEntry = (t: Triage, line: Line) =>
  t.enterable.find((e) => e.may_be_estimated && e.path === `coverage.${line}.expiring_premium`);

const premiumEntries = (t: Triage | undefined) => (t?.enterable ?? []).filter((e) => e.may_be_estimated);

/**
 * Each requested line's expiring premium not given yet, as the API offers it to this person
 * before the file is scored, or on the review screen.
 */
export function PremiumEntries({
  submission,
  triage,
  can,
  className,
}: {
  submission: SubmissionDetail;
  triage: Triage | undefined;
  can: PanelProps["can"];
  className?: string;
}) {
  const entries = premiumEntries(triage);
  if (entries.length === 0) return null;
  return (
    <section className={cn("space-y-2", className)} aria-label="Expiring premiums not given">
      <p className="text-xs text-muted-foreground">
        Enter the expiring premium if known. Mark an estimate as estimated. This only affects the line’s weight in the appetite tier.
      </p>
      {entries.map((item) => (
        <EnterValue key={item.path} submission={submission} item={item} can={can} />
      ))}
    </section>
  );
}

// -- the three readings ----------------------------------------------------------------------

/** The appetite tier: the average of the lines' tiers, each line with its rules. */
function TierSection(props: PanelProps & { triage: Triage }) {
  const { triage: t, submission: s, can } = props;
  const tier = t.tier;
  return (
    <>
      {tier && <p className="measure">{tier.words}</p>}
      {tier && (
        <details className="type-body">
          <summary className="link w-fit cursor-pointer">How the lines are weighted</summary>
          <p>{weightWords(tier)}</p>
          <p>Expiring premiums only affect the weight of each line in the appetite tier.</p>
        </details>
      )}
      <p className="text-muted-foreground">
        Industry type{" "}
        {t.industry ? (
          <span className="text-foreground">
            {t.industry.name}
            {t.industry.name !== t.industry.segment && <span className="text-faint"> · {t.industry.segment}</span>}
          </span>
        ) : (
          <span className="text-foreground">unknown: {firstLower(t.industry_missing ?? "")}</span>
        )}
      </p>
      <CardBleed>
        <table className="w-full text-left">
          <caption className="sr-only">Each line's tier</caption>
          <thead>
            <tr className="border-b">
              <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Line</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Tier</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-left type-label w-1/2">Why</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">In the average</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Expiring premium</th>
            </tr>
          </thead>
          <tbody>
            {t.lines.map((line) => (
              <LineRow
                key={line.line}
                line={line}
                weighted={tier?.weighted ?? false}
                entry={premiumEntry(t, line.line)}
                submission={s}
                can={can}
              />
            ))}
          </tbody>
        </table>
      </CardBleed>
      {tier && tier.left_out.length > 0 && (
        <p className="text-muted-foreground">
          Left out of the average: {tier.left_out.map((x) => `${x.label.toLowerCase()} (${x.why})`).join(", ")}
        </p>
      )}
      <DroppedLines {...props} triage={t} />
      <WhatChanged file={s.id} at="triage/lines" />
      {t.submission_rules.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs text-faint">The submission as a whole</p>
          <ul className="space-y-2">
            {t.submission_rules.map((rule) => (
              <RuleLine key={rule.rule_id} rule={rule} />
            ))}
          </ul>
        </div>
      )}
      {t.notes.length > 0 && (
        <div className="space-y-1">
          <p id="guide-notes" className="text-xs text-faint">Needs review · Appetite guide notes that rules cannot express</p>
          <ul className="space-y-1">
            {t.notes.map((note, index) => (
              <li key={index}>
                <Marked kind="waiting">{note.text}</Marked>
                {note.passage && <span className="text-xs text-faint"> · passage {note.passage.locator}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

function spottedWords(flag: FlagScore["passages"][number]): string {
  return flag.spotted
    .map((x) =>
      x.status === "dismissed"
        ? "dismissed"
        : x.evidence === "not_found"
          ? "source not found"
          : x.status === "confirmed"
            ? `confirmed${x.confirmed_by ? ` by ${x.confirmed_by}` : ""}`
            : "not yet confirmed",
    )
    .join(", ");
}

/** The playbook's passages the flag score read: red ones take points off, green add them,
 * each counted once; dismissed flags and quotes not found move nothing. */
function FlagPassages({ flags }: { flags: FlagScore }) {
  if (flags.passages.length === 0) return null;
  return (
    <ul className="space-y-2" id="playbook">
      {flags.passages.map((f) => {
        const points = f.points === null ? null : Number(f.points);
        return (
          <li key={f.key} id={f.passage ? `playbook-${f.passage.id}` : undefined} className="scroll-mt-20">
            <Marked kind={f.counted && f.colour === "red" ? "waiting" : null} className={cn(!f.counted && "text-muted-foreground")}>
              {f.colour_words}{f.statement && `: ${f.statement}`}
              {f.counted && points !== null && (
                <span className="tabular-nums text-muted-foreground">
                  {" "}
                  ({points > 0 ? "+" : points < 0 ? "−" : ""}
                  {Math.abs(points)} points)
                </span>
              )}
            </Marked>
            <span className="block text-xs text-faint">
              {f.passage_words} · {f.confirmation}
              {f.spotted.length > 0 && ` · ${plural(f.spotted.length, "flag")} spotted: ${spottedWords(f)}`}
              {f.rules.length > 0 && ` · from ${plural(f.rules.length, "rule")}: ${f.rules.map((r) => r.name).join(", ")}`}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function ComponentRow({ c }: { c: ScoreComponent }) {
  return (
    <tr id={`component-${c.key}`} className="scroll-mt-20 border-b border-subtle align-top last:border-b-0">
      <td className="px-4 py-2.5">{c.label}</td>
      <td className="px-4 py-2.5">
        {c.on ? "Ticked" : <span className="text-muted-foreground">{c.available ? "Not ticked" : "Not available yet"}</span>}
      </td>
      <td className="px-4 py-2.5 text-right tabular-nums">{c.on ? Number(c.weight) : <span className="text-faint">-</span>}</td>
      <td className="px-4 py-2.5 text-right tabular-nums">
        {c.value !== null && c.value !== undefined ? (
          wholeScore(c.value)
        ) : (
          <span className="text-faint">unknown</span>
        )}
      </td>
      <td className="px-4 py-2.5">
        {!c.on ? (
          <span className="text-faint">not in the score</span>
        ) : c.counts_as_50_because ? (
          <span>
            <span className="tabular-nums">50</span>{" "}
            <span className="text-muted-foreground">({c.counts_as_50_because})</span>
          </span>
        ) : (
          <span className="tabular-nums">{wholeScore(c.counts_as ?? c.value ?? null)}</span>
        )}
      </td>
    </tr>
  );
}

/** The score from 50: its components, and the flag score with each red and green passage. */
function ScoreSection({ triage: t }: { triage: Triage }) {
  const read = Object.entries(t.facts_read)
    .map(([status, count]) => `${count} ${status}`)
    .join(", ");
  return (
    <>
      <CardBleed>
        <table className="w-full text-left">
          <caption className="sr-only">The score's components</caption>
          <thead>
            <tr className="border-b">
              <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Component</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">In the score</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Weight</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Value</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Counts as</th>
            </tr>
          </thead>
          <tbody>
            {t.score!.components.map((c) => (
              <ComponentRow key={c.key} c={c} />
            ))}
          </tbody>
        </table>
      </CardBleed>
      {t.flags && (
        <div className="space-y-2">
          <h5 className="type-subheading">
            Flag score <span className="tabular-nums">{wholeScore(t.flags.value)}</span>
            <span className="font-normal text-muted-foreground">, from {wholeScore(t.flags.start)}</span>
          </h5>
          <p className="measure">{t.flags.words}</p>
          <FlagPassages flags={t.flags} />
        </div>
      )}
      {read && <p className="text-xs text-faint">Values the rules read: {read}</p>}
    </>
  );
}

/** The likelihood to bind, with the broker's record behind it; part of the score only when ticked. */
function LikelihoodToBindSection({ likelihood: w }: { likelihood: LikelihoodToBind | null }) {
  return (
    <>
      {w ? (
        // A two-up row: the words (2) beside the records table (3), stacked when narrow.
        <div className="flex flex-wrap items-start gap-6">
          <div className="measure min-w-0 flex-[2_1_300px] space-y-2">
            <p>{w.words}</p>
            <p className="text-muted-foreground">
              {w.in_score
                ? "The score includes a hit ratio component."
                : "The broker’s hit ratio does not affect this score."}
            </p>
            <p className="text-xs text-faint">
              Quotes from {formatDate(w.since)} to {formatDate(w.until)}, from recorded outcomes.
            </p>
            <p className="text-muted-foreground">
              {w.days_to_effective_date === null
                ? "Days to the effective date: unknown"
                : `${w.days_to_effective_date} days from receipt to the effective date`}
              {w.model?.evaluated && w.model.inputs.some((i) => i.name === "days_to_effective_date") && (
                <span className="block text-xs text-faint">Used to estimate likelihood to bind.</span>
              )}
            </p>
            {w.model && <ModelInputs model={w.model} />}
          </div>
          {w.records.length > 0 && (
            <div className="min-w-0 flex-[3_1_420px] space-y-1">
              <p className="text-xs text-faint">
                {w.model?.evaluated ? "Hit ratios for comparison" : "Likelihood to bind uses the broker’s record."}
              </p>
              <RecordsTable records={w.records} caption="Hit ratio by broker, office and industry type" />
            </div>
          )}
        </div>
      ) : (
        <p className="text-faint">unknown</p>
      )}
    </>
  );
}

/** A score kept from the earlier structure: its number, its earlier tier word and its
 * reasons, marked as kept; it is not worked out again. */
function KeptScore(props: PanelProps & { triage: Triage; failure?: ReactNode }) {
  const { triage: t } = props;
  const score = t.score!;
  return (
    <div className="space-y-6">
      <Card>
        <header className="space-y-3 p-4">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <p className="type-label w-full">Score</p>
            <ScoreWords state={score.state} value={score.value} figure="type-metric" />
            <TierWords tier={score.tier} />
            <ScoreFeedback scoreId={score.id} given={t.my_feedback} />
          </div>
          <p className="text-muted-foreground">{t.earlier_structure ?? "Worked out under the earlier structure."}</p>
          <ReasonLists reasons={score.reasons} />
          <Decisions {...props} />
        </header>
      </Card>
      <p className="text-xs text-muted-foreground">Scored {formatDateTime(score.computed_at)}.</p>
    </div>
  );
}

// -- the topic ------------------------------------------------------------------------------------

function missingPremiums(lines: TriageLine[]) {
  const included = lines.filter((line) => !line.left_out);
  return included.length > 1 ? included.filter((line) => !line.premium) : [];
}

function MissingPremiums({ triage, lines }: { triage: Triage; lines: TriageLine[] }) {
  const link = useTopicLink("triage");
  if (!lines.length) return null;
  if (lines.length === 1) {
    const { line } = lines[0]!;
    return (
      <p>
        {lineCode(line)} has no expiring premium. It only affects the weight of the line.{" "}
        {premiumEntry(triage, line) && <Link className="link" {...link(`premium-${line}`)}>Enter it</Link>}
      </p>
    );
  }
  const names = lines.map(({ line }) => lineCode(line));
  const entries = lines.filter(({ line }) => premiumEntry(triage, line));
  return (
    <p>
      {names.slice(0, -1).join(", ")} and {names.at(-1)} have no expiring premium. It only affects the weight of the lines.
      {entries.length > 0 && " Enter: "}
      {entries.map(({ line }, index) => (
        <Fragment key={line}>
          {index > 0 && " · "}
          <Link className="link" {...link(`premium-${line}`)} aria-label={`Enter the expiring premium for ${lineCode(line)}`}>
            {lineCode(line)}
          </Link>
        </Fragment>
      ))}
    </p>
  );
}

function likelihoodHint(likelihood: LikelihoodToBind | null) {
  if (!likelihood) return "not enough history";
  if (likelihood.model?.evaluated) return `from likelihood model version ${likelihood.model.number}`;
  const { hit_ratio: ratio, min_quotes: needed } = likelihood;
  const counts = `${ratio.binds} of ${plural(ratio.quotes, "quote")} bound`;
  if (ratio.enough_history) return counts;
  if (needed == null) return "not enough history";
  return ratio.quotes ? `${counts}, ${needed} quotes needed` : `no quotes yet, ${needed} needed`;
}

function ScoreHint({ triage: t, id }: { triage: Triage; id: string }) {
  const { data } = useReading(id);

  if (t.score?.state === "needs_information") return "no score yet";
  if (t.score?.state === "decline_suggested") return "decline suggested";
  const counted = t.flags?.passages.filter((passage) => passage.counted) ?? [];
  if (!counted.length) return data?.current_version_number && data.last_reading?.version_number === data.current_version_number
    ? "from 50, no flag counted" : "from 50";
  if (counted.length === 1) return `1 ${counted[0]!.colour} flag counted`;
  return `${counted.length} flags counted`;
}

function ByLine({ triage: t }: { triage: Triage }) {
  if (t.score?.state !== "scored" || t.lines.length < 2 || t.lines.every((line) => line.tier === t.tier?.tier)) return null;
  return (
    <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
      <span className="type-label">By line</span>
      {t.lines.map((line, index) => (
        <span key={line.line}>
          {index > 0 && <span className="mr-2 text-muted-foreground">·</span>}
          <LineTierWord tier={line.tier} label={lineCode(line.line)} />
        </span>
      ))}
    </p>
  );
}

export function TriagePanel(props: PanelProps) {
  const { submission: s, can } = props;
  const triage = useQuery({ queryKey: ["triage", s.id], queryFn: () => api.triage(s.id) });
  const { hash, state } = useLocation();
  const from: string | undefined = state?.topicLink;
  const link = useTopicLink("triage");
  const followed = useRef<{ hash: string; from?: string } | null>(null);
  useEffect(() => {
    if (!hash) {
      followed.current = null;
      return;
    }
    // A fresh click carries the key of the page it came from. Rewriting the open files does not.
    const last = followed.current;
    if (!triage.data || (last?.hash === hash && (!from || last.from === from))) return;
    const place = document.getElementById(hash.slice(1));
    if (!place) return;
    followed.current = { hash, from };
    openPart(place);
    const source = place.querySelector("details");
    if (hash.startsWith("#rule-") && source) source.open = true;
    const target = hash.startsWith("#premium-") ? place.querySelector("input") : null;
    const focus = target ?? place.querySelector<HTMLElement>(":scope > summary") ?? place;
    if (focus === place) focus.tabIndex = -1;
    focus.focus({ preventScroll: true });
    // The premium cell starts at the top of its row, above the input and its label.
    if (target) place.scrollIntoView({ block: "start", inline: "center" });
    else focus.scrollIntoView({ block: "start" });
  }, [triage.data, hash, from]);

  const change = useLastChange(s.id);
  if (triage.isPending) return <Working>Loading the score…</Working>;
  const failure = triage.isError ? <Failed what="the score" error={triage.error} retry={triage.refetch} /> : null;
  if (!triage.data) return failure;
  const t: Triage = triage.data;
  if (!t.score) {
    return (
      <div className="space-y-3">
        <Notice kind="waiting">{t.waiting ?? "Triage has not run on this submission yet."}</Notice>
        <PremiumEntries submission={s} triage={t} can={can} />
        <WhatChanged file={s.id} at="triage/premium" className="scroll-mb-40" />
        <Decisions {...props} failure={failure} />
      </div>
    );
  }
  if (t.structure === 1) return <KeptScore {...props} triage={t} failure={failure} />;
  const score = t.score;
  const premiums = missingPremiums(t.lines);
  const lineCounts = [plural(t.lines.length, "line")];
  if (t.dropped.length) lineCounts.push(`${t.dropped.length} dropped`);
  if (premiums.length) lineCounts.push(`${plural(premiums.length, "expiring premium")} missing`);
  const missingEntries = t.enterable.filter((e) => !e.may_be_estimated);

  return (
    <div className="space-y-3">
      <Card>
        <header className="@container space-y-3 px-2 py-4 sm:px-4">
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <div className="flex min-w-0 flex-col items-start justify-items-start gap-1 @min-[400px]:grid @min-[400px]:grid-cols-[auto_auto_auto] @min-[400px]:gap-x-6">
              <p className="type-label">Appetite tier</p>
              <div className="col-start-1 row-start-2">
                <Marks file={s.id} of="tier" now={tierText(score)}>
                  <TierWords tier={t.tier?.tier ?? score.tier} className="@max-[400px]:px-1" />
                </Marks>
              </div>
              <p className="type-label">Score</p>
              <div className="col-start-2 row-start-2 flex flex-col items-start gap-1 @min-[400px]:contents @min-[736px]:flex @min-[736px]:flex-row @min-[736px]:items-center @min-[736px]:gap-2">
                <div className="col-start-2 row-start-2">
                  <Marks file={s.id} of="score" now={scoreText(score)}>
                    <ScoreWords state={score.state} value={score.value} figure="type-metric"
                      className={cn(score.state !== "scored" && "@max-[400px]:px-0.5")} />
                  </Marks>
                  {score.state === "scored" && <> <ScoreLabel file={s.id} /></>}
                </div>
                {score.state === "scored" && <div className="col-span-full row-start-3"><BelowScore submission={s} score={scoreText(score)} /></div>}
              </div>
              <p className="type-label">Likelihood to bind</p>
              <p className="col-start-3 row-start-2 type-value">{t.likelihood_to_bind?.level_words ?? "unknown"}</p>
            </div>
            <ScoreFeedback scoreId={score.id} given={t.my_feedback} />
          </div>
          <ByLine triage={t} />
          {(!t.appetite_is_current || !t.settings_is_current) && (
            <p className="type-body">Newer versions are available. This score uses the previous settings or guide.</p>
          )}
          {score.state === "decline_suggested" && (
            <p className="text-muted-foreground">
              The appetite guide suggests declining this submission. The reasons are under{" "}
              <Link className="link" {...link("tier")}>How the tier was worked out</Link>.
            </p>
          )}
          {score.state !== "decline_suggested" && t.lines.filter((line) => line.decline_suggested).map(({ line }) => (
            <p key={line}>
              The guide suggests declining {lineCode(line)}.{" "}
              <Link className="link" {...link(`line-${line}`)}>
                {can("drop_line") ? "See why, or drop the line" : "See why"}
              </Link>
            </p>
          ))}
          {score.state === "needs_information" && (
            <p className="text-muted-foreground">
              Ranking is on hold: {missingNames(t) || "more information"} is missing.
            </p>
          )}
          <MissingPremiums triage={t} lines={premiums} />
          {t.notes.length > 0 && (
            <p>
              {plural(t.notes.length, "note")} in the appetite guide {t.notes.length === 1 ? "needs" : "need"} a look.{" "}
              <Link className="link" {...link("guide-notes")}>{t.notes.length === 1 ? "Read it" : "Read them"}</Link>
            </p>
          )}
          <Decisions {...props} failure={failure} />
        </header>
      </Card>

      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h3 className="type-section-header">Details</h3>
        <p className="type-meta text-muted-foreground">The explanation behind the summary. Open what you want to check.</p>
      </div>
      {(t.missing.length > 0 || change?.at === "triage/missing") && (
        <Detail title="What is missing" id="missing" hint={t.missing.length}>
          <ul className="space-y-1">
            {t.missing.map((m) => (
              <li key={m.field}>
                <Marked kind="waiting">
                  {m.label}: {plural(m.rules, "rule")} could not be evaluated
                  {m.blocks_decline ? ", including one that could suggest a decline" : ""}
                </Marked>
              </li>
            ))}
          </ul>
          {missingEntries.length > 0 && (
            <div className="space-y-2">
              {missingEntries.map((item) => (
                <EnterValue key={item.path} submission={s} item={item} can={can} />
              ))}
            </div>
          )}
          <WhatChanged file={s.id} at="triage/missing" />
        </Detail>
      )}
      <Detail id="tier" title="How the tier was worked out" hint={lineCounts.join(" · ")}>
        <TierSection {...props} triage={t} />
        <WhatChanged file={s.id} at="triage/premium" className="scroll-mb-40" />
      </Detail>
      <Detail id="score" title="How the score was worked out" hint={<ScoreHint triage={t} id={s.id} />}>
        <ScoreSection triage={t} />
        <div className="measure space-y-2">
          {t.how_worked_out.map((sentence, index) => (
            <p key={index}>{sentence}</p>
          ))}
        </div>
        {t.earlier.length > 0 && (
          <details>
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
              Earlier scores ({t.earlier.length})
            </summary>
            <ul className="mt-2 space-y-1">
              {t.earlier.map((e) => (
                <li key={e.id} className="text-muted-foreground">
                  <ScoreWords state={e.state} value={e.value} />, {TIER_WORDS[e.tier]}
                  {e.structure === 1 && " (earlier structure)"} · {e.trigger ? TRIGGER_WORDS[e.trigger] : "scored"}{" "}
                  {formatDateTime(e.computed_at)} · appetite guide v{e.appetite_version} · score settings v
                  {e.settings_version}
                </li>
              ))}
            </ul>
          </details>
        )}
      </Detail>
      <Detail id="likelihood_to_bind" title="How the likelihood to bind was worked out"
        hint={likelihoodHint(t.likelihood_to_bind)}>
        <LikelihoodToBindSection likelihood={t.likelihood_to_bind} />
      </Detail>
      <Detail id="playbook-flags" title="Flags from the playbook" hint={<FlagsHint id={s.id} />}>
        <SpottedFlags {...props} />
      </Detail>

      <Detail id="versions" title="Versions and assignment">
        <p>
          {score.state === "scored" ? "scored" : "triaged"} under appetite guide v{t.appetite_version} and score
          settings v{t.settings_version}
          {t.playbook_version !== null && `, playbook v${t.playbook_version}`}
          {t.likelihood_to_bind?.model?.evaluated && `, likelihood model v${t.likelihood_to_bind.model.number}`}
        </p>
        {t.assigned_by && s.assigned_underwriter && (
          <p>
            Assigned to {s.assigned_underwriter.name} by assignment rule {t.assigned_by.rule_ordinal}
            {t.assigned_by.rule && <span> ({t.assigned_by.rule})</span>}
          </p>
        )}
        <p className="text-xs text-muted-foreground">Scored {formatDateTime(score.computed_at)}.</p>
      </Detail>
    </div>
  );
}
TriagePanel.queries = (id: string) => [{ queryKey: ["triage", id], queryFn: () => api.triage(id) }];

/** Keep exceptions and the broker counts visible. The tier calculation and timing
 * explain the readings but do not call for a decision. Older scores had different reasons. */
function ScoreReasons({ triage: t, submissionId }: { triage: Triage; submissionId: string }) {
  const reasons = t.score?.reasons ?? [];
  if (t.structure === 1) return <ReasonLists reasons={reasons} submissionId={submissionId} marked />;
  const detail = (r: Reason) => r.link === "tier" && !r.decline;
  const likelihood = t.likelihood_to_bind;
  const days = likelihood?.days_to_effective_date;
  const visible = reasons.filter((r) => !detail(r) && !(likelihood && r.factor === "likelihood_to_bind"));
  return (
    <>
      <ReasonLists reasons={visible} submissionId={submissionId} marked />
      <div className="space-y-1">
        <p className="text-muted-foreground">
          <Link className="link" to={`/submissions/${submissionId}?topic=triage#likelihood_to_bind`}>Likelihood to bind</Link>
          {" "}<span className="type-value">{likelihood?.level_words.toLowerCase() ?? "unknown"}</span>
        </p>
        {likelihood && <p className="text-body">{likelihood.words}</p>}
      </div>
      <details className="space-y-2">
        <summary className="link w-fit cursor-pointer">Why this tier and score?</summary>
        <ReasonLists reasons={reasons.filter(detail)} submissionId={submissionId} marked />
        {t.likelihood_to_bind && (
          <p className="text-muted-foreground">
            {days == null ? "Days from receipt to the effective date unknown" : `${days} days from receipt to the effective date`}
          </p>
        )}
        <Link to={`/submissions/${submissionId}?topic=triage#score`} className="link block text-xs">
          See score components
        </Link>
      </details>
    </>
  );
}

/** The three readings on the overview, briefly, with the reasons and the feedback control. */
function ScoreCard({ submission: s }: PanelProps) {
  const triage = useQuery({ queryKey: ["triage", s.id], queryFn: () => api.triage(s.id) });
  const t = triage.data;
  const kept = t?.structure === 1;
  return (
    <Card className="md:col-span-2 xl:col-span-1">
      <CardHeader>
        <CardTitle>Score</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {triage.isPending && <Working>Loading…</Working>}
        {triage.isError && <Failed what="the score" error={triage.error} retry={triage.refetch} />}
        {t && !t.score && <Notice kind="waiting">{t.waiting ?? "Not scored yet."}</Notice>}
        {t?.score && (
          <>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <Marks file={s.id} of="score" now={scoreText(t.score)}>
                <ScoreWords state={t.score.state} value={t.score.value} figure="type-score" />
              </Marks>
              {!kept && t.score.state === "scored" && <ScoreLabel file={s.id} />}
              <TierWords tier={kept ? t.score.tier : (t.tier?.tier ?? t.score.tier)} />
              <ScoreFeedback scoreId={t.score.id} given={t.my_feedback} />
            </div>
            {!kept && t.score.state === "scored" && <BelowScore submission={s} score={scoreText(t.score)} overview />}
            {kept && (
              <p className="text-muted-foreground">{t.earlier_structure ?? "This score uses earlier scoring rules."}</p>
            )}
            <ScoreReasons triage={t} submissionId={s.id} />
          </>
        )}
      </CardContent>
    </Card>
  );
}
ScoreCard.queries = (id: string) => [{ queryKey: ["triage", id], queryFn: () => api.triage(id) }];

/** A score, or a stage at which a line's expiring premium may be given before one. */
const triaged = (s: SubmissionDetail) => s.score_state !== null || s.stage === "extracted" || s.stage === "cleared";

/** The Triage topic, registered in `TOPICS` (`index.tsx`). */
export const TRIAGE_TOPIC: Topic = {
  key: "triage",
  label: "Triage",
  content: TriagePanel,
  hasData: triaged,
  attention: (s) =>
    s.stage !== "triaged"
      ? null
      : s.score_state === "needs_information"
        ? "Needs information"
        : s.score_state === "decline_suggested"
          ? "Decline suggested: a person decides"
          : null,
};

/** The score card, first on the overview (`OVERVIEW_CARDS` in `index.tsx`). */
export const SCORE_CARD: OverviewCard = { key: "score", card: ScoreCard, shows: triaged };

/**
 * Triage in the submission file (docs/screens.md sections 3 and 4): the
 * Triage topic, with the score explained in two parts (appetite and book fit; likelihood
 * to bind), the decisions at triage, the missing values a person can give, and how the
 * score is worked out; and the score card on the overview. Every word about a rule or a
 * reason comes from the API, worded by code; every decision is the API's to allow.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardBleed, CardContent, CardHeader, CardTitle, SectionCard } from "@/components/ui/card";
import { FeedbackControl } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Marked, Notice, rowTint, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type Enterable,
  type GroupRecord,
  type Line,
  type LineTier,
  type ModelPart,
  type PlaybookFlag,
  type Reason,
  type RuleApplied,
  type ScoreState,
  type SubmissionDetail,
  type Triage,
  type TriageLine,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, plural } from "@/lib/format";
import { SCORE_STATE_MARK, TIER_MARK } from "@/lib/status";
import { cn } from "@/lib/utils";

import { SpottedFlags } from "./flags";
import { refusedHere, type OverviewCard, type PanelProps, type Topic } from "./shared";

// -- words and marks, shared with the work queue -------------------------------------------

export const TIER_WORDS: Record<LineTier, string> = {
  preferred: "Preferred",
  considered: "Considered",
  undesirable: "Undesirable",
  na: "N/A",
  attractive: "Attractive",
  caution: "Caution",
  adverse: "Adverse",
  note: "Note",
  none: "No tier",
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

/** A tier as a chip: its signal and icon with the word; Note is a neutral chip. */
export function TierWords({ tier, className }: { tier: LineTier; className?: string }) {
  if (tier === "none") return <span className={cn("text-faint", className)}>{TIER_WORDS.none}</span>;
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
  // Not scored: the state as a chip in place of the number.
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
  if (kind === "broker") return "likelihood";
  if (kind === "playbook" && target) return `playbook-${target}`;
  if (kind === "missing") return "missing";
  return null;
}

const firstLower = (text: string) => text.charAt(0).toLowerCase() + text.slice(1);

const SIGN = (helps: boolean | null) => (helps === true ? "+" : helps === false ? "−" : "·");

/**
 * Reasons in two short lists: appetite and book fit, then likelihood to bind. Each
 * leads to its evidence on the Triage topic when `submissionId` is given.
 */
export function ReasonLists({
  reasons,
  submissionId,
  className,
}: {
  reasons: Reason[];
  submissionId?: string;
  className?: string;
}) {
  const parts: [string, Reason[]][] = [
    ["Appetite and book fit", reasons.filter((r) => r.factor !== "hit_ratio")],
    ["Likelihood to bind", reasons.filter((r) => r.factor === "hit_ratio")],
  ];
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
                const text = reason.text;
                // The sign hangs in its own column, so wrapped words line up under the words.
                return (
                  <li key={index} className="flex gap-1.5">
                    <span aria-hidden className="w-2 shrink-0 text-center text-muted-foreground">
                      {SIGN(reason.helps)}
                    </span>
                    {submissionId && anchor ? (
                      <Link
                        to={{ pathname: `/submissions/${submissionId}`, search: "?topic=triage", hash: anchor }}
                        className="hover:underline"
                      >
                        {text}
                      </Link>
                    ) : (
                      <span>{text}</span>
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
  label,
  confirm,
  pending,
  onSubmit,
  onCancel,
}: {
  label: string;
  confirm: string;
  pending: boolean;
  onSubmit: (reason: string) => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    if (reason.trim()) onSubmit(reason.trim());
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2 animate-enter" aria-label={label}>
      <label className="block min-w-64 flex-1 text-xs">
        <span className="mb-1 block text-faint">{label} (required)</span>
        <Input
          autoFocus
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="Why, for the log"
          maxLength={4000}
        />
      </label>
      <Button type="submit" variant="outline" disabled={!reason.trim() || pending}>
        {confirm}
      </Button>
      <Button type="button" variant="ghost" onClick={onCancel}>
        Cancel
      </Button>
      {pending && <Working>Saving</Working>}
    </form>
  );
}

type Open = "decline" | "withdraw" | "send_on" | null;

const DECISIONS = ["move_to_review", "send_on_to_review", "decline", "withdraw", "drop_line", "restore_line"];

function Decisions({ submission: s, can, onChanged }: PanelProps) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState<Open>(null);
  const done = (updated?: SubmissionDetail) => {
    setOpen(null);
    void queryClient.invalidateQueries({ queryKey: ["triage", s.id] });
    // A new score can change what may be done next (send on, or move on): ask again.
    if (!updated) void queryClient.invalidateQueries({ queryKey: ["submission", s.id] });
    onChanged(updated);
  };
  const act = useMutation({
    mutationFn: async (args: { what: Exclude<Open, null> | "move" | "rescore"; reason?: string }) => {
      if (args.what === "move") return api.moveToReview(s.id);
      if (args.what === "decline") return api.decline(s.id, args.reason ?? "");
      if (args.what === "withdraw") return api.withdraw(s.id, args.reason ?? "");
      if (args.what === "send_on") return api.sendOnToReview(s.id, args.reason ?? "");
      await api.rescore(s.id);
      return undefined;
    },
    onSuccess: (updated) => done(updated),
  });
  // Outline buttons only: the page's one dark button is the header's (docs/screens.md).
  const buttons: { name: string; label: string; onClick: () => void }[] = [];
  if (can("move_to_review"))
    buttons.push({ name: "move", label: "Move on to review", onClick: () => act.mutate({ what: "move" }) });
  if (can("send_on_to_review"))
    buttons.push({ name: "send_on", label: "Send on to review…", onClick: () => setOpen("send_on") });
  if (can("rescore"))
    buttons.push({ name: "rescore", label: "Re-score", onClick: () => act.mutate({ what: "rescore" }) });
  if (can("decline")) buttons.push({ name: "decline", label: "Decline…", onClick: () => setOpen("decline") });
  if (can("withdraw")) buttons.push({ name: "withdraw", label: "Withdraw…", onClick: () => setOpen("withdraw") });
  if (buttons.length === 0) {
    // Offered to the role but not to this person on this file: say why, not nothing.
    const why = refusedHere(s, DECISIONS);
    return why ? <p className="text-muted-foreground">{why}</p> : null;
  }

  const forms: Record<Exclude<Open, null>, { label: string; confirm: string }> = {
    decline: { label: "Reason for declining", confirm: "Decline" },
    withdraw: { label: "Reason for withdrawing", confirm: "Withdraw" },
    send_on: { label: "Reason to send it on without the missing information", confirm: "Send on to review" },
  };
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Triage decisions">
        {buttons.map((b) => (
          <Button
            key={b.name}
            variant="outline"
            size="sm"
            disabled={act.isPending}
            onClick={b.onClick}
          >
            {b.label}
          </Button>
        ))}
        {act.isPending && <Working>Working</Working>}
      </div>
      {open && (
        <ReasonForm
          key={open}
          label={forms[open].label}
          confirm={forms[open].confirm}
          pending={act.isPending}
          onSubmit={(reason) => act.mutate({ what: open, reason })}
          onCancel={() => setOpen(null)}
        />
      )}
      {act.error && (
        <Notice kind="failed" role="alert">
          {act.error.message}
        </Notice>
      )}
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
    void queryClient.invalidateQueries({ queryKey: ["submission", s.id] });
    onChanged();
  };
  const drop = useMutation({
    mutationFn: (reason: string) => api.dropLine(s.id, line as Line, reason),
    onSuccess: done,
  });
  const restore = useMutation({ mutationFn: (which: Line) => api.restoreLine(s.id, which), onSuccess: done });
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
                <Button
                  variant="outline"
                  size="sm"
                  disabled={restore.isPending}
                  onClick={() => restore.mutate(d.line)}
                >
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
              onSubmit={(reason) => drop.mutate(reason)}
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
      {(drop.error ?? restore.error) && (
        <Notice kind="failed" role="alert">
          {(drop.error ?? restore.error)?.message}
        </Notice>
      )}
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

/** The playbook passages the score read: each counted once, saying whether a person
 * confirmed what a model spotted; dismissed flags and quotes not found move nothing. */
function PlaybookFlags({ flags, version }: { flags: PlaybookFlag[]; version: number | null }) {
  if (flags.length === 0) return null;
  return (
    <div className="space-y-1" id="playbook">
      <p className="text-xs text-faint">The playbook{version ? ` (version ${version})` : ""}: counted once per passage</p>
      <ul className="space-y-2">
        {flags.map((f) => (
          <li key={f.key} id={f.passage ? `playbook-${f.passage.id}` : undefined}>
            {f.counted ? (
              <Marked kind={TIER_MARK.caution}>
                Playbook flag: {f.statement}{" "}
                <span className="tabular-nums text-muted-foreground">({f.points} points)</span>
              </Marked>
            ) : (
              <span className="text-muted-foreground">{f.statement || "A flag"}</span>
            )}
            <span className="block text-xs text-faint">
              {f.passage_words} · {f.confirmation}
              {f.spotted.length > 0 &&
                ` · ${plural(f.spotted.length, "flag")} spotted: ` +
                  f.spotted
                    .map((x) =>
                      x.status === "dismissed"
                        ? "dismissed"
                        : x.evidence === "not_found"
                          ? "source not found"
                          : x.status === "confirmed"
                            ? `confirmed${x.confirmed_by ? ` by ${x.confirmed_by}` : ""}`
                            : "not yet confirmed",
                    )
                    .join(", ")}
              {f.rules.length > 0 && ` · from ${plural(f.rules.length, "rule")}: ${f.rules.map((r) => r.name).join(", ")}`}
            </span>
          </li>
        ))}
      </ul>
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
  const words = field
    .replaceAll("_", " ")
    .replace(/\b(sic|naics|fein|tiv)\b/gi, (w) => w.toUpperCase());
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/**
 * Where a rule comes from and what it read, as one line of meta cut short; opened, the
 * whole passage with its context and each value read with whether it is proposed or
 * confirmed.
 */
function RuleSource({ rule }: { rule: RuleApplied }) {
  const { passage, facts } = rule;
  if (!passage && facts.length === 0) return null;
  const where = passage ? `Passage ${passage.locator ?? passage.text}` : null;
  const short = [where, facts.length > 0 && `Read: ${facts.map((f) => fieldWords(f.field)).join(", ")}`]
    .filter(Boolean)
    .join(" · ");
  return (
    <details className="group type-meta">
      {/* The summary is the toggle: one line, cut short (the table sizes its cell from
          it, so it is capped). The details sit below it, selectable without closing. */}
      <summary className="flex max-w-[60ch] cursor-pointer list-none items-start gap-1 rounded-sm hover:text-muted-foreground [&::-webkit-details-marker]:hidden">
        <ChevronRight aria-hidden className="mt-0.5 size-3 shrink-0 transition-transform group-open:rotate-90" />
        <span className="min-w-0 truncate">{short}</span>
      </summary>
      <div className="space-y-0.5 pl-4">
        {where && (
          <p>
            {where}
            {passage?.context ? ` (${passage.context})` : ""}
          </p>
        )}
        {facts.length > 0 && (
          <p>Read: {facts.map((f) => `${fieldWords(f.field)} (${f.status ?? "proposed"})`).join(", ")}</p>
        )}
      </div>
    </details>
  );
}

function RuleLine({ rule }: { rule: RuleApplied }) {
  return (
    <li id={`rule-${rule.rule_id}`} className="scroll-mt-20 space-y-0.5">
      <p>
        {rule.word === "Adverse" ? (
          <Marked kind="held">Suggested: decline this line</Marked>
        ) : rule.word === "Decline suggested" ? (
          <Marked kind="held">Decline suggested: {rule.message}</Marked>
        ) : rule.outcome === "comment" ? (
          <span>“{rule.message}”</span>
        ) : (
          <span>{rule.message}</span>
        )}
        <span className="text-muted-foreground"> · {rule.name}</span>
        {rule.points !== null && (
          <span className="text-muted-foreground tabular-nums">
            {" "}
            · {Number(rule.points) > 0 ? "+" : "−"}
            {Math.abs(Number(rule.points))} points{rule.counted ? "" : " (passage already counted)"}
          </span>
        )}
      </p>
      <p className="text-xs text-muted-foreground">{rule.wording}</p>
      <RuleSource rule={rule} />
    </li>
  );
}

function LineRow({ line, industry }: { line: TriageLine; industry: string | null }) {
  const p = line.profitability;
  return (
    // A line the rules made Adverse or Caution is itself the exception: its row is tinted.
    <tr
      id={`line-${line.line}`}
      className={cn("scroll-mt-20 border-b border-subtle align-top last:border-b-0", rowTint(TIER_MARK[line.tier]))}
    >
      <td className="px-4 py-2.5">{line.label}</td>
      <td className="px-4 py-2.5 whitespace-nowrap">
        <TierWords tier={line.tier} />
      </td>
      <td className="px-4 py-2.5">
        {line.rules.length === 0 ? (
          <span className="text-faint">No rule applied to this line</span>
        ) : (
          <ul className="space-y-2">
            {line.rules.map((rule) => (
              <RuleLine key={rule.rule_id} rule={rule} />
            ))}
          </ul>
        )}
      </td>
      <td className="px-4 py-2.5 min-w-44">
        {p.tier ? (
          <span>
            Tier {p.tier}
            {p.points !== null && <span className="text-muted-foreground"> · {wholeScore(p.points)} points</span>}
            {p.lowest && <span className="block text-xs text-faint">lowest: the one used</span>}
            {p.row && (
              <span className="block text-xs text-faint">
                {p.row.state} · {industry ?? p.row.industry_type}
                {p.row.note ? ` · ${p.row.note}` : ""}
              </span>
            )}
          </span>
        ) : (
          <span className="text-faint">{p.why_none ? p.why_none.replace(/^./, (c) => c.toUpperCase()) : "No tier"}</span>
        )}
        <span className="block text-xs text-faint">
          Governing state {line.governing_state ?? "unknown"}
        </span>
      </td>
    </tr>
  );
}

function EnterValue({ submission, item, can }: { submission: SubmissionDetail; item: Enterable; can: PanelProps["can"] }) {
  const queryClient = useQueryClient();
  const [value, setValue] = useState("");
  const enter = useMutation({
    mutationFn: () => api.enterValue(submission.id, item.path, value.trim()),
    onSuccess: (triage) => {
      queryClient.setQueryData(["triage", submission.id], triage);
      void queryClient.invalidateQueries({ queryKey: ["submission", submission.id] });
      void queryClient.invalidateQueries({ queryKey: ["submissions"] });
      void queryClient.invalidateQueries({ queryKey: ["activity", submission.id] });
      setValue("");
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
  if (!can("enter_value")) return <p>{item.label}: unknown</p>;
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (value.trim()) enter.mutate();
      }}
    >
      <label className="block text-xs">
        <span className="mb-1 block text-faint">
          {item.label}
          {item.hint ? `, ${item.hint}` : ""}
        </span>
        <Input value={value} onChange={(event) => setValue(event.target.value)} className="w-48" />
      </label>
      <Button type="submit" variant="outline" size="sm" disabled={!value.trim() || enter.isPending}>
        Enter
      </Button>
      {enter.isPending && <Working>Scoring again</Working>}
      {enter.error && <Notice kind="failed">{enter.error.message}</Notice>}
    </form>
  );
}

function Section({ title, children, id, meta }: { title: string; children: ReactNode; id?: string; meta?: ReactNode }) {
  return (
    <SectionCard id={id} title={title} meta={meta} level={3}>
      {children}
    </SectionCard>
  );
}

const TRIGGER_WORDS: Record<string, string> = {
  triage: "triaged",
  fact_changed: "a value changed",
  rescore: "re-scored",
  review_started: "review started",
};

// -- the topic ------------------------------------------------------------------------------------

export function TriagePanel(props: PanelProps) {
  const { submission: s, can } = props;
  const triage = useQuery({ queryKey: ["triage", s.id], queryFn: () => api.triage(s.id) });
  const location = useLocation();
  // A reason's link leads here with the evidence's place in the address.
  useEffect(() => {
    if (!triage.data || !location.hash) return;
    document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: "start" });
  }, [triage.data, location.hash]);

  if (triage.isPending) return <Working>Loading the score…</Working>;
  if (triage.isError) return <Notice kind="failed">{triage.error.message}</Notice>;
  const t: Triage = triage.data;
  if (!t.score) {
    return (
      <div className="space-y-3">
        <Notice kind="waiting">{t.waiting ?? "Triage has not run on this submission yet."}</Notice>
        <Decisions {...props} />
      </div>
    );
  }
  const score = t.score;
  const read = Object.entries(t.facts_read)
    .map(([status, count]) => `${count} ${status}`)
    .join(", ");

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
        <p className="type-meta">
          {score.state === "scored" ? "scored" : "triaged"} under appetite guide v{t.appetite_version} and score
          settings v{t.settings_version}
          {t.playbook_version !== null && `, playbook v${t.playbook_version}`}
          {t.likelihood?.model?.evaluated && `, likelihood model v${t.likelihood.model.number}`}
          {(!t.appetite_is_current || !t.settings_is_current) && " (newer versions are approved: re-score to use them)"}
        </p>
        {score.state === "decline_suggested" && (
          <p className="text-muted-foreground">
            Every requested line is Adverse for this class, or a rule suggests declining the submission. Nothing is
            declined until a person decides.
          </p>
        )}
        {score.state === "needs_information" && (
          <p className="text-muted-foreground">
            A rule that could suggest a decline cannot be evaluated until{" "}
            {t.missing.map((m) => firstLower(m.label)).join(", ") || "the missing values"} arrive. It is not ranked
            until then, or until a manager sends it on with a reason.
          </p>
        )}
        {t.assigned_by && s.assigned_underwriter && (
          <p className="text-muted-foreground">
            Assigned to {s.assigned_underwriter.name} by assignment rule {t.assigned_by.rule_ordinal}
            {t.assigned_by.rule && <span className="text-faint"> ({t.assigned_by.rule})</span>}
          </p>
        )}
        <Decisions {...props} />
      </header>
      </Card>

      {/* Stacked, so the reasons get the page's width (Step 3b: side by side, "Why" was a
          column a few words wide). */}
      <div className="space-y-6">
        <Section title="Appetite and book fit">
          <p className="text-muted-foreground">
            Industry type{" "}
            {t.industry ? (
              <span className="text-foreground">
                {t.industry.name} <span className="text-faint">· {t.industry.segment}</span>
              </span>
            ) : (
              <span className="text-foreground">unknown: {firstLower(t.industry_missing ?? "")}</span>
            )}
          </p>
          <CardBleed>
            <table className="w-full text-left">
              <thead>
                <tr className="border-b">
                  <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Line</th>
                  <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Tier</th>
                  <th className="border-b border-border bg-muted px-4 py-2 text-left type-label w-1/2">Why</th>
                  <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">
                    Profitability
                    {t.profitability_synthetic && <span className="ml-1">(synthetic table)</span>}
                  </th>
                </tr>
              </thead>
              <tbody>
                {t.lines.map((line) => (
                  <LineRow key={line.line} line={line} industry={t.industry?.name ?? null} />
                ))}
              </tbody>
            </table>
          </CardBleed>
          <DroppedLines {...props} triage={t} />
          <PlaybookFlags flags={t.playbook_flags} version={t.playbook_version} />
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
              <p className="text-xs text-faint">Needs a person: what the appetite guide says that no rule can</p>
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
        </Section>

        <Section title="Likelihood to bind" id="likelihood">
          {t.likelihood ? (
            // A two-up row: the words (2) beside the records table (3), stacked when narrow.
            <div className="flex flex-wrap items-start gap-6">
            <div className="measure min-w-0 flex-[2_1_300px] space-y-2">
              <p className="type-metric">{t.likelihood.level_words}</p>
              <p>{t.likelihood.words}</p>
              <p className="text-xs text-faint">
                Quotes from {formatDate(t.likelihood.since)} to {formatDate(t.likelihood.until)}, from recorded
                outcomes.
              </p>
              <p className="text-muted-foreground">
                {t.likelihood.days_to_effective_date === null
                  ? "Days to the effective date: unknown"
                  : `${t.likelihood.days_to_effective_date} days from receipt to the effective date`}
                <span className="block text-xs text-faint">
                  {t.likelihood.model?.evaluated &&
                  t.likelihood.model.inputs.some((i) => i.name === "days_to_effective_date")
                    ? "Read by the likelihood model."
                    : "Shown as context; not part of the score."}
                </span>
              </p>
              {t.likelihood.model && <ModelInputs model={t.likelihood.model} />}
            </div>
              {t.likelihood.records.length > 0 && (
                <div className="min-w-0 flex-[3_1_420px] space-y-1">
                  <p className="text-xs text-faint">
                    Hit ratio by broker, office and industry type.{" "}
                    {t.likelihood.model?.evaluated
                      ? "The likelihood model reads its own inputs, listed above."
                      : "The score reads the broker's."}
                  </p>
                  <RecordsTable records={t.likelihood.records} caption="Hit ratio by broker, office and industry type" />
                </div>
              )}
            </div>
          ) : (
            <p className="text-faint">unknown</p>
          )}
        </Section>
      </div>

      {t.missing.length > 0 && (
        <Section title="What is missing" id="missing">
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
          {t.enterable.length > 0 && (
            <div className="space-y-2">
              {t.enterable.map((item) => (
                <EnterValue key={item.path} submission={s} item={item} can={can} />
              ))}
            </div>
          )}
        </Section>
      )}

      <Section title="Factors">
        <ul className="flex flex-wrap gap-x-6 gap-y-2">
          {score.factors.map((f) => (
            <li key={f.key}>
              {f.label}{" "}
              {f.value === null ? (
                <span className="text-faint">left out: {f.left_out_because}</span>
              ) : (
                <>
                  <span className="type-value">{wholeScore(f.value)}</span>
                  <span className="text-muted-foreground tabular-nums">
                    {" "}
                    (weight {wholeScore(f.weight)}
                    {f.weight !== f.weight_used ? `, ${Number(f.weight_used)} used` : ""})
                  </span>
                </>
              )}
            </li>
          ))}
          <li>
            →{" "}
            <ScoreWords state={score.state} value={score.value} />
          </li>
        </ul>
        {read && <p className="text-xs text-faint">Values the rules read: {read}</p>}
      </Section>

      <SpottedFlags {...props} />

      <details className="space-y-2">
        <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
          How the score is worked out (score settings v{t.settings_version})
        </summary>
        <div className="mt-2 measure space-y-2">
          {t.how_worked_out.map((sentence, index) => (
            <p key={index}>{sentence}</p>
          ))}
        </div>
      </details>

      {t.earlier.length > 0 && (
        <details>
          <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
            Earlier scores ({t.earlier.length})
          </summary>
          <ul className="mt-2 space-y-1">
            {t.earlier.map((e) => (
              <li key={e.id} className="text-muted-foreground">
                <ScoreWords state={e.state} value={e.value} />, {TIER_WORDS[e.tier].toLowerCase()} ·{" "}
                {e.trigger ? TRIGGER_WORDS[e.trigger] : "scored"} {formatDateTime(e.computed_at)} · appetite guide v
                {e.appetite_version} · score settings v{e.settings_version}
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="text-xs text-faint">Scored {formatDateTime(score.computed_at)}.</p>
    </div>
  );
}
TriagePanel.queries = (id: string) => [{ queryKey: ["triage", id], queryFn: () => api.triage(id) }];

/** The score on the overview, with its reasons in two parts and the feedback control. */
function ScoreCard({ submission: s }: PanelProps) {
  const triage = useQuery({ queryKey: ["triage", s.id], queryFn: () => api.triage(s.id) });
  const t = triage.data;
  return (
    <Card className="md:col-span-2 xl:col-span-1">
      <CardHeader>
        <CardTitle>Score</CardTitle>
        <Link to={`/submissions/${s.id}?topic=triage`} className="link text-xs">
          Triage
        </Link>
      </CardHeader>
      <CardContent className="space-y-3">
        {triage.isPending && <Working>Loading…</Working>}
        {triage.isError && <Notice kind="failed">{triage.error.message}</Notice>}
        {t && !t.score && <Notice kind="waiting">{t.waiting ?? "Not scored yet."}</Notice>}
        {t?.score && (
          <>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <ScoreWords state={t.score.state} value={t.score.value} figure="type-score" />
              <TierWords tier={t.score.tier} />
              <ScoreFeedback scoreId={t.score.id} given={t.my_feedback} />
            </div>
            <ReasonLists reasons={t.score.reasons} submissionId={s.id} />
            {t.likelihood && (
              <p className="text-muted-foreground">
                {/* From receipt, so it does not move as days pass; the Key figures card counts from today (K3a). */}
                {t.likelihood.days_to_effective_date === null
                  ? "Days from receipt to the effective date unknown"
                  : `${t.likelihood.days_to_effective_date} days from receipt to the effective date`}
              </p>
            )}
            <Link to={`/submissions/${s.id}?topic=triage`} className="link block text-xs">
              How the score is worked out
            </Link>
          </>
        )}
      </CardContent>
    </Card>
  );
}
ScoreCard.queries = (id: string) => [{ queryKey: ["triage", id], queryFn: () => api.triage(id) }];

const triaged = (s: SubmissionDetail) => s.score_state !== null || s.stage === "cleared";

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

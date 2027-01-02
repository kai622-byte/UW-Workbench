/**
 * The hand-off in the submission file (docs/screens.md section 3): the
 * Endorsements and hand-off topic (each requested line's endorsements, each with the
 * rule that recommended it or the person who added it; adding and removing with a
 * reason; running the recommendations again; the hand-off ready for rating) and the
 * Outcomes topic (indicated, quoted, bound, lost or withdrawn, with the premium as
 * reported, a premium for each line and what was known at the quote).
 * Every rule is worded by the API from the rule itself; every action is the API's to
 * allow. The premium is shown exactly as it was entered and never worked on.
 */

import { Unsaved, Value, WhatChanged } from "@/components/what-changed";
import { useChange } from "@/lib/use-change";
import { fullStop, pair, stageChange, type Words } from "@/lib/what-changed";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";

import { Next } from "@/components/next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice, NoticeList, Tag, Working } from "@/components/ui/marks";
import { Failed } from "@/components/ui/states";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type Finding,
  type Handoff,
  type Line,
  type LineEndorsements,
  type OpenWarning,
  type Outcome,
  type OutcomeInput,
  type Rerun,
  type SelectionView,
  type SubmissionDetail,
} from "@/lib/api";
import { formatAsReported, formatDate, formatDateTime, label, plural } from "@/lib/format";

import { useAuth } from "@/lib/auth";
import { Preliminary, StopsCheck } from "./ai-check";
import { goesOn, inWarnings, lookThrough, onHold, recommendedCount, whose } from "@/lib/next-step";
import { useTopicLink } from "@/lib/url-state";

import { useDecision } from "./decide";
import { Way } from "./first-card";
import { loadFindings } from "./risk/pieces";
import { refusedHere, type PanelProps, type Topic } from "./shared";

const handoffKey = (id: string) => ["handoff", id] as const;

function Section({ title, children, id }: { title: ReactNode; children: ReactNode; id?: string }) {
  return (
    <section id={id} className="scroll-mt-20 space-y-2">
      <h3 className="type-subheading">{title}</h3>
      {children}
    </section>
  );
}

/** A change that needs a reason: a field and a button, opened from the action. */
function ReasonForm({
  label,
  confirm,
  pending,
  onSubmit,
  onCancel,
  children,
}: {
  label: string;
  confirm: string;
  pending: boolean;
  onSubmit: (reason: string) => void;
  onCancel: () => void;
  children?: ReactNode;
}) {
  const [reason, setReason] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    if (reason.trim()) onSubmit(reason.trim());
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2 animate-enter" aria-label={label}>
      {children}
      <label className="block min-w-64 flex-1 text-xs">
        <span className="mb-1 block text-muted-foreground">Reason (required)</span>
        <Input
          autoFocus={!children}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="Why, for the log"
          maxLength={4000}
        />
      </label>
      <Button type="submit" variant="outline" disabled={!reason.trim() || pending}>
        {confirm}
      </Button>
      <Button type="button" variant="ghost" disabled={pending} onClick={onCancel}>
        Cancel
      </Button>
      {pending && <Working>Saving</Working>}
    </form>
  );
}

// -- the Endorsements and hand-off topic -------------------------------------------------------

function Who({ view }: { view: SelectionView }) {
  const s = view.selection;
  if (!s.change_reason) return null;
  const what = s.selected ? (s.recommended ? "Added back" : "Added") : "Removed";
  return (
    <span className="block text-xs text-muted-foreground">
      {what} by {view.changed_by?.name ?? "a person"}
      {s.changed_at ? ` on ${formatDate(s.changed_at)}` : ""}: {s.change_reason}
    </span>
  );
}

function SelectionRow({
  view,
  canAdjust,
  onChange,
  pending,
}: {
  view: SelectionView;
  canAdjust: boolean;
  onChange: (selected: boolean, reason: string, close: () => void) => void;
  pending: boolean;
}) {
  const [open, setOpen] = useState(false);
  const s = view.selection;
  return (
    <li className="space-y-1 border-t py-2 first:border-t-0" data-testid={`endorsement-${s.line}-${s.endorsement.code}`}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className={s.selected ? "" : "text-muted-foreground line-through"}>{view.name}</span>
        {s.recommended ? <span className="type-meta">Recommended</span> : <Tag>Added by a person</Tag>}
        {!s.selected && <span className="text-xs text-muted-foreground">removed</span>}
        {canAdjust && !open && (
          <Button variant="outline" size="sm" className="ml-auto" disabled={pending} onClick={() => setOpen(true)}>
            {s.selected ? "Remove…" : "Add back…"}
          </Button>
        )}
      </div>
      {view.rule && (
        <details className="type-meta">
          <summary className="link w-fit cursor-pointer">Why this endorsement?</summary>
          <p>{view.rule.wording} (endorsement rules v{view.rule.version_number})</p>
        </details>
      )}
      <Who view={view} />
      {open && (
        <ReasonForm
          label={`${s.selected ? "Remove" : "Add back"} ${view.name}`}
          confirm={s.selected ? "Remove" : "Add back"}
          pending={pending}
          onSubmit={(reason) => onChange(!s.selected, reason, () => setOpen(false))}
          onCancel={() => setOpen(false)}
        />
      )}
    </li>
  );
}

function LineCard({
  line,
  handoff,
  canAdjust,
  submissionId,
}: {
  line: LineEndorsements;
  handoff: Handoff;
  canAdjust: boolean;
  submissionId: string;
}) {
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  // One already on the line, removed or not, is changed from its own row ("Add back").
  const onLine = new Set(line.selections.map((v) => v.selection.endorsement.code));
  const addable = handoff.catalogue.filter((e) => !onLine.has(e.code));
  const [code, setCode] = useState("");
  const at = "endorsements/" + line.line;
  const selections = (h: Handoff) => h.lines.find((l) => l.line === line.line)!.selections;
  const pick = (h: Handoff, code: string) => selections(h).find((v) => v.selection.endorsement.code === code);
  const change = useChange(submissionId, {
    read: () => api.handoff(submissionId), entry: /^handoff\.endorsement_(added|removed)$/,
    shows: (answer, args) => pick(answer, args.code)?.selection.selected === args.selected,
    saved: (answer, args) => {
      const verb = !args.selected ? "removed" : onLine.has(args.code) ? "added back" : "added";
      const now = selections(answer).filter((v) => v.selection.selected).length;
      return { at, did: [`You ${verb} “${pick(answer, args.code)!.name}”. ${line.label}: `,
        pair(selected, now), now === 1 ? " endorsement." : " endorsements."] };
    },
    send: (args: { code: string; selected: boolean; reason: string; close: () => void }) =>
      api.adjustEndorsement(submissionId, {
        line: line.line,
        endorsement_code: args.code,
        selected: args.selected,
        reason: args.reason,
      }),
    done: (updated, { close }) => {
      queryClient.setQueryData(handoffKey(submissionId), updated);
      void queryClient.invalidateQueries({ queryKey: ["activity", submissionId] });
      close();
    },
  });
  const selected = line.selections.filter((v) => v.selection.selected).length;
  return (
    <div className="rounded-lg border bg-card p-4" aria-label={line.label} role="group">
      <div className="flex flex-wrap items-baseline gap-x-3">
        <h4 className="type-section-header">{line.label}</h4>
        <span className="text-muted-foreground">
          {plural(selected, "endorsement")}
        </span>
      </div>
      {line.could_not_evaluate.length > 0 && (
        <Notice kind="waiting" className="mt-2">
          Could not be evaluated: {line.could_not_evaluate_labels.join(", ").toLowerCase()} missing. The
          recommendations for this line are incomplete, not empty.
        </Notice>
      )}
      {line.selections.length === 0 && line.could_not_evaluate.length === 0 && (
        <p className="mt-2 text-muted-foreground">No endorsement recommended for this line.</p>
      )}
      {line.selections.length > 0 && (
        <ul className="mt-2">
          {line.selections.map((view) => (
            <SelectionRow
              key={view.selection.id}
              view={view}
              canAdjust={canAdjust}
              pending={change.isPending}
              onChange={(isSelected, reason, close) =>
                change.mutate({ code: view.selection.endorsement.code, selected: isSelected, reason, close })
              }
            />
          ))}
        </ul>
      )}
      {canAdjust && !adding && addable.length > 0 && (
        <Button variant="outline" size="sm" className="mt-2" disabled={change.isPending} onClick={() => setAdding(true)}>
          Add an endorsement…
        </Button>
      )}
      {adding && (
        <div className="mt-2">
          <ReasonForm
            label={`Add an endorsement on ${line.label.toLowerCase()}`}
            confirm="Add"
            pending={change.isPending}
            onSubmit={(reason) => code && change.mutate({ code, selected: true, reason, close: () => { setAdding(false); setCode(""); } })}
            onCancel={() => setAdding(false)}
          >
            <label className="block text-xs">
              <span className="mb-1 block text-muted-foreground">Endorsement</span>
              <NativeSelect
                aria-label="Endorsement"
                value={code}
                onChange={(event) => setCode(event.target.value)}
                className="w-48"
              >
                <option value="">Choose…</option>
                {addable.map((e) => (
                  <option key={e.code} value={e.code}>
                    {e.title ?? `Endorsement ${e.code}`}
                  </option>
                ))}
              </NativeSelect>
            </label>
          </ReasonForm>
        </div>
      )}
      {change.error && <div className="mt-2"><Unsaved error={change.error} /></div>}
      <WhatChanged file={submissionId} at={at} className="mt-2" />
    </div>
  );
}

function recommendations(answer: Rerun | Handoff) {
  if (!("handoff" in answer)) return "The recommendations were run again.";
  const { newly_recommended: added, no_longer_recommended: removed, kept } = answer;
  const words = (name: string, changes: typeof added) => {
    const text = changes.map((c) => c.words).join("; ");
    return changes.length ? ` ${name}: ${text}${fullStop(text)}` : "";
  };
  const diff = words("Newly recommended", added) + words("No longer recommended", removed);
  return `Ran again under endorsement rules v${answer.version_number}.`
    + (diff || " Nothing changed: the same endorsements are recommended.") + words("Your changes, kept", kept);
}

const WARNINGS_SHOWN = 5;

function OpenWarningLine({ warning: w }: { warning: OpenWarning }) {
  const topic = useTopicLink(w.stays ?? "");
  return <>
    {w.label && w.now && <>{w.label}: <Value mark={{ was: w.was ?? undefined, now: w.now }} />{fullStop(w.now)} </>}{w.text}
    {w.stays && <>{" "}<Link className="link" {...topic()}>{w.stays === "drafts" ? "Review broker requests" : "Clearance"}</Link></>}
  </>;
}

/** What stands before the hand-off: first what stays open after it, then what the click settles. */
function Warnings({ all, offered }: { all: OpenWarning[]; offered: boolean }) {
  const [open, setOpen] = useState(false);
  const stays = all.filter((w) => w.stays);
  const settled = all.filter((w) => !w.stays);
  const one = settled.length === 1;
  const list = (items: OpenWarning[], name: string) => !!items.length && (
    <NoticeList aria-label={name} items={items.map((w) => ({ kind: "waiting", text: <OpenWarningLine warning={w} /> }))} />
  );
  return <>
    {list(stays, "Stays open after the hand-off")}
    {offered && !!settled.length && (
      <p><span className="type-value">{plural(settled.length, "warning")}. Handing off settles {one ? "it" : "them"}:</span>{" "}
        {one ? "it stays in Activity and no longer brings" : "they stay in Activity and no longer bring"} this file back to you.</p>
    )}
    {list(open ? settled : settled.slice(0, WARNINGS_SHOWN), "Warnings before the hand-off")}
    {!open && settled.length > WARNINGS_SHOWN && (
      <button className="link" onClick={() => setOpen(true)}>Show {settled.length - WARNINGS_SHOWN} more</button>
    )}
  </>;
}

function HandOff(props: PanelProps & { unavailable: boolean; next: boolean; handoff: Handoff }) {
  const { submission: s, onChanged } = props;
  const client = useQueryClient();
  const [note, setNote] = useState("");
  const activity = useTopicLink("activity");
  const findings = useQuery({ queryKey: ["findings", s.id], queryFn: () => loadFindings(s.id) });
  const handOff = useDecision({
    ...props,
    onChanged: (updated) => {
      for (const queryKey of [handoffKey(s.id), ["findings", s.id], ["waiting", s.id]])
        void client.invalidateQueries({ queryKey });
      onChanged(updated);
    },
  });
  const { user } = useAuth();
  const held = onHold(s, user?.id);
  const { reset } = handOff;
  const open = !held;
  const warnings = props.handoff.warnings.length;
  // What a refusal said is over with the hold.
  useEffect(() => { if (open) reset(); }, [open, reset]);
  if (held) return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <Marked key={String(handOff.isError)} kind="waiting" role={handOff.isError ? "alert" : undefined} data-refused={handOff.isError || undefined}>{handOff.isError ? "Not handed off." : "On hold."} {held.sentence}</Marked>
      <Way link={held.link} sentence={held.plain ? undefined : held.bar} />
    </div>
  );
  return (
    <div className="flex flex-wrap items-end gap-2">
      {findings.isError ? <Failed what="findings" error={findings.error} retry={findings.refetch} />
        : <Preliminary file={s.id} open={findings.data?.needs_attention} warnings={warnings} named={warnings && inWarnings(findings.data)} />}
      <StopsCheck file={s.id} action="Handing off" />
      <label className="block min-w-0 max-w-[560px] flex-1 basis-64 text-xs">
        <span className="mb-1 block text-muted-foreground">Note for the log (optional)</span>
        <Input value={note} onChange={(event) => setNote(event.target.value)} maxLength={4000} />
      </label>
      {!props.unavailable && (
        <Next on={props.next && !handOff.isPending} reserve={props.next}
          bar={{ sentence: lookThrough(recommendedCount(props.handoff), true, true), go: "Go to the hand-off" }}>
          {({ tag, thing }) => (
            <div className="flex items-center gap-2">
              {tag}
              <Button {...thing} variant="outline" disabled={handOff.isPending}
                onClick={() => handOff.mutate({ what: "hand_off", words: note.trim() })}>
                Hand off ready for rating
              </Button>
            </div>
          )}
        </Next>
      )}
      {handOff.isPending && <Working className="w-full">Handing off</Working>}
      {handOff.error && (
        <Notice kind="failed" role="alert" className="w-full">
          {handOff.error.message}
          {handOff.error.changed && <>{" "}<Link className="link" {...activity()}>Activity</Link></>}
        </Notice>
      )}
    </div>
  );
}

// How long to keep asking for recommendations that should follow the move to review.
const EXPECT_FOR_MS = 20_000;
const NOT_RUN = "No recommendations have run on this submission yet.";

function EndorsementsPanel(props: PanelProps) {
  const { user } = useAuth();
  const { submission: s, can } = props;
  const queryClient = useQueryClient();
  const [openedAt] = useState(() => Date.now());
  const handoff = useQuery({
    queryKey: handoffKey(s.id),
    queryFn: () => api.handoff(s.id),
    // The recommendations are written just after the move to review: ask again until
    // they are there, or the API says why they wait.
    refetchInterval: (query) => {
      const data = query.state.data;
      const expecting = s.stage === "in_review" && data && data.version_number === null && !data.waiting;
      return expecting && Date.now() - openedAt < EXPECT_FOR_MS ? 1500 : false;
    },
  });
  const again = useChange<void, Rerun | Handoff>(s.id, {
    send: () => api.runEndorsementsAgain(s.id), read: () => api.handoff(s.id), entry: /^handoff\.recommended$/,
    matches: (event) => event.details.trigger === "rescore",
    shows: (answer) => {
      const previous = handoff.data?.ran_at;
      return "ran_at" in answer && !!answer.ran_at && (previous === null || !!previous && Date.parse(answer.ran_at) > Date.parse(previous));
    },
    saved: (result) => ({ at: "endorsements/run", did: [recommendations(result)] }),
    done: (result) => {
      queryClient.setQueryData(handoffKey(s.id), "handoff" in result ? result.handoff : result);
      void queryClient.invalidateQueries({ queryKey: ["submission", s.id] });
      void queryClient.invalidateQueries({ queryKey: ["activity", s.id] });
    },
  });
  if (handoff.isPending) return <Working>Loading…</Working>;
  const failure = handoff.isError && <Failed what="the endorsements" error={handoff.error} retry={handoff.refetch} />;
  if (!handoff.data) return failure;
  const h = handoff.data;
  const canAdjust = can("adjust_endorsements");
  const review = s.stage === "in_review";
  const held = onHold(s, user?.id);
  const missing = review && h.version_number === null && !h.waiting;
  const expecting = handoff.dataUpdatedAt - openedAt < EXPECT_FOR_MS;
  const guide = review && can("hand_off") && goesOn(whose(s, user?.id)) && !handoff.isError && !again.isPending;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 className="type-section-header">Endorsements and hand-off</h2>
        {h.version_number !== null && (
          <span className="text-muted-foreground">
            Recommended under endorsement rules v{h.version_number}
            {h.ran_at ? ` on ${formatDateTime(h.ran_at)}` : ""}
          </span>
        )}
        {canAdjust && h.current_version_number !== null && (
          <Next on={guide && missing && !expecting}
            bar={{ sentence: NOT_RUN, go: "Go to “Run the recommendations”" }}>
            {({ tag, thing }) => (
              <div className="ml-auto flex items-center gap-2">
                {tag}
                <Button {...thing} variant="outline" size="sm" disabled={again.isPending} onClick={() => again.mutate()}>
                  {h.version_number === null ? "Run the recommendations" : "Run the recommendations again"}
                </Button>
              </div>
            )}
          </Next>
        )}
      </div>
      {failure}
      {h.waiting && <Notice kind="waiting">{h.waiting}.</Notice>}
      {h.version_number !== null && !h.version_is_current && h.current_version_number !== null && (
        <Notice kind="waiting">
          Endorsement rules v{h.current_version_number} is now current. Run the recommendations again to see what it
          changes; your own changes are kept.
        </Notice>
      )}
      {h.stale.length > 0 && !review && !h.handed_off && (
        <NoticeList aria-label="Decisions that may no longer hold" items={h.stale.map((text) => ({ kind: "waiting", text }))} />
      )}
      {again.isPending && <Working>Running the recommendations</Working>}
      <Unsaved error={again.error} />
      <WhatChanged file={s.id} at="endorsements/run" className="scroll-mb-40" />
      {missing &&
        (expecting ? (
          <p className="text-muted-foreground">
            <Working>Recommending endorsements</Working>
          </p>
        ) : (
          <Notice kind="waiting">{NOT_RUN}</Notice>
        ))}
      <p className="text-xs text-muted-foreground">
        Review the recommended endorsements by number.{canAdjust && " You can add or remove one with a reason."}
      </p>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,420px),1fr))] items-start gap-4">
        {h.lines.map((line) => (
          <LineCard key={line.line} line={line} handoff={h} canAdjust={canAdjust} submissionId={s.id} />
        ))}
      </div>

      <Section title="Hand-off" id="hand-off">
        {review && !held && <Warnings all={h.warnings} offered={can("hand_off")} />}
        {h.handed_off ? <>
          <p>
            <Marked kind="done">
              Handed off ready for rating by {h.handed_off.by?.name ?? "a person"} on{" "}
              {formatDateTime(h.handed_off.at)}
            </Marked>
            {h.handed_off.note && <span className="text-muted-foreground">: {h.handed_off.note}</span>}
          </p>
          {h.handed_off.changed_since.map((c) => (
            <p key={c.field}>Changed since: {c.label} <Value mark={c} />, by {c.by ?? "a document"} on {formatDateTime(c.at)}</p>
          ))}
          {h.handed_off.settled.length > 0 && (
            <div className="text-muted-foreground">
              <p>Settled with it:</p>
              <ul className="list-disc pl-5">{h.handed_off.settled.map((text, i) => <li key={i}>{text}</li>)}</ul>
            </div>
          )}
        </>
        : can("hand_off") || held ? (
          <HandOff {...props} unavailable={handoff.isError} next={guide && !missing} handoff={h} />
        ) : (
          <p className="text-muted-foreground">
            {refusedHere(s, ["hand_off"]) ??
              (s.stage === "in_review" ? "Your role does not hand submissions off." : "Not handed off.")}
          </p>
        )}
        {held && <Warnings all={h.warnings} offered={false} />}
      </Section>
    </div>
  );
}
EndorsementsPanel.queries = (id: string) => [{ queryKey: handoffKey(id), queryFn: () => api.handoff(id) }];

const REVIEWED: SubmissionDetail["stage"][] = ["in_review", "ready_for_rating", "bound", "lost", "withdrawn"];

type Flagged = Finding & { decision?: string };

const ENDORSEMENTS_TOPIC: Topic = {
  key: "endorsements",
  label: "Endorsements, hand-off",
  content: EndorsementsPanel,
  hasData: (s) => REVIEWED.includes(s.stage),
  attention: (s) => {
    const items = s.attention as Flagged[];
    const changed = (decision: string) =>
      items.some((a) => a.code === "decision_may_not_hold" && a.decision === decision);
    // After the hand-off too: a value it rested on may have changed since.
    if (changed("hand_off")) return "A value the hand-off rested on has changed";
    if (s.stage !== "in_review") return null;
    if (items.some((a) => a.code === "endorsement_unplaced")) return "A recommendation names no line";
    if (changed("endorsement_selection")) return "A value the recommendations read has changed";
    return null;
  },
};

// -- the Outcomes topic -------------------------------------------------------------------------

const OUTCOME_WORDS: Record<Outcome["kind"], string> = {
  indicated: "Indicated",
  quoted: "Quoted",
  bound: "Bound",
  lost: "Lost",
  withdrawn: "Withdrawn",
};
const WITH_LINE_PREMIUMS: Outcome["kind"][] = ["quoted", "bound"];
const SOURCE_WORDS: Record<Outcome["source"], string> = {
  person: "a person",
  import: "an import",
  synthetic_history: "the synthetic history",
  system_of_record: "the system of record",
};

function today(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** An amount as typed, without a currency sign, separators or spaces; never changed otherwise. */
const asTyped = (text: string) => text.trim().replace(/[$,\s]/g, "");

/** The lines still on the submission: a dropped line has no premium. */
function linesOf(s: SubmissionDetail): Line[] {
  const dropped = new Set((s.dropped_lines ?? []).map((d) => d.line));
  return s.lines.filter((line) => !dropped.has(line));
}

function RecordOutcome({ submission: s, outcomes, onChanged }: Pick<PanelProps, "submission" | "onChanged"> & { outcomes: Outcome[] }) {
  const queryClient = useQueryClient();
  const quoted = outcomes.some((o) => o.kind === "quoted");
  const indicated = outcomes.some((o) => o.kind === "indicated");
  const kinds: Outcome["kind"][] = [
    ...(quoted || indicated ? [] : (["indicated"] as const)),
    ...(quoted ? [] : (["quoted"] as const)),
    "bound",
    "lost",
    "withdrawn",
  ];
  const [kind, setKind] = useState<Outcome["kind"]>(kinds.includes("quoted") ? "quoted" : kinds[0]!);
  const [date, setDate] = useState(today());
  const [time, setTime] = useState("");
  const [premium, setPremium] = useState("");
  const [byLine, setByLine] = useState<Partial<Record<Line, string>>>({});
  const [note, setNote] = useState("");
  const record = useChange(s.id, {
    send: (input: OutcomeInput) => api.recordOutcome(s.id, input),
    read: (file) => file, entry: /^outcome\.recorded$/,
    consequence: ({ kind }) => (e) => e.action === "submission.stage_changed"
      && e.details.from_stage === "ready_for_rating" && e.details.to_stage === kind,
    matches: (e, input) => e.details.kind === input.kind && e.details.occurred_on === input.occurred_on,
    shows: async (file, input) => {
      const stage = ["indicated", "quoted"].includes(input.kind) ? "ready_for_rating" : input.kind;
      if (file.stage !== stage) return false;
      const fresh = await api.handoff(s.id);
      return fresh.outcomes.some((o) => o.kind === input.kind && o.occurred_on === input.occurred_on
        && !outcomes.some((old) => old.id === o.id));
    },
    saved: (file, input) => {
      const premium = input.premium ? ", " + formatAsReported(input.premium) : "";
      const did: Words = [{ now: `${input.kind} on ${formatDate(input.occurred_on)}${premium}.` }];
      const moved = file.stage !== s.stage ? stageChange(s, file) : undefined;
      return { at: "outcomes", version: file.version, did: did.concat(moved?.did ?? []), marks: moved?.marks };
    },
    done: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: handoffKey(s.id) });
      // A different outcome can arrive on a refusal. Only our own save clears the form.
      setKind("quoted");
      setDate(today());
      setTime("");
      setPremium("");
      setByLine({});
      setNote("");
      onChanged(updated);
    },
  });
  const chosen = kinds.includes(kind) ? kind : kinds[0]!;
  const lines = linesOf(s);
  const withLines = WITH_LINE_PREMIUMS.includes(chosen);
  function submit(event: FormEvent) {
    event.preventDefault();
    const linePremiums: Partial<Record<Line, string>> = {};
    if (withLines)
      for (const line of lines) {
        const typed = asTyped(byLine[line] ?? "");
        if (typed) linePremiums[line] = typed;
      }
    record.mutate({
      kind: chosen,
      occurred_on: date,
      occurred_at: time || null,
      // A withdrawal carries no premium, whatever was typed before switching to it.
      premium: chosen === "withdrawn" ? null : asTyped(premium) || null,
      line_premiums: linePremiums,
      note: note.trim() || null,
    });
  }
  const needsFigure = chosen === "indicated" && !asTyped(premium);
  return (
    <form onSubmit={submit} className="space-y-2 rounded-lg border p-4" aria-label="Record an outcome">
      <fieldset disabled={record.isPending} className="flex min-w-0 flex-wrap items-end gap-2">
        <label className="block text-xs">
          <span className="mb-1 block text-muted-foreground">Outcome</span>
          <NativeSelect aria-label="Outcome" value={chosen} onChange={(e) => setKind(e.target.value as Outcome["kind"])} className="w-36">
            {kinds.map((k) => (
              <option key={k} value={k}>
                {OUTCOME_WORDS[k]}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="block text-xs">
          <span className="mb-1 block text-muted-foreground">Date</span>
          <Input type="date" aria-label="Date" value={date} max={today()} onChange={(e) => setDate(e.target.value)} className="w-40" />
        </label>
        <label className="block text-xs">
          <span className="mb-1 block text-muted-foreground">Time (optional)</span>
          <Input type="time" aria-label="Time" value={time} onChange={(e) => setTime(e.target.value)} className="w-32" />
        </label>
        {chosen !== "withdrawn" && (
          <label className="block text-xs">
            <span className="mb-1 block text-muted-foreground">
              {chosen === "indicated" ? "Indicated figure, from the rating system" : "Premium as reported (optional)"}
            </span>
            <Input
              aria-label={chosen === "indicated" ? "Indicated figure" : "Premium as reported"}
              inputMode="decimal"
              placeholder={chosen === "indicated" ? "As the rating system gave it" : "As the rating system reported it"}
              value={premium}
              onChange={(e) => setPremium(e.target.value)}
              className="w-56"
            />
          </label>
        )}
        <label className="block min-w-48 flex-1 text-xs">
          <span className="mb-1 block text-muted-foreground">Note (optional)</span>
          <Input aria-label="Note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={4000} />
        </label>
      </fieldset>
      {withLines && lines.length > 0 && (
        <fieldset disabled={record.isPending} className="flex flex-wrap items-end gap-2">
          <legend className="mb-1 text-xs text-muted-foreground">Premium for each line, as reported (optional; a line left empty is unknown)</legend>
          {lines.map((line) => (
            <label key={line} className="block text-xs">
              <span className="mb-1 block text-muted-foreground">{label(line)}</span>
              <Input
                aria-label={`Premium for ${label(line).toLowerCase()}`}
                inputMode="decimal"
                value={byLine[line] ?? ""}
                onChange={(e) => setByLine((held) => ({ ...held, [line]: e.target.value }))}
                className="w-40"
              />
            </label>
          ))}
        </fieldset>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" variant="outline" disabled={record.isPending || !date || needsFigure}>
          Record {OUTCOME_WORDS[chosen].toLowerCase()}
        </Button>
        {record.isPending && <Working>Saving</Working>}
      </div>
      <p className="text-xs text-muted-foreground">
        {chosen === "indicated"
          ? "Indicated leaves the submission open and is not a quote. Copy the indication draft into your own mail first; nothing is sent from here."
          : chosen === "quoted"
            ? "Quoted leaves the submission open."
            : chosen === "withdrawn"
              ? "Withdrawn ends the submission. Without a quote recorded it does not count as a quote."
              : chosen === "lost" && indicated && !quoted
                ? "Lost ends the submission. After an indication with no quote, it is not a quote."
                : `${OUTCOME_WORDS[chosen]} ends the submission${quoted ? "" : ", and records the quote with it"}.`}{" "}
        {chosen === "indicated"
          ? "The figure is kept exactly as entered; no rule or score reads it."
          : "Premiums are kept exactly as entered, and never calculated, summed or split."}
      </p>
      <Unsaved error={record.error} />
    </form>
  );
}

function LinePremiums({ outcome: o }: { outcome: Outcome }) {
  if (!WITH_LINE_PREMIUMS.includes(o.kind) || (o.line_premiums.length === 0 && o.lines_unknown === 0)) return null;
  return (
    <span className="block text-xs text-muted-foreground" data-line-premiums>
      By line, as reported:{" "}
      {o.line_premiums.map((p, index) => (
        <span key={p.line}>
          {index > 0 && " · "}
          {label(p.line)} <span className="tabular-nums">{formatAsReported(p.premium)}</span>
          {p.source !== o.source && <span className="text-muted-foreground"> (from {SOURCE_WORDS[p.source]})</span>}
        </span>
      ))}
      {o.lines_unknown > 0 && (
        <span>
          {o.line_premiums.length > 0 && " · "}
          {plural(o.lines_unknown, "line")} unknown
        </span>
      )}
    </span>
  );
}

function Snapshot({ handoff }: { handoff: Handoff }) {
  const snap = handoff.quote_snapshot;
  if (!snap) return null;
  return (
    <p className="text-xs text-muted-foreground">
      What was known at the quote was kept on {formatDateTime(snap.taken_at)}
      {snap.reconstructed ? ", reconstructed from the import as it then stood" : ""}.
    </p>
  );
}

function OutcomesPanel({ submission: s, can, onChanged }: PanelProps) {
  const handoff = useQuery({ queryKey: handoffKey(s.id), queryFn: () => api.handoff(s.id) });
  if (handoff.isPending) return <Working>Loading…</Working>;
  if (handoff.isError)
    return (
      <Notice kind="failed" role="alert">
        {handoff.error.message}
      </Notice>
    );
  const list = handoff.data.outcomes;
  return (
    <div className="space-y-5">
      <h2 className="type-section-header">Outcomes</h2>
      {list.length === 0 ? (
        <p className="text-muted-foreground">No outcome recorded yet.</p>
      ) : (
        <ul className="space-y-2">
          {list.map((o) => (
            <li key={o.id} className="animate-enter" data-outcome={o.kind}>
              <span>{OUTCOME_WORDS[o.kind]}</span>{" "}
              <span className="text-muted-foreground">
                on {formatDate(o.occurred_on)}
                {o.occurred_at ? ` at ${o.occurred_at.slice(0, 5)}` : ""}
              </span>
              {o.premium !== null && (
                <span>
                  {" "}
                  · {o.kind === "indicated" ? "indicated figure" : "premium"}{" "}
                  <span className="tabular-nums">{formatAsReported(o.premium)}</span>{" "}
                  <span className="text-xs text-muted-foreground">{o.kind === "indicated" ? "as typed from the rating system" : "as reported"}</span>
                </span>
              )}
              {o.source === "synthetic_history" && <Tag className="ml-2">Synthetic</Tag>}
              <LinePremiums outcome={o} />
              <span className="block text-xs text-muted-foreground">
                {o.recorded_by
                  ? `Recorded by ${o.recorded_by.name}`
                  : o.source === "synthetic_history"
                    ? "Synthetic history"
                    : o.source === "system_of_record"
                      ? "From the system of record"
                      : "Imported"}
                {o.note ? `: ${o.note}` : ""}
              </span>
            </li>
          ))}
        </ul>
      )}
      <Snapshot handoff={handoff.data} />
      {can("record_outcome") && <RecordOutcome submission={s} outcomes={list} onChanged={onChanged} />}
      <WhatChanged file={s.id} at="outcomes" />
    </div>
  );
}
OutcomesPanel.queries = (id: string) => [{ queryKey: handoffKey(id), queryFn: () => api.handoff(id) }];

const OUTCOMES_TOPIC: Topic = {
  key: "outcomes",
  label: "Outcomes",
  content: OutcomesPanel,
  hasData: (s) => ["ready_for_rating", "bound", "lost"].includes(s.stage) || s.stage === "withdrawn",
};

export const HANDOFF_TOPICS: Topic[] = [ENDORSEMENTS_TOPIC, OUTCOMES_TOPIC];

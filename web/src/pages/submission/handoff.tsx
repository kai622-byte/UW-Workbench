/**
 * The hand-off in the submission file (`m2e-handoff`, docs/screens.md section 3): the
 * Endorsements and hand-off topic (each requested line's endorsements, each with the
 * rule that recommended it or the person who added it; adding and removing with a
 * reason; running the recommendations again; the hand-off ready for rating) and the
 * Outcomes topic (quoted, bound, lost or withdrawn, with the premium as reported).
 * Every rule is worded by the API from the rule itself; every action is the API's to
 * allow. The premium is shown exactly as it was entered and never worked on.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice, NoticeList, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type Finding,
  type Handoff,
  type LineEndorsements,
  type Outcome,
  type OutcomeInput,
  type Rerun,
  type SelectionView,
  type SubmissionDetail,
} from "@/lib/api";
import { formatDate, formatDateTime, plural } from "@/lib/format";

import { refusedHere, type PanelProps, type Topic } from "./shared";

const handoffKey = (id: string) => ["handoff", id] as const;

function Section({ title, children, id }: { title: ReactNode; children: ReactNode; id?: string }) {
  return (
    <section id={id} className="scroll-mt-20 space-y-2">
      <h3 className="text-sm font-semibold text-foreground">{title}</h3>
      {children}
    </section>
  );
}

/** A premium as reported: the digits as entered, grouped in thousands, never rounded. */
export function premiumWords(premium: string): string {
  const [whole = "", cents] = premium.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `$${grouped}${cents !== undefined ? `.${cents}` : ""}`;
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
        <span className="mb-1 block text-faint">Reason (required)</span>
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
      <Button type="button" variant="ghost" onClick={onCancel}>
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
  onChange: (selected: boolean, reason: string) => void;
  pending: boolean;
}) {
  const [open, setOpen] = useState(false);
  const s = view.selection;
  return (
    <li className="space-y-1 border-t py-2 first:border-t-0" data-testid={`endorsement-${s.line}-${s.endorsement.code}`}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className={s.selected ? "" : "text-faint line-through"}>{view.name}</span>
        {s.recommended ? <Tag>Recommended</Tag> : <Tag>Added by a person</Tag>}
        {!s.selected && <span className="text-xs text-muted-foreground">removed</span>}
        {canAdjust && !open && (
          <Button variant="ghost" size="sm" className="ml-auto" onClick={() => setOpen(true)}>
            {s.selected ? "Remove…" : "Add back…"}
          </Button>
        )}
      </div>
      {view.rule && (
        <span className="block text-xs text-faint">
          {view.rule.wording} <span className="whitespace-nowrap">(endorsement rules v{view.rule.version_number})</span>
        </span>
      )}
      <Who view={view} />
      {open && (
        <ReasonForm
          label={`${s.selected ? "Remove" : "Add back"} ${view.name}`}
          confirm={s.selected ? "Remove" : "Add back"}
          pending={pending}
          onSubmit={(reason) => {
            onChange(!s.selected, reason);
            setOpen(false);
          }}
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
  const change = useMutation({
    mutationFn: (args: { code: string; selected: boolean; reason: string }) =>
      api.adjustEndorsement(submissionId, {
        line: line.line,
        endorsement_code: args.code,
        selected: args.selected,
        reason: args.reason,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(handoffKey(submissionId), updated);
      void queryClient.invalidateQueries({ queryKey: ["activity", submissionId] });
      setAdding(false);
      setCode("");
    },
  });
  const selected = line.selections.filter((v) => v.selection.selected).length;
  return (
    <div className="rounded-lg border p-4" aria-label={line.label} role="group">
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
        <p className="mt-2 text-faint">No endorsement recommended for this line.</p>
      )}
      {line.selections.length > 0 && (
        <ul className="mt-2">
          {line.selections.map((view) => (
            <SelectionRow
              key={view.selection.id}
              view={view}
              canAdjust={canAdjust}
              pending={change.isPending}
              onChange={(isSelected, reason) =>
                change.mutate({ code: view.selection.endorsement.code, selected: isSelected, reason })
              }
            />
          ))}
        </ul>
      )}
      {canAdjust && !adding && addable.length > 0 && (
        <Button variant="ghost" size="sm" className="mt-2" onClick={() => setAdding(true)}>
          Add an endorsement…
        </Button>
      )}
      {adding && (
        <div className="mt-2">
          <ReasonForm
            label={`Add an endorsement on ${line.label.toLowerCase()}`}
            confirm="Add"
            pending={change.isPending}
            onSubmit={(reason) => code && change.mutate({ code, selected: true, reason })}
            onCancel={() => setAdding(false)}
          >
            <label className="block text-xs">
              <span className="mb-1 block text-faint">Endorsement</span>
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
      {change.error && (
        <Notice kind="failed" role="alert" className="mt-2">
          {change.error.message}
        </Notice>
      )}
    </div>
  );
}

function RerunWords({ rerun }: { rerun: Rerun }) {
  const parts: [string, string[]][] = [
    ["Newly recommended", rerun.newly_recommended.map((c) => c.words)],
    ["No longer recommended", rerun.no_longer_recommended.map((c) => c.words)],
    ["Your changes, kept", rerun.kept.map((c) => c.words)],
  ];
  const any = parts.some(([, items]) => items.length > 0);
  return (
    <div className="space-y-1 rounded-lg border p-3 animate-enter" role="status">
      <p>Ran again under endorsement rules v{rerun.version_number}.</p>
      {!any && <p className="text-muted-foreground">Nothing differs.</p>}
      {parts
        .filter(([, items]) => items.length > 0)
        .map(([title, items]) => (
          <p key={title} className="text-muted-foreground">
            {title}: {items.join("; ")}
          </p>
        ))}
    </div>
  );
}

function HandOff({ submission: s, onChanged }: Pick<PanelProps, "submission" | "onChanged">) {
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const handOff = useMutation({
    mutationFn: () => api.handOff(s.id, note.trim()),
    onSuccess: (updated: SubmissionDetail) => {
      setNote("");
      void queryClient.invalidateQueries({ queryKey: handoffKey(s.id) });
      onChanged(updated);
    },
  });
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="block min-w-64 flex-1 text-xs">
        <span className="mb-1 block text-faint">Note for the log (optional)</span>
        <Input value={note} onChange={(event) => setNote(event.target.value)} maxLength={4000} />
      </label>
      <Button variant="outline" disabled={handOff.isPending} onClick={() => handOff.mutate()}>
        Hand off ready for rating
      </Button>
      {handOff.isPending && <Working>Handing off</Working>}
      {handOff.error && (
        <Notice kind="failed" role="alert" className="w-full">
          {handOff.error.message}
        </Notice>
      )}
    </div>
  );
}

// How long to keep asking for recommendations that should follow the move to review.
const EXPECT_FOR_MS = 20_000;

function EndorsementsPanel({ submission: s, can, onChanged }: PanelProps) {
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
  const [rerun, setRerun] = useState<Rerun | null>(null);
  const again = useMutation({
    mutationFn: () => api.runEndorsementsAgain(s.id),
    onSuccess: (result) => {
      setRerun(result);
      queryClient.setQueryData(handoffKey(s.id), result.handoff);
      void queryClient.invalidateQueries({ queryKey: ["submission", s.id] });
      void queryClient.invalidateQueries({ queryKey: ["activity", s.id] });
    },
  });
  if (handoff.isPending) return <Working>Loading…</Working>;
  if (handoff.isError)
    return (
      <Notice kind="failed" role="alert">
        {handoff.error.message}
      </Notice>
    );
  const h = handoff.data;
  const canAdjust = can("adjust_endorsements");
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
          <Button
            variant="outline"
            size="sm"
            className="ml-auto"
            disabled={again.isPending}
            onClick={() => again.mutate()}
          >
            {h.version_number === null ? "Run the recommendations" : "Run the recommendations again"}
          </Button>
        )}
      </div>
      {h.waiting && <Notice kind="waiting">{h.waiting}.</Notice>}
      {h.version_number !== null && !h.version_is_current && h.current_version_number !== null && (
        <Notice kind="waiting">
          Endorsement rules v{h.current_version_number} is now current. Run the recommendations again to see what it
          changes; your own changes are kept.
        </Notice>
      )}
      {h.stale.length > 0 && (
        <NoticeList aria-label="Decisions that may no longer hold" items={h.stale.map((text) => ({ kind: "waiting", text }))} />
      )}
      {again.isPending && <Working>Running the recommendations</Working>}
      {again.error && (
        <Notice kind="failed" role="alert">
          {again.error.message}
        </Notice>
      )}
      {rerun && <RerunWords rerun={rerun} />}
      {h.version_number === null && !h.waiting && s.stage === "in_review" &&
        (handoff.dataUpdatedAt - openedAt < EXPECT_FOR_MS ? (
          <p className="text-muted-foreground">
            <Working>Recommending endorsements</Working>
          </p>
        ) : (
          <Notice kind="waiting">No recommendations have run on this submission yet.</Notice>
        ))}
      <p className="text-xs text-faint">
        A recommendation is advice. Endorsements are known by number until their titles are loaded.
      </p>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,420px),1fr))] items-start gap-4">
        {h.lines.map((line) => (
          <LineCard key={line.line} line={line} handoff={h} canAdjust={canAdjust} submissionId={s.id} />
        ))}
      </div>

      <Section title="Hand-off" id="hand-off">
        {h.handed_off ? (
          <p>
            <Marked kind="done">
              Handed off ready for rating by {h.handed_off.by?.name ?? "a person"} on{" "}
              {formatDateTime(h.handed_off.at)}
            </Marked>
            {h.handed_off.note && <span className="text-muted-foreground">: {h.handed_off.note}</span>}
          </p>
        ) : can("hand_off") ? (
          <HandOff submission={s} onChanged={onChanged} />
        ) : (
          <p className="text-faint">
            {refusedHere(s, ["hand_off"]) ??
              (s.stage === "in_review" ? "Your role does not hand submissions off." : "Not handed off.")}
          </p>
        )}
      </Section>
    </div>
  );
}
EndorsementsPanel.queries = (id: string) => [{ queryKey: handoffKey(id), queryFn: () => api.handoff(id) }];

const REVIEWED: SubmissionDetail["stage"][] = ["in_review", "ready_for_rating", "bound", "lost", "withdrawn"];

type Flagged = Finding & { decision?: string };

export const ENDORSEMENTS_TOPIC: Topic = {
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
  quoted: "Quoted",
  bound: "Bound",
  lost: "Lost",
  withdrawn: "Withdrawn",
};

function today(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

function RecordOutcome({ submission: s, outcomes, onChanged }: Pick<PanelProps, "submission" | "onChanged"> & { outcomes: Outcome[] }) {
  const queryClient = useQueryClient();
  const quoted = outcomes.some((o) => o.kind === "quoted");
  const kinds: Outcome["kind"][] = quoted ? ["bound", "lost", "withdrawn"] : ["quoted", "bound", "lost", "withdrawn"];
  const [kind, setKind] = useState<Outcome["kind"]>(kinds[0]!);
  const [date, setDate] = useState(today());
  const [premium, setPremium] = useState("");
  const [note, setNote] = useState("");
  const record = useMutation({
    mutationFn: (input: OutcomeInput) => api.recordOutcome(s.id, input),
    onSuccess: (updated) => {
      setPremium("");
      setNote("");
      void queryClient.invalidateQueries({ queryKey: handoffKey(s.id) });
      onChanged(updated);
    },
  });
  const chosen = kinds.includes(kind) ? kind : kinds[0]!;
  function submit(event: FormEvent) {
    event.preventDefault();
    record.mutate({
      kind: chosen,
      occurred_on: date,
      // A withdrawal carries no premium, whatever was typed before switching to it.
      premium: chosen === "withdrawn" ? null : premium.trim().replace(/[$,\s]/g, "") || null,
      note: note.trim() || null,
    });
  }
  return (
    <form onSubmit={submit} className="space-y-2 rounded-lg border p-4" aria-label="Record an outcome">
      <div className="flex flex-wrap items-end gap-2">
        <label className="block text-xs">
          <span className="mb-1 block text-faint">Outcome</span>
          <NativeSelect aria-label="Outcome" value={chosen} onChange={(e) => setKind(e.target.value as Outcome["kind"])} className="w-36">
            {kinds.map((k) => (
              <option key={k} value={k}>
                {OUTCOME_WORDS[k]}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="block text-xs">
          <span className="mb-1 block text-faint">Date</span>
          <Input type="date" aria-label="Date" value={date} max={today()} onChange={(e) => setDate(e.target.value)} className="w-40" />
        </label>
        {chosen !== "withdrawn" && (
          <label className="block text-xs">
            <span className="mb-1 block text-faint">Premium as reported (optional)</span>
            <Input
              aria-label="Premium as reported"
              inputMode="decimal"
              placeholder="As the rating system reported it"
              value={premium}
              onChange={(e) => setPremium(e.target.value)}
              className="w-56"
            />
          </label>
        )}
        <label className="block min-w-48 flex-1 text-xs">
          <span className="mb-1 block text-faint">Note (optional)</span>
          <Input aria-label="Note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={4000} />
        </label>
        <Button type="submit" variant="outline" disabled={record.isPending || !date}>
          Record {OUTCOME_WORDS[chosen].toLowerCase()}
        </Button>
        {record.isPending && <Working>Saving</Working>}
      </div>
      <p className="text-xs text-faint">
        {chosen === "quoted"
          ? "Quoted leaves the submission open."
          : chosen === "withdrawn"
            ? "Withdrawn ends the submission. Without a quote recorded it does not count as a quote."
            : `${OUTCOME_WORDS[chosen]} ends the submission${quoted ? "" : ", and records the quote with it"}.`}{" "}
        The premium is kept exactly as entered and never calculated.
      </p>
      {record.error && (
        <Notice kind="failed" role="alert">
          {record.error.message}
        </Notice>
      )}
    </form>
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
        <p className="text-faint">No outcome recorded yet.</p>
      ) : (
        <ul className="space-y-2">
          {list.map((o) => (
            <li key={o.id} className="animate-enter">
              <span>{OUTCOME_WORDS[o.kind]}</span>{" "}
              <span className="text-muted-foreground">on {formatDate(o.occurred_on)}</span>
              {o.premium !== null && (
                <span>
                  {" "}
                  · premium <span className="tabular-nums">{premiumWords(o.premium)}</span>{" "}
                  <span className="text-xs text-faint">as reported</span>
                </span>
              )}
              {o.source === "synthetic_history" && <Tag className="ml-2">Synthetic</Tag>}
              <span className="block text-xs text-faint">
                {o.recorded_by ? `Recorded by ${o.recorded_by.name}` : o.source === "import" ? "Imported" : "Synthetic history"}
                {o.note ? `: ${o.note}` : ""}
              </span>
            </li>
          ))}
        </ul>
      )}
      {can("record_outcome") && <RecordOutcome key={list.length} submission={s} outcomes={list} onChanged={onChanged} />}
    </div>
  );
}
OutcomesPanel.queries = (id: string) => [{ queryKey: handoffKey(id), queryFn: () => api.handoff(id) }];

export const OUTCOMES_TOPIC: Topic = {
  key: "outcomes",
  label: "Outcomes",
  content: OutcomesPanel,
  hasData: (s) => ["ready_for_rating", "bound", "lost"].includes(s.stage) || s.stage === "withdrawn",
};

export const HANDOFF_TOPICS: Topic[] = [ENDORSEMENTS_TOPIC, OUTCOMES_TOPIC];

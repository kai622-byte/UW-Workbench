/**
 * The walk-through of an uploaded guide's draft (docs/screens.md,
 * section 8): one step per group of the file (a row of the grid, or the text under a
 * heading), in the file's order. Each step shows the passages as they are in the file,
 * then each rule drafted from them in plain words, to confirm, edit or reject.
 *
 * Rules are worded by the API from the rule itself. Text a model wrote (a note) sits
 * inside `WrittenByAI`. By default only the steps where something changed are shown.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Notice, Tag } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import {
  api,
  type Decision,
  type FlagColour,
  type Guide,
  type GuideStep,
  type NoteStep,
  type PassageStep,
  type RuleStep,
  type VersionDetail,
} from "@/lib/api";
import { useUrlState } from "@/lib/url-state";

import { DecisionButtons, DecisionTag, RuleForm } from "./rules";

const CHANGE_WORDS: Record<RuleStep["change"], string> = {
  new: "New",
  changed: "Changed",
  carried: "Unchanged",
  kept: "Kept",
  manual: "Added by hand",
  loaded: "Loaded from a file",
  clarified: "From the chat",
};

function useRefresh() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ["config"] });
}

export function Walkthrough({
  guide,
  version,
  canEdit,
}: {
  guide: Guide;
  version: VersionDetail;
  canEdit: boolean;
}) {
  const url = useUrlState();
  const every = url.get("every") === "1";
  const steps = every ? guide.steps : guide.steps.filter((s) => s.changed);
  const wanted = Number(url.get("step") || "1");
  const index = Math.min(Math.max(Number.isFinite(wanted) ? wanted : 1, 1), Math.max(steps.length, 1));
  const step = steps[index - 1];
  const go = (to: number) => url.update({ step: to === 1 ? "" : String(to) });
  const editable = canEdit && version.status === "draft";

  return (
    <section aria-label="Walk-through" className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h3 className="type-section-header">Walk-through</h3>
        {step && (
          <p className="text-muted-foreground">
            Step {index} of {steps.length}: <span className="text-foreground">{step.title}</span>
          </p>
        )}
        <label className="ml-auto inline-flex items-center gap-1.5 text-muted-foreground">
          <input
            type="checkbox"
            className="accent-foreground"
            checked={!every}
            onChange={(event) => url.update({ every: event.target.checked ? "" : "1", step: "" })}
          />
          Only what changed or waits on you
        </label>
      </div>

      {!step && (
        <p className="text-muted-foreground">
          {guide.steps.length === 0
            ? "No passages."
            : `Nothing changed since v${guide.based_on_number ?? "?"}: every rule is carried over, and nothing waits on you.`}
        </p>
      )}

      {step && (
        <>
          <StepView key={step.title} step={step} guide={guide} version={version} editable={editable} />
          <nav aria-label="Steps" className="flex items-center justify-between gap-2">
            <Button variant="outline" size="sm" disabled={index <= 1} onClick={() => go(index - 1)}>
              <ChevronLeft aria-hidden />
              Back
            </Button>
            <span className="text-faint">
              {step.open > 0 ? `${step.open} to decide in this step` : "Nothing to decide in this step"}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={index >= steps.length}
              onClick={() => go(index + 1)}
            >
              Next
              <ChevronRight aria-hidden />
            </Button>
          </nav>
        </>
      )}
    </section>
  );
}

function StepView({
  step,
  guide,
  version,
  editable,
}: {
  step: GuideStep;
  guide: Guide;
  version: VersionDetail;
  editable: boolean;
}) {
  const refresh = useRefresh();
  const undecided = [...step.passages.flatMap((p) => p.rules), ...step.rules].filter(
    (r) => r.decision === "undecided",
  );
  const confirmAll = useMutation({
    mutationFn: async () => {
      for (const rule of undecided) {
        // A rule on a field proposed in this draft is confirmed with its field.
        if (rule.proposes.length > 0) await api.confirmWithFields(rule.id);
        else await api.decideRule(rule.id, "confirmed");
      }
    },
    onSettled: refresh,
  });

  return (
    <div className="space-y-4 rounded-lg border p-4 animate-enter">
      {step.passages.length > 0 && <AsInTheFile step={step} kind={guide.kind} />}

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h4 className="type-subheading">As rules</h4>
          {editable && undecided.length > 1 && (
            <Button
              variant="outline"
              size="sm"
              className="ml-auto"
              disabled={confirmAll.isPending}
              onClick={() => confirmAll.mutate()}
            >
              Confirm the {undecided.length} undecided rules in this step
            </Button>
          )}
        </div>
        {confirmAll.error && (
          <Notice kind="failed" role="alert">
            {confirmAll.error.message}
          </Notice>
        )}
        <ul className="space-y-3">
          {step.passages.map((passage) => (
            <PassageItem
              key={passage.id}
              passage={passage}
              guide={guide}
              version={version}
              editable={editable}
            />
          ))}
        </ul>
        {(step.rules.length > 0 || step.notes.length > 0) && (
          <ul className="space-y-2">
            {step.rules.map((rule) => (
              <RuleItem key={rule.id} rule={rule} version={version} editable={editable} />
            ))}
            {step.notes.map((note) => (
              <NoteItem key={note.id} note={note} guide={guide} editable={editable} />
            ))}
          </ul>
        )}
        {step.removed.length > 0 && (
          <Removed step={step} versionId={guide.version_id} editable={editable} />
        )}
      </div>
    </div>
  );
}

/** The step's passages as they are in the file: a row of the grid, or the text. */
function AsInTheFile({ step, kind }: { step: GuideStep; kind: Guide["kind"] }) {
  const heading = kind === "playbook" ? "In the playbook" : "In the guide";
  if (step.layout === "row") {
    // Rows with the same headings make one step (a playbook's "All industries"): a column
    // seen again starts the next row of the file.
    const rows: (typeof step.passages)[] = [];
    for (const p of step.passages) {
      const last = rows.at(-1);
      if (!last || last.some((q) => q.column === p.column)) rows.push([p]);
      else last.push(p);
    }
    return (
      <div className="space-y-1">
        <h4 className="type-subheading">{heading}</h4>
        <div className="overflow-x-auto">
          <table aria-label="As in the file" className="text-left">
            <thead>
              <tr>
                {rows[0]!.map((p) => (
                  <th key={p.id} scope="col" className="border-b border-border bg-muted px-4 py-2 text-left type-label">
                    {p.column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row[0]!.id}>
                  {row.map((p) => (
                    <td key={p.id} className="px-4 py-2.5 align-top">
                      {p.text}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }
  return (
    <div className="space-y-1">
      <h4 className="type-subheading">{heading}</h4>
      <ul aria-label="As in the file" className="space-y-0.5">
        {step.passages.map((p) => (
          <li key={p.id} className={p.kind === "list_item" ? "pl-3" : undefined}>
            {p.kind === "list_item" ? `– ${p.text}` : p.text}
          </li>
        ))}
      </ul>
    </div>
  );
}

function PassageItem({
  passage,
  guide,
  version,
  editable,
}: {
  passage: PassageStep;
  guide: Guide;
  version: VersionDetail;
  editable: boolean;
}) {
  const refresh = useRefresh();
  const [adding, setAdding] = useState(false);
  const mark = useMutation({
    mutationFn: (disposition: "no_rule_needed" | "undecided") =>
      api.markPassage(passage.id, disposition),
    onSuccess: refresh,
  });
  const said = passage.column
    ? `${passage.column.replace(/[.:\s]+$/, "")}: ${passage.text}`
    : passage.text;
  const uncovered = passage.covered_by === "none";

  return (
    <li aria-label={`Passage: ${said}`} className="space-y-2 border-t pt-3 first:border-t-0 first:pt-0">
      <p className="flex flex-wrap items-baseline gap-x-2">
        <span>“{said}”</span>
        <span className="text-xs text-faint">{passage.locator ?? ""}</span>
        {passage.asked && (
          <a href="#assistant" className="link text-xs">
            the assistant asked about this
          </a>
        )}
      </p>
      {passage.rules.length > 0 && (
        <ul className="space-y-2 pl-3">
          {passage.rules.map((rule) => (
            <RuleItem key={rule.id} rule={rule} version={version} editable={editable} />
          ))}
        </ul>
      )}
      {passage.notes.length > 0 && (
        <ul className="space-y-2 pl-3">
          {passage.notes.map((note) => (
            <NoteItem key={note.id} note={note} guide={guide} editable={editable} />
          ))}
        </ul>
      )}
      {uncovered && (
        <div className="flex flex-wrap items-center gap-2 pl-3">
          {passage.disposition === "no_rule_needed" ? (
            <Tag kind="done">No rule needed</Tag>
          ) : (
            <Tag kind="waiting">
              {guide.kind === "playbook"
                ? "Not covered by a rule, a look for or a note"
                : "Not covered by a rule or a note"}
            </Tag>
          )}
          {editable && passage.disposition === "undecided" && (
            <>
              <Button
                variant="outline"
                size="sm"
                disabled={mark.isPending}
                onClick={() => mark.mutate("no_rule_needed")}
              >
                No rule needed
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setAdding(true)}>
                <Plus aria-hidden />
                Add a rule
              </Button>
            </>
          )}
          {editable && passage.disposition === "no_rule_needed" && (
            <Button
              variant="ghost"
              size="sm"
              disabled={mark.isPending}
              onClick={() => mark.mutate("undecided")}
            >
              Undo
            </Button>
          )}
        </div>
      )}
      {mark.error && (
        <Notice kind="failed" role="alert">
          {mark.error.message}
        </Notice>
      )}
      {adding && (
        <RuleForm
          version={version}
          rule={null}
          passageId={passage.id}
          onDone={() => setAdding(false)}
        />
      )}
    </li>
  );
}

export function RuleItem({
  rule,
  version,
  editable,
}: {
  rule: RuleStep;
  version: VersionDetail;
  editable: boolean;
}) {
  const refresh = useRefresh();
  const [editing, setEditing] = useState(false);
  const decide = useMutation({
    mutationFn: (decision: Decision) =>
      // A rule on a field proposed in this draft is confirmed with its field.
      decision === "confirmed" && rule.proposes.length > 0
        ? api.confirmWithFields(rule.id)
        : api.decideRule(rule.id, decision),
    onSuccess: refresh,
  });
  return (
    <li aria-label={`Rule: ${rule.name}`} className="space-y-1">
      <div className="flex flex-wrap items-start gap-2">
        <span className="min-w-0 flex-1">{rule.wording}</span>
        <Tag kind={rule.change === "carried" ? "done" : undefined}>{CHANGE_WORDS[rule.change]}</Tag>
        <DecisionTag decision={rule.decision} />
        {editable && (
          <span className="inline-flex gap-1">
            <DecisionButtons
              decision={rule.decision}
              busy={decide.isPending}
              onDecide={(decision) => decide.mutate(decision)}
            />
            <Button variant="ghost" size="sm" onClick={() => setEditing(!editing)}>
              Edit
            </Button>
          </span>
        )}
      </div>
      {rule.was && (
        <p className="text-muted-foreground">
          {rule.change === "clarified" ? "In place of" : "Was"}: {rule.was}
        </p>
      )}
      {rule.proposes.length > 0 && (
        <Notice kind="waiting">
          Tests a field proposed in this draft: {rule.proposes.join(", ")}. Confirming the rule
          confirms the field with it.
        </Notice>
      )}
      <p className="text-xs text-faint">
        {rule.name} · {rule.rule_set}
      </p>
      {decide.error && (
        <Notice kind="failed" role="alert">
          {decide.error.message}
        </Notice>
      )}
      {editing && (
        <RuleForm version={version} rule={rule} onDone={() => setEditing(false)} />
      )}
    </li>
  );
}

export function NoteItem({ note, guide, editable }: { note: NoteStep; guide: Guide; editable: boolean }) {
  const refresh = useRefresh();
  const decide = useMutation({
    mutationFn: (decision: Decision) => api.decideNote(note.id, decision),
    onSuccess: refresh,
  });
  // The colour of the flag a "look for" raises is the configuration owner's, never the
  // model's (depth contract T13); empty reads as red.
  const colour: FlagColour = note.colour ?? "red";
  const recolour = useMutation({
    mutationFn: (to: FlagColour) => api.decideNote(note.id, note.decision, to),
    onSuccess: refresh,
  });
  const body = (
    <div className="flex flex-wrap items-start gap-2">
      <span className="min-w-0 flex-1">
        {note.kind === "look_for" ? "Look for in the documents: " : "Note: "}
        {note.text}
      </span>
      <DecisionTag decision={note.decision} />
      {editable && (
        <DecisionButtons
          decision={note.decision}
          busy={decide.isPending}
          onDecide={(decision) => decide.mutate(decision)}
        />
      )}
    </div>
  );
  return (
    <li aria-label={note.kind === "look_for" ? "Look for" : "Note"}>
      {note.by_model ? (
        <WrittenByAI model={guide.drafting.model ?? "the model"} writtenAt={note.created_at}>
          {body}
        </WrittenByAI>
      ) : (
        body
      )}
      {note.kind === "look_for" && !editable && <p className="mt-1 text-xs text-faint">Raises a {FLAG_WORDS[colour].toLowerCase()}</p>}
      {note.kind === "look_for" && editable && (
        <label className="mt-1 inline-flex items-center gap-2 text-xs text-faint">
          The flag it raises
          <NativeSelect
            aria-label="The flag it raises"
            value={colour}
            disabled={recolour.isPending}
            onChange={(event) => recolour.mutate(event.target.value as FlagColour)}
          >
            <option value="red">{FLAG_WORDS.red}: counts against</option>
            <option value="green">{FLAG_WORDS.green}: counts for</option>
          </NativeSelect>
        </label>
      )}
      {(decide.error ?? recolour.error) && (
        <Notice kind="failed" role="alert">
          {(decide.error ?? recolour.error)?.message}
        </Notice>
      )}
    </li>
  );
}

const FLAG_WORDS: Record<FlagColour, string> = { red: "Red flag", green: "Green flag" };

function Removed({
  step,
  versionId,
  editable,
}: {
  step: GuideStep;
  versionId: string;
  editable: boolean;
}) {
  const refresh = useRefresh();
  const keep = useMutation({
    mutationFn: (ruleId: string) => api.keepRule(versionId, ruleId),
    onSuccess: refresh,
  });
  return (
    <div className="space-y-2 border-t pt-3">
      <h4 className="type-subheading">No longer in the guide</h4>
      <ul className="space-y-2">
        {step.removed.map((rule) => (
          <li key={rule.rule_id} aria-label={`Removed: ${rule.name}`} className="flex flex-wrap items-start gap-2">
            <span className="min-w-0 flex-1">{rule.wording}</span>
            <Tag>Removed</Tag>
            {editable && (
              <Button
                variant="outline"
                size="sm"
                disabled={keep.isPending}
                onClick={() => keep.mutate(rule.rule_id)}
              >
                Keep it
              </Button>
            )}
          </li>
        ))}
      </ul>
      {keep.error && (
        <Notice kind="failed" role="alert">
          {keep.error.message}
        </Notice>
      )}
    </div>
  );
}

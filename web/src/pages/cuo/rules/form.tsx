// A rule by hand in a draft: the rule form, its conditions, and the inputs it lays out
// from the API's catalogue of fields.

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type Condition,
  type Line,
  type RuleInput,
  type RuleOutcome,
  type RuleRow,
  type RuleSubject,
  type VersionDetail,
} from "@/lib/api";
import { label } from "@/lib/format";

import {
  APPETITE_OUTCOMES,
  COMPARISON_WORDS,
  LINES,
  OUTCOME_WORDS,
  PLAYBOOK_OUTCOMES,
  SUBJECTS,
} from "./words";

interface ConditionDraft {
  field: string;
  is: string;
  value: string | string[];
}

function toDraft(condition: Condition): ConditionDraft {
  const value = condition.value;
  return {
    field: condition.field,
    is: condition.is,
    value: Array.isArray(value)
      ? value.map(String)
      : value === null || value === undefined
        ? ""
        : typeof value === "boolean"
          ? (value ? "yes" : "no")
          : String(value),
  };
}

export function RuleForm({
  version,
  rule,
  passageId,
  onDone,
}: {
  version: VersionDetail;
  rule: Omit<RuleRow, "fired_on"> | null;
  /** The guide passage a new rule stands for (the walk-through, `m2h-appetite-upload`). */
  passageId?: string | null;
  onDone: () => void;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(rule?.name ?? "");
  const [ruleSet, setRuleSet] = useState(rule?.rule_set ?? "My rules");
  const [appliesTo, setAppliesTo] = useState<RuleSubject>(rule?.applies_to ?? "line");
  const [line, setLine] = useState<Line | "">(rule?.line ?? "");
  const [conditions, setConditions] = useState<ConditionDraft[]>(
    rule ? rule.conditions.map(toDraft) : [{ field: "", is: "", value: "" }],
  );
  const [outcome, setOutcome] = useState<RuleOutcome>(rule?.outcome ?? "flag");
  const [message, setMessage] = useState(rule?.message ?? "");
  const [points, setPoints] = useState(rule?.points ? Number(rule.points).toString() : "");

  const subject = SUBJECTS.find((s) => s.value === appliesTo);
  const fixedLine = subject?.line;
  const ruleLine: Line | null = fixedLine ?? (line || null);
  const catalogue = useQuery({
    queryKey: ["config", "catalogue", version.id, appliesTo, ruleLine],
    queryFn: () => api.catalogue({ version_id: version.id, applies_to: appliesTo, line: ruleLine }),
    placeholderData: keepPreviousData,
  });
  const fields = catalogue.data?.fields ?? [];

  const save = useMutation({
    mutationFn: () => {
      const body: RuleInput = {
        name,
        rule_set: ruleSet,
        applies_to: appliesTo,
        line: appliesTo === "submission" ? null : ruleLine,
        conditions: conditions
          .filter((c) => c.field)
          .map((c) => ({
            field: c.field,
            is: c.is,
            value:
              c.is === "is_missing"
                ? null
                : fields.find((f) => f.key === c.field)?.kind === "yes_no"
                  ? c.value === "yes"
                  : c.value,
          })),
        outcome,
        message,
        // A note does not move the score, so it has no points.
        points: outcome === "comment" ? null : points.trim() || null,
        passage_id: rule ? rule.passage_id : (passageId ?? null),
      };
      return rule ? api.editRule(rule.id, body) : api.addRule(version.id, body);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["config"] });
      onDone();
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }
  const setCondition = (index: number, change: Partial<ConditionDraft>) =>
    setConditions((all) => all.map((c, i) => (i === index ? { ...c, ...change } : c)));

  return (
    <form
      onSubmit={submit}
      aria-label={rule ? `Edit the rule ${rule.name}` : "Add a rule"}
      className="space-y-3 rounded-lg border p-4 animate-enter"
    >
      <p className="type-section-header">{rule ? `Edit “${rule.name}”` : "Add a rule"}</p>
      <div className="flex flex-wrap items-end gap-3">
        <Labelled text="Name">
          <Input aria-label="Name" value={name} onChange={(e) => setName(e.target.value)} />
        </Labelled>
        <Labelled text="Set">
          <Input aria-label="Set" value={ruleSet} onChange={(e) => setRuleSet(e.target.value)} />
        </Labelled>
        <Labelled text="Applies to">
          <NativeSelect
            aria-label="Applies to"
            value={appliesTo}
            onChange={(e) => {
              setAppliesTo(e.target.value as RuleSubject);
              setLine("");
            }}
          >
            {SUBJECTS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.words}
              </option>
            ))}
          </NativeSelect>
        </Labelled>
        {appliesTo !== "submission" && (
          <Labelled text="Line">
            {fixedLine ? (
              <p className="h-9 py-2 text-muted-foreground">{label(fixedLine)}</p>
            ) : (
              <NativeSelect
                aria-label="Line"
                value={line}
                onChange={(e) => setLine(e.target.value as Line | "")}
              >
                <option value="">{appliesTo === "claim" ? "Any line" : "Every requested line"}</option>
                {LINES.map((l) => (
                  <option key={l} value={l}>
                    {label(l)}
                  </option>
                ))}
              </NativeSelect>
            )}
          </Labelled>
        )}
      </div>

      <fieldset className="space-y-2">
        <legend className="text-muted-foreground">When (all conditions must hold)</legend>
        {conditions.map((condition, index) => {
          const field = fields.find((f) => f.key === condition.field);
          return (
            <div key={index} className="flex flex-wrap items-center gap-2">
              <NativeSelect
                aria-label={`Field ${index + 1}`}
                value={condition.field}
                onChange={(e) => setCondition(index, { field: e.target.value, is: "", value: "" })}
              >
                <option value="">Choose a field</option>
                {fields.map((f) => (
                  <option key={f.key} value={f.key}>
                    {f.label}
                    {f.added ? " (added)" : ""}
                  </option>
                ))}
              </NativeSelect>
              <NativeSelect
                aria-label={`Comparison ${index + 1}`}
                value={condition.is}
                disabled={!field}
                onChange={(e) =>
                  setCondition(index, {
                    is: e.target.value,
                    value: e.target.value.endsWith("one_of") ? [] : "",
                  })
                }
              >
                <option value="">Comparison</option>
                {field?.comparisons.map((c) => (
                  <option key={c} value={c}>
                    {COMPARISON_WORDS[c] ?? c}
                  </option>
                ))}
              </NativeSelect>
              {field && condition.is && condition.is !== "is_missing" && (
                <ValueInput
                  index={index}
                  field={field}
                  many={condition.is.endsWith("one_of")}
                  industries={catalogue.data?.industry_types ?? []}
                  value={condition.value}
                  onChange={(value) => setCondition(index, { value })}
                />
              )}
              {conditions.length > 1 && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  aria-label={`Remove condition ${index + 1}`}
                  onClick={() => setConditions((all) => all.filter((_, i) => i !== index))}
                >
                  <X aria-hidden />
                </Button>
              )}
            </div>
          );
        })}
        {conditions.length < 4 && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setConditions((all) => [...all, { field: "", is: "", value: "" }])}
          >
            <Plus aria-hidden />
            Condition
          </Button>
        )}
      </fieldset>

      <div className="flex flex-wrap items-end gap-3">
        <Labelled text="Then">
          <NativeSelect
            aria-label="Then"
            value={outcome}
            onChange={(e) => setOutcome(e.target.value as RuleOutcome)}
          >
            {(version.kind === "playbook" ? PLAYBOOK_OUTCOMES : APPETITE_OUTCOMES).map((o) => (
              <option key={o} value={o}>
                {o === "decline" && appliesTo === "submission" ? "Decline suggested" : OUTCOME_WORDS[o]}
              </option>
            ))}
          </NativeSelect>
        </Labelled>
        <Labelled text="Message" className="min-w-64 flex-1">
          <Input aria-label="Message" value={message} onChange={(e) => setMessage(e.target.value)} />
        </Labelled>
        {outcome !== "comment" && version.kind !== "playbook" && (
          <Labelled text="Points">
            <Input
              aria-label="Points"
              type="number"
              min={0}
              step="any"
              placeholder="Default"
              className="w-28"
              value={points}
              onChange={(e) => setPoints(e.target.value)}
            />
          </Labelled>
        )}
      </div>
      {save.error && (
        <Notice kind="failed" role="alert">
          {save.error.message}
        </Notice>
      )}
      <div className="flex gap-2">
        <Button type="submit" variant="outline" disabled={save.isPending}>
          {rule ? "Save the rule" : "Add the rule"}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Labelled({
  text,
  className,
  children,
}: {
  text: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={className}>
      <span aria-hidden className="mb-1 block text-xs text-faint">
        {text}
      </span>
      {children}
    </div>
  );
}

function ValueInput({
  index,
  field,
  many,
  industries,
  value,
  onChange,
}: {
  index: number;
  field: { key: string; label: string; kind: string; choices: string[] };
  many: boolean;
  industries: { key: string; name: string }[];
  value: string | string[];
  onChange: (value: string | string[]) => void;
}) {
  const name = `Value ${index + 1}`;
  const options: { value: string; words: string }[] =
    field.key === "industry_type"
      ? industries.map((i) => ({ value: i.key, words: i.name }))
      : field.kind === "yes_no"
        ? [
            { value: "yes", words: "Yes" },
            { value: "no", words: "No" },
          ]
        : field.choices.map((c) => ({ value: c, words: label(c) }));
  if (options.length > 0 && many) {
    const chosen = Array.isArray(value) ? value : [];
    return (
      <fieldset aria-label={name} className="flex max-w-xl flex-wrap gap-x-3 gap-y-1">
        {options.map((o) => (
          <label key={o.value} className="inline-flex items-center gap-1.5">
            <input
              type="checkbox"
              className="accent-foreground"
              checked={chosen.includes(o.value)}
              onChange={(e) =>
                onChange(e.target.checked ? [...chosen, o.value] : chosen.filter((x) => x !== o.value))
              }
            />
            {o.words}
          </label>
        ))}
      </fieldset>
    );
  }
  if (options.length > 0) {
    return (
      <NativeSelect aria-label={name} value={String(value)} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.words}
          </option>
        ))}
      </NativeSelect>
    );
  }
  return (
    <Input
      aria-label={name}
      className="w-48"
      type={field.kind === "date" ? "date" : "text"}
      inputMode={field.kind === "number" || field.kind === "money" ? "decimal" : undefined}
      placeholder={many ? "Values, separated by commas" : field.kind === "money" ? "Amount" : "Value"}
      value={Array.isArray(value) ? value.join(", ") : value}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

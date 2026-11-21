/**
 * The assignment rules panel of the CUO view (`m5c-triage`, depth contract DP7): the
 * underwriting manager's ordered list. When a submission with no underwriter is triaged,
 * the first active rule that matches assigns it, to one underwriter or a team taken in
 * turn, and the file says which rule. A manager can always reassign. Changes are logged
 * and need no approval. Others with the view read the list.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Plus, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type AssignmentRuleInput, type AssignmentRules, type Line } from "@/lib/api";
import { label, plural } from "@/lib/format";

const LINES: Line[] = ["general_liability", "commercial_auto", "workers_compensation", "excess", "property"];

const BLANK: AssignmentRuleInput = {
  line: null,
  industry_segment: null,
  industry_type_key: null,
  state: null,
  broker_id: null,
  assign_to_user_id: null,
  team: null,
  active: true,
};

function toInput(rule: AssignmentRuleInput): AssignmentRuleInput {
  const { line, industry_segment, industry_type_key, state, broker_id, assign_to_user_id, team, active } = rule;
  return { line, industry_segment, industry_type_key, state, broker_id, assign_to_user_id, team, active };
}

function RuleEditor({
  rule,
  index,
  count,
  options,
  onChange,
  onMove,
  onRemove,
}: {
  rule: AssignmentRuleInput;
  index: number;
  count: number;
  options: AssignmentRules;
  onChange: (rule: AssignmentRuleInput) => void;
  onMove: (by: number) => void;
  onRemove: () => void;
}) {
  const asTeam = rule.team !== null;
  const set = (changes: Partial<AssignmentRuleInput>) => onChange({ ...rule, ...changes });
  const n = index + 1;
  return (
    <li className="space-y-2 rounded-md border p-3 animate-enter" aria-label={`Rule ${n}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="w-14 text-muted-foreground">Rule {n}</span>
        <NativeSelect
          aria-label={`Rule ${n}: line`}
          value={rule.line ?? ""}
          onChange={(e) => set({ line: (e.target.value || null) as Line | null })}
        >
          <option value="">Any line</option>
          {LINES.map((l) => (
            <option key={l} value={l}>
              {label(l)}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label={`Rule ${n}: segment`}
          value={rule.industry_segment ?? ""}
          onChange={(e) => set({ industry_segment: e.target.value || null })}
        >
          <option value="">Any segment</option>
          {options.segments.map((seg) => (
            <option key={seg} value={seg}>
              {seg}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label={`Rule ${n}: industry type`}
          value={rule.industry_type_key ?? ""}
          onChange={(e) => set({ industry_type_key: e.target.value || null })}
        >
          <option value="">Any industry type</option>
          {options.industry_types.map((t) => (
            <option key={t.key} value={t.key}>
              {t.name}
            </option>
          ))}
        </NativeSelect>
        <Input
          aria-label={`Rule ${n}: governing state`}
          placeholder="Any state"
          maxLength={2}
          className="w-24 uppercase"
          value={rule.state ?? ""}
          onChange={(e) => set({ state: e.target.value.replace(/[^a-z]/gi, "").toUpperCase() || null })}
        />
        <NativeSelect
          aria-label={`Rule ${n}: broker`}
          value={rule.broker_id ?? ""}
          onChange={(e) => set({ broker_id: e.target.value || null })}
        >
          <option value="">Any broker</option>
          {options.brokers.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </NativeSelect>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="w-14 text-muted-foreground">Assign</span>
        <NativeSelect
          aria-label={`Rule ${n}: assign to`}
          value={asTeam ? "team" : "one"}
          onChange={(e) =>
            set(
              e.target.value === "team"
                ? { team: rule.assign_to_user_id ? [rule.assign_to_user_id] : [], assign_to_user_id: null }
                : { team: null, assign_to_user_id: rule.team?.[0] ?? null },
            )
          }
        >
          <option value="one">to one underwriter</option>
          <option value="team">to a team, in turn</option>
        </NativeSelect>
        {asTeam ? (
          <fieldset className="flex flex-wrap gap-3" aria-label={`Rule ${n}: team`}>
            {options.underwriters.map((u) => (
              <label key={u.id} className="inline-flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={rule.team?.includes(u.id) ?? false}
                  onChange={(e) =>
                    set({
                      team: e.target.checked
                        ? [...(rule.team ?? []), u.id]
                        : (rule.team ?? []).filter((x) => x !== u.id),
                    })
                  }
                />
                {u.name}
              </label>
            ))}
          </fieldset>
        ) : (
          <NativeSelect
            aria-label={`Rule ${n}: underwriter`}
            value={rule.assign_to_user_id ?? ""}
            onChange={(e) => set({ assign_to_user_id: e.target.value || null })}
          >
            <option value="">Choose an underwriter</option>
            {options.underwriters.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
          </NativeSelect>
        )}
        <label className="inline-flex items-center gap-1.5">
          <input type="checkbox" checked={rule.active} onChange={(e) => set({ active: e.target.checked })} />
          On
        </label>
        <span className="ml-auto inline-flex gap-1">
          <Button variant="ghost" size="sm" disabled={index === 0} onClick={() => onMove(-1)} aria-label={`Move rule ${n} up`}>
            <ArrowUp aria-hidden />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            disabled={index === count - 1}
            onClick={() => onMove(1)}
            aria-label={`Move rule ${n} down`}
          >
            <ArrowDown aria-hidden />
          </Button>
          <Button variant="ghost" size="sm" onClick={onRemove} aria-label={`Remove rule ${n}`}>
            <X aria-hidden />
            Remove
          </Button>
        </span>
      </div>
    </li>
  );
}

export function AssignmentRulesPanel() {
  const queryClient = useQueryClient();
  const rules = useQuery({ queryKey: ["config", "assignment-rules"], queryFn: api.assignmentRules });
  const [draft, setDraft] = useState<AssignmentRuleInput[] | null>(null);
  const save = useMutation({
    mutationFn: (list: AssignmentRuleInput[]) => api.saveAssignmentRules(list),
    onSuccess: (answer) => {
      queryClient.setQueryData(["config", "assignment-rules"], answer);
      setDraft(null);
    },
  });

  if (rules.isPending) return <Working>Loading the assignment rules…</Working>;
  if (rules.isError) return <Notice kind="failed">Could not load the assignment rules: {rules.error.message}</Notice>;
  const data = rules.data;
  const editing = draft !== null;
  const change = (index: number, rule: AssignmentRuleInput) =>
    setDraft((d) => (d ?? []).map((r, i) => (i === index ? rule : r)));
  const move = (index: number, by: number) =>
    setDraft((d) => {
      const list = [...(d ?? [])];
      const [item] = list.splice(index, 1);
      list.splice(index + by, 0, item!);
      return list;
    });

  return (
    <div className="space-y-4">
      <div>
        <h2 className="type-section-header">Assignment rules</h2>
        <p className="measure text-muted-foreground">
          When a submission with no underwriter is triaged, the first rule that matches assigns it, to one
          underwriter or to a team taken in turn, and the file says which rule. A criterion left open matches any
          submission; one the submission has no value for does not match. A manager can always reassign. Changes are
          logged and need no approval; assigning moves no stage.
        </p>
      </div>

      {!editing && (
        <>
          {data.rules.length === 0 ? (
            <p className="text-faint">No assignment rules: submissions stay unassigned until someone assigns them.</p>
          ) : (
            <ol className="space-y-1">
              {data.rules.map((r) => (
                <li key={r.id} className={r.active ? undefined : "text-muted-foreground"}>
                  {r.words}{" "}
                  <span className="text-xs text-faint">· assigned {plural(r.assigned, "submission")}</span>
                </li>
              ))}
            </ol>
          )}
          {data.can_manage && (
            <Button variant="outline" size="sm" onClick={() => setDraft(data.rules.map(toInput))}>
              Change the rules
            </Button>
          )}
        </>
      )}

      {editing && (
        <div className="space-y-3">
          <ol className="space-y-2">
            {draft.map((rule, index) => (
              <RuleEditor
                key={index}
                rule={rule}
                index={index}
                count={draft.length}
                options={data}
                onChange={(next) => change(index, next)}
                onMove={(by) => move(index, by)}
                onRemove={() => setDraft((d) => (d ?? []).filter((_, i) => i !== index))}
              />
            ))}
          </ol>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" onClick={() => setDraft((d) => [...(d ?? []), { ...BLANK }])}>
              <Plus aria-hidden />
              Add a rule
            </Button>
            <Button size="sm" disabled={save.isPending} onClick={() => save.mutate(draft)}>
              Save the rules
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setDraft(null)}>
              Cancel
            </Button>
            {save.isPending && <Working>Saving</Working>}
          </div>
          {save.error && (
            <Notice kind="failed" role="alert">
              {save.error.message}
            </Notice>
          )}
        </div>
      )}
    </div>
  );
}

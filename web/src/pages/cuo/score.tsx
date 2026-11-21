/**
 * The score settings panel of the CUO view (`m2c-triage`, docs/screens.md section 8):
 * the current numbers, a draft the CUO edits and submits, and re-scoring the open
 * submissions once a version is approved. Approval itself is the one approval step
 * (`m2b-rules`): the head of the profit centre approves on the Approvals page. A draft
 * changes no score; an approved version changes scores when they are re-scored.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice, Working } from "@/components/ui/marks";
import { api, type SettingsInput, type SettingsOverview, type SettingsVersion } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, plural } from "@/lib/format";

const KEY = ["config", "score-settings"];

const n = (value: string | number) => String(Number(value));

const NUMBER_FIELDS: { key: keyof SettingsInput; label: string; group: string }[] = [
  { key: "weight_appetite", label: "Appetite fit", group: "Weights" },
  { key: "weight_profitability", label: "Profitability", group: "Weights" },
  { key: "weight_hit_ratio", label: "Hit ratio", group: "Weights" },
  { key: "points_prefer", label: "Attractive, added", group: "Points per passage" },
  { key: "points_flag", label: "Caution or Adverse, taken off", group: "Points per passage" },
  { key: "hit_ratio_k", label: "Pull toward the book average, in quotes", group: "Hit ratio" },
  { key: "hit_ratio_min_quotes", label: "Minimum quotes", group: "Hit ratio" },
];
const GROUPS = ["Weights", "Points per passage", "Hit ratio"];

function versionWords(v: SettingsVersion): string {
  const round = v.version.approvals.at(-1);
  if (v.version.status === "approved")
    return `current, approved ${v.version.approved_at ? formatDate(v.version.approved_at) : ""}`;
  if (v.version.status === "submitted" && round)
    return `submitted by ${round.submitted_by.name} ${formatDate(round.submitted_at)}, waiting for approval`;
  const returned = round?.decision === "returned" ? round : null;
  if (returned)
    return `draft, returned by ${returned.decided_by?.name ?? "the approver"}: “${returned.comment ?? ""}”`;
  return "draft";
}

/** The numbers of a version, read only, each beside the current one when it differs. */
function Numbers({ shown, current }: { shown: SettingsVersion; current: SettingsVersion | null }) {
  const s = shown.settings;
  const was = (key: keyof SettingsInput) => {
    if (!current || current.version.id === shown.version.id) return null;
    const before = current.settings[key];
    const now = s[key];
    if (typeof before === "object" || typeof now === "object") return null;
    return n(before) === n(now) ? null : <span className="text-faint"> (was {n(before)})</span>;
  };
  return (
    <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-x-8 gap-y-3">
      {GROUPS.map((group) => (
        <div key={group}>
          <dt className="text-xs text-faint">{group}</dt>
          {NUMBER_FIELDS.filter((f) => f.group === group).map((f) => (
            <dd key={f.key}>
              {f.label} <span className="tabular-nums">{n(s[f.key] as string)}</span>
              {was(f.key)}
            </dd>
          ))}
        </div>
      ))}
      <div>
        <dt className="text-xs text-faint">Points per profitability tier</dt>
        {Object.entries(s.tier_points).map(([tier, points]) => {
          const before = current?.settings.tier_points[tier];
          return (
            <dd key={tier}>
              Tier {tier} <span className="tabular-nums">{n(points)}</span>
              {current && current.version.id !== shown.version.id && before !== undefined && n(before) !== n(points) && (
                <span className="text-faint"> (was {n(before)})</span>
              )}
            </dd>
          );
        })}
      </div>
    </dl>
  );
}

function DraftForm({
  draft,
  approver,
  onSaved,
}: {
  draft: SettingsVersion;
  approver: string;
  onSaved: (o?: SettingsOverview) => void;
}) {
  const initial = Object.fromEntries(
    NUMBER_FIELDS.map((f) => [f.key, n(draft.settings[f.key] as string)]),
  ) as Record<string, string>;
  const [values, setValues] = useState(initial);
  const [tiers, setTiers] = useState<[string, string][]>(
    Object.entries(draft.settings.tier_points).map(([k, v]) => [k, n(v)]),
  );
  const [note, setNote] = useState("");
  const input = (): SettingsInput => ({
        weight_appetite: values.weight_appetite ?? "",
        weight_profitability: values.weight_profitability ?? "",
        weight_hit_ratio: values.weight_hit_ratio ?? "",
        points_prefer: values.points_prefer ?? "",
        points_flag: values.points_flag ?? "",
        hit_ratio_k: values.hit_ratio_k ?? "",
        hit_ratio_min_quotes: Number(values.hit_ratio_min_quotes),
        tier_points: Object.fromEntries(tiers.filter(([k]) => k.trim())),
  });
  const save = useMutation({
    mutationFn: () => api.editSettingsDraft(draft.version.id, input()),
    onSuccess: onSaved,
  });
  // Submitting saves what is on screen first, so what is approved is what was shown.
  const submitIt = useMutation({
    mutationFn: async () => {
      await api.editSettingsDraft(draft.version.id, input());
      return api.submitVersion(draft.version.id, note);
    },
    onSuccess: () => onSaved(),
  });
  const discard = useMutation({
    mutationFn: () => api.discardVersion(draft.version.id),
    onSuccess: () => onSaved(),
  });
  const busy = save.isPending || submitIt.isPending || discard.isPending;
  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }
  return (
    <form onSubmit={submit} className="space-y-4" aria-label="Draft score settings">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-x-8 gap-y-4">
        {GROUPS.map((group) => (
          <fieldset key={group} className="space-y-2">
            <legend className="text-xs text-faint">{group}</legend>
            {NUMBER_FIELDS.filter((f) => f.group === group).map((f) => (
              <label key={f.key} className="flex items-center justify-between gap-2">
                <span>{f.label}</span>
                <Input
                  inputMode="decimal"
                  className="h-8 w-20 text-right tabular-nums"
                  value={values[f.key] ?? ""}
                  onChange={(event) => setValues({ ...values, [f.key]: event.target.value })}
                />
              </label>
            ))}
          </fieldset>
        ))}
        <fieldset className="space-y-2">
          <legend className="text-xs text-faint">Points per profitability tier</legend>
          {tiers.map(([tier, points], index) => (
            <label key={index} className="flex items-center justify-between gap-2">
              <span>Tier {tier}</span>
              <Input
                inputMode="decimal"
                aria-label={`Tier ${tier} points`}
                className="h-8 w-20 text-right tabular-nums"
                value={points}
                onChange={(event) =>
                  setTiers(tiers.map((t, i) => (i === index ? [t[0], event.target.value] : t)))
                }
              />
            </label>
          ))}
        </fieldset>
      </div>
      <div className="space-y-2 border-t pt-3">
        {draft.blockers.length > 0 && (
          <Notice kind="waiting">Not ready to submit: {draft.blockers.join("; ")}</Notice>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" variant="outline" disabled={busy}>
            Save the draft
          </Button>
          <Input
            aria-label="Note for the approver"
            placeholder="Note for the approver (optional)"
            className="max-w-sm"
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          <Button type="button" disabled={busy} onClick={() => submitIt.mutate()}>
            Submit for approval
          </Button>
          <Button type="button" variant="ghost" disabled={busy} onClick={() => discard.mutate()}>
            Discard the draft
          </Button>
          {busy && <Working>Saving</Working>}
          {save.isSuccess && !busy && <Marked kind="done">Saved</Marked>}
        </div>
        <p className="text-xs text-faint">
          Once submitted it cannot change; the {approver.toLowerCase()} approves it or returns it with a comment.
        </p>
        {(save.error ?? submitIt.error ?? discard.error) && (
          <Notice kind="failed">{(save.error ?? submitIt.error ?? discard.error)?.message}</Notice>
        )}
      </div>
    </form>
  );
}

export function ScoreSettingsPanel() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: KEY, queryFn: api.scoreSettings });
  const overview = useQuery({ queryKey: ["config", "overview"], queryFn: api.configOverview });
  const refresh = (data?: SettingsOverview) => {
    if (data) queryClient.setQueryData(KEY, data);
    void queryClient.invalidateQueries({ queryKey: ["config"] });
  };
  const start = useMutation({ mutationFn: api.startSettingsDraft, onSuccess: refresh });
  const rescore = useMutation({
    mutationFn: api.rescoreAll,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["submissions"] }),
  });
  const canRescore = user?.permissions.includes("triage:rescore") ?? false;

  if (settings.isPending) return <Working>Loading the score settings…</Working>;
  if (settings.isError) return <Notice kind="failed">{settings.error.message}</Notice>;
  const { current, waiting, earlier, can_edit } = settings.data;
  const approver = overview.data?.approver_title ?? "the approver";

  return (
    <div className="space-y-6">
      <div>
        <h2 className="type-section-header">Score settings</h2>
        <p className="text-muted-foreground">
          The weights and points the priority score uses. A change is a draft until it is submitted and
          approved by the {approver.toLowerCase()}; scores change when they are re-scored.
        </p>
      </div>

      {current ? (
        <section className="space-y-3 rounded-lg border p-4" aria-label="Current score settings">
          <p className="type-section-header">
            Score settings v{current.version.number}{" "}
            <span className="text-muted-foreground">{versionWords(current)}</span>
          </p>
          <Numbers shown={current} current={null} />
          <details>
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
              How the score is worked out
            </summary>
            <div className="mt-2 measure space-y-2">
              {current.words.map((sentence, index) => (
                <p key={index}>{sentence}</p>
              ))}
            </div>
          </details>
          {canRescore && (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" size="sm" disabled={rescore.isPending} onClick={() => rescore.mutate()}>
                Re-score all open submissions
              </Button>
              {rescore.isPending && <Working>Re-scoring</Working>}
              {rescore.data && !rescore.isPending && (
                <Marked kind="done">
                  Re-scored {plural(rescore.data.rescored, "submission")} against the
                  current versions
                </Marked>
              )}
              {rescore.error && <Notice kind="failed">{rescore.error.message}</Notice>}
            </div>
          )}
        </section>
      ) : (
        <Notice kind="waiting">No score settings are approved yet: nothing can be scored.</Notice>
      )}

      {waiting && (
        <section className="space-y-3 rounded-lg border p-4 animate-enter" aria-label="Score settings waiting">
          <p className="type-section-header">
            Score settings v{waiting.version.number}{" "}
            <span className="text-muted-foreground">{versionWords(waiting)}</span>
          </p>
          {waiting.version.status === "draft" && can_edit ? (
            <DraftForm key={waiting.version.id} draft={waiting} approver={approver} onSaved={refresh} />
          ) : (
            <Numbers shown={waiting} current={current} />
          )}
          {waiting.version.status === "submitted" && (
            <Notice kind="waiting">Waits for the {approver.toLowerCase()} on the Approvals page.</Notice>
          )}
        </section>
      )}

      {!waiting && can_edit && (
        <div className="flex items-center gap-2">
          <Button variant="outline" disabled={start.isPending} onClick={() => start.mutate()}>
            Change the settings
          </Button>
          <span className="text-muted-foreground">Starts a draft from the current numbers.</span>
          {start.error && <Notice kind="failed">{start.error.message}</Notice>}
        </div>
      )}

      {earlier.length > 0 && (
        <details>
          <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
            Earlier versions ({earlier.length})
          </summary>
          <ul className="mt-2 space-y-1 text-muted-foreground">
            {earlier.map((v) => (
              <li key={v.id}>
                v{v.number}, {v.status}
                {v.approved_at ? `, approved ${formatDate(v.approved_at)}` : ""}
                {v.created_by ? `, drafted by ${v.created_by.name}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/**
 * What a waiting version of the score settings changes, for the Approvals page: each
 * number that differs from the current one, "Appetite fit 50 → 70".
 */
export function SettingsChange() {
  const settings = useQuery({ queryKey: KEY, queryFn: api.scoreSettings });
  const waiting = settings.data?.waiting;
  const current = settings.data?.current;
  if (!waiting) return null;
  const changes: string[] = [];
  for (const f of NUMBER_FIELDS) {
    const now = n(waiting.settings[f.key] as string);
    const before = current ? n(current.settings[f.key] as string) : null;
    if (before !== now) changes.push(`${f.label} ${before ?? "none"} → ${now}`);
  }
  const tiers = new Set([
    ...Object.keys(waiting.settings.tier_points),
    ...Object.keys(current?.settings.tier_points ?? {}),
  ]);
  for (const tier of tiers) {
    const now = waiting.settings.tier_points[tier];
    const before = current?.settings.tier_points[tier];
    if ((now && n(now)) !== (before && n(before)))
      changes.push(`Tier ${tier} ${before ? n(before) : "none"} → ${now ? n(now) : "none"}`);
  }
  return (
    <p className="text-muted-foreground">
      {changes.length > 0 ? changes.join(" · ") : "The same numbers as the current version"}
    </p>
  );
}

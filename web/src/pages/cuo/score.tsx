/**
 * How the score is worked out, in the CUO view (docs/screens.md section 8; depth contract
 * T15 to T17): the components the score is made of, each ticked or not and weighed, the
 * value of each appetite tier, and the points of a red and a green flag. A draft the CUO
 * edits and submits; the head of the profit centre approves it on the Approvals page. A
 * draft changes no score; an approved version changes scores when they are re-scored.
 * Which components may be ticked is the API's to refuse; the screen only offers.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice, Working } from "@/components/ui/marks";
import {
  api,
  type ScoreComponent,
  type ScoreComponentKey,
  type ScoreSettings,
  type SettingsInput,
  type SettingsOverview,
  type SettingsVersion,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, plural, VERSION_STATUS_WORDS } from "@/lib/format";

const KEY = ["config", "score-settings"];
const REPLAY_FIRST = "replay it first";

/** The Replays page with this version of the score settings chosen to replay. */
const replayAddress = (versionId: string) => `/cuo/replays?score_settings=${encodeURIComponent(versionId)}`;

const n = (value: string | number | null | undefined) =>
  value === null || value === undefined || value === "" ? "none" : String(Number(value));

const VALUED_TIERS: { key: string; label: string }[] = [
  { key: "preferred", label: "Preferred" },
  { key: "considered", label: "Considered" },
  { key: "undesirable", label: "Undesirable" },
];

const NUMBER_FIELDS: { key: "points_prefer" | "points_flag" | "hit_ratio_k" | "hit_ratio_min_quotes"; label: string; group: string }[] = [
  { key: "points_prefer", label: "Green flag, added", group: "Points per playbook passage" },
  { key: "points_flag", label: "Red flag, taken off", group: "Points per playbook passage" },
  { key: "hit_ratio_k", label: "Pull toward the book average, in quotes", group: "Hit ratio" },
  { key: "hit_ratio_min_quotes", label: "Minimum quotes", group: "Hit ratio" },
];
const GROUPS = ["Points per playbook passage", "Hit ratio"];

function versionWords(v: SettingsVersion): string {
  const round = v.version.approvals.at(-1);
  if (v.version.status === "approved")
    return `current, approved ${v.version.approved_at ? formatDate(v.version.approved_at) : ""}`;
  if (v.version.status === "submitted" && round)
    return `submitted by ${round.submitted_by.name} ${formatDate(round.submitted_at)}, waiting for approval`;
  const returned = round?.decision === "returned" ? round : null;
  if (returned)
    return `draft, returned by ${returned.decided_by?.name ?? "the approver"}: “${returned.comment ?? ""}”`;
  return VERSION_STATUS_WORDS[v.version.status];
}

function Was({ now, before }: { now: string; before: string | null }) {
  if (before === null || before === now) return null;
  return <span className="text-faint"> (was {before})</span>;
}

/** A version kept from the earlier structure: read only, marked as such. */
function EarlierNumbers({ shown }: { shown: SettingsVersion }) {
  const s = shown.settings;
  return (
    <div className="space-y-2">
      <p className="text-muted-foreground">
        Of the earlier structure, where the appetite guide, the profitability table and the hit ratio made the score.
        Kept as it was approved; no submission is scored under it.
      </p>
      <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-x-8 gap-y-3">
        <div>
          <dt className="text-xs text-faint">Weights</dt>
          <dd>Appetite fit <span className="tabular-nums">{n(s.weight_appetite)}</span></dd>
          <dd>Profitability <span className="tabular-nums">{n(s.weight_profitability)}</span></dd>
          <dd>Hit ratio <span className="tabular-nums">{n(s.weight_hit_ratio)}</span></dd>
        </div>
        <div>
          <dt className="text-xs text-faint">Points per passage</dt>
          <dd>Added <span className="tabular-nums">{n(s.points_prefer)}</span></dd>
          <dd>Taken off <span className="tabular-nums">{n(s.points_flag)}</span></dd>
        </div>
        <div>
          <dt className="text-xs text-faint">Points per profitability tier</dt>
          {Object.entries(s.tier_points ?? {}).map(([tier, points]) => (
            <dd key={tier}>
              Tier {tier} <span className="tabular-nums">{n(points)}</span>
            </dd>
          ))}
        </div>
      </dl>
    </div>
  );
}

/** The numbers of a version, read only, each beside the current one when it differs. */
function Numbers({ shown, current }: { shown: SettingsVersion; current: SettingsVersion | null }) {
  const s = shown.settings;
  if (s.structure === 1) return <EarlierNumbers shown={shown} />;
  const before = current && current.version.id !== shown.version.id && current.settings.structure === 2 ? current.settings : null;
  const beforeComponent = (key: ScoreComponentKey) => before?.components.find((c) => c.key === key);
  return (
    <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,240px),1fr))] gap-x-8 gap-y-3">
      <div>
        <dt className="text-xs text-faint">Components</dt>
        {s.components.map((c) => {
          const was = beforeComponent(c.key);
          return (
            <dd key={c.key}>
              {c.label}{" "}
              {!c.available ? (
                <span className="text-muted-foreground">Not available yet</span>
              ) : c.on ? (
                <span className="tabular-nums">weight {n(c.weight)}</span>
              ) : (
                <span className="text-muted-foreground">not ticked</span>
              )}
              {was && <Was now={c.on ? n(c.weight) : "not ticked"} before={was.on ? n(was.weight) : "not ticked"} />}
            </dd>
          );
        })}
      </div>
      <div>
        <dt className="text-xs text-faint">Value of each tier</dt>
        {VALUED_TIERS.map((t) => (
          <dd key={t.key}>
            {t.label} <span className="tabular-nums">{n(s.tier_values[t.key])}</span>
            {before && <Was now={n(s.tier_values[t.key])} before={n(before.tier_values[t.key])} />}
          </dd>
        ))}
        <dd className="text-muted-foreground">N/A has no value: it is left out of the average</dd>
      </div>
      {GROUPS.map((group) => (
        <div key={group}>
          <dt className="text-xs text-faint">{group}</dt>
          {NUMBER_FIELDS.filter((f) => f.group === group).map((f) => (
            <dd key={f.key}>
              {f.label} <span className="tabular-nums">{n(s[f.key])}</span>
              {before && <Was now={n(s[f.key])} before={n(before[f.key])} />}
            </dd>
          ))}
        </div>
      ))}
    </dl>
  );
}

type ComponentDraft = Pick<ScoreComponent, "key" | "label" | "on" | "available" | "always_on" | "weight">;

function DraftForm({
  draft,
  approver,
  onSaved,
}: {
  draft: SettingsVersion;
  approver: string;
  onSaved: (o?: SettingsOverview) => void;
}) {
  const earlierStructure = draft.settings.structure === 1;
  const settings = earlierStructure && draft.starts_from ? draft.starts_from : draft.settings;
  const navigate = useNavigate();
  const [components, setComponents] = useState<ComponentDraft[]>(
    settings.components.map((c) => ({
      key: c.key,
      label: c.label,
      on: c.on,
      available: c.available,
      always_on: c.always_on,
      weight: c.on ? n(c.weight) : c.weight === "0" || !c.weight ? "" : n(c.weight),
    })),
  );
  const [tierValues, setTierValues] = useState<Record<string, string>>(
    Object.fromEntries(VALUED_TIERS.map((t) => [t.key, settings.tier_values[t.key] ? n(settings.tier_values[t.key]) : ""])),
  );
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(NUMBER_FIELDS.map((f) => [f.key, n(settings[f.key])])),
  );
  const [note, setNote] = useState("");
  const input = (): SettingsInput => ({
    components: components.map((c) => ({ key: c.key, on: c.on, weight: c.weight.trim() || "0" })),
    tier_values: tierValues,
    points_prefer: values.points_prefer ?? "",
    points_flag: values.points_flag ?? "",
    hit_ratio_k: values.hit_ratio_k ?? "",
    hit_ratio_min_quotes: Number(values.hit_ratio_min_quotes),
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
    onError: () => onSaved(),
  });
  const replay = useMutation({
    mutationFn: () => api.editSettingsDraft(draft.version.id, input()),
    onSuccess: (o) => {
      onSaved(o);
      void navigate(replayAddress(draft.version.id));
    },
  });
  const discard = useMutation({
    mutationFn: () => api.discardVersion(draft.version.id),
    onSuccess: () => onSaved(),
  });
  const busy = save.isPending || submitIt.isPending || discard.isPending || replay.isPending;
  const replayFirst = draft.blockers.some((b) => b.startsWith(REPLAY_FIRST));
  const change = (key: ScoreComponentKey, to: Partial<ComponentDraft>) =>
    setComponents(components.map((c) => (c.key === key ? { ...c, ...to } : c)));
  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }
  return (
    <form onSubmit={submit} className="space-y-4" aria-label="Draft score settings">
      {earlierStructure && (
        <p className="measure text-muted-foreground">
          This draft is of the earlier structure. The form starts from the three readings&apos; first values, with the
          numbers both structures hold; saving it makes it a draft of the three readings.
        </p>
      )}
      <fieldset className="space-y-2">
        <legend className="text-xs text-faint">Components: the score is the weighted average of those ticked</legend>
        <ul className="space-y-1.5">
          {components.map((c) => {
            const fixed = c.always_on;
            return (
              <li key={c.key} className="flex flex-wrap items-center gap-3" aria-label={c.label}>
                <label className="flex min-w-48 items-center gap-2">
                  <input
                    type="checkbox"
                    checked={c.on}
                    disabled={fixed || !c.available}
                    onChange={(event) => change(c.key, { on: event.target.checked })}
                  />
                  <span className={c.available ? undefined : "text-muted-foreground"}>{c.label}</span>
                </label>
                <Input
                  inputMode="decimal"
                  aria-label={`${c.label} weight`}
                  className="h-8 w-20 text-right tabular-nums"
                  disabled={!c.available || !c.on}
                  value={c.available ? c.weight : ""}
                  onChange={(event) => change(c.key, { weight: event.target.value })}
                />
                {fixed && <span className="text-xs text-faint">Always ticked, with a weight above zero</span>}
                {!c.available && <span className="text-muted-foreground">Not available yet</span>}
              </li>
            );
          })}
        </ul>
        <p className="text-xs text-faint">
          A ticked component that cannot be worked out for a submission counts as 50, and says why. The hit ratio and
          likelihood_to_bind are never both ticked while likelihood_to_bind rests on the hit ratio alone.
        </p>
      </fieldset>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,220px),1fr))] gap-x-8 gap-y-4">
        <fieldset className="space-y-2">
          <legend className="text-xs text-faint">Value of each tier, for the average of the lines</legend>
          {VALUED_TIERS.map((t) => (
            <label key={t.key} className="flex items-center justify-between gap-2">
              <span>{t.label}</span>
              <Input
                inputMode="decimal"
                aria-label={`${t.label} value`}
                className="h-8 w-20 text-right tabular-nums"
                value={tierValues[t.key] ?? ""}
                onChange={(event) => setTierValues({ ...tierValues, [t.key]: event.target.value })}
              />
            </label>
          ))}
          <p className="text-xs text-faint">N/A has no value: it is left out of the average.</p>
        </fieldset>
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
      </div>
      <div className="space-y-2 border-t pt-3">
        {draft.blockers.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <Notice kind="waiting">Not ready to submit: {draft.blockers.join("; ")}</Notice>
            {replayFirst && (
              <Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => replay.mutate()}>
                Save and replay this draft
              </Button>
            )}
          </div>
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
          <Button type="button" disabled={busy || replayFirst} onClick={() => submitIt.mutate()}>
            Submit for approval
          </Button>
          <Button type="button" variant="ghost" disabled={busy} onClick={() => discard.mutate()}>
            Discard the draft
          </Button>
          {busy && <Working>Saving</Working>}
          {save.isSuccess && !busy && <Marked kind="done">Saved</Marked>}
        </div>
        <p className="text-xs text-faint">
          Replay it first, on the Replays page, after its last change. Once submitted it cannot change; the {approver.toLowerCase()} approves
          it or returns it with a comment.
        </p>
        {(save.error ?? submitIt.error ?? discard.error ?? replay.error) && (
          <Notice kind="failed" role="alert">
            {(save.error ?? submitIt.error ?? discard.error ?? replay.error)?.message}
          </Notice>
        )}
      </div>
    </form>
  );
}

export function ScoreSettingsPanel() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  // Fetched afresh on each visit: a replay finished meanwhile may have cleared a blocker.
  const settings = useQuery({ queryKey: KEY, queryFn: api.scoreSettings, staleTime: 0 });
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
        <h2 className="type-section-header">How the score is worked out</h2>
        <p className="measure text-muted-foreground">
          The score starts at 50 for every submission and is the weighted average of the components ticked. The
          appetite tier is worked out apart, as the average of the lines&apos; tiers, from the value of each tier. A
          change is a draft until it is submitted and approved by the {approver.toLowerCase()}; scores change when
          they are re-scored.
        </p>
      </div>

      {current ? (
        <section className="space-y-3 rounded-lg border p-4" aria-label="Current score settings">
          <p className="type-section-header">
            Score settings v{current.version.number}{" "}
            <span className="text-muted-foreground">{versionWords(current)}</span>
          </p>
          <Numbers shown={current} current={null} />
          <div className="measure space-y-2">
            {current.words.map((sentence, index) => (
              <p key={index}>{sentence}</p>
            ))}
          </div>
          {canRescore && (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" size="sm" disabled={rescore.isPending} onClick={() => rescore.mutate()}>
                Re-score all open submissions
              </Button>
              {rescore.isPending && <Working>Re-scoring</Working>}
              {rescore.data && !rescore.isPending && (
                <Marked kind="done">
                  Re-scored {plural(rescore.data.rescored, "submission")} against the current versions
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
                v{v.number}, {VERSION_STATUS_WORDS[v.status]}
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

/** Each number of a version in words, keyed so two versions can be compared. */
function described(s: ScoreSettings): Map<string, string> {
  const out = new Map<string, string>();
  if (s.structure === 1) {
    out.set("Appetite fit", n(s.weight_appetite));
    out.set("Profitability", n(s.weight_profitability));
    out.set("Hit ratio", n(s.weight_hit_ratio));
    for (const [tier, points] of Object.entries(s.tier_points ?? {})) out.set(`Tier ${tier}`, n(points));
  } else {
    for (const c of s.components) if (c.available) out.set(c.label, c.on ? `weight ${n(c.weight)}` : "not ticked");
    for (const t of VALUED_TIERS) out.set(t.label, n(s.tier_values[t.key]));
  }
  for (const f of NUMBER_FIELDS) out.set(f.label, n(s[f.key]));
  return out;
}

/**
 * What a waiting version of the score settings changes, for the Approvals page: each
 * number that differs from the current one, "Hit ratio not ticked → weight 20".
 */
export function SettingsChange({ versionId, round, kept = false, children }: {
  versionId: string; round: number; kept?: boolean; children: React.ReactNode;
}) {
  const settings = useQuery({
    queryKey: [...KEY, versionId, round], queryFn: api.scoreSettings,
  });
  const waiting = settings.data?.waiting;
  const current = settings.data?.current;
  if (settings.isPending) return <Working>Loading score settings</Working>;
  const latest = waiting?.version.approvals.at(-1);
  if (!waiting || settings.isError || waiting.version.id !== versionId ||
    latest?.round !== round || latest.decision !== "pending") {
    return (
      <Notice kind={settings.isError ? "failed" : "waiting"}>
        {settings.isError
          ? "Could not load the current score settings."
          : "Check the current score settings before deciding."}{" "}
        {kept && "Your comment is kept. "}
        <Button variant="outline" disabled={settings.isFetching} onClick={() => void settings.refetch()}>
          Check settings
        </Button>
      </Notice>
    );
  }
  const now = described(waiting.settings);
  const before = current ? described(current.settings) : new Map<string, string>();
  const changes: string[] = [];
  if (current && current.settings.structure !== waiting.settings.structure)
    changes.push("From the earlier structure to the three readings");
  for (const [label, value] of now) {
    const was = before.get(label);
    if (was !== value) changes.push(`${label} ${was ?? "none"} → ${value}`);
  }
  return (
    <>
      <p className="text-muted-foreground">
        {changes.length > 0 ? changes.join(" · ") : "The same numbers as the current version"}
      </p>
      {children}
    </>
  );
}

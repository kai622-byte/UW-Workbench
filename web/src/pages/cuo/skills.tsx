/**
 * The skill files and the agent's settings, a panel of the configuration owner's view
 * (lane `m5l-agent`; depth contract section 17, A7 to A9, A11, A14). The two underwriter
 * agents' skills of the chosen version, each file shown as plain text; the lines that hold
 * a figure with a unit, worded by the API; uploading a zip as a draft; submitting it, and
 * for the approver, approving or returning it. Under it, the cap on a run and the web
 * switch, changed without approval and logged.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, NoticeList, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Switch } from "@/components/ui/switch";
import {
  api,
  type AgentKind,
  type AgentSettings,
  type SkillVersion,
  type SkillVersionSummary,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime } from "@/lib/format";
import { VERSION_STATUS_MARK } from "@/lib/status";
import { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

const STATUS_WORDS: Record<SkillVersionSummary["status"], string> = {
  draft: "Draft",
  submitted: "Waiting for approval",
  approved: "Current",
  superseded: "Superseded",
  discarded: "Discarded",
};

const AGENT_WORDS: Record<AgentKind, string> = {
  casualty: "Casualty agent",
  property: "Property agent",
};

/** Which version to open: the one asked for, else a draft, else one waiting, else the current. */
function chosen(versions: SkillVersionSummary[], wanted: string): SkillVersionSummary | undefined {
  return (
    versions.find((v) => v.id === wanted) ??
    versions.find((v) => v.status === "draft") ??
    versions.find((v) => v.status === "submitted") ??
    versions.find((v) => v.status === "approved") ??
    versions[0]
  );
}

export function SkillFilesPanel() {
  const { user } = useAuth();
  const url = useUrlState();
  const canEdit = user?.permissions.includes("config:edit") ?? false;
  const versions = useQuery({ queryKey: ["config", "skill-files"], queryFn: api.skillVersions });
  const current = chosen(versions.data ?? [], url.get("version"));

  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="type-section-header">Skill files</h2>
          {versions.data && versions.data.length > 1 && (
            <NativeSelect
              aria-label="Version of the skill files"
              value={current?.id ?? ""}
              onChange={(event) => url.update({ version: event.target.value, file: "" })}
            >
              {versions.data.map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.number} ({STATUS_WORDS[v.status].toLowerCase()})
                </option>
              ))}
            </NativeSelect>
          )}
          {canEdit && <UploadSkillFiles onUploaded={(id) => url.update({ version: id, file: "" })} />}
        </div>
        <p className="measure text-muted-foreground">
          What the two underwriter agents read: how an underwriter works a file, one skill a folder of Markdown. A
          version reaches the agents only once it is approved, and a run keeps the version it started under. Upload a
          zip holding the folders <code>casualty/</code> and <code>property/</code>.
        </p>
        {versions.isError && (
          <Notice kind="failed" role="alert">
            Could not load the skill files: {versions.error.message}
          </Notice>
        )}
        {versions.data && !current && (
          <p className="text-muted-foreground">No skill files yet. Upload a zip of the two agents' folders.</p>
        )}
        {current && <SkillVersionView key={current.id} versionId={current.id} canEdit={canEdit} />}
      </div>
      <AgentSettingsCard />
    </div>
  );
}

function UploadSkillFiles({ onUploaded }: { onUploaded: (versionId: string) => void }) {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const send = useMutation({
    mutationFn: (file: File) => api.uploadSkillFiles(file),
    onSuccess: (uploaded) => {
      void queryClient.invalidateQueries({ queryKey: ["config"] });
      onUploaded(uploaded.id);
    },
  });
  return (
    <span className="ml-auto inline-flex flex-col items-end gap-1">
      <input
        ref={input}
        type="file"
        accept=".zip,application/zip"
        aria-label="Skill files zip"
        className="sr-only"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) send.mutate(file);
          event.target.value = "";
        }}
      />
      <Button variant="outline" size="sm" disabled={send.isPending} onClick={() => input.current?.click()}>
        <Upload aria-hidden />
        {send.isPending ? "Uploading…" : "Upload skill files"}
      </Button>
      {send.error && (
        <Notice kind="failed" role="alert" className="max-w-xl whitespace-pre-line">
          {send.error.message}
        </Notice>
      )}
    </span>
  );
}

function SkillVersionView({ versionId, canEdit }: { versionId: string; canEdit: boolean }) {
  const version = useQuery({
    queryKey: ["config", "skill-files", versionId],
    queryFn: () => api.skillVersion(versionId),
  });
  if (version.isError) {
    return (
      <Notice kind="failed" role="alert">
        Could not load this version: {version.error.message}
      </Notice>
    );
  }
  if (!version.data) return <Working>Loading</Working>;
  return (
    <div className="space-y-4">
      <Summary version={version.data} canEdit={canEdit} />
      <FigureLines version={version.data} />
      <Skills version={version.data} />
    </div>
  );
}

function Summary({ version, canEdit }: { version: SkillVersion; canEdit: boolean }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");
  const round = version.approvals.at(-1);
  const waiting = version.status === "submitted";
  const mine = waiting && round?.submitted_by.id === user?.id;
  const canDecide = waiting && (user?.permissions.includes("config:approve") ?? false) && !mine;
  const act = useMutation({
    mutationFn: async (what: "submit" | "discard" | "approve" | "return"): Promise<void> => {
      if (what === "submit") await api.submitVersion(version.id, comment);
      else if (what === "discard") await api.discardVersion(version.id);
      else if (what === "approve") await api.approveVersion(version.id, comment);
      else await api.returnVersion(version.id, comment);
    },
    onSuccess: () => {
      setComment("");
      void queryClient.invalidateQueries({ queryKey: ["config"] });
    },
  });
  const draft = version.status === "draft";
  const lastReturned = version.approvals.filter((a) => a.decision === "returned").at(-1);

  return (
    <section aria-label={`Skill files v${version.number}`} className="space-y-3 rounded-lg border bg-card p-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p className="type-subheading">Skill files v{version.number}</p>
        <Tag kind={VERSION_STATUS_MARK[version.status]}>{STATUS_WORDS[version.status]}</Tag>
        <span className="text-muted-foreground">
          {version.skills} skills in {version.files} files
          {version.created_by ? ` · loaded by ${version.created_by.name}` : ""} {formatDate(version.created_at)}
          {version.origin === "seed" ? " · the workbench's own, as written" : ""}
        </span>
      </div>
      {round && version.status !== "draft" && (
        <p className="text-muted-foreground">
          Submitted by {round.submitted_by.name} {formatDate(round.submitted_at)}
          {round.decided_by && ` · ${round.decision} by ${round.decided_by.name}`}
          {round.decided_at && ` ${formatDate(round.decided_at)}`}
        </p>
      )}
      {draft && lastReturned?.comment && (
        <Notice kind="waiting">
          Returned by {lastReturned.decided_by?.name ?? "the approver"}: “{lastReturned.comment}”
        </Notice>
      )}
      {draft && version.blockers.length > 0 && (
        <NoticeList
          aria-label="Why it cannot be submitted yet"
          items={version.blockers.map((text) => ({ kind: "waiting" as const, text: `Not yet: ${text}` }))}
        />
      )}
      {mine && <p className="text-faint">You submitted it, so someone else decides.</p>}
      {((draft && canEdit) || canDecide) && (
        <div className="flex flex-wrap items-start gap-2">
          <textarea
            aria-label={draft ? "Note for the approver" : "Comment"}
            placeholder={draft ? "Note for the approver (optional)" : "Comment (needed to return it)"}
            rows={2}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            className="min-h-9 flex-1 rounded-md border border-input bg-card px-3 py-2 text-sm outline-none placeholder:text-faint focus-visible:ring-2 focus-visible:ring-ring"
          />
          {draft ? (
            <>
              <Button variant="outline" disabled={act.isPending} onClick={() => act.mutate("discard")}>
                Discard
              </Button>
              <Button
                disabled={act.isPending || version.blockers.length > 0}
                onClick={() => act.mutate("submit")}
              >
                Submit for approval
              </Button>
            </>
          ) : (
            <>
              <Button
                variant="outline"
                disabled={act.isPending || !comment.trim()}
                onClick={() => act.mutate("return")}
              >
                Return
              </Button>
              <Button disabled={act.isPending} onClick={() => act.mutate("approve")}>
                Approve
              </Button>
            </>
          )}
        </div>
      )}
      {act.error && (
        <Notice kind="failed" role="alert">
          {act.error.message}
        </Notice>
      )}
    </section>
  );
}

function FigureLines({ version }: { version: SkillVersion }) {
  const count = version.figures.length;
  return (
    <section aria-label="Lines that hold a figure" className="space-y-2 rounded-lg border bg-card p-4">
      <p className="type-subheading">
        Lines that hold a figure{count > 0 && <span className="text-muted-foreground"> · {count}</span>}
      </p>
      <p className="measure text-muted-foreground">
        A skill holds method, not thresholds, points or prices: those belong in the appetite guide and the playbook.
        Every line with a currency amount, a percentage or points is listed here to be read. Nothing is refused for
        it.
      </p>
      {count === 0 ? (
        <p>No line holds a currency amount, a percentage or points.</p>
      ) : (
        <ul className="measure space-y-1">
          {version.figures.map((f) => (
            <li key={`${f.agent}/${f.skill}/${f.path}:${f.line}`} data-figure-line>
              {f.words}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Skills({ version }: { version: SkillVersion }) {
  const url = useUrlState();
  const all = version.agents.flatMap((a) =>
    a.skills.flatMap((s) => s.files.map((f) => ({ agent: a.agent, skill: s, file: f }))),
  );
  const key = (agent: string, skill: string, path: string) => `${agent}/${skill}/${path}`;
  const wanted = url.get("file");
  const open = all.find((x) => key(x.agent, x.skill.name, x.file.path) === wanted) ?? all[0];
  if (!open) return null;
  return (
    <div className="flex flex-wrap gap-4">
      <nav aria-label="Skills" className="w-full max-w-[22rem] space-y-4 rounded-lg border bg-card p-4">
        {version.agents.map((a) => (
          <div key={a.agent} className="space-y-2">
            <p className="type-subheading">
              {AGENT_WORDS[a.agent]} <span className="text-muted-foreground">· {a.skills.length} skills</span>
            </p>
            {a.skills.length === 0 && <p className="text-muted-foreground">No skill.</p>}
            <ul className="space-y-2">
              {a.skills.map((s) => (
                <li key={s.name}>
                  <p className="type-value">{s.name}</p>
                  <p className="text-muted-foreground">{s.description}</p>
                  <ul className="mt-1">
                    {s.files.map((f) => {
                      const id = key(a.agent, s.name, f.path);
                      const selected = open.agent === a.agent && open.skill.name === s.name && open.file.path === f.path;
                      return (
                        <li key={f.path}>
                          <button
                            type="button"
                            aria-current={selected ? "true" : undefined}
                            onClick={() => url.update({ file: id })}
                            className={cn(
                              "w-full rounded-md px-2 py-0.5 text-left text-link underline-offset-2 hover:underline",
                              selected && "bg-accent font-semibold text-foreground no-underline",
                            )}
                          >
                            {f.path}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <section
        aria-label={`${open.agent}/${open.skill.name}/${open.file.path}`}
        className="min-w-0 flex-1 basis-[32rem] space-y-2 rounded-lg border bg-card p-4"
      >
        <p className="type-subheading">
          {AGENT_WORDS[open.agent]} · {open.skill.name} · {open.file.path}
        </p>
        <p className="type-meta">
          {open.file.characters.toLocaleString()} characters · sha256 {open.file.sha256.slice(0, 12)}
        </p>
        <pre className="measure overflow-x-auto font-sans text-sm whitespace-pre-wrap">{open.file.content}</pre>
      </section>
    </div>
  );
}

function AgentSettingsCard() {
  const settings = useQuery({ queryKey: ["config", "agent-settings"], queryFn: api.agentSettings });
  return (
    <section aria-label="The agent's settings" className="space-y-3">
      <div className="measure">
        <h2 className="type-section-header">The agent's settings</h2>
        <p className="text-muted-foreground">
          For every run of the underwriter agents in the organisation. A change is logged, needs no approval, and the
          next run reads it.
        </p>
      </div>
      {settings.isPending ? (
        <Working>Loading…</Working>
      ) : settings.isError ? (
        <Notice kind="failed">Could not load the settings: {settings.error.message}</Notice>
      ) : (
        <SettingsForm key={`${settings.data.run_cap}/${settings.data.changed_at ?? ""}`} settings={settings.data} />
      )}
    </section>
  );
}

function SettingsForm({ settings }: { settings: AgentSettings }) {
  const queryClient = useQueryClient();
  const [cap, setCap] = useState(settings.run_cap);
  const save = useMutation({
    mutationFn: (changes: { run_cap?: string; web_enabled?: boolean }) => api.setAgentSettings(changes),
    onSuccess: (next) => {
      queryClient.setQueryData(["config", "agent-settings"], next);
    },
  });
  const value = Number(cap);
  const valid =
    /^\d+(\.\d{1,2})?$/.test(cap.trim()) &&
    value >= Number(settings.run_cap_minimum) &&
    value <= Number(settings.run_cap_maximum);
  const changedCap = valid && value !== Number(settings.run_cap);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (changedCap) save.mutate({ run_cap: cap.trim() });
  }
  return (
    <div className="space-y-3 rounded-lg border bg-card p-4">
      <form onSubmit={submit} aria-label="The cap on a run" className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="agent-run-cap" className="type-value">
            The cap on a run
          </label>
          {settings.can_edit ? (
            <>
              <span className="text-muted-foreground">$</span>
              <Input
                id="agent-run-cap"
                inputMode="decimal"
                aria-describedby="agent-run-cap-help"
                className="h-8 w-24 text-right tabular-nums"
                value={cap}
                onChange={(event) => setCap(event.target.value)}
              />
              <Button type="submit" variant="outline" size="sm" disabled={!changedCap || save.isPending}>
                Save the cap
              </Button>
            </>
          ) : (
            <span id="agent-run-cap" className="tabular-nums">
              ${settings.run_cap}
            </span>
          )}
        </div>
        <p id="agent-run-cap-help" className="measure text-muted-foreground">
          A run stops when the model's cost, at list prices, reaches this amount; what it found before stays. From $
          {settings.run_cap_minimum} to ${settings.run_cap_maximum}; the default is ${settings.run_cap_default}.
        </p>
        {settings.can_edit && cap.trim() !== "" && !valid && (
          <Notice kind="waiting">
            An amount in dollars and cents from ${settings.run_cap_minimum} to ${settings.run_cap_maximum}.
          </Notice>
        )}
      </form>
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span id="agent-web-label" className="type-value">
            The web search
          </span>
          <Switch
            aria-labelledby="agent-web-label"
            aria-describedby="agent-web-help"
            checked={settings.web_enabled}
            disabled={!settings.can_edit || save.isPending}
            onCheckedChange={(next) => save.mutate({ web_enabled: next })}
          />
          <span>{settings.web_enabled ? "On" : "Off"}</span>
        </div>
        <p id="agent-web-help" className="measure text-muted-foreground">
          On, the agents may search the web and read public pages about the insured, and what they record from a page
          is checked against it. Off, they read only what the workbench holds.
        </p>
      </div>
      <p className="text-xs text-faint">
        {settings.changed_by
          ? `Last changed by ${settings.changed_by.name}${settings.changed_at ? `, ${formatDateTime(settings.changed_at)}` : ""}`
          : "The defaults: never changed"}
      </p>
      {save.isError && (
        <Notice kind="failed" role="alert">
          {save.error.message}
        </Notice>
      )}
    </div>
  );
}

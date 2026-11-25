/**
 * The appetite guide panel (`m2h-appetite-upload`; docs/screens.md, section 8): upload the
 * guide as a PDF or an Excel workbook, which makes a new draft of the appetite rules; the
 * model drafts its rules; what changed since the current version; the walk-through; and
 * submitting the draft for approval once everything is decided.
 *
 * The playbook panel (`m5h-playbook`, `./playbook.tsx`) is this same panel with the kind
 * `playbook`: each passage drafted as a rule, a "look for" or a note.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { Notice, NoticeList, Tag, Working } from "@/components/ui/marks";
import {
  api,
  type Guide,
  type GuideVersion,
  type PassageStep,
  type UploadedKind,
  type VersionDetail,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatBytes, formatDate, formatDateTime } from "@/lib/format";
import { VERSION_STATUS_MARK } from "@/lib/status";
import { useUrlState } from "@/lib/url-state";

import { Assistant } from "./chat";
import { Walkthrough } from "./walkthrough";

/** The words of each kind of uploaded document. */
const KIND_WORDS: Record<
  UploadedKind,
  { title: string; version: string; document: string; upload: string; empty: string }
> = {
  appetite_rules: {
    title: "Appetite guide",
    version: "Appetite rules",
    document: "guide",
    upload: "Upload a guide",
    empty:
      "No guide uploaded yet. Upload the appetite guide as a PDF or an Excel workbook: the assistant drafts its rules, and you go through them one part of the guide at a time.",
  },
  playbook: {
    title: "Playbook",
    version: "Playbook",
    document: "playbook",
    upload: "Upload a playbook",
    empty:
      "No playbook uploaded yet. Upload the playbook as a PDF or an Excel workbook: the assistant drafts each passage as a rule, a thing to look for in a submission's documents, or a note, and you go through them one part of the playbook at a time.",
  },
};

const STATUS_WORDS: Record<VersionDetail["status"], string> = {
  draft: "Draft",
  submitted: "Waiting for approval",
  approved: "Current",
  superseded: "Superseded",
  discarded: "Discarded",
};

/** Which uploaded guide to open: the one asked for, else a draft, else the newest. */
function chosen(guides: GuideVersion[], wanted: string[]): GuideVersion | undefined {
  return (
    wanted.map((id) => guides.find((g) => g.version_id === id)).find(Boolean) ??
    guides.find((g) => g.status === "draft") ??
    guides[0]
  );
}

export function GuidePanel({ kind = "appetite_rules" }: { kind?: UploadedKind }) {
  const { user } = useAuth();
  const url = useUrlState();
  const words = KIND_WORDS[kind];
  const canEdit = user?.permissions.includes("config:edit") ?? false;
  const guides = useQuery({ queryKey: ["config", "guides", kind], queryFn: () => api.guides(kind) });
  // The version open last stays open when it stops being a draft (submitted, say).
  const [last, setLast] = useState("");
  const current = chosen(guides.data ?? [], [url.get("guide"), last]);
  const openId = current?.version_id ?? "";
  if (openId && openId !== last) setLast(openId);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="type-section-header">{words.title}</h2>
        {guides.data && guides.data.length > 1 && (
          <NativeSelect
            aria-label={`Uploaded ${words.document}`}
            value={current?.version_id ?? ""}
            onChange={(event) => url.update({ guide: event.target.value, step: "", every: "" })}
          >
            {guides.data.map((g) => (
              <option key={g.version_id} value={g.version_id}>
                v{g.number}: {g.filename} ({STATUS_WORDS[g.status].toLowerCase()})
              </option>
            ))}
          </NativeSelect>
        )}
        {canEdit && (
          <UploadGuide
            kind={kind}
            onUploaded={(id) => url.update({ guide: id, step: "", every: "" })}
          />
        )}
      </div>
      {guides.isError && (
        <Notice kind="failed" role="alert">
          Could not load the uploaded {words.document}s: {guides.error.message}
        </Notice>
      )}
      {guides.data && !current && <p className="text-muted-foreground">{words.empty}</p>}
      {current && <GuideVersionView key={current.version_id} versionId={current.version_id} canEdit={canEdit} />}
    </div>
  );
}

function UploadGuide({
  kind,
  onUploaded,
}: {
  kind: UploadedKind;
  onUploaded: (versionId: string) => void;
}) {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const words = KIND_WORDS[kind];
  const send = useMutation({
    mutationFn: (file: File) => api.uploadGuide(file, kind),
    onSuccess: async (uploaded) => {
      // The list's first read may still be on its way, asked before this upload: invalidating
      // joins a first read rather than asking again, so the upload would never be listed.
      // Cancel it first, and the list is read again.
      await queryClient.cancelQueries({ queryKey: ["config", "guides", kind] });
      void queryClient.invalidateQueries({ queryKey: ["config"] });
      onUploaded(uploaded.version_id);
    },
  });
  return (
    <span className="ml-auto inline-flex flex-col items-end gap-1">
      <input
        ref={input}
        type="file"
        accept=".pdf,.xlsx"
        aria-label={`${words.title} file`}
        className="sr-only"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) send.mutate(file);
          event.target.value = "";
        }}
      />
      <Button
        variant="outline"
        size="sm"
        disabled={send.isPending}
        onClick={() => input.current?.click()}
      >
        <Upload aria-hidden />
        {send.isPending ? "Uploading…" : words.upload}
      </Button>
      {send.error && (
        <Notice kind="failed" role="alert" className="max-w-xl">
          {send.error.message}
        </Notice>
      )}
    </span>
  );
}

function GuideVersionView({ versionId, canEdit }: { versionId: string; canEdit: boolean }) {
  const guide = useQuery({
    queryKey: ["config", "guide", versionId],
    queryFn: () => api.guide(versionId),
    // While the model drafts, look again every few seconds.
    refetchInterval: (query) => (query.state.data?.drafting.state === "running" ? 3000 : false),
  });
  // Read again when drafting moves on, so what blocks submitting is current.
  const version = useQuery({
    queryKey: ["config", "version", versionId, guide.data?.drafting.state],
    queryFn: () => api.version(versionId),
    placeholderData: keepPreviousData,
  });

  if (guide.isError || version.isError) {
    return (
      <Notice kind="failed" role="alert">
        Could not load the {KIND_WORDS[guide.data?.kind ?? "appetite_rules"].document}:{" "}
        {(guide.error ?? version.error)?.message}
      </Notice>
    );
  }
  if (!guide.data || !version.data) return <Working>Loading</Working>;
  return (
    <>
      <Summary guide={guide.data} version={version.data} canEdit={canEdit} />
      {guide.data.drafting.state !== "running" && (
        <>
          <Walkthrough guide={guide.data} version={version.data} canEdit={canEdit} />
          {guide.data.proposed_fields.length > 0 && (
            <ProposedFields guide={guide.data} editable={canEdit && version.data.status === "draft"} />
          )}
          {guide.data.drafting.state === "drafted" && (
            <Assistant guide={guide.data} version={version.data} canEdit={canEdit} />
          )}
          <Coverage guide={guide.data} />
        </>
      )}
    </>
  );
}

function Summary({
  guide,
  version,
  canEdit,
}: {
  guide: Guide;
  version: VersionDetail;
  canEdit: boolean;
}) {
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["config"] });
  const act = useMutation({
    mutationFn: async (what: "submit" | "discard" | "draft"): Promise<void> => {
      if (what === "submit") await api.submitVersion(version.id, note);
      else if (what === "discard") await api.discardVersion(version.id);
      else await api.draftAgain(version.id);
    },
    onSuccess: () => {
      setNote("");
      void refresh();
    },
  });
  const fetchFile = useMutation({
    mutationFn: async () => {
      if (!guide.document) return;
      const data = await api.guideFile(guide.document.id);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([data], { type: guide.document.content_type }));
      link.download = guide.document.filename;
      link.click();
      URL.revokeObjectURL(link.href);
    },
  });
  const draft = version.status === "draft";
  const words = KIND_WORDS[guide.kind];
  const drafting = guide.drafting;
  const c = guide.counts;
  const file = guide.document;
  const pages =
    file?.page_count != null
      ? file.content_type === "application/pdf"
        ? `${file.page_count} pages`
        : `${file.page_count} sheets`
      : null;

  return (
    <div className="space-y-3 rounded-lg border p-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p className="type-section-header">
          {words.version} v{version.number}
        </p>
        <Tag kind={VERSION_STATUS_MARK[version.status]}>{STATUS_WORDS[version.status]}</Tag>
        {guide.based_on_number != null && (
          <span className="text-muted-foreground">based on v{guide.based_on_number}</span>
        )}
      </div>
      {file && (
        <p className="flex flex-wrap items-center gap-x-2 text-muted-foreground">
          <span>
            {file.filename} · {[pages, formatBytes(file.size_bytes)].filter(Boolean).join(", ")} ·
            uploaded {guide.uploaded_by ? `by ${guide.uploaded_by.name} ` : ""}
            {formatDate(file.created_at)}
          </span>
          <Button
            variant="ghost"
            size="sm"
            disabled={fetchFile.isPending}
            onClick={() => fetchFile.mutate()}
          >
            <Download aria-hidden />
            The file as uploaded
          </Button>
        </p>
      )}

      {drafting.state === "running" && (
        <Working>
          The assistant is drafting {guide.kind === "playbook" ? "the playbook" : "the rules"}
        </Working>
      )}
      {drafting.state === "failed" && (
        <div className="flex flex-wrap items-center gap-2">
          <Notice kind="failed">The rules could not be drafted: {drafting.message}</Notice>
          {canEdit && draft && (
            <Button
              variant="outline"
              size="sm"
              disabled={act.isPending}
              onClick={() => act.mutate("draft")}
            >
              Draft again
            </Button>
          )}
        </div>
      )}
      {drafting.state === "drafted" && (
        <p className="text-faint">
          {drafting.model
            ? `Drafted by ${drafting.model} (${drafting.prompt_version})`
            : (drafting.message ?? "Loaded from a file")}
          {drafting.at ? `, ${formatDateTime(drafting.at)}` : ""}. Every rule is worded from the
          rule itself.
        </p>
      )}
      {drafting.problems && drafting.problems.length > 0 && (
        <NoticeList
          aria-label="Not taken from the draft"
          items={drafting.problems.map((text) => ({ kind: "waiting", text }))}
        />
      )}

      <p className="text-muted-foreground">
        {guide.based_on_number != null
          ? `${c.carried} unchanged from v${guide.based_on_number} · ${c.changed} changed · ${c.new} new · ${c.removed} removed`
          : `${c.rules} rules`}
        {" · "}undecided {c.undecided} · notes {c.notes}
        {guide.kind === "playbook" && ` · to look for ${c.look_fors}`} · passages {c.passages}, not
        covered{" "}
        {c.uncovered}
        {c.no_rule_needed > 0 && `, no rule needed ${c.no_rule_needed}`}
      </p>

      {guide.mapping_changes.length > 0 && (
        <div className="space-y-1">
          <p className="text-muted-foreground">
            SIC codes changed since v{guide.based_on_number}; they are accepted with the version when
            it is submitted:
          </p>
          <ul aria-label="SIC code changes" className="space-y-0.5">
            {guide.mapping_changes.map((m) => (
              <li key={m.sic_code}>
                {m.sic_code}
                {m.description ? ` (${m.description})` : ""}:{" "}
                {m.change === "new"
                  ? `new, ${m.now}`
                  : m.change === "removed"
                    ? `removed, was ${m.was}`
                    : `${m.was} → ${m.now}`}
              </li>
            ))}
          </ul>
        </div>
      )}

      {draft && version.blockers.length > 0 && drafting.state !== "running" && (
        <NoticeList
          aria-label="Before it can be submitted"
          items={version.blockers.map((text) => ({ kind: "waiting", text }))}
        />
      )}
      {draft && canEdit && drafting.state !== "running" && (
        <div className="flex flex-wrap items-center gap-2">
          <Input
            aria-label="Note for the approver"
            placeholder="Note for the approver (optional)"
            className="w-72"
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          <Button
            disabled={act.isPending || version.blockers.length > 0}
            onClick={() => act.mutate("submit")}
          >
            Submit for approval
          </Button>
          <Button variant="ghost" disabled={act.isPending} onClick={() => act.mutate("discard")}>
            Discard draft
          </Button>
        </div>
      )}
      {(act.error ?? fetchFile.error) && (
        <Notice kind="failed" role="alert">
          {(act.error ?? fetchFile.error)?.message}
        </Notice>
      )}
    </div>
  );
}

// -- fields the assistant proposed ------------------------------------------------------------

function ProposedFields({ guide, editable }: { guide: Guide; editable: boolean }) {
  const queryClient = useQueryClient();
  const reject = useMutation({
    mutationFn: (id: string) => api.rejectField(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["config"] }),
  });
  return (
    <section aria-label="Proposed fields" className="space-y-2">
      <h3 className="type-section-header">Fields the assistant proposed</h3>
      <p className="text-muted-foreground">
        A proposed field exists for triage only once you confirm a rule on it. Rejecting a field
        rejects the rules on it.
      </p>
      <ul className="space-y-2">
        {guide.proposed_fields.map((field) => (
          <li key={field.id} className="flex flex-wrap items-center gap-2 rounded-md border p-3">
            <span className="min-w-0 flex-1">
              {field.label}{" "}
              <span className="text-faint">
                ({field.type.replace("_", " ")}
                {field.choices.length > 0 && `: ${field.choices.join(", ")}`},{" "}
                {field.scope === "line" ? `on ${field.line ?? "each"} line` : "on the submission"}) ·
                tested by {field.rules} {field.rules === 1 ? "rule" : "rules"}
              </span>
            </span>
            {field.status === "proposed" && <Tag kind="waiting">Proposed</Tag>}
            {field.status === "active" && <Tag kind="done">Confirmed</Tag>}
            {field.status === "retired" && <Tag>Rejected</Tag>}
            {editable && field.status === "proposed" && (
              <Button
                variant="ghost"
                size="sm"
                disabled={reject.isPending}
                onClick={() => reject.mutate(field.id)}
              >
                Reject the field
              </Button>
            )}
          </li>
        ))}
      </ul>
      {reject.error && (
        <Notice kind="failed" role="alert">
          {reject.error.message}
        </Notice>
      )}
    </section>
  );
}

// -- coverage: every passage, covered by a rule, by a note, or not --------------------------------

function coverageWords(p: PassageStep): { words: string; kind?: "waiting" | "done" } {
  if (p.covered_by === "rule") return { words: "Covered by a rule", kind: "done" };
  if (p.covered_by === "note") return { words: "Covered by a note", kind: "done" };
  if (p.disposition === "no_rule_needed") return { words: "No rule needed" };
  return { words: "Not covered", kind: "waiting" };
}

function Coverage({ guide }: { guide: Guide }) {
  const [open, setOpen] = useState(false);
  const [onlyOpen, setOnlyOpen] = useState(false);
  const c = guide.counts;
  const covered = c.passages - c.uncovered - c.no_rule_needed;
  return (
    <section aria-label="Coverage" className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="type-section-header">Coverage</h3>
        <span className="text-muted-foreground">
          {covered} of {c.passages} passages covered · no rule needed {c.no_rule_needed} · not
          covered {c.uncovered}
        </span>
        <Button variant="ghost" size="sm" onClick={() => setOpen(!open)}>
          {open ? "Hide the coverage" : "Show the coverage"}
        </Button>
        {open && (
          <label className="ml-auto inline-flex items-center gap-1.5 text-muted-foreground">
            <input
              type="checkbox"
              className="accent-foreground"
              checked={onlyOpen}
              onChange={(event) => setOnlyOpen(event.target.checked)}
            />
            Only what is not covered
          </label>
        )}
      </div>
      {open && (
        <ol aria-label="The guide, passage by passage" className="space-y-3 animate-enter">
          {guide.steps.map((step) => {
            const shown = step.passages.filter(
              (p) => !onlyOpen || (p.covered_by === "none" && p.disposition === "undecided"),
            );
            if (shown.length === 0) return null;
            return (
              <li key={step.title} className="space-y-1">
                <p className="text-muted-foreground">{step.title}</p>
                <ul className="space-y-1 pl-3">
                  {shown.map((p) => {
                    const { words, kind } = coverageWords(p);
                    return (
                      <li key={p.id} className="flex flex-wrap items-baseline gap-2">
                        <span className="min-w-0 flex-1">
                          {p.column ? `${p.column.replace(/[.:\s]+$/, "")}: ` : ""}
                          {p.text}
                        </span>
                        <Tag kind={kind}>{words}</Tag>
                      </li>
                    );
                  })}
                </ul>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

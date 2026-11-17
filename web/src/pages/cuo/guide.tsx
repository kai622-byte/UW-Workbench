/**
 * The appetite guide panel (`m2h-appetite-upload`; docs/screens.md, section 8): upload the
 * guide as a PDF or an Excel workbook, which makes a new draft of the appetite rules; the
 * model drafts its rules; what changed since the current version; the walk-through; and
 * submitting the draft for approval once everything is decided.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { Notice, NoticeList, Tag, Working, type MarkKind } from "@/components/ui/marks";
import { api, type Guide, type GuideVersion, type VersionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatBytes, formatDate, formatDateTime } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

import { Walkthrough } from "./walkthrough";

const GUIDES_KEY = ["config", "guides"];

const STATUS_MARK: Partial<Record<VersionDetail["status"], MarkKind>> = {
  draft: "waiting",
  submitted: "waiting",
  approved: "done",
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

export function GuidePanel() {
  const { user } = useAuth();
  const url = useUrlState();
  const canEdit = user?.permissions.includes("config:edit") ?? false;
  const guides = useQuery({ queryKey: GUIDES_KEY, queryFn: api.guides });
  // The version open last stays open when it stops being a draft (submitted, say).
  const [last, setLast] = useState("");
  const current = chosen(guides.data ?? [], [url.get("guide"), last]);
  const openId = current?.version_id ?? "";
  if (openId && openId !== last) setLast(openId);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg">Appetite guide</h2>
        {guides.data && guides.data.length > 1 && (
          <NativeSelect
            aria-label="Uploaded guide"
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
          <UploadGuide onUploaded={(id) => url.update({ guide: id, step: "", every: "" })} />
        )}
      </div>
      {guides.isError && (
        <Notice kind="failed" role="alert">
          Could not load the uploaded guides: {guides.error.message}
        </Notice>
      )}
      {guides.data && !current && (
        <p className="text-muted-foreground">
          No guide uploaded yet. Upload the appetite guide as a PDF or an Excel workbook: the
          assistant drafts its rules, and you go through them one part of the guide at a time.
        </p>
      )}
      {current && <GuideVersionView key={current.version_id} versionId={current.version_id} canEdit={canEdit} />}
    </div>
  );
}

function UploadGuide({ onUploaded }: { onUploaded: (versionId: string) => void }) {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const send = useMutation({
    mutationFn: (file: File) => api.uploadGuide(file),
    onSuccess: (uploaded) => {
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
        aria-label="Appetite guide file"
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
        {send.isPending ? "Uploading…" : "Upload a guide"}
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
        Could not load the guide: {(guide.error ?? version.error)?.message}
      </Notice>
    );
  }
  if (!guide.data || !version.data) return <Working>Loading the guide</Working>;
  return (
    <>
      <Summary guide={guide.data} version={version.data} canEdit={canEdit} />
      {guide.data.drafting.state !== "running" && (
        <Walkthrough guide={guide.data} version={version.data} canEdit={canEdit} />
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
        <p className="text-base">Appetite rules v{version.number}</p>
        <Tag kind={STATUS_MARK[version.status]}>{STATUS_WORDS[version.status]}</Tag>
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

      {drafting.state === "running" && <Working>The assistant is drafting the rules</Working>}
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
          Drafted by {drafting.model} ({drafting.prompt_version})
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
        {" · "}undecided {c.undecided} · notes {c.notes} · passages {c.passages}, not covered{" "}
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

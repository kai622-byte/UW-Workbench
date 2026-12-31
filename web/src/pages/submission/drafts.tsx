/**
 * Drafts for the broker and the prepared ask (docs/screens.md section 12,
 * design decision 17): what is missing, what was asked and when, each ticked off as it
 * arrives; a draft written by code from a template for a person to copy into their own
 * mail. **Nothing is sent**: there is no send button. The one working action is copy. The
 * attachment switch is drawn disabled and says "Not available yet".
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { SectionCard } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Marked, Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Failed, Loading } from "@/components/ui/states";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import { api, type Ask, type DraftInfo, type SubmissionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, plural } from "@/lib/format";
import { FollowUpText, useStandingSwitch } from "@/pages/Brief";

import { offered, type PanelProps, type Topic } from "./shared";

const draftsQuery = (id: string) => ({ queryKey: ["drafts", id], queryFn: () => api.drafts(id) });
const askQuery = (id: string) => ({ queryKey: ["ask", id], queryFn: () => api.ask(id) });

const RECEIVED_WORDS = { email: "by email", delivery: "by a delivery", person: "by a person" } as const;

function AskCard({ ask, s, can }: { ask: Ask; s: SubmissionDetail; can: (action: string) => boolean }) {
  const queryClient = useQueryClient();
  const received = useMutation({
    mutationFn: (itemId: string) => api.askReceived(s.id, itemId),
    onSuccess: (data) => queryClient.setQueryData(["ask", s.id], data),
  });
  const open = ask.items.filter((i) => !i.received_on);
  const done = ask.items.filter((i) => i.received_on);
  const notAsked = ask.missing.filter((m) => !m.asked_on);
  return (
    <SectionCard
      level={3}
      title="What is missing"
      meta={`${plural(notAsked.length, "item")} to request · ${open.length ? plural(open.length, "open request") : "No open requests"}`}
    >
      {ask.missing.length === 0 && open.length === 0 && (
        <Marked kind="done" className="text-muted-foreground">
          Nothing is missing.
        </Marked>
      )}
      {open.length > 0 && (
        <ul className="space-y-1" aria-label="Open requests">
          {open.map((item) => (
            <li key={item.id} className="flex flex-wrap items-baseline gap-x-3">
              <Marked kind="waiting">{item.label}</Marked>
              <span className="type-meta">asked {formatDate(item.asked_on)}</span>
              {can("copy_draft") && (
                <Button
                  variant="link"
                  size="sm"
                  className="h-auto px-0"
                  disabled={received.isPending}
                  onClick={() => received.mutate(item.id)}
                >
                  Mark as received
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {notAsked.length > 0 && (
        <div className="space-y-1">
          <p className="type-subheading">Not yet requested</p>
          <ul className="space-y-0.5 text-body">
            {notAsked.map((m) => (
              <li key={`${m.kind}:${m.field}:${m.line}:${m.label}`}>{m.label}</li>
            ))}
          </ul>
        </div>
      )}
      {done.length > 0 && (
        <div className="space-y-1">
          <p className="type-subheading">Resolved</p>
          <ul className="space-y-0.5">
            {done.map((item) => (
              <li key={item.id}>
                <Marked
                  kind={item.received_by ? "done" : null}
                  className={item.received_by ? "text-muted-foreground" : "pl-5 text-muted-foreground"}
                >
                  {item.label}:{" "}
                  {item.received_by
                    ? `received ${formatDate(item.received_on)} ${RECEIVED_WORDS[item.received_by]}`
                    : `no longer missing since ${formatDate(item.received_on)}, but not received`}
                </Marked>
              </li>
            ))}
          </ul>
        </div>
      )}
      {received.error && (
        <Notice kind="failed" role="alert">
          {received.error.message}
        </Notice>
      )}
    </SectionCard>
  );
}

function DraftView({ draft, s, can }: { draft: DraftInfo; s: SubmissionDetail; can: (action: string) => boolean }) {
  const queryClient = useQueryClient();
  const [copyFailed, setCopyFailed] = useState(false);
  const record = useMutation({
    mutationFn: () => api.copyDraft(s.id, draft.id),
    onSuccess: (data) => {
      setCopyFailed(false);
      queryClient.setQueryData(["drafts", s.id], data);
    },
  });
  // Recorded as copied only once the text is on the clipboard, or the person says they
  // copied it by hand.
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(draft.body);
    } catch {
      setCopyFailed(true);
      return;
    }
    record.mutate();
  };
  const text = (
    <pre className="max-h-96 overflow-auto rounded-md border bg-background p-3 font-sans text-sm whitespace-pre-wrap text-body">
      {draft.body}
    </pre>
  );
  return (
    <div className="space-y-2" data-draft={draft.id}>
      <p className="flex flex-wrap items-baseline gap-x-3">
        <span className="type-subheading">{draft.template_words}</span>
        <span className="type-meta">
          {draft.created_by ? `by ${draft.created_by}` : "prepared automatically"}, {formatDateTime(draft.created_at)}
          {draft.items.length > 0 ? ` · ${plural(draft.items.length, "item")}` : ""}
        </span>
        {draft.copied_at && (
          <Marked kind="done" className="text-muted-foreground">
            Copied {formatDateTime(draft.copied_at)}
          </Marked>
        )}
      </p>
      {draft.written_by === "model" && draft.model ? (
        <WrittenByAI model={draft.model} writtenAt={draft.created_at}>
          {text}
          <p className="mt-1 text-xs text-faint">
            AI wrote the greeting and closing. The requested items come from the file.
          </p>
        </WrittenByAI>
      ) : (
        text
      )}
      <div className="flex flex-wrap items-center gap-3">
        {can("copy_draft") && (
          <Button variant="outline" size="sm" onClick={() => void copy()} disabled={record.isPending}>
            Copy
          </Button>
        )}
        <label className="inline-flex items-center gap-2 text-xs" title="Not available yet">
          <input type="checkbox" disabled className="peer" aria-describedby={`attach-${draft.id}`} />
          <span className="peer-disabled:text-disabled">Add attachments</span>
          <span id={`attach-${draft.id}`} className="text-faint">
            Not available yet
          </span>
        </label>
      </div>
      {copyFailed && (
        <div className="flex flex-wrap items-center gap-3">
          <Notice kind="waiting">The browser would not copy: select the text above and copy it by hand.</Notice>
          <Button variant="outline" size="sm" onClick={() => record.mutate()} disabled={record.isPending}>
            I copied it
          </Button>
        </div>
      )}
      {record.error && (
        <Notice kind="failed" role="alert">
          {record.error.message}
        </Notice>
      )}
    </div>
  );
}

/**
 * The prepared follow-up that names this file (depth contract 15): one text to
 * the file's broker contact covering every file of yours there with things due, and when
 * the last follow-up to that contact was copied. It refuses nothing: a person may still
 * write a follow-up of their own below at any time, the switch off or on.
 */
function ContactFollowUp({ s }: { s: SubmissionDetail }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  // Read again once closed: copied, it no longer stands here, and the last copy moves.
  const close = () => {
    setOpen(false);
    void queryClient.invalidateQueries({ queryKey: ["file-follow-up", s.id] });
  };
  const found = useQuery({ queryKey: ["file-follow-up", s.id], queryFn: () => api.fileFollowUp(s.id) });
  // Neither line while file status and follow-ups are switched off (depth contract 18).
  const switched = useStandingSwitch();
  if (switched.data?.on === false) return null;
  if (!found.data || !found.data.contact) return null;
  const { contact, follow_up: followUp, last_copied_at: lastCopied } = found.data;
  return (
    <div className="space-y-2" aria-label="Follow-up to the contact" role="group">
      {followUp && (
        <div className="space-y-2">
          <p className="flex flex-wrap items-baseline gap-x-3">
            <span>
              Part of a follow-up to {followUp.contact} covering {plural(followUp.files.length, "file")}
            </span>
            <Button variant="link" size="sm" className="h-auto px-0" aria-expanded={open} onClick={() => (open ? close() : setOpen(true))}>
              {open ? "Close" : "Read and copy"}
            </Button>
          </p>
          {open && <FollowUpText followUp={followUp} onDone={close} />}
        </div>
      )}
      <p className="type-meta">
        {lastCopied
          ? `A follow-up to ${contact} was last copied ${formatDateTime(lastCopied)}`
          : `No follow-up to ${contact} has been copied yet`}
      </p>
    </div>
  );
}

function DraftsTopic({ submission: s, can }: PanelProps) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const drafts = useQuery(draftsQuery(s.id));
  const ask = useQuery(askQuery(s.id));
  const [template, setTemplate] = useState("missing_information");
  const [reason, setReason] = useState("");
  const [byModel, setByModel] = useState(false);
  const [figure, setFigure] = useState(""); // an indication's, as typed
  const write = useMutation({
    mutationFn: () =>
      api.writeDraft(s.id, template, {
        reason: template === "decline" ? reason.trim() : undefined,
        worded_by_model: template === "follow_up" && byModel,
        figure: template === "indication" ? figure.trim().replace(/[$,\s]/g, "") : undefined,
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(["drafts", s.id], data);
      void queryClient.invalidateQueries({ queryKey: ["ask", s.id] });
      setReason("");
    },
  });
  if (drafts.isPending || ask.isPending) return <Loading what="the drafts" />;
  if (drafts.isError) return <Failed what="the drafts" error={drafts.error} />;
  if (ask.isError) return <Failed what="what is missing" error={ask.error} />;
  const d = drafts.data;
  const needsReason = (template === "decline" && !reason.trim()) || (template === "indication" && !figure.trim());
  return (
    <div className="space-y-4">
      <AskCard ask={ask.data} s={s} can={can} />
      <SectionCard
        level={3}
        title="Drafts for the broker"
        meta="Copy the draft into your email to send it. The workbench does not send email to brokers."
      >
        {user?.permissions.includes("submission:note") && <ContactFollowUp s={s} />}
        {can("copy_draft") && (
          <form
            aria-label="Write a draft"
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (!needsReason) write.mutate();
            }}
          >
            <label className="block text-xs">
              <span className="mb-1 block text-faint">Template</span>
              <NativeSelect value={template} onChange={(event) => setTemplate(event.target.value)}>
                {d.templates.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </NativeSelect>
            </label>
            {template === "decline" && (
              <label className="block min-w-72 flex-1 text-xs">
                <span className="mb-1 block text-faint">The reason, as the draft will state it (required)</span>
                <Input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={2000} />
              </label>
            )}
            {template === "indication" && (
              <label className="block text-xs">
                <span className="mb-1 block text-faint">The figure you got from the rating system (required)</span>
                <Input aria-label="Indicated figure" inputMode="decimal" value={figure} onChange={(event) => setFigure(event.target.value)} className="w-56" />
              </label>
            )}
            {template === "follow_up" && d.model_configured && (
              <label className="inline-flex items-center gap-2 text-xs">
                <input type="checkbox" checked={byModel} onChange={(event) => setByModel(event.target.checked)} />
                Use AI for the greeting and closing (paid, about 2 cents)
              </label>
            )}
            <Button type="submit" variant="outline" disabled={needsReason || write.isPending}>
              Write the draft
            </Button>
            {write.isPending && <Working>Writing</Working>}
          </form>
        )}
        {write.error && (
          <Notice kind="failed" role="alert">
            {write.error.message}
          </Notice>
        )}
        {d.drafts.length === 0 ? (
          <p className="text-muted-foreground">No draft written yet.</p>
        ) : (
          <div className="space-y-6">
            {d.drafts.map((draft) => (
              <DraftView key={draft.id} draft={draft} s={s} can={can} />
            ))}
          </div>
        )}
      </SectionCard>
    </div>
  );
}
DraftsTopic.queries = (id: string) => [draftsQuery(id), askQuery(id)];

export const DRAFTS_TOPIC: Topic = {
  key: "drafts",
  label: "Drafts for the broker",
  content: DraftsTopic,
  // Drafts stay to read once the file has closed; a file still arriving has none.
  hasData: (s) => offered(s, "copy_draft") || !["received", "extracted"].includes(s.stage),
};

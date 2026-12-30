/**
 * Flags from the playbook (docs/screens.md, "Flags from the playbook"):
 * what a model spotted in the submission's documents for the playbook's "look for"
 * passages, inside "Written by AI", with the page and the words it rests on. A flag
 * counts from the moment it is recorded and says it is not yet confirmed; a person
 * confirms it, or dismisses it with a reason, and a dismissed one moves nothing. Words
 * the model quoted that are not on their page are "source not found" and count for
 * nothing. Shown in the Triage topic (`triage.tsx`).
 */

import { skipToken, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { partWords, useCheck } from "@/lib/ai-check";
import { useTopicLink } from "@/lib/url-state";

import { DocumentView } from "@/components/DocumentView";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Tag, Working } from "@/components/ui/marks";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import { Unsaved, WhatChanged } from "@/components/what-changed";
import { fromScoring, useChange } from "@/lib/use-change";
import { api, type AiCheck, type SpottedFlag, type SpottedFlags as Flags } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import type { PanelProps } from "./shared";

export function openPart(element: HTMLElement | null) {
  const part = element?.closest<HTMLDetailsElement>("details[data-detail]");
  if (part) part.open = true;
}

const key = (id: string) => ["playbook-flags", id];

function changedSinceReading(check?: AiCheck) {
  const part = check?.parts.find(p => p.part === "playbook");
  return part && !part.stands && (part.state === "missing" || (check?.gap && !["incomplete", "not_run"].includes(check.gap)));
}

/** Both closed titles use the same reading, even when the previous score predates it. */
export function useReading(id: string) {
  return useQuery<Flags>({ queryKey: key(id), queryFn: skipToken });
}

export function FlagsHint({ id }: { id: string }) {
  const check = useCheck(id);
  const reading = useReading(id);
  if (!reading.isSuccess) return null;
  const { current_version_number: version, last_reading: last, flags } = reading.data;
  if (version === null) return "no approved playbook yet";
  if (!last) return "documents not checked yet";
  if (last.version_number !== version) return `not checked for playbook v${version} yet`;
  if (changedSinceReading(check.data)) return "not checked since the file changed";
  const spotted = flags.filter((flag) => flag.is_current && flag.counts);
  if (!spotted.length) return check.data?.unchecked === "no_documents" ? "no flag in what outside sources found" : "no flag in the documents";
  const waiting = spotted.filter((flag) => flag.status === "recorded").length;
  if (!waiting) return spotted.length === 1 ? "1 flag, confirmed" : `${spotted.length} flags, all confirmed`;
  if (spotted.length === 1) return "1 flag, not yet confirmed";
  return `${spotted.length} flags, ${waiting} not yet confirmed`;
}

export function SpottedFlags({ submission: s, can, onChanged }: PanelProps) {
  const queryClient = useQueryClient();
  const flags = useQuery({ queryKey: key(s.id), queryFn: () => api.spottedFlags(s.id) });
  const done = (answer: Flags) => {
    queryClient.setQueryData(key(s.id), answer);
    void queryClient.invalidateQueries({ queryKey: ["triage", s.id] });
    onChanged();
  };
  const { data: check } = useCheck(s.id);
  const topic = useTopicLink("agent");
  if (flags.isPending) return <Working>Loading the flags from the playbook…</Working>;
  if (flags.isError) return <Notice kind="failed" ref={openPart}>{flags.error.message}</Notice>;
  const f = flags.data;
  const current = f.flags.filter((x) => x.is_current);
  const earlier = f.flags.filter((x) => !x.is_current);
  const counting = current.filter((x) => x.counts).length;
  const part = check?.parts.find(p => p.part === "playbook");
  const unavailable = part?.state === "unavailable" || part?.state === "empty";
  const last = f.last_reading;
  const stale = last && changedSinceReading(check);
  const outside = check?.unchecked === "no_documents" && !unavailable;
  const runs = check?.running && (stale || part?.state === "waiting" || part?.state === "working");
  let words = last
    ? `Read for the playbook${last.version_number ? ` v${last.version_number}` : ""} ${formatDateTime(last.at)}: ${counting} ${counting === 1 ? "flag with its" : "flags with their"} words on the page, not dismissed.`
    : (outside ? "What outside sources found has" : "The documents have") + " not been checked against the playbook" + (runs ? " yet." : ".");
  let link = false;
  if (f.current_version_number === null) words = "There is no approved playbook yet.";
  else {
    if (stale) words += " That does not cover the file as it is now.";
    if (runs) words += " The AI check is running.";
    else if (!last || stale) {
      if (unavailable && check) words += " " + partWords(check, part);
      else if (s.stage === "triaged") words += " That is part of the AI check, which can run after the review has started.";
      else if (s.stage === "in_review") {
        words += " That is part of the AI check, which is optional and costs money.";
        link = !!check?.ai_on && can("run_agent") && !check.running;
      }
    }
  }
  return (
    <section aria-label="Flags from the playbook" className="space-y-2">
      <p className="text-muted-foreground">{words}</p>
      {link && <Link className="link" {...topic()}>See what it does and costs</Link>}
      {current.length > 0 && (
        <ul className="space-y-3">
          {current.map((flag) => (
            <FlagItem key={flag.id} flag={flag} submissionId={s.id} can={can} onDone={done} />
          ))}
        </ul>
      )}
      {earlier.length > 0 && (
        <details>
          <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
            Read under an earlier playbook version ({earlier.length})
          </summary>
          <ul className="mt-2 space-y-3">
            {earlier.map((flag) => (
              <FlagItem key={flag.id} flag={flag} submissionId={s.id} can={() => false} onDone={done} />
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function where(flag: SpottedFlag): string {
  if (flag.document_filename) {
    return `${flag.page ? `Page ${flag.page} of ` : ""}${flag.document_filename}`;
  }
  return flag.outside_finding_synthetic
    ? "An outside finding (synthetic)"
    : "An outside finding";
}

function FlagItem({
  flag,
  submissionId,
  can,
  onDone,
}: {
  flag: SpottedFlag;
  submissionId: string;
  can: (action: string) => boolean;
  onDone: (answer: Flags) => void;
}) {
  const [open, setOpen] = useState(false);
  const [dismissing, setDismissing] = useState(false);
  const [reason, setReason] = useState("");
  const at = "triage/flag/" + flag.id;
  const decide = useChange(submissionId, {
    send: (dismiss: boolean) => dismiss ? api.dismissFlag(submissionId, flag.id, reason.trim()) : api.confirmFlag(submissionId, flag.id),
    read: () => api.spottedFlags(submissionId), entry: /^flag\.decided$/, consequence: () => fromScoring,
    shows: (answer, dismiss) => answer.flags.some((f) => f.id === flag.id && f.status === (dismiss ? "dismissed" : "confirmed")),
    done: (answer) => { setDismissing(false); setReason(""); onDone(answer); },
    saved: (_, dismiss) => ({ at, follows: true, did: [dismiss ? "You dismissed the flag; it no longer counts." : "You confirmed the flag."] }),
  });
  const found = flag.evidence === "verified";
  const busy = decide.isPending;
  const decided = flag.decided_by ? ` by ${flag.decided_by.name}` : "";
  return (
    <li aria-label={`Flag: ${flag.statement}`} className="space-y-2 rounded-lg border p-3 animate-enter">
      <p className="type-value">{flag.colour === "green" ? "Green flag" : "Red flag"}</p>
      <WrittenByAI model={flag.model} writtenAt={flag.spotted_at} labelClassName="text-muted-foreground">
        <p>{flag.statement}</p>
        <p className="text-muted-foreground">
          {where(flag)}: “{flag.quote}”
        </p>
      </WrittenByAI>
      <div className="flex flex-wrap items-center gap-2">
        {!found && <Tag kind="failed">Source not found: it counts for nothing</Tag>}
        {flag.status === "recorded" && flag.counts && (
          <span className="text-muted-foreground">Not yet confirmed</span>
        )}
        {flag.status === "confirmed" && (
          <Tag kind="done">
            Confirmed{decided}
            {flag.decided_at ? `, ${formatDateTime(flag.decided_at)}` : ""}
          </Tag>
        )}
        {flag.status === "dismissed" && (
          <span className="text-muted-foreground">
            Dismissed{decided}: {flag.reason}. It moves nothing.
          </span>
        )}
        {!flag.is_current && <Tag>Playbook v{flag.version_number}</Tag>}
      </div>
      <p className="text-xs text-muted-foreground">
        The playbook, v{flag.version_number}
        {flag.passage.context ? ` · ${flag.passage.context}` : ""}: {flag.passage.text}
        {flag.passage.look_for ? ` Looked for: ${flag.passage.look_for}` : ""}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {flag.document_id && (
          <Button variant="ghost" size="sm" onClick={() => setOpen(!open)}>
            {open ? "Hide the source" : "Open the source"}
          </Button>
        )}
        {can("confirm_flag") && flag.status !== "confirmed" && (
          <Button variant="outline" size="sm" disabled={busy} onClick={() => decide.mutate(false)}>
            Confirm
          </Button>
        )}
        {can("dismiss_flag") && flag.status !== "dismissed" && !dismissing && (
          <Button variant="ghost" size="sm" disabled={busy} onClick={() => setDismissing(true)}>
            Dismiss…
          </Button>
        )}
      </div>
      {dismissing && (
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (reason.trim()) decide.mutate(true);
          }}
        >
          <Input
            aria-label="Why it is dismissed"
            placeholder="Why it is dismissed"
            className="w-80"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
          <Button variant="outline" size="sm" type="submit" disabled={busy || !reason.trim()}>
            Dismiss
          </Button>
          <Button variant="ghost" size="sm" type="button" onClick={() => setDismissing(false)}>
            Cancel
          </Button>
        </form>
      )}
      <Unsaved error={decide.error} />
      <WhatChanged file={submissionId} at={at} />
      {open && flag.document_id && <Source flag={flag} submissionId={submissionId} />}
    </li>
  );
}

function Source({ flag, submissionId }: { flag: SpottedFlag; submissionId: string }) {
  const documents = useQuery({
    queryKey: ["documents", submissionId],
    queryFn: () => api.documents(submissionId),
  });
  const document = documents.data?.find((d) => d.id === flag.document_id);
  if (documents.isError) return <Notice kind="failed" ref={openPart}>{documents.error.message}</Notice>;
  if (!document) return <Working>Loading the document</Working>;
  return (
    <div aria-label="The source" className="min-h-80 overflow-auto rounded-md border">
      <DocumentView document={document} place={{ page: flag.page, quote: flag.quote, cell: null }} />
    </div>
  );
}

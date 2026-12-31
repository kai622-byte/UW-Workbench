import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Upload } from "lucide-react";
import { Fragment, useRef, useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router";

import { ResolveForm } from "@/components/ResolveEmailForm";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Marked, Notice, NoticeList, rowTint, Tag, Working } from "@/components/ui/marks";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useAskAfter } from "@/lib/needs-you";
import { api, type EmailListItem, type MailboxInfo } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatDuration, label, plural } from "@/lib/format";
import { canCorrect } from "@/lib/intake";
import { attentionMark, EMAIL_STATUS_MARK } from "@/lib/status";

/** Broker emails as they arrive: upload one, and resolve the ones that need review. */
/** A reader's configured name in words (the API reports the setting's value). */
const PROVIDER_WORDS: Record<string, string> = {
  builtin: "the workbench's reader",
  "in-house": "the in-house reader",
};

export function IntakePage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [onlyQueue, setOnlyQueue] = useState(false);
  const [resolving, setResolving] = useState<string | null>(null);
  // Arriving from a deleted email's page.
  const arrival = useLocation().state as { deleted: boolean; documents: boolean; changed: { id: string; reference: string }[] } | null;
  const [notice, setNotice] = useState<ReactNode>(arrival?.deleted && <>
    {arrival.documents ? "The email was deleted, with its documents and every value read from it." : "The email was deleted, with every value read from it."}
    {arrival.changed?.map(s => <Fragment key={s.id}>
      {" "}<Link className="text-link underline" to={`/submissions/${s.id}`}>{s.reference}</Link> has changed: its other documents and emails count now.
    </Fragment>)}
  </>);

  const config = useQuery({
    queryKey: ["intake-config"],
    queryFn: api.intakeConfig,
    // The mailbox is checked every couple of minutes; keep "checked … ago" current.
    refetchInterval: 60_000,
  });
  const emails = useQuery({
    queryKey: ["emails", onlyQueue],
    queryFn: () => api.emails(onlyQueue ? ["needs_review", "failed"] : undefined),
    // Reading and extraction carry on after the upload answers; watch them finish.
    refetchInterval: (query) =>
      query.state.data?.items.some((email) => email.status === "received") ? 2000 : false,
  });
  useAskAfter(!!emails.data?.items.some((email) => email.status === "received"));
  const refresh = async () => {
    // The list's first read may still be on its way, asked before this change: invalidating
    // joins a first read rather than asking again, so the change would never be listed.
    // Cancel it first, and the list is read again.
    await queryClient.cancelQueries({ queryKey: ["emails"] });
    void queryClient.invalidateQueries({ queryKey: ["emails"] });
    void queryClient.invalidateQueries({ queryKey: ["submissions"] });
  };
  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      const results = [];
      for (const file of files) results.push(await api.uploadEmail(file));
      return results;
    },
    onSuccess: (results) => {
      const repeats = results.filter((email) => email.duplicate).length;
      setNotice(
        repeats > 0
          ? `${repeats} of ${results.length} had been received before and were not stored again.`
          : null,
      );
      void refresh();
    },
    onSettled: () => {
      if (input.current) input.current.value = "";
    },
  });
  const retry = useMutation({ mutationFn: api.retryEmail, onSuccess: refresh });

  // The API decides who may manage intake; it says so in the user's permissions.
  const canManage = user?.permissions.includes("intake:manage") ?? false;
  const error = upload.error ?? retry.error ?? emails.error;

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="measure">
          <h1 className="type-page-title">Intake</h1>
          <p className="mt-1 text-muted-foreground">
            Broker emails. Attachments are stored unchanged, classified and read; anything
            uncertain is held for review. AI reads each new email, which costs a little each time.
          </p>
        </div>
        {canManage && (
          <div>
            <input
              ref={input}
              type="file"
              accept=".eml,message/rfc822"
              multiple
              className="sr-only"
              aria-label="Email files to upload"
              onChange={(event) => {
                const files = Array.from(event.target.files ?? []);
                if (files.length > 0) upload.mutate(files);
              }}
            />
            <Button onClick={() => input.current?.click()} disabled={upload.isPending}>
              <Upload aria-hidden />
              {upload.isPending ? "Uploading…" : "Upload email (.eml)"}
            </Button>
          </div>
        )}
      </header>

      {config.data && (
        <Card>
          <CardContent className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs">
            {config.data.model === "not_configured" && (
              <Marked kind="held" role="status">
                Automatic reading is unavailable. Uploaded emails stay here for review.
              </Marked>
            )}
            <details>
              <summary className="link w-fit cursor-pointer">How documents are read</summary>
              <div className="mt-2 space-y-1">
                {config.data.slots.map((slot) => (
                  <p key={slot.slot}>
                    <span className="text-muted-foreground">{label(slot.slot)} read by </span>
                    {PROVIDER_WORDS[slot.provider] ?? slot.provider}
                  </p>
                ))}
                <p className="text-muted-foreground">
                  {config.data.model === "not_configured"
                    ? "No language model is configured."
                    : `Model ${config.data.model_name}, route ${config.data.model_route}`}
                  {config.data.model === "replay" && " (recorded responses only)"}
                </p>
              </div>
            </details>
            {config.data.mailbox && <MailboxLine mailbox={config.data.mailbox} />}
          </CardContent>
        </Card>
      )}

      {error && (
        <Notice kind="failed" role="alert">
          {error.message}
        </Notice>
      )}
      {notice && (
        <Notice kind="done" role="status">
          {notice}
        </Notice>
      )}

      <Card>
        <CardHeader>
          <CardTitle>
            {onlyQueue ? "Review needed" : "Received"}
            {emails.data && (
              <span className="ml-2 font-normal text-muted-foreground">
                {plural(emails.data.total, "email")}
              </span>
            )}
          </CardTitle>
          <label className="flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              checked={onlyQueue}
              onChange={(event) => setOnlyQueue(event.target.checked)}
            />
            Only show emails needing review
            {emails.data && emails.data.needs_review > 0 && (
              <Marked kind="waiting" className="text-muted-foreground">
                {emails.data.needs_review}
              </Marked>
            )}
          </label>
        </CardHeader>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Received</TableHead>
              <TableHead>From</TableHead>
              <TableHead>Subject</TableHead>
              <TableHead>Read as</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Submission</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {emails.data?.items.map((email) => (
              <EmailRow
                key={email.id}
                email={email}
                canManage={canManage}
                resolving={resolving === email.id}
                onResolve={() => setResolving(resolving === email.id ? null : email.id)}
                onRetry={() => retry.mutate(email.id)}
                onResolved={() => {
                  setResolving(null);
                  void refresh();
                }}
              />
            ))}
            {emails.data?.items.length === 0 && (
              <TableRow className="hover:bg-transparent">
                <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
                  {onlyQueue ? "No emails need review." : "No emails have been received."}
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Card>
    </div>
  );
}

function EmailRow(props: {
  email: EmailListItem;
  canManage: boolean;
  resolving: boolean;
  onResolve: () => void;
  onRetry: () => void;
  onResolved: () => void;
}) {
  const { email, canManage } = props;
  const correctable = canCorrect(email);
  return (
    <>
      {/* An email that failed is itself the exception: its row carries the fail tint. */}
      <TableRow className={rowTint(email.status === "failed" ? "failed" : null)}>
        <TableCell className="whitespace-nowrap tabular-nums">
          {formatDateTime(email.received_at)}
        </TableCell>
        <TableCell>
          {email.sender_name ?? email.sender}
          <span className="block text-xs text-faint">{email.sender}</span>
          {email.forwarded_by && (
            <span className="block text-xs text-faint">
              forwarded by {email.forwarded_by}
            </span>
          )}
        </TableCell>
        <TableCell className="max-w-md">
          <Link
            to={`/intake/emails/${email.id}`}
            className="link"
          >
            {email.subject || "(no subject)"}
          </Link>
          <span className="block text-xs text-faint">
            {plural(email.attachment_count, "attachment")}
          </span>
        </TableCell>
        <TableCell>{email.kind === "unknown" ? "-" : label(email.kind)}</TableCell>
        <TableCell>
          <span className="inline-flex items-center gap-2">
            <Tag kind={EMAIL_STATUS_MARK[email.status]}>{label(email.status)}</Tag>
            {email.status === "received" && <Working />}
          </span>
        </TableCell>
        <TableCell>
          {email.submissions.length === 0
            ? "-"
            : email.submissions.map((submission) => (
                <Link
                  key={submission.id}
                  to={`/submissions/${submission.id}/review`}
                  className="link block"
                >
                  {submission.insured_name}
                  <span className="block text-xs text-faint">
                    {submission.reference} · {submission.stage_label}
                    {submission.role === "follow_up" && " · follow-up"}
                  </span>
                </Link>
              ))}
        </TableCell>
        <TableCell className="text-right whitespace-nowrap">
          {canManage && email.can_retry && (
            <Button size="sm" variant="ghost" onClick={props.onRetry}>
              <RefreshCw aria-hidden />
              Try again
            </Button>
          )}
          {canManage && correctable && (
            <Button size="sm" variant="outline" onClick={props.onResolve}>
              {email.status === "unrelated" ? "Treat as a submission" : "Resolve"}
            </Button>
          )}
        </TableCell>
      </TableRow>
      {email.attention.length > 0 && (
        <TableRow className="hover:bg-transparent">
          <TableCell />
          <TableCell colSpan={6} className="pt-0 text-xs text-muted-foreground">
            <NoticeList
              aria-label={`Why ${email.subject} needs review`}
              className="space-y-0.5"
              items={email.attention.map((item) => ({
                kind: attentionMark(item),
                text: item.message,
              }))}
            />
          </TableCell>
        </TableRow>
      )}
      {props.resolving && (
        <TableRow className="hover:bg-transparent">
          <TableCell />
          <TableCell colSpan={6}>
            <ResolveForm emailId={email.id} onDone={props.onResolved} />
          </TableCell>
        </TableRow>
      )}
    </>
  );
}

function MailboxLine({ mailbox }: { mailbox: MailboxInfo }) {
  if (mailbox.error) {
    return (
      <Marked kind="failed" aria-label="Mailbox">
        Checking {mailbox.address} failed{" "}
        {mailbox.checked_at && `${formatDuration(mailbox.checked_at)} ago`}: {mailbox.error}
      </Marked>
    );
  }
  return (
    <Marked
      kind={mailbox.checked_at ? null : "held"}
      aria-label="Mailbox"
      className="text-muted-foreground"
    >
      Watching <span className="text-foreground">{mailbox.address}</span>
      {mailbox.checked_at
        ? ` · checked ${formatDuration(mailbox.checked_at)} ago`
        : " · not checked yet"}
      {mailbox.last_taken_at &&
        ` · last email taken in ${formatDuration(mailbox.last_taken_at)} ago`}
    </Marked>
  );
}

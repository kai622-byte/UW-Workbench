import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useState, type FormEvent } from "react";
import { ArrowLeft, Download, Eye, Trash2 } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";

import { ResolveForm } from "@/components/ResolveEmailForm";
import { AttachmentPreview } from "@/components/review/AttachmentPreview";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Marked,
  Notice,
  NoticeList,
  Tag,
  Working,
  type MarkKind,
} from "@/components/ui/marks";
import { useAskAfter } from "@/lib/needs-you";
import { CONFIDENCE_HELP, lowNote, percent } from "@/lib/confidence";
import { canPreview, downloadDocument } from "@/lib/documents";
import { api, type DocumentInfo, type EmailDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { canCorrect } from "@/lib/intake";
import { attentionMark, EMAIL_STATUS_MARK, findingMark, runMark } from "@/lib/status";
import {
  formatBytes,
  formatDateTime,
  formatDuration,
  label,
  readingIssueWords,
  together,
} from "@/lib/format";

/** One broker email: what it was read as, its attachments and how far each has got. */
export function EmailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  // The API decides who may manage intake; it says so in the user's permissions.
  const canManage = user?.permissions.includes("intake:manage") ?? false;
  const email = useQuery({
    queryKey: ["email", id],
    queryFn: () => api.email(id),
    // Reading carries on in the background; follow it until it settles.
    refetchInterval: (query) =>
      query.state.data?.status === "received" ? 3000 : false,
  });
  useAskAfter(email.data?.status === "received");

  if (email.isPending) {
    return (
      <p className="text-muted-foreground">
        <Working>Loading…</Working>
      </p>
    );
  }
  if (email.isError) {
    return (
      <Notice kind="failed" role="alert">
        {email.error.message}
      </Notice>
    );
  }
  const e = email.data;
  return (
    <div className="space-y-4">
      <Link
        to="/intake"
        className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-3.5" aria-hidden />
        Intake
      </Link>

      <header>
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="type-page-title">
            {e.subject || "(no subject)"}
          </h1>
          <Tag kind={EMAIL_STATUS_MARK[e.status]}>{label(e.status)}</Tag>
        </div>
        <p className="mt-1 text-muted-foreground">
          From {e.sender_name ? `${e.sender_name} <${e.sender}>` : e.sender} ·{" "}
          {formatDateTime(e.received_at)}
          {e.forwarded_by && <> · forwarded by {e.forwarded_by}</>}
          {e.uploaded_by && <> · uploaded by {e.uploaded_by}</>}
          {e.kind !== "unknown" && (
            <> · read as {label(e.kind).toLowerCase()}</>
          )}
        </p>
      </header>

      {e.reading?.reason && (
        <p className="text-muted-foreground animate-enter">
          {e.reading.by === "user"
            ? e.reading.reason
            : e.reading.by === "header"
              ? `Placed without reading: ${e.reading.reason.toLowerCase()}.`
              : `The model's reading${
                  typeof e.reading.confidence === "number"
                    ? ` (${Math.round(e.reading.confidence * 100)}% sure)`
                    : ""
                }: ${e.reading.reason}`}
        </p>
      )}
      {canManage && canCorrect(e) && (
        <Card>
          <CardHeader>
            <CardTitle>
              {e.status === "unrelated"
                ? "Treat this email as a submission"
                : "Decide what this email is"}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {e.status === "unrelated" && (
              <p className="measure text-muted-foreground">
                Read as not a submission. If it is one, for example a
                colleague's referral with the broker's email attached, say so
                here and it is worked as a submission.
              </p>
            )}
            <ResolveForm
              key={e.status}
              emailId={e.id}
              onDone={() => {
                void queryClient.invalidateQueries({ queryKey: ["email", id] });
                void queryClient.invalidateQueries({ queryKey: ["emails"] });
              }}
            />
          </CardContent>
        </Card>
      )}
      {e.status === "received" && (
        <p role="status" className="flex items-start gap-2 text-muted-foreground">
          <Working className="mt-[0.45em]" />
          <span>
            Being worked: reading the email, classifying the attachments and
            reading each one. Emails are worked one at a time, so this one may
            be waiting for others to finish. This page updates by itself.
          </span>
        </p>
      )}
      {e.attention.length > 0 && (
        <NoticeList
          aria-label="Why this email needs review"
          items={e.attention.map((item) => ({
            kind: attentionMark(item),
            text: item.message,
          }))}
        />
      )}

      <Card>
        <CardHeader>
          <CardTitle>Submissions</CardTitle>
        </CardHeader>
        <CardContent>
          {e.submissions.length === 0 ? (
            <p className="text-muted-foreground">
              {e.status === "received"
                ? "None yet: a submission is opened once the email has been read."
                : e.status === "unrelated"
                  ? "None: this email is not a submission."
                  : "None. The reasons above say what is needed."}
            </p>
          ) : (
            <ul className="space-y-2">
              {e.submissions.map((s) => (
                <li key={s.id}>
                  <Link
                    to={`/submissions/${s.id}/review`}
                    className="link"
                  >
                    {s.insured_name}: review documents and extracted values
                  </Link>
                  <span className="block text-xs text-faint">
                    {s.reference} · {s.stage_label}
                    {s.role === "follow_up" && " · this email followed it up"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Attachments</CardTitle>
          <span className="text-xs text-muted-foreground">
            {e.documents.length} stored unchanged
          </span>
        </CardHeader>
        <CardContent>
          {e.documents.length === 0 ? (
            <p className="text-muted-foreground">
              This email has no attachments.
            </p>
          ) : (
            <ul className="divide-y">
              {e.documents.map((document) => (
                <Attachment key={document.id} document={document} />
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <DeleteEmail email={e} />

      <Card>
        <CardHeader>
          <CardTitle>Message</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="whitespace-pre-wrap">{e.body || "(no text)"}</p>
        </CardContent>
      </Card>
    </div>
  );
}

function Attachment({ document }: { document: DocumentInfo }) {
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const run = document.latest_run;
  const problems =
    run?.findings.filter((finding) => finding.severity === "error") ?? [];
  let progress: string;
  let mark: MarkKind | null = null;
  if (document.type === "unknown") progress = "Not classified yet";
  else if (!run) {
    progress =
      document.type === "other"
        ? "Kept; no values are read from documents of this type"
        : "Waiting to be read";
  } else if (run.status === "succeeded") {
    progress = `${run.value_count} values read by ${run.provider} ${run.provider_version ?? ""}, ${formatDuration(run.started_at, new Date(run.finished_at))}`;
    if (run.confidence !== null) {
      progress += ` · ${percent(run.confidence)} confidence, ${lowNote(run.low_confidence_count)}`;
    }
  } else {
    progress = readingIssueWords(run);
    mark = runMark(run);
  }
  return (
    <li className="py-2">
      <div className="flex flex-wrap items-center gap-2">
        <Tag>{label(document.type)}</Tag>
        {canPreview(document) ? (
          <button
            type="button"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
            className="link min-w-0 break-all text-left"
          >
            {document.filename}
          </button>
        ) : (
          <span className="min-w-0 break-all">{document.filename}</span>
        )}
        <span className="text-xs text-faint">
          {formatBytes(document.size_bytes)}
        </span>
        <span className="ml-auto flex gap-1">
          {canPreview(document) && (
            <Button size="sm" variant="ghost" onClick={() => setOpen(!open)}>
              <Eye aria-hidden />
              {open ? "Hide preview" : "Preview"}
            </Button>
          )}
          <Button
            size="sm"
            variant="ghost"
            disabled={saving}
            aria-label={`Download ${document.filename}`}
            onClick={() => {
              setSaving(true);
              setFailed(null);
              downloadDocument(document)
                .catch((error: unknown) =>
                  setFailed(
                    error instanceof Error ? error.message : String(error),
                  ),
                )
                .finally(() => setSaving(false));
            }}
          >
            <Download aria-hidden />
            Download
          </Button>
        </span>
      </div>
      {failed && (
        <Notice kind="failed" plain role="alert" className="mt-1">
          {failed}
        </Notice>
      )}
      <p
        className="mt-1 text-muted-foreground"
        title={run?.confidence != null ? CONFIDENCE_HELP : undefined}
      >
        <Marked kind={mark}>{progress}</Marked>
      </p>
      {problems.length > 0 && (
        <NoticeList
          plain
          className="mt-1 space-y-0.5 text-xs"
          items={problems.map((finding) => ({
            kind: findingMark(finding),
            text: finding.message,
          }))}
        />
      )}
      {open && (
        <div
          aria-label={`Preview of ${document.filename}`}
          role="region"
          className="mt-2 max-h-[75vh] animate-enter overflow-auto rounded-md border bg-muted"
        >
          <AttachmentPreview document={document} />
        </div>
      )}
    </li>
  );
}

function DeleteEmail({ email: { id: emailId, deletion, submissions } }: { email: EmailDetail }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [refused, setRefused] = useState(false);
  const [reason, setReason] = useState("");
  const kept = deletion.submissions_changed;
  const untouched = submissions.filter(s => s.role === "follow_up" && !kept.some(k => k.id === s.id));
  const again = kept.some(s => s.score === "again");
  const decided = kept.some(s => s.score === "stays");
  const remove = useMutation({
    mutationFn: () => api.deleteEmail(emailId, reason.trim()),
    onSuccess: (result) => {
      queryClient.removeQueries({ queryKey: ["email", emailId] });
      const gone = new Set(deletion.submissions_deleted.map(s => s.id));
      const files = new Set([...kept, ...untouched].map(s => s.id));
      queryClient.removeQueries({ predicate: ({ queryKey: [key, id] }) =>
        typeof id === "string" && (gone.has(id) || (key === "submission" && files.has(id))) });
      void queryClient.invalidateQueries({ predicate: ({ queryKey: [key, id] }) =>
        (typeof id === "string" && files.has(id)) ||
        ["emails", "submissions", "clearance", "brief", "follow-ups"].includes(String(key)) });
      const documents = result.documents_deleted > 0;
      const changed = kept.filter(s => documents && result.submissions_changed.includes(s.reference))
        .map(({ id, reference }) => ({ id, reference }));
      navigate("/intake", { state: { deleted: true, documents, changed } });
    },
  });
  if (!open) {
    return (
      <div>
        <Button
          variant="outline"
          onClick={() => (deletion.allowed ? setOpen(true) : setRefused(true))}
        >
          <Trash2 aria-hidden />
          Delete this email
        </Button>
        {refused && (
          <Notice kind="failed" role="alert" className="mt-2">
            You can't delete this email. {deletion.reason}.
          </Notice>
        )}
      </div>
    );
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (reason.trim().length >= 3) remove.mutate();
  }
  return (
    <Card className="animate-enter">
      <CardHeader>
        <CardTitle>Delete this email?</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} aria-label="Delete email" className="space-y-3">
          <p>This removes, for good:</p>
          <ul className="list-disc space-y-1 pl-5">
            <li>
              the email{deletion.documents > 0 && ` and its ${deletion.documents} stored document${deletion.documents === 1 ? "" : "s"}`};
            </li>
            {deletion.submissions_deleted.map((s) => (
              <li key={s.id}>
                submission {s.reference} ({s.insured_name}), with every value
                read for it;
              </li>
            ))}
            {kept.map(s => (
              <Fragment key={s.id}>
                <li>
                  from submission {s.reference} ({s.insured_name}): the documents this email added and every value read from them
                  {s.reviewed > 0 && `, also ${s.reviewed} that a person confirmed or corrected`};
                </li>
                {s.written.length > 0 && (
                  <li>
                    that submission's {together(s.written)}, because {s.written.length === 1 && ["summary", "AI check"].includes(s.written[0]!) ? "it" : "they"} may quote the documents
                    {s.written.includes("AI check") && ". A new AI check costs money"};
                  </li>
                )}
              </Fragment>
            ))}
            {deletion.other_emails > 0 && (
              <li>
                the documents {deletion.other_emails} other email
                {deletion.other_emails === 1 ? "" : "s"} added to that
                submission;
              </li>
            )}
            <li>
              {kept.length
                ? "most of what the activity history says about them. What stays: who did what and when, some lines about flags and insureds, and this deletion with your reason."
                : `what the activity history says about ${deletion.documents || deletion.submissions_deleted.length ? "them" : "it"}. The history keeps who did what and when, and records this deletion with your reason.`}
            </li>
          </ul>
          {untouched.map(s => <p key={s.id}>{s.reference} ({s.insured_name}) stays as it is.</p>)}
          {kept.length > 0 && (
            <p className="measure">
              {kept.map(s => s.name_after && `${s.reference} is then called ${s.name_after === "Unknown insured" ? '"Unknown insured", because nothing else names it' : s.name_after}${s.name_after.endsWith(".") ? "" : "."} `)}
              What a person typed stays, except on a building, a vehicle or another entry that only this email listed. The other documents and emails fill in the rest; what none of them says is unknown.
              {again && decided ? " The score is worked out again, except on a submission that is already decided."
                : again ? " The score is worked out again." : decided && " The stage and the score stay as they were decided."}
            </p>
          )}
          <Input
            aria-label="Reason for deleting"
            placeholder="Why is it being deleted? (required)"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
          <div className="flex gap-2">
            <Button
              type="submit"
              disabled={reason.trim().length < 3 || remove.isPending}
            >
              Delete for good
            </Button>
            <Button
              type="button"
              variant="ghost"
              onClick={() => setOpen(false)}
            >
              Cancel
            </Button>
          </div>
          {remove.error && (
            <Notice kind="failed" role="alert">
              {remove.error.message}
            </Notice>
          )}
        </form>
      </CardContent>
    </Card>
  );
}

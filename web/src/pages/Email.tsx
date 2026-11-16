import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { ArrowLeft, Download, Eye, Trash2, TriangleAlert } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";

import { ResolveForm } from "@/components/ResolveEmailForm";
import { AttachmentPreview } from "@/components/review/AttachmentPreview";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { CONFIDENCE_HELP, lowNote, percent } from "@/lib/confidence";
import { canPreview, downloadDocument } from "@/lib/documents";
import {
  api,
  type DocumentInfo,
  type EmailDeletion,
  type EmailStatus,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { canCorrect } from "@/lib/intake";
import {
  formatBytes,
  formatDateTime,
  formatDuration,
  label,
} from "@/lib/format";

const STATUS_VARIANT: Record<EmailStatus, "outline" | "success" | "warning" | "danger" | "secondary"> = {
  received: "outline",
  processed: "success",
  needs_review: "warning",
  unrelated: "secondary",
  failed: "danger",
}; // prettier-ignore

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

  if (email.isPending) return <p className="text-muted-foreground">Loading…</p>;
  if (email.isError) {
    return (
      <p role="alert" className="text-destructive">
        {email.error.message}
      </p>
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
          <h1 className="text-xl font-semibold tracking-tight">
            {e.subject || "(no subject)"}
          </h1>
          <Badge variant={STATUS_VARIANT[e.status]}>{label(e.status)}</Badge>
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
        <p className="text-muted-foreground">
          {e.reading.by === "user"
            ? e.reading.reason
            : e.reading.by === "header"
              ? `Placed without reading: ${e.reading.reason.toLowerCase()}.`
              : `Claude's reading${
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
                ? "Is this a submission after all?"
                : "Decide what this email is"}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ResolveForm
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
        <p role="status" className="text-muted-foreground">
          Being worked: reading the email, classifying the attachments and
          reading each one. Emails are worked one at a time, so this one may be
          waiting for others to finish. This page updates by itself.
        </p>
      )}
      {e.attention.length > 0 && (
        <ul
          aria-label="Why it needs a person"
          className="space-y-1 text-warning"
        >
          {e.attention.map((item, index) => (
            <li key={index}>
              <TriangleAlert className="mr-1 inline size-4" aria-hidden />
              {item.message}
            </li>
          ))}
        </ul>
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
                    className="font-medium text-primary underline-offset-4 hover:underline"
                  >
                    {s.insured_name}: review documents and extracted values
                  </Link>
                  <span className="block text-xs text-muted-foreground">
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

      <DeleteEmail emailId={e.id} deletion={e.deletion} />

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
    progress = `Not read by ${run.provider}: ${run.error ?? run.status}`;
  }
  return (
    <li className="py-2">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="outline">{label(document.type)}</Badge>
        {canPreview(document) ? (
          <button
            type="button"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
            className="font-medium text-primary underline-offset-4 hover:underline"
          >
            {document.filename}
          </button>
        ) : (
          <span className="font-medium">{document.filename}</span>
        )}
        <span className="text-xs text-muted-foreground">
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
        <p role="alert" className="mt-1 text-destructive">
          {failed}
        </p>
      )}
      <p
        className={
          run && run.status !== "succeeded"
            ? "mt-1 text-destructive"
            : "mt-1 text-muted-foreground"
        }
        title={run?.confidence != null ? CONFIDENCE_HELP : undefined}
      >
        {progress}
      </p>
      {problems.length > 0 && (
        <ul className="mt-1 space-y-0.5 text-xs text-destructive">
          {problems.map((finding, index) => (
            <li key={index}>{finding.message}</li>
          ))}
        </ul>
      )}
      {open && (
        <div
          aria-label={`Preview of ${document.filename}`}
          role="region"
          className="mt-2 max-h-[75vh] overflow-auto rounded-md border bg-muted/40"
        >
          <AttachmentPreview document={document} />
        </div>
      )}
    </li>
  );
}

function DeleteEmail({
  emailId,
  deletion,
}: {
  emailId: string;
  deletion: EmailDeletion;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [refused, setRefused] = useState(false);
  const [reason, setReason] = useState("");
  const remove = useMutation({
    mutationFn: () => api.deleteEmail(emailId, reason.trim()),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: ["email", emailId] });
      void queryClient.invalidateQueries({ queryKey: ["emails"] });
      void queryClient.invalidateQueries({ queryKey: ["submissions"] });
      void queryClient.invalidateQueries({ queryKey: ["submission"] });
      navigate("/intake", { state: { deleted: true } });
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
          <p role="alert" className="mt-2 text-destructive">
            You can't delete this email. {deletion.reason}.
          </p>
        )}
      </div>
    );
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (reason.trim().length >= 3) remove.mutate();
  }
  return (
    <Card className="border-destructive/40">
      <CardHeader>
        <CardTitle>Delete this email?</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} aria-label="Delete email" className="space-y-3">
          <p>This removes, for good:</p>
          <ul className="list-disc space-y-1 pl-5">
            <li>
              the email and its {deletion.documents} stored document
              {deletion.documents === 1 ? "" : "s"};
            </li>
            {deletion.submissions_deleted.map((s) => (
              <li key={s.id}>
                submission {s.reference} ({s.insured_name}), with every value
                read for it;
              </li>
            ))}
            {deletion.submissions_changed.map((s) => (
              <li key={s.id}>
                from submission {s.reference} ({s.insured_name}): the documents
                this email added and the values read from them;
              </li>
            ))}
            {deletion.other_emails > 0 && (
              <li>
                the documents {deletion.other_emails} other email
                {deletion.other_emails === 1 ? "" : "s"} added to that
                submission;
              </li>
            )}
            <li>
              what the activity history says about them. The history keeps who
              did what and when, and records this deletion with your reason.
            </li>
          </ul>
          <Input
            aria-label="Reason for deleting"
            placeholder="Why is it being deleted? (required)"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
          <div className="flex gap-2">
            <Button
              type="submit"
              className="bg-destructive text-white hover:bg-destructive/90"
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
            <p role="alert" className="text-destructive">
              {remove.error.message}
            </p>
          )}
        </form>
      </CardContent>
    </Card>
  );
}

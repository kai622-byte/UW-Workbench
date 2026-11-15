import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, TriangleAlert, Upload } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, type EmailListItem, type EmailStatus, type ResolveEmail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, label } from "@/lib/format";

const STATUS_VARIANT: Record<EmailStatus, "outline" | "success" | "warning" | "danger" | "secondary"> = {
  received: "outline",
  processed: "success",
  needs_review: "warning",
  unrelated: "secondary",
  failed: "danger",
}; // prettier-ignore

/** Broker emails as they arrive: upload one, and resolve the ones that need a person. */
export function IntakePage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [onlyQueue, setOnlyQueue] = useState(false);
  const [resolving, setResolving] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const config = useQuery({ queryKey: ["intake-config"], queryFn: api.intakeConfig });
  const emails = useQuery({
    queryKey: ["emails", onlyQueue],
    queryFn: () => api.emails(onlyQueue ? ["needs_review", "failed"] : undefined),
    // Reading and extraction carry on after the upload answers; watch them finish.
    refetchInterval: (query) =>
      query.state.data?.items.some((email) => email.status === "received") ? 2000 : false,
  });
  const refresh = () => {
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
      refresh();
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
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Intake</h1>
          <p className="mt-1 text-muted-foreground">
            Broker emails. Attachments are stored unchanged, classified and read; anything
            uncertain waits here for a person.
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
            {config.data.slots.map((slot) => (
              <span key={slot.slot}>
                <span className="text-muted-foreground">{label(slot.slot)} read by </span>
                <span className="font-medium">{slot.provider}</span>
              </span>
            ))}
            {config.data.model === "not_configured" ? (
              <span role="status" className="flex items-center gap-1.5 text-warning">
                <TriangleAlert className="size-3.5" aria-hidden />
                No language model is configured. Emails are stored, then wait here until
                ANTHROPIC_API_KEY is set.
              </span>
            ) : (
              <span className="text-muted-foreground">
                Model {config.data.model_name}
                {config.data.model === "replay" && " (recorded responses only)"}
              </span>
            )}
          </CardContent>
        </Card>
      )}

      {error && (
        <p role="alert" className="text-destructive">
          {error.message}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}

      <Card>
        <CardHeader>
          <CardTitle>
            {onlyQueue ? "Waiting for a person" : "Received"}
            {emails.data && (
              <span className="ml-2 font-normal text-muted-foreground">
                {emails.data.total} email{emails.data.total === 1 ? "" : "s"}
              </span>
            )}
          </CardTitle>
          <label className="flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              checked={onlyQueue}
              onChange={(event) => setOnlyQueue(event.target.checked)}
            />
            Only those that need a person
            {emails.data && emails.data.needs_review > 0 && (
              <Badge variant="warning">{emails.data.needs_review}</Badge>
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
                  refresh();
                }}
              />
            ))}
            {emails.data?.items.length === 0 && (
              <TableRow className="hover:bg-transparent">
                <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
                  {onlyQueue ? "Nothing is waiting for a person." : "No emails have been received."}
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
  const waiting = email.status === "needs_review" || email.status === "failed";
  // An email already tied to a submission is past the point of deciding what it is.
  const undecided = waiting && email.submissions.length === 0;
  return (
    <>
      <TableRow>
        <TableCell className="whitespace-nowrap tabular-nums">
          {formatDateTime(email.received_at)}
        </TableCell>
        <TableCell>
          {email.sender_name ?? email.sender}
          <span className="block text-xs text-muted-foreground">{email.sender}</span>
        </TableCell>
        <TableCell className="max-w-md">
          <Link
            to={`/intake/emails/${email.id}`}
            className="font-medium text-primary underline-offset-4 hover:underline"
          >
            {email.subject || "(no subject)"}
          </Link>
          <span className="block text-xs text-muted-foreground">
            {email.attachment_count} attachment{email.attachment_count === 1 ? "" : "s"}
          </span>
        </TableCell>
        <TableCell>{email.kind === "unknown" ? "-" : label(email.kind)}</TableCell>
        <TableCell>
          <Badge variant={STATUS_VARIANT[email.status]}>{label(email.status)}</Badge>
        </TableCell>
        <TableCell>
          {email.submissions.length === 0
            ? "-"
            : email.submissions.map((submission) => (
                <Link
                  key={submission.id}
                  to={`/submissions/${submission.id}/review`}
                  className="block text-primary underline-offset-4 hover:underline"
                >
                  {submission.insured_name}
                  <span className="block text-xs text-muted-foreground">
                    {submission.reference} · {submission.stage_label}
                    {submission.role === "follow_up" && " · follow-up"}
                  </span>
                </Link>
              ))}
        </TableCell>
        <TableCell className="text-right whitespace-nowrap">
          {canManage && waiting && (
            <>
              <Button size="sm" variant="ghost" onClick={props.onRetry}>
                <RefreshCw aria-hidden />
                Try again
              </Button>
              {undecided && (
                <Button size="sm" variant="outline" onClick={props.onResolve}>
                  Resolve
                </Button>
              )}
            </>
          )}
        </TableCell>
      </TableRow>
      {email.attention.length > 0 && (
        <TableRow className="hover:bg-transparent">
          <TableCell />
          <TableCell colSpan={6} className="pt-0 text-xs text-warning">
            <ul aria-label={`Why ${email.subject} needs a person`} className="space-y-0.5">
              {email.attention.map((item, index) => (
                <li key={index}>
                  <TriangleAlert className="mr-1 inline size-3.5" aria-hidden />
                  {item.message}
                </li>
              ))}
            </ul>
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

function ResolveForm({ emailId, onDone }: { emailId: string; onDone: () => void }) {
  const [kind, setKind] = useState<ResolveEmail["kind"]>("new_submission");
  const [brokerId, setBrokerId] = useState("");
  const [insuredName, setInsuredName] = useState("");
  const [submissionId, setSubmissionId] = useState("");
  const detail = useQuery({ queryKey: ["email", emailId], queryFn: () => api.email(emailId) });
  const filters = useQuery({ queryKey: ["queue-filters"], queryFn: api.queueFilters });
  const open = useQuery({
    queryKey: ["submissions", "open-for-follow-up"],
    queryFn: () => api.submissions({ sort: "reference", order: "desc", page_size: 200 }),
    enabled: kind === "follow_up",
  });
  const resolve = useMutation({
    mutationFn: () =>
      api.resolveEmail(emailId, {
        kind,
        broker_id: kind === "new_submission" && brokerId ? brokerId : undefined,
        insured_name: kind === "new_submission" && insuredName.trim() ? insuredName.trim() : undefined,
        submission_id: kind === "follow_up" ? submissionId : undefined,
      }),
    onSuccess: onDone,
  });
  const suggested = detail.data?.reading?.submissions?.[0]?.insured_name ?? "";
  function submit(event: FormEvent) {
    event.preventDefault();
    resolve.mutate();
  }
  return (
    <form onSubmit={submit} aria-label="Resolve email" className="space-y-2 py-2">
      {detail.data?.reading?.reason && (
        <p className="text-xs text-muted-foreground">
          The reading suggested: {detail.data.reading.reason}
        </p>
      )}
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-xs">
          <span className="mb-1 block text-muted-foreground">This email is</span>
          <NativeSelect
            value={kind}
            onChange={(event) => setKind(event.target.value as ResolveEmail["kind"])}
          >
            <option value="new_submission">A new submission</option>
            <option value="follow_up">A follow-up to a submission</option>
            <option value="unrelated">Not a submission</option>
          </NativeSelect>
        </label>
        {kind === "new_submission" && (
          <>
            <label className="text-xs">
              <span className="mb-1 block text-muted-foreground">Broker</span>
              <NativeSelect value={brokerId} onChange={(event) => setBrokerId(event.target.value)}>
                <option value="">Matched from the sender</option>
                {filters.data?.brokers.map((broker) => (
                  <option key={broker.id} value={broker.id}>
                    {broker.name}
                  </option>
                ))}
              </NativeSelect>
            </label>
            <label className="text-xs">
              <span className="mb-1 block text-muted-foreground">Insured</span>
              <Input
                className="w-72"
                placeholder={suggested || "Legal name of the insured"}
                value={insuredName}
                onChange={(event) => setInsuredName(event.target.value)}
              />
            </label>
          </>
        )}
        {kind === "follow_up" && (
          <label className="text-xs">
            <span className="mb-1 block text-muted-foreground">Submission</span>
            <NativeSelect
              className="w-96"
              value={submissionId}
              onChange={(event) => setSubmissionId(event.target.value)}
            >
              <option value="">Choose a submission</option>
              {open.data?.items.map((submission) => (
                <option key={submission.id} value={submission.id}>
                  {submission.reference} · {submission.insured.legal_name}
                </option>
              ))}
            </NativeSelect>
          </label>
        )}
        <Button
          type="submit"
          disabled={resolve.isPending || (kind === "follow_up" && !submissionId)}
        >
          Save decision
        </Button>
      </div>
      {resolve.error && (
        <p role="alert" className="text-destructive">
          {resolve.error.message}
        </p>
      )}
    </form>
  );
}

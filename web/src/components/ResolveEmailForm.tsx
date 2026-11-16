import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type ResolveEmail } from "@/lib/api";

/** A person says what an email is, when the pipeline could not, or read it wrongly. */
export function ResolveForm({ emailId, onDone }: { emailId: string; onDone: () => void }) {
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
    <form onSubmit={submit} aria-label="Resolve email" className="animate-enter space-y-2 py-2">
      {detail.data?.reading?.reason && (
        <p className="text-xs text-muted-foreground">
          The reading suggested: {detail.data.reading.reason}
        </p>
      )}
      <div className="flex flex-wrap items-end gap-2">
        <label className="w-full text-xs sm:w-auto">
          <span className="mb-1 block text-faint">This email is</span>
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
            <label className="w-full text-xs sm:w-auto">
              <span className="mb-1 block text-faint">Broker</span>
              <NativeSelect value={brokerId} onChange={(event) => setBrokerId(event.target.value)}>
                <option value="">Matched from the sender</option>
                {filters.data?.brokers.map((broker) => (
                  <option key={broker.id} value={broker.id}>
                    {broker.name}
                  </option>
                ))}
              </NativeSelect>
            </label>
            <label className="w-full text-xs sm:w-auto">
              <span className="mb-1 block text-faint">Insured</span>
              <Input
                className="w-full sm:w-72"
                placeholder={suggested || "Legal name of the insured"}
                value={insuredName}
                onChange={(event) => setInsuredName(event.target.value)}
              />
            </label>
          </>
        )}
        {kind === "follow_up" && (
          <label className="w-full text-xs sm:w-auto">
            <span className="mb-1 block text-faint">Submission</span>
            <NativeSelect
              className="w-full sm:w-96"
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
        <Notice kind="failed" role="alert">
          {resolve.error.message}
        </Notice>
      )}
    </form>
  );
}

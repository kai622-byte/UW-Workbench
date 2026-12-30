import { useMutation, useQuery } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";

import { AddBrokerForm } from "@/components/AddBrokerForm";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type ResolveEmail } from "@/lib/api";

/** A person says what an email is, when the pipeline could not, or read it wrongly. */
export function ResolveForm({ emailId, onDone }: { emailId: string; onDone: () => void }) {
  const [kind, setKind] = useState<ResolveEmail["kind"]>("new_submission");
  // Null until the person chooses: the broker the attached emails suggest stands until then.
  const [brokerChoice, setBrokerChoice] = useState<string | null>(null);
  const [insuredName, setInsuredName] = useState("");
  const [submissionId, setSubmissionId] = useState("");
  const [adding, setAdding] = useState(false);
  const [added, setAdded] = useState<string | null>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const detail = useQuery({ queryKey: ["email", emailId], queryFn: () => api.email(emailId) });
  const brokers = useQuery({ queryKey: ["intake-brokers"], queryFn: api.intakeBrokers });
  const open = useQuery({
    queryKey: ["submissions", "open-for-follow-up"],
    queryFn: () => api.submissions({ sort: "reference", order: "desc", page_size: 200 }),
    enabled: kind === "follow_up",
  });
  const email = detail.data;
  const matched = email?.sender_broker ?? null;
  const suggestion = matched ? null : (email?.suggested_broker ?? null);
  const brokerId = brokerChoice ?? suggestion?.id ?? "";
  const suggestedFrom = suggestion
    ? email?.attached_emails.find((attached) => attached.broker?.id === suggestion.id)?.sender
    : undefined;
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
  const entries = email?.reading?.submissions ?? [];
  const suggested = entries[0]?.insured_name ?? "";
  const brokerMissing = kind === "new_submission" && !matched && !brokerId;
  function submit(event: FormEvent) {
    event.preventDefault();
    resolve.mutate();
  }
  return (
    <div className="animate-enter space-y-2 py-2">
      <form onSubmit={submit} aria-label="Resolve email" className="space-y-2">
        {email?.reading?.reason && email.reading.by !== "user" && (
          <p className="text-xs text-muted-foreground">
            The reading suggested: {email.reading.reason}
          </p>
        )}
        {kind === "new_submission" && entries.length > 1 && (
          <p className="text-xs text-muted-foreground">
            This opens {entries.length} submissions, one for each insured the email names:{" "}
            {entries.map((entry) => entry.insured_name?.trim() || "Unknown insured").join("; ")}. A name you type replaces the first, unless an application gives another.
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
                <NativeSelect value={brokerId} onChange={(event) => setBrokerChoice(event.target.value)}>
                  <option value="">
                    {matched ? `Matched from the sender: ${matched.name}` : "Choose the broker"}
                  </option>
                  {brokers.data?.map((broker) => (
                    <option key={broker.id} value={broker.id}>
                      {broker.name}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <Button
                ref={addButton}
                type="button"
                variant="ghost"
                aria-expanded={adding}
                disabled={!email}
                onClick={() => {
                  setAdded(null);
                  setAdding(!adding);
                }}
              >
                Add a broker
              </Button>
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
            disabled={
              resolve.isPending ||
              (kind === "follow_up" && !submissionId) ||
              (kind === "new_submission" && (!email || brokerMissing))
            }
          >
            Save decision
          </Button>
        </div>
        {kind === "new_submission" && email && !matched && (
          <p className="text-xs text-muted-foreground">
            {suggestion && suggestedFrom && brokerId === suggestion.id
              ? `The attached email is from ${suggestedFrom}, which is ${suggestion.name}'s. ${suggestion.name} is chosen; change it if that is wrong.`
              : `${email.sender} is not a known broker contact. Choose the broker, or add it to the list.`}
          </p>
        )}
        {detail.error && (
          <Notice kind="failed" role="alert">
            {detail.error.message}
          </Notice>
        )}
        {kind === "new_submission" && brokers.error && (
          <Notice kind="failed" role="alert">
            {brokers.error.message}
          </Notice>
        )}
        {resolve.error && (
          <Notice kind="failed" role="alert">
            {resolve.error.message}
          </Notice>
        )}
      </form>
      {kind === "new_submission" && adding && (
        <AddBrokerForm
          email={email}
          onCancel={() => {
            setAdding(false);
            addButton.current?.focus();
          }}
          onAdded={(broker) => {
            setBrokerChoice(broker.id);
            setAdding(false);
            setAdded(broker.name);
            addButton.current?.focus();
          }}
        />
      )}
      {added && (
        <Notice kind="done" role="status">
          {added} was added to the list of brokers.
        </Notice>
      )}
    </div>
  );
}

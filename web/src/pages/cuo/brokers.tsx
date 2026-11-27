/**
 * The brokers panel of the configuration view: every broker in the list, and removing one
 * that nothing refers to, with its offices and contacts, for good. Shown only to the roles
 * that may remove a broker; the API says which brokers can go and, for the rest, why not.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { SectionCard } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { api, type BrokerKind, type ListedBroker } from "@/lib/api";
import { formatDate, plural } from "@/lib/format";

const KIND_WORDS: Record<BrokerKind, string> = { retailer: "Retailer", wholesaler: "Wholesaler" };
const BROKERS = ["brokers"];

function Offices({ offices }: { offices: ListedBroker["offices"] }) {
  if (offices.length === 0) return <span className="text-faint">No offices</span>;
  return (
    <>
      {offices.map((office, index) => (
        <span key={office.id}>
          {index > 0 && "; "}
          {office.name} ({office.city ?? <Unknown />}, {office.state ?? <Unknown />})
        </span>
      ))}
    </>
  );
}

function Contacts({ contacts }: { contacts: ListedBroker["contacts"] }) {
  if (contacts.length === 0) return <span className="text-faint">No contacts</span>;
  return <>{contacts.map((contact) => `${contact.name} <${contact.email}>`).join("; ")}</>;
}

function ConfirmRemoval({
  broker,
  onCancel,
  onRemoved,
}: {
  broker: ListedBroker;
  onCancel: () => void;
  onRemoved: (name: string) => void;
}) {
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => field.current?.focus(), []);
  const remove = useMutation({
    mutationFn: () => api.removeBroker(broker.id, reason.trim()),
    onSuccess: async (removed) => {
      // A list whose first read is still on its way would only be joined by invalidating,
      // and would still show the broker: cancel it so it is read again.
      await queryClient.cancelQueries({ queryKey: BROKERS });
      await queryClient.cancelQueries({ queryKey: ["intake-brokers"] });
      void queryClient.invalidateQueries({ queryKey: BROKERS });
      void queryClient.invalidateQueries({ queryKey: ["intake-brokers"] });
      void queryClient.invalidateQueries({ queryKey: ["queue-filters"] });
      onRemoved(removed.name);
    },
  });
  const ready = reason.trim().length >= 3;
  function submit(event: FormEvent) {
    event.preventDefault();
    if (ready && !remove.isPending) remove.mutate();
  }
  return (
    <form
      onSubmit={submit}
      aria-label={`Remove ${broker.name}`}
      className="mt-2 w-full space-y-3 rounded-md border p-3 animate-enter"
    >
      <p className="measure">
        This removes {broker.name}, its {plural(broker.offices.length, "office")} and its{" "}
        {plural(broker.contacts.length, "contact")} from the list of brokers, for good. The activity history
        records the removal with your reason.
      </p>
      <Input
        ref={field}
        aria-label="Reason for removing"
        placeholder="Why is it being removed? (required)"
        maxLength={2000}
        value={reason}
        onChange={(event) => setReason(event.target.value)}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={!ready || remove.isPending}>
          Remove for good
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        {remove.isPending && <Working>Removing</Working>}
      </div>
      {remove.error && (
        <Notice kind="failed" role="alert">
          {remove.error.message}
        </Notice>
      )}
    </form>
  );
}

function BrokerItem({
  broker,
  confirming,
  onOpen,
  onClose,
  onRemoved,
}: {
  broker: ListedBroker;
  confirming: boolean;
  onOpen: () => void;
  onClose: () => void;
  onRemoved: (name: string) => void;
}) {
  const button = useRef<HTMLButtonElement>(null);
  return (
    <li
      aria-label={broker.name}
      className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2 border-b border-subtle py-3 last:border-b-0"
    >
      <div className="min-w-0 space-y-1">
        <p className="type-value">{broker.name}</p>
        <p className="text-body">
          {KIND_WORDS[broker.kind]}, {broker.appointed ? "appointed" : "not appointed"}
        </p>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
          <dt className="type-label">Offices</dt>
          <dd className="text-body">
            <Offices offices={broker.offices} />
          </dd>
          <dt className="type-label">Contacts</dt>
          <dd className="text-body">
            <Contacts contacts={broker.contacts} />
          </dd>
          <dt className="type-label">Email domain</dt>
          <dd className="text-body">{broker.email_domain ?? <Unknown />}</dd>
          <dt className="type-label">Added</dt>
          <dd className="type-meta">{formatDate(broker.added_at)}</dd>
        </dl>
      </div>
      <div className="shrink-0">
        {broker.removable ? (
          <Button
            ref={button}
            variant="outline"
            size="sm"
            aria-expanded={confirming}
            onClick={onOpen}
          >
            <Trash2 aria-hidden />
            Remove
          </Button>
        ) : (
          <p className="measure max-w-sm text-muted-foreground">{broker.refusal}</p>
        )}
      </div>
      {confirming && (
        <ConfirmRemoval
          broker={broker}
          onCancel={() => {
            onClose();
            button.current?.focus();
          }}
          onRemoved={onRemoved}
        />
      )}
    </li>
  );
}

export function BrokersPanel() {
  const brokers = useQuery({ queryKey: BROKERS, queryFn: api.brokers });
  const [confirming, setConfirming] = useState<string | null>(null);
  const [removed, setRemoved] = useState<string | null>(null);
  const done = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (removed) done.current?.focus();
  }, [removed]);

  if (brokers.isPending) return <Loading what="the brokers" />;
  if (brokers.isError) return <Failed what="the brokers" error={brokers.error} />;
  return (
    <div className="space-y-4">
      <SectionCard title="Brokers" meta={plural(brokers.data.length, "broker")}>
        <p className="measure text-muted-foreground">
          Every broker in the list, with its offices and contacts. A broker can be removed only while nothing refers
          to it: no submission, open or closed, and no broker of record letter, follow-up or assignment rule names
          it, its offices or its contacts. Removing it takes its offices and contacts with it, for good.
        </p>
        {removed && (
          <Notice kind="done" role="status" ref={done} tabIndex={-1} className="mt-3">
            {removed} was removed from the list of brokers.
          </Notice>
        )}
        {brokers.data.length === 0 ? (
          <p className="mt-3 text-faint">No brokers in the list.</p>
        ) : (
          <ul className="mt-2" aria-label="Brokers">
            {brokers.data.map((broker) => (
              <BrokerItem
                key={broker.id}
                broker={broker}
                confirming={confirming === broker.id}
                onOpen={() => {
                  setRemoved(null);
                  setConfirming(broker.id);
                }}
                onClose={() => setConfirming(null)}
                onRemoved={(name) => {
                  setConfirming(null);
                  setRemoved(name);
                }}
              />
            ))}
          </ul>
        )}
      </SectionCard>
    </div>
  );
}

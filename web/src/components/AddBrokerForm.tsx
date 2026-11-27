import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type BrokerKind, type EmailDetail, type IntakeBroker } from "@/lib/api";

/** Adds a broker, with its office, to the organisation's list, from an email being resolved. */
export function AddBrokerForm({
  email,
  onAdded,
  onCancel,
}: {
  email: EmailDetail | undefined;
  onAdded: (broker: IntakeBroker) => void;
  onCancel: () => void;
}) {
  const queryClient = useQueryClient();
  const domainHelp = useId();
  const contactHelp = useId();
  const prefill = contactToPrefill(email);
  const [name, setName] = useState("");
  const [kind, setKind] = useState<BrokerKind>("retailer");
  const [appointed, setAppointed] = useState(false);
  const [officeName, setOfficeName] = useState("");
  const [city, setCity] = useState("");
  const [state, setState] = useState("");
  const [contactName, setContactName] = useState(prefill?.name ?? "");
  const [contactEmail, setContactEmail] = useState(prefill?.email ?? "");
  const [domain, setDomain] = useState("");

  const contactGiven = contactName.trim() !== "" && contactEmail.trim() !== "";
  const contactHalf = !contactGiven && (contactName.trim() !== "" || contactEmail.trim() !== "");
  const complete =
    name.trim() !== "" &&
    officeName.trim() !== "" &&
    city.trim() !== "" &&
    state.length === 2 &&
    !contactHalf;

  const add = useMutation({
    mutationFn: () =>
      api.addBroker({
        name: name.trim(),
        kind,
        appointed,
        email_domain: domain.trim() || null,
        office: { name: officeName.trim(), city: city.trim(), state },
        contact: contactGiven ? { name: contactName.trim(), email: contactEmail.trim() } : null,
      }),
    onSuccess: async (broker) => {
      // A first read of the list still on its way would otherwise land after this and drop
      // the broker just added; cancel it, so the list is read again.
      await queryClient.cancelQueries({ queryKey: ["intake-brokers"] });
      queryClient.setQueryData<IntakeBroker[]>(["intake-brokers"], (brokers) =>
        brokers
          ? [...brokers, broker].sort((a, b) => a.name.localeCompare(b.name))
          : [broker],
      );
      void queryClient.invalidateQueries({ queryKey: ["intake-brokers"] });
      void queryClient.invalidateQueries({ queryKey: ["queue-filters"] });
      onAdded(broker);
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (complete && !add.isPending) add.mutate();
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label="Add a broker"
      className="animate-enter space-y-3 rounded-lg border p-3"
    >
      <h3 className="type-subheading">Add a broker</h3>
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Broker name">
          <Input
            autoFocus
            className="w-full sm:w-64"
            required
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </Field>
        <Field label="Kind">
          <NativeSelect value={kind} onChange={(event) => setKind(event.target.value as BrokerKind)}>
            <option value="retailer">Retailer</option>
            <option value="wholesaler">Wholesaler</option>
          </NativeSelect>
        </Field>
        <label className="flex h-9 items-center gap-2 text-xs">
          <input
            type="checkbox"
            checked={appointed}
            onChange={(event) => setAppointed(event.target.checked)}
          />
          Appointed
        </label>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Office name">
          <Input
            className="w-full sm:w-64"
            required
            maxLength={200}
            value={officeName}
            onChange={(event) => setOfficeName(event.target.value)}
          />
        </Field>
        <Field label="City">
          <Input
            className="w-full sm:w-48"
            required
            maxLength={100}
            value={city}
            onChange={(event) => setCity(event.target.value)}
          />
        </Field>
        <Field label="State">
          <Input
            className="w-16"
            required
            maxLength={2}
            autoComplete="off"
            value={state}
            onChange={(event) =>
              setState(event.target.value.toUpperCase().replace(/[^A-Z]/g, "").slice(0, 2))
            }
          />
        </Field>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Contact name (optional)">
          <Input
            className="w-full sm:w-64"
            maxLength={200}
            aria-describedby={contactHalf ? contactHelp : undefined}
            value={contactName}
            onChange={(event) => setContactName(event.target.value)}
          />
        </Field>
        <Field label="Contact email (optional)">
          <Input
            className="w-full sm:w-72"
            type="email"
            maxLength={320}
            aria-describedby={contactHalf ? contactHelp : undefined}
            value={contactEmail}
            onChange={(event) => setContactEmail(event.target.value)}
          />
        </Field>
        {contactHalf && (
          <p id={contactHelp} className="w-full text-xs text-muted-foreground">
            Give both the contact's name and email, or neither.
          </p>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-x-3 gap-y-1">
        <Field label="Email domain (optional)">
          <Input
            className="w-full sm:w-64"
            maxLength={255}
            aria-describedby={domainHelp}
            placeholder="broker.example"
            value={domain}
            onChange={(event) => setDomain(event.target.value)}
          />
        </Field>
        <p id={domainHelp} className="pb-2 text-xs text-muted-foreground">
          Every email from this domain is then matched to this broker. Leave it empty for a
          public mail service.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="outline" disabled={!complete || add.isPending}>
          Add to the list of brokers
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
      {add.error && (
        <Notice kind="failed" role="alert">
          {add.error.message}
        </Notice>
      )}
    </form>
  );
}

/**
 * The contact the new broker most likely has: the email's sender when it is someone outside
 * the organisation that no broker has; when the sender is one of the organisation's own
 * people, the one address outside it that wrote an attached email and no broker has. Never
 * an address of the organisation's own.
 */
function contactToPrefill(email: EmailDetail | undefined): { name: string; email: string } | null {
  if (email === undefined) return null;
  if (!email.sender_internal) {
    return email.sender_broker ? null : { name: email.sender_name ?? "", email: email.sender };
  }
  const unmatched = email.attached_emails.filter(
    (attached) => attached.sender && !attached.internal && !attached.broker,
  );
  const first = unmatched[0];
  if (!first?.sender || new Set(unmatched.map((attached) => attached.sender)).size !== 1) return null;
  return { name: first.sender_name ?? "", email: first.sender };
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="w-full text-xs sm:w-auto">
      <span className="mb-1 block text-faint">{label}</span>
      {children}
    </label>
  );
}

/** Small pieces the risk topics share: amounts and words that may be unknown, the reason form, and the loaders that note what each topic's answer said. */

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Working } from "@/components/ui/marks";
import { Unknown } from "@/components/ui/states";
import { api } from "@/lib/api";
import { formatMoney, label } from "@/lib/format";

// -- small pieces ----------------------------------------------------------------------------

/** An amount, or "unknown" when the loss run did not give it: never zero. */
export function Amount({ value }: { value: string | null }) {
  return value === null ? <Unknown /> : <>{formatMoney(value)}</>;
}

/** A fixed value in words, or "unknown" when it was not given. */
export function Known({ value }: { value: string | null }) {
  return value === null ? <Unknown /> : <>{label(value)}</>;
}

/** A decision that needs a reason: a field and a button. */
export function ReasonForm({
  label: what,
  confirm,
  placeholder = "Why, for the log",
  pending,
  onSubmit,
  onCancel,
}: {
  label: string;
  confirm: string;
  placeholder?: string;
  pending: boolean;
  onSubmit: (reason: string) => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    if (reason.trim()) onSubmit(reason.trim());
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2 animate-enter" aria-label={what}>
      <label className="block min-w-64 flex-1 text-xs">
        <span className="mb-1 block text-faint">{what} (required)</span>
        <Input
          autoFocus
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder={placeholder}
          maxLength={500}
        />
      </label>
      <Button type="submit" variant="outline" disabled={!reason.trim() || pending}>
        {confirm}
      </Button>
      <Button type="button" variant="ghost" onClick={onCancel}>
        Cancel
      </Button>
      {pending && <Working>Saving</Working>}
    </form>
  );
}

/** Long text cut short, with a way to read the whole. */
export function Clipped({ text, length = 30 }: { text: string | null; length?: number }) {
  const [open, setOpen] = useState(false);
  if (!text) return <Unknown />;
  if (text.length <= length) return <span className="block min-w-32">{text}</span>;
  return (
    <span className="block min-w-32">
      {open ? text : `${text.slice(0, length).trimEnd()}…`}{" "}
      <button type="button" className="link text-xs" onClick={() => setOpen(!open)}>
        {open ? "less" : "more"}
      </button>
    </span>
  );
}


// -- what the topics' answers said ----------------------------------------------------------

/**
 * What the topics' own answers said, by submission, for the topic list: whether
 * workplace safety has been fetched, and what the Findings topic asks a person to look
 * at. Filled as the page loads each topic's data (`queries` below).
 */
export const known = new Map<string, boolean | number>();

export async function loadFindings(id: string) {
  const found = await api.findings(id);
  known.set(`findings:${id}`, found.needs_attention);
  return found;
}

export async function loadWorkplaceSafety(id: string) {
  const found = await api.workplaceSafety(id);
  known.set(`safety:${id}`, found.result !== null);
  return found;
}

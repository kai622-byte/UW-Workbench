/**
 * Who the file waits on, for what and by when (`m5d-risk`; depth contract 4.2): one control
 * that sets it or clears it, and the line the file's header shows. "Waiting on broker"
 * stays the queue's tab for party broker. The workbench sends nothing: the person asks in
 * their own mail.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type SubmissionDetail } from "@/lib/api";
import { formatDate } from "@/lib/format";

import type { PanelProps } from "../shared";

export const waitingQuery = (id: string) => ({ queryKey: ["waiting", id], queryFn: () => api.waitingOn(id) });

/** The file's header line: who it waits on, for what and by when. Nothing when it waits on nobody. */
export function WaitingLine({ submission: s }: { submission: SubmissionDetail }) {
  const view = useQuery(waitingQuery(s.id));
  const w = view.data?.current;
  if (!w) return null;
  return (
    <Marked kind="waiting" className="text-muted-foreground">
      Waiting on {w.party_words} for {w.thing}
      {w.due_on ? `, by ${formatDate(w.due_on)}` : ""}
      {w.overdue ? " (overdue)" : ""}
    </Marked>
  );
}

export function WaitingControl({ submission: s, can, onChanged }: PanelProps) {
  const queryClient = useQueryClient();
  const view = useQuery(waitingQuery(s.id));
  const [open, setOpen] = useState(false);
  const [party, setParty] = useState("broker");
  const [thing, setThing] = useState("");
  const [due, setDue] = useState("");
  const done = (updated: SubmissionDetail) => {
    setOpen(false);
    setThing("");
    setDue("");
    for (const key of ["waiting", "findings"]) void queryClient.invalidateQueries({ queryKey: [key, s.id] });
    onChanged(updated);
  };
  const set = useMutation({ mutationFn: () => api.setWaitingOn(s.id, party, thing.trim(), due || null), onSuccess: done });
  const clear = useMutation({ mutationFn: () => api.clearWaitingOn(s.id), onSuccess: done });
  const error = set.error ?? clear.error;
  const w = view.data?.current ?? null;
  const allowed = can("set_waiting_on");
  function submit(event: FormEvent) {
    event.preventDefault();
    if (thing.trim()) set.mutate();
  }
  return (
    <div className="space-y-2">
      {w ? (
        <p className="flex flex-wrap items-center gap-3">
          <Marked kind="waiting">
            Waiting on {w.party_words} for {w.thing}
            {w.due_on ? `, by ${formatDate(w.due_on)}` : ""}, since {formatDate(w.since)}
            {w.overdue ? " (overdue)" : ""}
          </Marked>
          {allowed && (
            <Button variant="outline" size="sm" onClick={() => clear.mutate()} disabled={clear.isPending}>
              It came: clear
            </Button>
          )}
        </p>
      ) : (
        !allowed && <p className="text-muted-foreground">Not waiting on anyone.</p>
      )}
      {allowed && !open && (
        <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
          {w ? "Wait on someone else" : "Say who the file waits on"}
        </Button>
      )}
      {open && (
        <form onSubmit={submit} aria-label="Who the file waits on" className="flex flex-wrap items-end gap-2 animate-enter">
          <label className="block text-xs">
            <span className="mb-1 block text-faint">Waits on</span>
            <NativeSelect value={party} onChange={(event) => setParty(event.target.value)}>
              {(view.data?.parties ?? [{ value: "broker", label: "the broker" }]).map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </NativeSelect>
          </label>
          <label className="block min-w-64 flex-1 text-xs">
            <span className="mb-1 block text-faint">For what (required)</span>
            <Input autoFocus value={thing} onChange={(event) => setThing(event.target.value)} maxLength={500}
              placeholder="For example: loss runs for 2026" />
          </label>
          <label className="block text-xs">
            <span className="mb-1 block text-faint">By</span>
            <Input type="date" value={due} onChange={(event) => setDue(event.target.value)} />
          </label>
          <Button type="submit" variant="outline" disabled={!thing.trim() || set.isPending}>
            Save
          </Button>
          <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          {set.isPending && <Working>Saving</Working>}
        </form>
      )}
      <p className="text-xs text-faint">
        A follow-up email from the broker ends a wait on the broker by itself. Ask in your own mail; the workbench
        sends nothing.
      </p>
      {error && (
        <Notice kind="failed" role="alert">
          {error.message}
        </Notice>
      )}
    </div>
  );
}

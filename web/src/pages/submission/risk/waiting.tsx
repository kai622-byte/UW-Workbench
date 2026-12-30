/**
 * Record a wait, for what and by when (depth contract 4.2): one control
 * that sets it or clears it, and the line the file's header shows. "Waiting on broker"
 * stays the queue's tab for party broker. The workbench sends nothing: the person asks in
 * their own mail.
 */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useContext, useEffect, useRef, useState, type FormEvent } from "react";
import { useLocation } from "react-router";

import { UrlScope } from "@/lib/url-state";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { useChange } from "@/lib/use-change";
import { fullStop, inQueue, movedInQueue } from "@/lib/what-changed";
import { formatDay } from "@/lib/format";
import { WhatChanged, Unsaved } from "@/components/what-changed";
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
    void queryClient.resetQueries({ queryKey: waitingQuery(s.id).queryKey, exact: true });
    void queryClient.invalidateQueries({ queryKey: ["findings", s.id] });
    onChanged(updated);
  };
  const w = view.data?.current ?? null;
  const inFindings = useContext(UrlScope) === "findings";
  const wait = useChange(s.id, {
    send: (end: boolean) => end ? api.clearWaitingOn(s.id) : api.setWaitingOn(s.id, party, thing.trim(), due || null),
    read: (file) => file, entry: /^submission\.(waiting_on(_broker)?|broker_replied|waiting_ended)$/, done,
    matches: (event, end) => end === ["submission.broker_replied", "submission.waiting_ended"].includes(event.action),
    shows: async (_, end) => {
      const { current } = await api.waitingOn(s.id);
      return end ? current === null : current?.party === party && current.thing === thing.trim()
        && current.due_on === (due || null) && current.since !== w?.since;
    },
    saved: (file, end) => {
      const name = view.data?.parties.find((p) => p.value === party)?.label ?? "the broker";
      const moved = movedInQueue(s, file);
      const need = thing.trim() + (due ? ", until " + formatDay(due) : "");
      return { at: inFindings ? "findings/wait" : "overview", version: file.version, did: end
        ? [`The wait on ${w?.party_words} has ended.`, moved && ` In the work queue the file is under ${inQueue(file)} again.`]
        : [{ now: `the file waits on ${name} for ${need}${fullStop(need)}` }, moved] };
    },
  });
  const allowed = can("set_waiting_on");
  const { hash } = useLocation();
  const place = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!inFindings || hash !== "#waiting") return;
    place.current?.focus({ preventScroll: true });
    place.current?.scrollIntoView({ block: "start" });
  }, [inFindings, hash]);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (thing.trim()) wait.mutate(false);
  }
  return (
    <div className="space-y-2" ref={place} id={inFindings ? "waiting" : undefined} tabIndex={-1}>
      {w ? (
        <p className="flex flex-wrap items-center gap-3">
          <Marked kind="waiting">
            Waiting on {w.party_words} for {w.thing}
            {w.due_on ? `, by ${formatDate(w.due_on)}` : ""}, since {formatDate(w.since)}
            {w.overdue ? " (overdue)" : ""}
          </Marked>
          {allowed && (
            <Button variant="outline" size="sm" onClick={() => wait.mutate(true)} disabled={wait.isPending}>
              Clear wait
            </Button>
          )}
        </p>
      ) : (
        !allowed && <p className="text-muted-foreground">Not waiting on anyone.</p>
      )}
      {allowed && !open && (
        <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
          {w ? "Wait on someone else" : "Record who you’re waiting for"}
        </Button>
      )}
      {open && (
        <form onSubmit={submit} aria-label="Record a wait" className="flex flex-wrap items-end gap-2 animate-enter">
          <label className="block text-xs">
            <span className="mb-1 block text-faint">Waiting for</span>
            <NativeSelect value={party} onChange={(event) => setParty(event.target.value)}>
              {(view.data?.parties ?? [{ value: "broker", label: "the broker" }]).map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </NativeSelect>
          </label>
          <label className="block min-w-64 flex-1 text-xs">
            <span className="mb-1 block text-faint">What do you need? (required)</span>
            <Input autoFocus value={thing} onChange={(event) => setThing(event.target.value)} maxLength={500}
              placeholder="For example: loss runs for 2026" />
          </label>
          <label className="block text-xs">
            <span className="mb-1 block text-faint">Due date</span>
            <Input type="date" value={due} onChange={(event) => setDue(event.target.value)} />
          </label>
          <Button type="submit" variant="outline" disabled={!thing.trim() || wait.isPending}>
            Save
          </Button>
          <Button type="button" variant="ghost" disabled={wait.isPending} onClick={() => setOpen(false)}>
            Cancel
          </Button>
          {wait.isPending && <Working>Saving</Working>}
        </form>
      )}
      <p className="text-xs text-faint">
        Send requests from your own email. A broker’s reply automatically clears a wait on that broker.
      </p>
      <Unsaved error={wait.error} />
      {inFindings && <WhatChanged file={s.id} at="findings/wait" />}
    </div>
  );
}

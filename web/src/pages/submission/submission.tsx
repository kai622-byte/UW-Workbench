/** The submission at any stage: its activity and notes (assignment: `assignment.tsx`). */

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type ActivityEvent } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import type { PanelProps } from "./shared";

export const activityQuery = (id: string) => ({
  queryKey: ["activity", id],
  queryFn: () => api.activity(id),
});

export function ActivityPanel({ submission, can, onChanged }: PanelProps) {
  const id = submission.id;
  const activity = useQuery(activityQuery(id));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Activity</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {can("add_note") && <NoteForm submissionId={id} onAdded={() => onChanged()} />}
        {activity.isPending && (
          <p className="text-muted-foreground">
            <Working>Loading…</Working>
          </p>
        )}
        <ol className="space-y-3">
          {activity.data?.map((event) => (
            <ActivityItem key={event.id} event={event} />
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}

ActivityPanel.queries = (id: string) => [activityQuery(id)];

export function AssignControl(props: {
  current: string;
  disabled: boolean;
  onChange: (underwriterId: string) => void;
}) {
  const filters = useQuery({ queryKey: ["queue-filters"], queryFn: api.queueFilters });
  return (
    <NativeSelect
      aria-label="Assign underwriter"
      value={props.current}
      disabled={props.disabled || !filters.data}
      onChange={(event) => props.onChange(event.target.value)}
    >
      <option value="">Unassigned</option>
      {filters.data?.underwriters.map((u) => (
        <option key={u.id} value={u.id}>
          {u.name}
        </option>
      ))}
    </NativeSelect>
  );
}

function NoteForm({ submissionId, onAdded }: { submissionId: string; onAdded: () => void }) {
  const [text, setText] = useState("");
  const add = useMutation({
    mutationFn: () => api.addNote(submissionId, text),
    onSuccess: () => {
      setText("");
      onAdded();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) add.mutate();
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-start gap-2">
      <textarea
        aria-label="Note"
        placeholder="Add a note to the file"
        rows={2}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="min-h-9 flex-1 rounded-md border border-input bg-card px-3 py-2 text-sm outline-none placeholder:text-faint focus-visible:ring-2 focus-visible:ring-ring"
      />
      <Button type="submit" variant="outline" disabled={!text.trim() || add.isPending}>
        Add note
      </Button>
      {add.error && (
        <Notice kind="failed" role="alert">
          {add.error.message}
        </Notice>
      )}
    </form>
  );
}

function ActivityItem({ event }: { event: ActivityEvent }) {
  const note = typeof event.details.note === "string" ? event.details.note : null;
  return (
    <li className="flex gap-3 animate-enter">
      <span
        aria-hidden
        className={
          event.actor_type === "user"
            ? "mt-1.5 size-2 shrink-0 rounded-full bg-foreground"
            : "mt-1.5 size-2 shrink-0 rounded-full border border-muted-foreground"
        }
      />
      <div className="min-w-0">
        <p>
          <span>{event.actor_name}</span>
          {event.actor_type !== "user" && (
            <span className="text-faint"> ({event.actor_type})</span>
          )}
          <span className="text-faint"> · {formatDateTime(event.occurred_at)}</span>
        </p>
        <p className="text-muted-foreground">{event.summary}</p>
        {note && <p className="mt-1 rounded-md bg-muted px-3 py-2">{note}</p>}
      </div>
    </li>
  );
}

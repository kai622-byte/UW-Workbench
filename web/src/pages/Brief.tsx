/**
 * The brief: what the scheduled work found for this person today, written by code from
 * what the workbench already knows (depth contract, "The tick and the brief"). It is the
 * only notification channel: no email, no pop-up. Earlier briefs open by date.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type Brief, type BriefItem, type Clock } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

export const TODAYS_BRIEF = ["brief", "today"] as const;

/** Today's brief, for the page and for the menu's waiting count. */
export function useTodaysBrief(enabled = true) {
  return useQuery({
    queryKey: TODAYS_BRIEF,
    queryFn: api.brief,
    enabled,
    refetchInterval: 60_000,
  });
}

/** Whether today's brief is written and not yet opened: the menu carries a waiting count. */
export function briefWaits(brief: Brief | undefined): boolean {
  return Boolean(brief?.written && !brief.opened_at);
}

export function BriefPage() {
  const url = useUrlState();
  const queryClient = useQueryClient();
  const clock = useQuery({ queryKey: ["clock"], queryFn: api.clock });
  const today = useTodaysBrief();
  const asked = url.get("date");
  const earlier = useQuery({
    queryKey: ["brief", asked],
    queryFn: () => api.briefOn(asked),
    enabled: asked !== "" && asked !== today.data?.for_date,
  });
  const showingEarlier = asked !== "" && asked !== today.data?.for_date;
  const shown = showingEarlier ? earlier : today;

  // Opening the page marks the brief read, once per day shown.
  const marked = useRef<string | null>(null);
  const opened = useMutation({
    mutationFn: (date: string) => api.briefOpened(date),
    onSuccess: (brief) => {
      queryClient.setQueryData(brief.for_date === today.data?.for_date ? TODAYS_BRIEF : ["brief", brief.for_date], brief);
    },
  });
  const { mutate: markOpened } = opened;
  const brief = shown.data;
  useEffect(() => {
    if (!brief || !brief.written || brief.opened_at || marked.current === brief.for_date) return;
    marked.current = brief.for_date;
    markOpened(brief.for_date);
  }, [brief, markOpened]);

  const dates = today.data ? [today.data.for_date, ...today.data.earlier] : [];

  return (
    <div className="measure space-y-5">
      <header className="space-y-1">
        <h1 className="type-page-title">Brief</h1>
        {clock.data ? <TodayLine clock={clock.data} /> : null}
        {clock.isError && (
          <Notice kind="failed" role="alert">
            Could not read today's date: {clock.error.message}
          </Notice>
        )}
      </header>

      {dates.length > 1 && (
        <label className="block max-w-56 text-xs">
          <span className="mb-1 block text-faint">Brief for</span>
          <NativeSelect
            aria-label="Brief for"
            value={brief?.for_date ?? asked}
            onChange={(event) =>
              url.update({ date: event.target.value === today.data?.for_date ? "" : event.target.value })
            }
          >
            {dates.map((date, index) => (
              <option key={date} value={date}>
                {index === 0 ? `Today, ${formatDate(date)}` : formatDate(date)}
              </option>
            ))}
          </NativeSelect>
        </label>
      )}

      {shown.isPending && shown.fetchStatus !== "idle" ? (
        <p className="text-muted-foreground">
          <Working>Loading…</Working>
        </p>
      ) : shown.isError ? (
        <Notice kind="failed" role="alert">
          Could not load the brief: {shown.error.message}
        </Notice>
      ) : brief ? (
        <BriefBody brief={brief} isToday={!showingEarlier} />
      ) : null}

      {clock.data?.can_set && <MoveTodayForward clock={clock.data} />}
    </div>
  );
}

function TodayLine({ clock }: { clock: Clock }) {
  const { user } = useAuth();
  const moved = clock.today !== clock.real_today;
  return (
    <p className="text-muted-foreground">
      Today is {formatDate(clock.today)} for {user?.organisation.name ?? "the organisation"} (
      {clock.timezone})
      {moved && <span className="text-faint"> · moved forward here; the real date is {formatDate(clock.real_today)}</span>}
    </p>
  );
}

function BriefBody({ brief, isToday }: { brief: Brief; isToday: boolean }) {
  if (!brief.written && !brief.working_day) {
    return <p className="text-muted-foreground">No brief is written on a weekend; Monday's takes in what happened since Friday.</p>;
  }
  if (!brief.written) {
    return (
      <p className="text-muted-foreground">
        {isToday
          ? "Today's brief has not been written yet."
          : `The brief for ${formatDate(brief.for_date)} was not written.`}
      </p>
    );
  }
  if (brief.items.length === 0) {
    return <p className="text-muted-foreground">{isToday ? "Nothing new today." : "Nothing new that day."}</p>;
  }
  return (
    <ul aria-label="Brief items" className="divide-y rounded-lg border">
      {brief.items.map((item, index) => (
        <li key={index} className="space-y-0.5 px-4 py-3 animate-enter">
          <ItemHeading item={item} />
          <p className={item.submission_id ? "text-muted-foreground" : undefined}>{item.text}</p>
        </li>
      ))}
    </ul>
  );
}

function ItemHeading({ item }: { item: BriefItem }) {
  if (item.submission_id) {
    return (
      <p>
        <Link to={`/submissions/${item.submission_id}`} className="link">
          {item.reference ?? "unknown"}
        </Link>
        <span className="text-muted-foreground"> · {item.insured ?? "unknown"}</span>
      </p>
    );
  }
  if (item.kind === "approval" || item.version_id) {
    return (
      <p>
        <Link to="/approvals" className="link">
          Approvals
        </Link>
      </p>
    );
  }
  return null;
}

/** The day after a calendar date, as a calendar date. */
function nextDay(date: string): string {
  const day = new Date(`${date}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + 1);
  return day.toISOString().slice(0, 10);
}

/** A review link only: move the organisation's today forward to try the brief. */
function MoveTodayForward({ clock }: { clock: Clock }) {
  const queryClient = useQueryClient();
  const [date, setDate] = useState(() => nextDay(clock.today));
  const move = useMutation({
    mutationFn: () => api.setToday(date),
    onSuccess: (next) => {
      queryClient.setQueryData(["clock"], next);
      setDate(nextDay(next.today));
      // Day counts, windows and the brief all follow today.
      void queryClient.invalidateQueries();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (date) move.mutate();
  }
  return (
    <section aria-label="Move today forward" className="space-y-2 rounded-lg border p-4">
      <h2 className="type-section-header">Move today forward</h2>
      <p className="text-muted-foreground">
        A review-link control, for trying the brief: it moves the organisation's today forward
        and writes the brief for each day passed. It is not available anywhere else.
      </p>
      <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
        <label className="text-xs">
          <span className="mb-1 block text-faint">New today</span>
          <Input
            type="date"
            aria-label="New today"
            min={nextDay(clock.today)}
            value={date}
            onChange={(event) => setDate(event.target.value)}
            className="w-44"
          />
        </label>
        <Button type="submit" variant="ghost" disabled={!date || move.isPending}>
          {move.isPending ? <Working>Moving today forward</Working> : "Move today forward"}
        </Button>
      </form>
      {move.isError && (
        <Notice kind="failed" role="alert">
          {move.error.message}
        </Notice>
      )}
    </section>
  );
}

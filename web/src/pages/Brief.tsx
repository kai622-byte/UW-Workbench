/**
 * The brief: what the scheduled work found for this person today, written by code from
 * what the workbench already knows (depth contract, "The tick and the brief"). It is the
 * only notification channel: no email, no pop-up. Earlier briefs open by date.
 *
 * Its sections (depth contract 15; docs/screens.md, "The Brief page"): what is new since
 * the last brief, with a follow-up ready to copy opened in place; where your files stand,
 * in three groups; and, for a person who assigns, where the team's files stand. A brief
 * written before the standing picture was kept says "not written that day" under them.
 * While file status and follow-ups are switched off (depth contract 18) one line stands
 * where the two sections would be.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { columnHelper, DataTable, useDataTable } from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice, WaitingCount, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  ApiError,
  FOLLOW_UP_CHANGED,
  type Brief,
  type BriefItem,
  type Clock,
  type FollowUp,
  type Standing,
  type StandingFile,
  type TeamFilesRow,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, plural } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

const TODAYS_BRIEF = ["brief", "today"] as const;

/** Today's brief, for the page and for the menu's waiting count. */
export function useTodaysBrief(enabled = true) {
  return useQuery({
    queryKey: TODAYS_BRIEF,
    queryFn: api.brief,
    enabled,
    refetchInterval: 60_000,
  });
}

export const STANDING_SWITCH = ["standing-switch"] as const;

/**
 * File status and follow-ups (depth contract 18): whether they are on for the
 * organisation, for the top bar's switch and a file's Drafts panel.
 */
export function useStandingSwitch(enabled = true) {
  // Polled as the brief is, so a change someone else makes reaches every screen.
  return useQuery({ queryKey: STANDING_SWITCH, queryFn: api.standingSwitch, enabled, refetchInterval: 60_000 });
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
    <div className="space-y-5">
      <header className="measure space-y-1">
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
  return (
    <div className="space-y-6">
      <NewSince brief={brief} isToday={isToday} />
      {brief.standing.switched_off ? (
        <SwitchedOff isToday={isToday} />
      ) : (
        <>
          <YourFiles standing={brief.standing} />
          <TeamFiles standing={brief.standing} />
        </>
      )}
    </div>
  );
}

/** Where the two sections would be, while file status and follow-ups are switched off. */
function SwitchedOff({ isToday }: { isToday: boolean }) {
  const { user } = useAuth();
  const organisation = user?.organisation.name ?? "the organisation";
  const canChange = user?.permissions.includes("config:edit") ?? false;
  return (
    <p className="measure text-muted-foreground" data-standing="switched-off">
      {isToday
        ? `File status and follow-ups are switched off for ${organisation}.`
        : `File status and follow-ups were switched off for ${organisation} that day.`}
      {isToday && canChange && " Switch it on in the top bar."}
    </p>
  );
}

/** "Friday, Nov 20, 2026": the day of a brief, with its weekday. */
function dayWords(date: string): string {
  const weekday = new Date(`${date}T00:00:00Z`).toLocaleDateString("en-US", { weekday: "long", timeZone: "UTC" });
  return `${weekday}, ${formatDate(date)}`;
}

function NewSince({ brief, isToday }: { brief: Brief; isToday: boolean }) {
  const previous = brief.earlier[0];
  return (
    <section aria-label="New since the last brief" className="measure space-y-2">
      <h2 className="flex items-baseline justify-between gap-3">
        <span className="type-section-header">{previous ? `New since ${dayWords(previous)}` : "New since yesterday"}</span>
        <span className="type-meta tabular-nums">{brief.items.length}</span>
      </h2>
      {brief.items.length === 0 ? (
        <p className="text-muted-foreground">{isToday ? "Nothing new today." : "Nothing new that day."}</p>
      ) : (
        <ul aria-label="Brief items" className="divide-y rounded-lg border bg-card">
          {brief.items.map((item, index) => (
            <li key={index} className="space-y-0.5 px-4 py-3 animate-enter">
              <ItemHeading item={item} />
              <p className={item.submission_id ? "text-muted-foreground" : undefined}>{item.text}</p>
              {item.kind === "follow_up_ready" && item.follow_up_id && <FollowUpInPlace id={item.follow_up_id} />}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

const GROUP_WORDS = { needs_you: "Needs you", waiting: "Waiting on others", moving: "Moving" } as const;

/** "not written that day": a brief written before the standing picture was kept. */
function NotWritten() {
  return <p className="text-muted-foreground">Not written that day.</p>;
}

function YourFiles({ standing }: { standing: Standing }) {
  const files = standing.files;
  const written = standing.written_at ? new Date(standing.written_at).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) : null;
  return (
    <section aria-label="Where your files stand" className="space-y-3">
      <h2 className="measure flex flex-wrap items-baseline justify-between gap-3">
        <span className="type-section-header">Where your files stand</span>
        {files && (
          <span className="type-meta">
            {written ? `as of ${written} · ` : ""}
            {plural(files.length, "open file")}
            {standing.unknown?.effective_date ? ` · ${standing.unknown.effective_date} with the effective date unknown` : ""}
          </span>
        )}
      </h2>
      {!files ? (
        <NotWritten />
      ) : files.length === 0 ? (
        <p className="text-muted-foreground">No open file is assigned to you.</p>
      ) : (
        <>
          {(["needs_you", "waiting", "moving"] as const).map((group) => {
            const rows = files.filter((f) => f.group === group);
            return (
              <div key={group} className="measure space-y-1" role="group" aria-label={GROUP_WORDS[group]}>
                <h3 className="flex items-baseline justify-between gap-3">
                  <span className="type-subheading">{GROUP_WORDS[group]}</span>
                  {group === "needs_you" && rows.length > 0 ? (
                    <WaitingCount count={rows.length} aria-label={`${rows.length} need you`} />
                  ) : (
                    <span className="type-meta tabular-nums">{rows.length}</span>
                  )}
                </h3>
                {rows.length > 0 && (
                  <ul className="divide-y rounded-lg border bg-card">
                    {rows.map((file) => (
                      <StandingRow key={file.submission_id} file={file} marked={group === "needs_you"} />
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
          <p className="measure">
            <Link to="/queue" className="link">
              Open these in the work queue
            </Link>
          </p>
        </>
      )}
    </section>
  );
}

function StandingRow({ file, marked }: { file: StandingFile; marked: boolean }) {
  return (
    <li className="space-y-0.5 px-4 py-2.5" data-standing={file.reference}>
      <p>
        <Link to={`/submissions/${file.submission_id}`} className="link">
          {file.reference}
        </Link>
        <span className="text-muted-foreground"> · {file.insured ?? "unknown"}</span>
      </p>
      <p className="text-body">{file.line}</p>
      {file.detail && <p className="text-muted-foreground">{file.detail}</p>}
      {marked && file.marks.length > 0 && (
        <ul className="flex flex-wrap gap-x-4 gap-y-0.5" aria-label="Why it needs you">
          {file.marks.map((mark) => (
            <li key={mark.kind}>
              <Marked kind="waiting">{mark.text}</Marked>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

const teamHelper = columnHelper<TeamFilesRow>();
const teamColumns = teamHelper.columns([
  teamHelper.accessor("name", {
    header: "Underwriter",
    enableSorting: false,
    cell: (info) => (
      <Link to={`/queue?underwriter=${info.row.original.user_id}`} className="link">
        {info.getValue()}
      </Link>
    ),
  }),
  teamHelper.accessor("open", { header: "Open", enableSorting: false, meta: { numeric: true } }),
  teamHelper.accessor("needs_them", { header: "Needs them", enableSorting: false, meta: { numeric: true } }),
  teamHelper.accessor("on_the_broker", { header: "On the broker", enableSorting: false, meta: { numeric: true } }),
  teamHelper.accessor("nothing_moved", { header: "Nothing moved", enableSorting: false, meta: { numeric: true } }),
  teamHelper.accessor("past_a_date", { header: "Past a date", enableSorting: false, meta: { numeric: true } }),
  teamHelper.accessor("effective_soon", { header: "Effective soon", enableSorting: false, meta: { numeric: true } }),
  teamHelper.accessor("to_copy", { header: "To copy", enableSorting: false, meta: { numeric: true } }),
  teamHelper.accessor("unanswered", { header: "Unanswered", enableSorting: false, meta: { numeric: true } }),
]);
const NO_ROWS: TeamFilesRow[] = [];

function TeamFiles({ standing }: { standing: Standing }) {
  const { user } = useAuth();
  const url = useUrlState();
  const team = standing.team;
  const table = useDataTable({ columns: teamColumns, data: team?.underwriters ?? NO_ROWS, url, defaultSort: "name" });
  if (!team && !user?.permissions.includes("submission:assign")) return null;
  return (
    <section aria-label="Where the team's files stand" className="space-y-3">
      <h2 className="type-section-header">Where the team's files stand</h2>
      {!team ? (
        <NotWritten />
      ) : (
        <>
          <DataTable table={table} label="The team's files" empty="No underwriter has open files." />
          <p className="measure">
            <span className="type-label">Triaged and assigned to nobody</span>{" "}
            <span className="tabular-nums">{team.unassigned_count}</span>
            {team.unassigned.length > 0 && <span className="text-muted-foreground"> · </span>}
            {team.unassigned.map((s, index) => (
              <span key={s.submission_id}>
                {index > 0 && <span className="text-muted-foreground"> · </span>}
                <Link to={`/submissions/${s.submission_id}`} className="link">
                  {s.reference}
                </Link>
              </span>
            ))}
            {team.unassigned_count > team.unassigned.length && (
              <span className="text-muted-foreground"> · and {team.unassigned_count - team.unassigned.length} more</span>
            )}
          </p>
        </>
      )}
    </section>
  );
}

/** A follow-up ready to copy, opened in place: its whole text, the files it covers, Copy. */
function FollowUpInPlace({ id }: { id: string }) {
  const [open, setOpen] = useState(false);
  const followUp = useQuery({ queryKey: ["follow-up", id], queryFn: () => api.followUp(id), retry: false });
  const copied = followUp.data?.copied_at;
  const gone = followUp.isError && (!followUp.data || (followUp.error instanceof ApiError && followUp.error.status === 404));
  return (
    <div className="space-y-2 pt-1">
      <div className="flex flex-wrap items-center gap-3">
        {copied && (
          <Marked kind="done" className="text-muted-foreground">
            Copied {formatDateTime(copied)}
          </Marked>
        )}
        {gone ? (
          <span className="text-muted-foreground">No longer ready to copy.</span>
        ) : (
          (!copied || open) && (
            <Button variant="outline" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>
              {open ? "Close" : "Read and copy"}
            </Button>
          )
        )}
      </div>
      {open && !gone && followUp.data && <FollowUpText followUp={followUp.data} onDone={() => setOpen(false)} />}
    </div>
  );
}

/**
 * Mark the follow-up copied and put its text on the clipboard in the same click. The
 * clipboard is handed a promise of the text the API gives back, so a browser that allows
 * a clipboard write only during the click (Safari) still takes it, and a follow-up that
 * changed since it was written is refused before anything reaches the clipboard.
 */
function markAndCopy(followUp: FollowUp): { marked: Promise<FollowUp>; clipboard: Promise<void> } {
  const marked = api.copyFollowUp(followUp.id, followUp.body);
  const clipboard =
    typeof ClipboardItem !== "undefined" && typeof navigator.clipboard?.write === "function"
      ? navigator.clipboard.write([
          new ClipboardItem({ "text/plain": marked.then((d) => new Blob([d.body], { type: "text/plain" })) }),
        ])
      : marked.then((d) => navigator.clipboard.writeText(d.body));
  return { marked, clipboard };
}

/**
 * A follow-up's whole text, the files it covers and Copy, for the Brief page and a
 * file's Drafts panel. Nothing is sent. If the browser will not take the text, it stays
 * on screen, recorded as copied, to select and copy by hand.
 */
export function FollowUpText({ followUp, onDone, onFileCopy }: {
  followUp: FollowUp;
  onDone?: () => void;
  onFileCopy?: (copied: FollowUp) => void;
}) {
  const queryClient = useQueryClient();
  const [handCopy, setHandCopy] = useState(false);
  const copy = useMutation({
    mutationFn: async () => {
      const { marked, clipboard } = markAndCopy(followUp);
      clipboard.catch(() => undefined); // settled below, or refused with the marking
      const data = await marked;
      queryClient.setQueryData(["follow-up", data.id], data);
      onFileCopy?.(data);
      // Every file it covers asks again when its page opens. Not now: the text stays for a copy by hand.
      void queryClient.invalidateQueries({ queryKey: ["file-follow-up"], refetchType: "none" });
      void queryClient.invalidateQueries({ queryKey: ["follow-ups"] });
      void queryClient.invalidateQueries({ queryKey: ["submission"] });
      try {
        await clipboard;
      } catch {
        setHandCopy(true);
        return;
      }
      onDone?.();
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === FOLLOW_UP_CHANGED) {
        void queryClient.invalidateQueries({ queryKey: ["follow-up", followUp.id] });
        void queryClient.invalidateQueries({ queryKey: ["file-follow-up"] });
        void queryClient.invalidateQueries({ queryKey: ["submission"] });
      }
    },
  });
  const changed = copy.error instanceof ApiError && copy.error.code === FOLLOW_UP_CHANGED;
  return (
    <div className="space-y-2 animate-enter" data-follow-up={followUp.id}>
      <p className="type-meta">
        {!onFileCopy && <>To {followUp.contact} · covers {plural(followUp.files.length, "file")}:{" "}</>}
        {followUp.files.map((f, index) => (
          <span key={f.submission_id}>
            {index > 0 && ", "}
            <Link to={`/submissions/${f.submission_id}`} className="link">
              {f.reference ?? "unknown"}
            </Link>{" "}
            ({f.step_words} follow-up)
          </span>
        ))}
      </p>
      <pre className="max-h-96 overflow-auto rounded-md border bg-background p-3 font-sans text-sm whitespace-pre-wrap text-body">
        {followUp.body}
      </pre>
      <p className="text-xs text-faint">You copy it into your own mail; the workbench sends nothing.</p>
      {(!followUp.copied_at || changed) && (
        <Button variant="outline" size="sm" onClick={() => copy.mutate()} disabled={copy.isPending}>
          Copy
        </Button>
      )}
      {handCopy && (
        <Notice kind="waiting">Recorded as copied, but the browser would not copy: select the text above and copy it by hand.</Notice>
      )}
      {changed ? (
        <Notice kind="waiting" role="alert">
          This follow-up has changed since it was written. It has been written again: read it and copy it again.
        </Notice>
      ) : (
        copy.error && (
          <Notice kind="failed" role="alert">
            {copy.error.message}
          </Notice>
        )
      )}
    </div>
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

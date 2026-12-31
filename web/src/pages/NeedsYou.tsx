import { skipToken, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";

import { columnHelper, DataTable, useDataTable } from "@/components/DataTable";
import { Next, nextLink } from "@/components/next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { TabNav } from "@/components/ui/tab-nav";
import type { NeedsYou, NeedsYouFile, QueueTabCount } from "@/lib/api";
import { formatDate, plural } from "@/lib/format";
import { needsCount, type useNeedsYou } from "@/lib/needs-you";
import { useMedia } from "@/lib/use-media";
import { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { EARLIER, queueLabel } from "./queue-score";
import { ScoreWords, TierWords } from "./submission/triage";

export function QueueViews({ tabs, tab, needs, selectTab }: {
  tabs: QueueTabCount[];
  tab: string;
  needs?: number;
  selectTab: (key: string) => void;
}) {
  const { replace } = useUrlState();
  const narrow = useMedia("(width < 74rem)");
  const stages = tabs.filter(t => t.key !== "bound" && t.key !== "closed");
  const history = tab === "bound" || tab === "closed" || tab === "all";
  const allCount = tabs.reduce((total, t) => total + t.count, 0);
  const options = (items: QueueTabCount[]) => items.map(t =>
    <option key={t.key} value={t.key}>{t.label} {t.count}</option>);
  const past = <>
    {options(tabs.filter(t => t.key === "bound" || t.key === "closed"))}
    <option value="all">All {allCount}</option>
  </>;
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2">
      {needs !== undefined && <TabNav label="Your files" current={tab} onSelect={() => replace({})}
        items={[{ key: "needs_you", label: "Needs you", count: needs, waiting: true }]} />}
      {needs !== undefined && narrow ? (
        <NativeSelect aria-label="Other views" value={tab === "needs_you" ? "" : tab}
          className="min-w-0 flex-1 sm:flex-none" onChange={event => selectTab(event.target.value)}>
          <option value="" disabled>Other views</option>
          <optgroup label="By stage">{options(stages)}</optgroup>
          <optgroup label="History and all files">{past}</optgroup>
        </NativeSelect>
      ) : <>
        {needs !== undefined && <span className="type-meta text-muted-foreground">By stage</span>}
        <TabNav
          label="Queue tabs"
          current={tab}
          onSelect={selectTab}
          items={stages.map(t => ({ ...t, waiting: needs === undefined && ["arriving", "waiting"].includes(t.key) }))}
        />
        <NativeSelect
          aria-label="History and all files"
          value={history ? tab : ""}
          className={history ? "[&_select]:bg-accent [&_select]:font-semibold" : undefined}
          onChange={(event) => selectTab(event.target.value)}
        >
          <option value="" disabled>History and all files</option>
          {past}
        </NativeSelect>
      </>}
    </div>
  );
}

function Name({ file, next }: { file: NeedsYouFile; next: boolean }) {
  return (
    <Next on={next} behind bar={{ sentence: "Choose a file: click the insured’s name." }}>
      {({ tag, thing }) => (
        <Link {...thing} className={cn(nextLink, "max-w-full min-[74rem]:items-start")} to={`/submissions/${file.id}`}>
          <span className="wrap-anywhere">{file.insured || "unknown"}</span>{tag}
        </Link>
      )}
    </Next>
  );
}

function Reason({ file }: { file: NeedsYouFile }) {
  return (
    <div className="wrap-anywhere">
      <p className="type-value">{file.title}</p>
      <p className="text-body">{file.text}</p>
      {file.also.length > 0 && (
        <p className="type-meta text-muted-foreground">Also: {file.also.join(" · ")}</p>
      )}
    </div>
  );
}

const score = (file: NeedsYouFile) => file.score_state ? (
  <span className="inline-flex flex-wrap items-baseline gap-1.5">
    <ScoreWords state={file.score_state} value={file.score} figure="type-value" />
    <span className="type-meta text-muted-foreground">{file.structure === 1 ? EARLIER : queueLabel(file)}</span>
  </span>
) : "Not scored";
const tier = (file: NeedsYouFile) => file.tier ? <TierWords tier={file.tier} /> : "unknown";
const effective = (file: NeedsYouFile) => file.effective_date ? formatDate(file.effective_date) : "unknown";
const helper = columnHelper<NeedsYouFile>();

function Files({ files, label }: { files: NeedsYouFile[]; label: string }) {
  const url = useUrlState();
  const narrow = useMedia("(width < 74rem)");
  const due = label === "Needs you";
  const columns = useMemo(() => {
    const header = due ? "Why it needs you" : "Where it stands";
    const name = (file: NeedsYouFile, index: number) => <Name file={file} next={due && index === 0} />;
    if (narrow) return [helper.display({ id: "file", header, cell: ({ row }) => (
      <>
        <Reason file={row.original} />
        {name(row.original, row.index)}
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {score(row.original)}{tier(row.original)}{effective(row.original)}
        </p>
      </>
    ) })];
    return [
      helper.display({ id: "why", header, cell: ({ row }) => <Reason file={row.original} /> }),
      helper.display({ id: "insured", header: "Insured", cell: ({ row }) => name(row.original, row.index) }),
      helper.display({ id: "score", header: "Score", meta: { numeric: true }, cell: ({ row }) => score(row.original) }),
      helper.display({ id: "tier", header: "Tier", cell: ({ row }) => tier(row.original) }),
      helper.display({ id: "effective", header: "Effective", cell: ({ row }) => effective(row.original) }),
    ];
  }, [due, narrow]);
  const table = useDataTable({ columns, data: files, url, defaultSort: "", getRowId: file => file.id });
  return (
    <div className={cn(!narrow && [
      "[&_table]:table-fixed [&_tr>*:first-child]:w-[32%] [&_tr>*:nth-child(2)]:w-[23%]",
      "[&_tr>*:nth-child(3)]:w-[17%] [&_tr>*:nth-child(4)]:w-[14%] [&_td]:whitespace-normal",
    ])}>
      <DataTable table={table} label={label} />
    </div>
  );
}

function Group({ label, files, words }: { label: string; files: NeedsYouFile[]; words: string }) {
  const client = useQueryClient();
  const key = ["queue-fold", label];
  const { data } = useQuery<boolean>({ queryKey: key, queryFn: skipToken, initialData: false, gcTime: Infinity });
  const open = !!files.length && data;
  const Arrow = open ? ChevronDown : ChevronRight;
  return (
    <section className="mt-3 overflow-hidden rounded-lg border bg-card">
      <button className="flex w-full items-baseline gap-2 px-3 py-3 text-left enabled:hover:bg-accent"
        type="button" disabled={!files.length} aria-expanded={open}
        onClick={() => client.setQueryData(key, !open)}>
        <Arrow className="size-4 shrink-0 self-center" aria-hidden />
        <span className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <span className="type-section-header">{label} {files.length}</span>
          {!!files.length && <span className="type-body text-muted-foreground">{words}</span>}
        </span>
      </button>
      {open && <div className="[&_th]:h-0 [&_th]:py-0 [&_th]:border-0 [&_th]:text-[0px] [&_th]:leading-none [&>div>div]:rounded-none [&>div>div]:border-x-0 [&>div>div]:border-b-0"><Files files={files} label={label} /></div>}
    </section>
  );
}

function FileList({ files, days }: { files: NeedsYouFile[]; days: number }) {
  const due = files.filter(f => f.group === "needs_you");
  const waiting = files.filter(f => f.group === "waiting");
  const moving = files.filter(f => f.group === "moving");
  const fresh = moving.filter(f => f.stage === "triaged").length;
  const first = moving[0];
  if (!files.length) return (
    <div className="measure space-y-2 rounded-lg border bg-card p-4">
      <p><span className="type-section-header">No open file is assigned to you.</span>{" "}
        A file comes to you when somebody assigns it to you, or when you upload its email under Intake and choose “Assign to me”.</p>
      <Link className="link" to="/queue?underwriter=anyone">Show everyone's files</Link>
    </div>
  );
  return <>
    {due.length ? (
      <Files files={due} label="Needs you" />
    ) : (
      <div className="space-y-2 rounded-lg border bg-card p-4">
        <p className="type-section-header">Nothing is due on your files right now.</p>
        <p className="measure text-body">A file comes up here when a date passes or is close, when it waits for you, or when nothing has moved for {plural(days, "working day")}.</p>
        {first ? (
          <p>You could {first.stage === "triaged" ? "start" : "go on"} with <Name file={first} next /></p>
        ) : <p>{waiting.length === 1 ? "Your one file is waiting on others."
          : waiting.length === 2 ? "Both of your files are waiting on others."
          : `All ${waiting.length} of your files are waiting on others.`}</p>}
      </div>
    )}
    <Group label="Waiting on others" files={waiting}
      words="Nothing for you to do. A file comes up above as soon as it needs you, for example when its date passes." />
    <Group label="Moving" files={moving}
      words={`No date is due. New answers from brokers and finished AI checks are in here too. ${fresh} not started yet.`} />
  </>;
}

type Answer = ReturnType<typeof useNeedsYou>;

function List({ data, answer }: { data: NeedsYou; answer: Answer }) {
  const { replace } = useUrlState();
  const touch = useMedia("(pointer: coarse)");
  const area = useRef<HTMLDivElement>(null);
  const timer = useRef<number | undefined>(undefined);
  // An answer kept from the last visit can be replaced at once, even on a touch screen.
  const [shown, setShown] = useState(answer.isFetchedAfterMount ? data.files : null);
  if (!shown && answer.isFetchedAfterMount) setShown(data.files);
  const files = shown ?? data.files;
  const changed = files !== data.files;
  const busy = useCallback(() => touch || area.current?.matches(":hover") || area.current?.querySelector(":focus-visible"), [touch]);
  const cancel = () => window.clearTimeout(timer.current);
  const follow = useCallback((delay: number) => {
    cancel();
    timer.current = window.setTimeout(() => {
      if (!busy()) setShown(data.files);
    }, delay);
  }, [busy, data.files]);
  useEffect(() => {
    if (changed && !busy()) follow(0);
    return cancel;
  }, [changed, busy, follow]);
  function update() {
    cancel();
    setShown(data.files);
    requestAnimationFrame(() => area.current?.querySelector<HTMLElement>("[data-files] a, [data-files] button:enabled")?.focus());
  }
  const count = files.length;
  const due = needsCount(data.files);
  const standing = needsCount(files);
  const waiting = files.filter(f => f.group === "waiting").length;
  const { unassigned } = data;
  return <>
    {(count > 0 || unassigned > 0) && <p className="mt-2 text-body">
      {count > 0 && <>
      <span className="type-value">{count === 1 ? "1 open file is" : `${count} open files are`} assigned to you:</span>{" "}
      {standing} {standing === 1 ? "needs" : "need"} you · {waiting} waiting on others · {count - standing - waiting} moving.{" "}</>}
      {!!unassigned && <Link className="link" to="/queue?tab=to_work&underwriter=unassigned">
        {plural(unassigned, "file")} ready to start {unassigned === 1 ? "is" : "are"} assigned to nobody
      </Link>}
    </p>}
    <QueueViews tabs={data.tabs} tab="needs_you" needs={due} selectTab={tab => replace({ tab })} />
    <div ref={area} onPointerEnter={cancel} onFocus={cancel} onPointerLeave={() => follow(1000)} onBlur={() => follow(1000)}>
      <div role="status" className="my-2 grid min-h-8 items-center type-meta text-muted-foreground [&>*]:col-start-1 [&>*]:row-start-1">
        <p className={cn((!due || changed || answer.isError) && "invisible")}>Soonest effective date first. A file leaves when its reason is settled, not when you open it.</p>
        <div className="flex flex-wrap items-center gap-2">
          {changed && <>
            <span className="type-value">The list has changed.</span>
            <Button variant="outline" size="sm" onClick={update}>Update the list</Button>
          </>}
          {answer.isError && <Notice kind="failed" plain>
            Not up to date since {new Date(answer.dataUpdatedAt).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}. Trying again.
          </Notice>}
        </div>
      </div>
      <div data-files=""><FileList files={files} days={data.quiet_days} /></div>
    </div>
  </>;
}

export function NeedsYouPage({ answer }: { answer: Answer }) {
  const { replace } = useUrlState();
  return (
    <div className="w-full max-w-[1180px]">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <h1 className="type-page-title">Work queue</h1>
        <form className="relative min-w-0 flex-1 sm:max-w-72" onSubmit={event => {
          event.preventDefault();
          const q = String(new FormData(event.currentTarget).get("q")).trim();
          if (q) replace({ tab: "all", underwriter: "anyone", q });
        }}>
          <Search className="absolute top-2.5 left-3 size-4 text-muted-foreground" aria-hidden />
          <Input type="search" name="q" aria-label="Search all files" placeholder="Search all files" className="pl-9" />
        </form>
      </div>
      {answer.data ? <List data={answer.data} answer={answer} /> : answer.isError ? (
        <div className="mt-4 space-y-2">
          <Notice kind="failed" role="alert">Could not load your files: {answer.error.message}</Notice>
          <Button variant="outline" onClick={() => void answer.refetch()}>Try again</Button>{" "}
          <Link className="link" to="/queue?tab=to_work">Open To work</Link>
        </div>
      ) : <Working>Loading…</Working>}
    </div>
  );
}

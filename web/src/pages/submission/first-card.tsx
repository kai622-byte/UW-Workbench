import { skipToken, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { WhatChanged } from "@/components/what-changed";
import { Next as NextLabel, nextLink } from "@/components/next";
import { Card } from "@/components/ui/card";
import { Working } from "@/components/ui/marks";
import { Failed } from "@/components/ui/states";
import { api, type ActivityEvent, type Findings, type SubmissionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, lineCode } from "@/lib/format";
import { useNeedsYou } from "@/lib/needs-you";
import {
  beforeReview, BROKER_REQUESTS, CAME_IN, handedOff, handoffStatus, inReview, missingNames, proposedValue, QUEUE, recommendedCount, valueToCheck, waitsOnOthers,
  type Step, type StepLink,
} from "@/lib/next-step";
import { useTopicLink } from "@/lib/url-state";
import { lastChange, useLastChange, type Change } from "@/lib/what-changed";
import { cn } from "@/lib/utils";

import { stageChange } from "./decide";
import { AiCheckRow } from "./ai-check";
import { EarlierWork, ReadResults, ResultsSoFar } from "./results";
import { reviewItems } from "./overview-attention";
import { loadFindings } from "./risk/pieces";
import { waitingQuery } from "./risk/waiting";
import type { PanelProps } from "./shared";
import { activityQuery } from "./submission";

export function Way({ link, sentence, onClick }: { link: StepLink; sentence?: string; onClick?: () => void }) {
  const topic = useTopicLink("topic" in link ? link.topic : "");
  const [params] = useSearchParams();
  const files = params.get("files");
  const destination = "topic" in link ? topic(link.place) : {
    to: link.path + (files && link.path.includes("/review?") ? "&files=" + encodeURIComponent(files) : ""),
  };
  if (!sentence) return <Link className="link" {...destination}>{link.words}</Link>;
  return (
    <NextLabel on bar={{ sentence }}>
      {({ tag, thing }) => <Link className={nextLink} {...destination} {...thing} onClick={onClick}>{tag}{link.words}</Link>}
    </NextLabel>
  );
}

/** One click on what came is enough: then the next of it, or the file's own step. */
function looked(came: Change | null) {
  if (came?.value) lastChange.add(came, { value: undefined });
  else if (came?.documents) lastChange.add(came, { documents: false });
}

function Row({ step, claim, first, onFollow }: { step: Step; claim?: PanelProps["claim"]; first?: boolean; onFollow?: () => void }) {
  const Heading = first ? "h2" : "h3";
  return (
    <div className={cn("flex flex-wrap items-center gap-x-5 gap-y-2 rounded-md",
      (step.claim || step.link) && !step.held && "bg-muted p-3")}>
      <div className="min-w-0 space-y-1">
        <Heading className={first ? "type-section-header" : "type-subheading"}>{step.heading}</Heading>
        <p className="measure">{step.sentence}</p>
        {step.note && <p className="measure type-meta">{step.note}</p>}
      </div>
      {step.claim && claim?.(step.sentence)}
      {step.link && <Way link={step.link} sentence={step.held || step.plain ? undefined : step.bar ?? step.sentence} onClick={onFollow} />}
    </div>
  );
}

function Reason({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const [clipped, setClipped] = useState(false);
  const reason = useRef<HTMLParagraphElement>(null);
  useLayoutEffect(() => {
    const element = reason.current;
    if (open || !element) return;
    const measure = () => setClipped(element.scrollHeight > element.clientHeight);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [open, text]);
  return (
    <div>
      <p ref={reason} className={cn("measure wrap-anywhere", !open && "line-clamp-2")}>Reason: {text}</p>
      {!open && clipped && <button className="link" onClick={() => setOpen(true)}>Show all</button>}
    </div>
  );
}

function actor(event?: ActivityEvent) {
  return event?.actor_type === "user" ? event.actor_name : null;
}

function Started({ submission: s, event }: { submission: SubmissionDetail; event?: ActivityEvent }) {
  const name = actor(event);
  if (!name || !event) return <p>In review since {formatDateTime(s.stage_entered_at)}</p>;
  const prefix = "sent on without the missing information: ";
  const why = event.details.reason;
  const sent = typeof why === "string" && why.startsWith(prefix);
  return (
    <>
      <p>{sent ? "Sent on to review" : "Risk review started"} by {name} on {formatDateTime(event.occurred_at)}</p>
      {sent && <Reason text={why.slice(prefix.length)} />}
    </>
  );
}

function OpenItems({ findings, omit, ask }: { findings: Findings; omit: Findings["missing"][number] | null; ask: boolean }) {
  const { checks, missing } = reviewItems(findings, omit);
  const items = [...checks, ...missing.map((item) => item.label)];
  const [all, setAll] = useState(false);
  if (!items.length) return <p>{omit ? "Nothing else is open." : "No open findings."}</p>;
  return (
    <div className="space-y-1">
      <h3 className="type-subheading">Still open ({items.length})</h3>
      <ul className="list-disc space-y-1 pl-5">
        {(all ? items : items.slice(0, 4)).map((text, i) => <li key={i}>{text}</li>)}
      </ul>
      <div className="flex flex-wrap gap-x-4">
        {!all && items.length > 4 && <button className="link" onClick={() => setAll(true)}>Show {items.length - 4} more</button>}
        {ask && missing.length > 0 && <Way link={BROKER_REQUESTS} />}
      </div>
    </div>
  );
}

function Next(props: PanelProps) {
  const { submission: s, claim, can, decided } = props;
  const { user } = useAuth();
  const client = useQueryClient();
  const [opened] = useState(Date.now);
  const review = s.stage === "in_review";
  const since = decided?.started ? decided.at : null;
  const again = (start: number | null, pending: boolean) =>
    start !== null && pending && Date.now() - start + 1500 <= 20_000 ? 1500 : false;
  const triage = useQuery({
    queryKey: ["triage", s.id], queryFn: () => api.triage(s.id),
  });
  const handoff = useQuery({
    queryKey: ["handoff", s.id], queryFn: () => api.handoff(s.id), enabled: review,
    refetchInterval: ({ state: { data } }) => again(since ?? opened, data?.version_number === null && !data.waiting),
  });
  const activity = useQuery({ ...activityQuery(s.id), enabled: review });
  const findings = useQuery({ queryKey: ["findings", s.id], queryFn: () => loadFindings(s.id) });
  const waiting = useQuery(waitingQuery(s.id));
  const w = waiting.data?.current;
  const wait = waitsOnOthers(waiting.data);
  // The contradicted values they were led to, kept by this window until one is decided (`pages/Review.tsx`).
  const queryKey = ["looked", s.id, "values"];
  const { data: seen = [] } = useQuery<string[]>({ queryKey, queryFn: skipToken, gcTime: Infinity });
  const value = review ? proposedValue(findings.data, seen) : valueToCheck(s, findings.data, seen);
  const recommended = recommendedCount(handoff.data);
  const came = useLastChange(s.id);
  const step = came?.documents ? CAME_IN : waiting.isPending || findings.isPending || triage.isPending ? null : review
    ? inReview(s, user?.id, { value, wait, recommended })
    : beforeReview(s, user?.id, { value, wait, missing: missingNames(triage.data) });
  const triageLink = useTopicLink("triage");
  const manage = useTopicLink("findings");
  const suggestions = triage.data?.lines.filter((line) => line.decline_suggested);
  return (
    <>
      {review && (
        <div className="space-y-1">
          <h2 className="type-section-header" tabIndex={-1}>Continue review</h2>
          <Started submission={s} event={stageChange(activity.data, s.stage)} />
          {decided?.already && <p>This review had already been started.</p>}
          {activity.isError && <Failed verb="find out" what="who did this" error={activity.error} retry={activity.refetch} />}
        </div>
      )}
      {review && findings.isError && step !== CAME_IN ? <Failed what="findings" error={findings.error} retry={findings.refetch} />
        : step ? <Row step={step} claim={claim} first={!review} onFollow={() => {
          looked(came);
          if (value && step.sentence === value.label) client.setQueryData(queryKey, [...seen, value.field]);
        }} /> : <Working>Loading…</Working>}
      {waiting.isError && <Failed verb="check" what="whether this file waits on somebody" error={waiting.error} retry={waiting.refetch} />}
      {review && (
        <>
          {findings.data && !findings.isError && (
            <OpenItems findings={findings.data} omit={value && step?.sentence === value.label ? value : null} ask={can("copy_draft")} />
          )}
          {w && (
            <div>
              <h3 className="type-subheading">Waiting on {w.party_words}</h3>
              <p>{w.thing && `${w.thing} · `}Since {formatDate(w.since)}
                {w.due_on && ` · Due ${formatDate(w.due_on)}`}{w.overdue && " (overdue)"}</p>
              {can("set_waiting_on") && <Link className="link" {...manage("waiting")}>Manage wait</Link>}
            </div>
          )}
          {!!suggestions?.length && (
            <div>
              <h3 className="type-subheading">Guide suggestion</h3>
              {suggestions.map(({ line }) => (
                <p key={line}>The guide suggests declining {lineCode(line)}.{" "}
                  <Link className="link" {...triageLink(`line-${line}`)}>Review {lineCode(line)} in Triage</Link>
                </p>
              ))}
            </div>
          )}
          <AiCheckRow {...props} />
          {handoffStatus(s).clear && <p className="type-meta">Open items do not stop the hand-off.</p>}
          <ResultsSoFar submission={s} />
          <EarlierWork submission={s} since={stageChange(activity.data, s.stage)} />
        </>
      )}
    </>
  );
}

/** What a file handed off still needs of its underwriter, by the reasons of their list, then the way to the next. */
function AfterHandOff({ submission: s, mine }: { submission: SubmissionDetail; mine: boolean }) {
  const client = useQueryClient();
  const came = useLastChange(s.id);
  const list = useNeedsYou(useAuth().user, false);
  const row = mine ? list.data?.files.find((f) => f.id === s.id) : undefined;
  // An answer from before the hand-off names what it has settled.
  const old = !!row && row.stage !== s.stage;
  // The pages looked at, kept by this window for the day.
  const queryKey = ["looked", s.id, list.data?.today];
  const { data: seen = [] } = useQuery<string[]>({ queryKey, queryFn: skipToken, gcTime: Infinity });
  const step = handedOff({ ...came, work: old ? [] : row?.work, seen });
  const { link } = step;
  if (mine && link === QUEUE && (old || !list.data)) {
    if (list.isError) return <Failed verb="check" what="whether this file needs you" error={list.error} retry={list.refetch} />;
    if (old || list.isLoading) return <Working>Loading…</Working>;
  }
  return <Row step={step} onFollow={() => {
    if (came?.value || came?.documents) looked(came);
    else if ("topic" in link) {
      client.setQueryData(queryKey, [...seen, link.topic]);
      // The list can know of work that what was kept of the file does not.
      void client.invalidateQueries({ predicate: (kept) => kept.queryKey[1] === s.id });
    }
  }} />;
}

export function Ended({ submission: s, can, triage }: PanelProps & { triage?: boolean }) {
  const { user } = useAuth();
  const activity = useQuery(activityQuery(s.id));
  const outcomes = useTopicLink("outcomes");
  const clearance = useTopicLink("clearance");
  if (activity.isError) return <Failed verb="find out" what="who did this" error={activity.error} retry={activity.refetch} />;
  const event = stageChange(activity.data, s.stage);
  if (activity.isPending) return <Working>Loading…</Working>;
  if (!event) return s.stage === "declined" || s.stage === "withdrawn" ? <p>On {formatDateTime(s.stage_entered_at)}.</p> : null;
  const name = actor(event);
  const mine = s.assigned_underwriter?.id === user?.id;
  const when = formatDateTime(event.occurred_at);
  const who = `${name ? " by " + name : ""} on ${when}.`;
  const result = <Link className="link" {...outcomes()}>Outcomes</Link>;
  if (s.stage === "ready_for_rating") {
    return (
      <>
        <p>Handed off ready for rating{who}</p>
        {(mine || name === user?.name) && <AfterHandOff submission={s} mine={mine} />}
        {s.flag_open && <p>{s.flag_open} <Link className="link" {...clearance()}>Clearance</Link></p>}
        <p>{can("record_outcome") ? <>When you have the outcome, record it under {result}.</> : "The outcome is recorded under Outcomes."}</p>
      </>
    );
  }
  if (s.stage === "blocked") return <p>On {when}. <Link className="link" {...clearance()}>Clearance</Link></p>;
  if (s.stage === "bound" || s.stage === "lost" || event.details.from_stage === "ready_for_rating")
    return <><p>Recorded{who}</p>{result}</>;
  return (
    <>
      <p>{triage ? s.stage_label + who : `${name ? "By " + name + " on" : "On"} ${when}.`}</p>
      {typeof event.details.reason === "string" && <Reason text={event.details.reason} />}
      {triage && (mine || (!s.assigned_underwriter && name === user?.name)) && <Way link={QUEUE} sentence={s.stage_label + "."} />}
    </>
  );
}

/** What a click brought, or the documents that came: their link stands here only while the file has no box for it. */
export function Arrived({ submission: s, step }: { submission: SubmissionDetail; step?: boolean }) {
  const came = useLastChange(s.id);
  if (came?.started) return <ReadResults submission={s} change={came} />;
  if (!came?.documents || ["triaged", "in_review", "ready_for_rating"].includes(s.stage)) return null;
  return <> <Way link={CAME_IN.link} sentence={step ? CAME_IN.sentence : undefined} onClick={() => looked(came)} /></>;
}

export function FirstCard(props: PanelProps) {
  const { id, stage, stage_label } = props.submission;
  // A file still arriving has no step of its own, but the broker's answer can come to it all the same.
  if (["received", "extracted", "cleared"].includes(stage))
    return <WhatChanged file={id} at="overview"><Arrived submission={props.submission} step /></WhatChanged>;
  const heading = stage === "blocked" ? "Blocked at clearance" : stage_label;
  return (
    <Card aria-label="Next step" className="space-y-3 wrap-anywhere p-4">
      <WhatChanged file={id} page="overview" at="overview">
        <Arrived submission={props.submission} />
      </WhatChanged>
      {stage === "triaged" || stage === "in_review" ? <Next {...props} /> : (
        <>
          <h2 tabIndex={-1} className="type-section-header">{heading}</h2>
          <Ended {...props} />
        </>
      )}
    </Card>
  );
}

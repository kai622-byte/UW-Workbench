import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router";

import { Notice, NoticeList, Working } from "@/components/ui/marks";
import { Value } from "@/components/what-changed";
import { api, failureWords, type ActivityEvent, type Handoff, type SubmissionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { firstLower, formatDateTime, plural } from "@/lib/format";
import { recommendedCount } from "@/lib/next-step";
import { useTopicLink } from "@/lib/url-state";
import { lastChange, openWords, useLastChange, type Change } from "@/lib/what-changed";

import { loadFindings } from "./risk/pieces";
import { activityQuery } from "./submission";

type Props = { submission: SubmissionDetail };
const endorsements = (id: string) => ({ queryKey: ["handoff", id], queryFn: () => api.handoff(id) });
const list = new Intl.ListFormat("en-GB");

export function Arrived({ submission }: Props) {
  const change = useLastChange(submission.id);
  const files = useTopicLink("files");
  if (change?.documents) return <> <Link className="link" {...files()}>Open the documents</Link></>;
  return change?.started ? <ReadResults submission={submission} change={change} /> : null;
}

function ReadResults({ submission: { id }, change }: Props & { change: Change }) {
  const { time, seen } = change;
  const [late, setLate] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLate(true), time + 20_000 - Date.now());
    return () => clearTimeout(timer);
  }, [time]);

  // Observe the same readings as Continue review, including its existing retry intervals.
  const handoff = useQuery(endorsements(id));
  const triage = useQuery({ queryKey: ["triage", id], queryFn: () => api.triage(id) });
  const findings = useQuery({ queryKey: ["findings", id], queryFn: () => loadFindings(id) });
  const h = handoff.dataUpdatedAt >= time ? handoff.data : undefined;
  const t = triage.dataUpdatedAt >= time ? triage.data : undefined;
  const open = findings.dataUpdatedAt >= time ? findings.data?.needs_attention : undefined;
  const count = recommendedCount(h);
  const pending = h && count === null && !h.waiting;

  useEffect(() => {
    const results: Change["results"] = {};
    if (count !== null) results.endorsements = count
      ? [" ", { now: `${plural(count, "endorsement")} recommended.` }] : [" No endorsement is recommended."];
    results.cost = [" No AI was started and nothing was charged."];
    if (open != null && t) {
      const same = seen.open === open && !!t.score && t.score.id === seen.triage?.score?.id;
      results.open = [same ? " Tier, score and open items are unchanged." : " " + openWords(open)];
    }
    if (pending) results.pending = [late ? " Not there yet: endorsement recommendations." : " Endorsement recommendations have been started."];
    if (JSON.stringify(results) !== JSON.stringify(change.results)) lastChange.add(change, { results });
  }, [change, count, late, open, pending, seen, t]);
  return null;
}

function recommendations(h: Handoff) {
  if (h.waiting) return h.waiting.replace(/\.?$/, ".");
  const count = recommendedCount(h);
  if (count === null) return "Endorsements: not run yet.";
  const lines = h.lines.filter((line) => line.selections.some(({ selection }) => selection.recommended));
  const words = count ? `${plural(count, "endorsement")} recommended on ${plural(lines.length, "line")}`
    : "No endorsement recommended";
  const incomplete = h.lines.filter((line) => line.could_not_evaluate.length).map((line) =>
    `; incomplete for ${line.label}: ${list.format(line.could_not_evaluate_labels.map(firstLower))} missing`);
  return words + incomplete.join("") + ".";
}

export function ResultsSoFar({ submission }: Props) {
  const result = useQuery(endorsements(submission.id));
  if (result.isPending) return <Working>Loading…</Working>;
  const refresh = <button className="link" onClick={() => void result.refetch()}>Refresh</button>;
  return <div>
    <h3 className="type-subheading">Results so far</h3>
    {result.isError ? <Notice kind="failed">Could not load endorsements. {failureWords(result.error)} {refresh}</Notice>
      : <p>{recommendations(result.data)} {refresh}</p>}
    {!result.isError && !!result.data.stale?.length && (
      <NoticeList className="mt-2" aria-label="Decisions that may no longer hold" items={result.data.stale.map((text) => ({ kind: "waiting", text }))} />
    )}
  </div>;
}

export function EarlierWork({ submission: s, since }: Props & { since?: ActivityEvent }) {
  const { user } = useAuth();
  const change = useLastChange(s.id);
  const activity = useQuery(activityQuery(s.id));
  const [all, setAll] = useState(false);
  if (!activity.data) return null;
  const start = Date.parse(since?.occurred_at ?? s.stage_entered_at);
  const entries = activity.data.filter((e) => e.actor_type === "user" && Date.parse(e.occurred_at) > start
    && e.action !== "rules.evaluated" && e.action !== "feedback.given" && e.action !== "agent.run_started"
    && (e.action !== "triage.scored" && e.action !== "handoff.recommended" || e.details.trigger === "rescore"));
  const latest = change && activity.dataUpdatedAt >= change.time
    ? entries.find((e) => e.actor_name === user?.name && change.entry?.test(e.action)) : undefined;
  return <div className="space-y-1">
    <h3 className="type-subheading">Earlier work ({entries.length})</h3>
    {!entries.length && <p>Nothing recorded yet. What you confirm, request or decide is kept here.</p>}
    <ol>{(all ? entries : entries.slice(0, 3)).map((e) =>
      <li key={e.id}>{e === latest ? <Value mark={{ now: e.summary }} /> : e.summary}{" "}
        <span className="type-meta">{e.actor_name}, {formatDateTime(e.occurred_at)}</span>
      </li>)}</ol>
    {!all && entries.length > 3 && <button className="link" onClick={() => setAll(true)}>Show {entries.length - 3} more</button>}
  </div>;
}

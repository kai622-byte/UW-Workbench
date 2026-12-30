import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { Notice, NoticeList, Working } from "@/components/ui/marks";
import { Value } from "@/components/what-changed";
import { api, failureWords, type ActivityEvent, type Handoff, type SubmissionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { firstLower, formatDateTime, plural } from "@/lib/format";
import { recommendedCount } from "@/lib/next-step";
import { changed, figures, followed, lastChange, openWords, useLastChange, type Change, type Words } from "@/lib/what-changed";

import { loadFindings } from "./risk/pieces";
import { activityQuery } from "./submission";

type Props = { submission: SubmissionDetail };
const endorsements = (id: string) => ({ queryKey: ["handoff", id], queryFn: () => api.handoff(id) });
const list = new Intl.ListFormat("en-GB");

export function Arrived({ submission }: Props) {
  const change = useLastChange(submission.id);
  return change?.started ? <ReadResults submission={submission} change={change} /> : null;
}

function ReadResults({ submission: { id, document_count }, change }: Props & { change: Change }) {
  const { time, seen } = change;
  const [late, setLate] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLate(true), time + 20_000 - Date.now());
    return () => clearTimeout(timer);
  }, [time]);

  // Observe the same readings as Continue review, including its existing retry intervals.
  const handoff = useQuery(endorsements(id));
  const summary = useQuery({ queryKey: ["summary", id], queryFn: () => api.summary(id) });
  const triage = useQuery({ queryKey: ["triage", id], queryFn: () => api.triage(id) });
  const findings = useQuery({ queryKey: ["findings", id], queryFn: () => loadFindings(id) });
  const h = handoff.dataUpdatedAt >= time ? handoff.data : undefined;
  const s = summary.dataUpdatedAt >= time ? summary.data : undefined;
  const t = triage.dataUpdatedAt >= time ? triage.data : undefined;
  const open = findings.dataUpdatedAt >= time ? findings.data?.needs_attention : undefined;
  const count = recommendedCount(h);
  const flags = t?.flags;
  const waiting: string[] = [];
  if (s?.model_configured) {
    if (document_count && flags?.playbook_version && !flags.read_at) waiting.push("document checks");
    if (!s.summary) waiting.push("a summary");
  }
  if (h && count === null && !h.waiting) waiting.push("endorsement recommendations");
  const pending = list.format(waiting);

  useEffect(() => {
    const results: Change["results"] = {};
    let marks = change.marks;
    if (count !== null) results.endorsements = count
      ? [" ", { now: `${plural(count, "endorsement")} recommended.` }] : [" No endorsement is recommended."];
    if (s?.summary && s.summary.id !== seen.summary) results.summary = [" ", { now: "a summary." }];
    if (flags?.read_at && flags.read_at !== seen.triage?.flags?.read_at) {
      const prior = new Set(seen.triage?.flags?.passages.filter((p) => p.counted).map((p) => p.key));
      const added = flags.passages.filter((p) => p.counted && !prior.has(p.key) && p.spotted.some((s) => s.counts));
      const counts = ["red", "green"].flatMap((colour) => {
        const n = added.filter((p) => p.colour === colour).length;
        return n ? [plural(n, colour + " flag")] : [];
      });
      const checks: Words = [` Documents checked against the playbook: ${list.format(counts) || "no flag"} counted.`];
      if (counts.length && t?.earlier[0]?.id === seen.triage?.score?.id && t?.score) {
        const [values, more] = figures(seen, { triage: t });
        const moved = changed(values);
        checks.push(...followed(moved, more));
        marks = { ...marks, ...moved };
      }
      results.checks = checks;
    }
    if (open != null) results.open = [" " + openWords(open)];
    if (pending) results.pending = [late ? ` Not there yet: ${pending}.`
      : ` ${pending[0]!.toUpperCase()}${pending.slice(1)} ${pending === "a summary" ? "has" : "have"} been started.`];
    if (JSON.stringify(results) !== JSON.stringify(change.results)) lastChange.add(change, { results, marks });
  }, [change, count, flags, late, open, pending, s, seen, t]);

  function refresh() {
    void handoff.refetch();
    void summary.refetch();
    void triage.refetch();
    void findings.refetch();
  }
  return late && pending ? <> <button className="link" onClick={refresh}>Refresh</button></> : null;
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
    && e.action !== "rules.evaluated" && e.action !== "feedback.given"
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

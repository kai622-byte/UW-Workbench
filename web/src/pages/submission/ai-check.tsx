import { useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { CircleDollarSign } from "lucide-react";
import { useContext, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router";

import { Next, NextVisible } from "@/components/next";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Working } from "@/components/ui/marks";
import { Failed, Loading } from "@/components/ui/states";
import { Marks, Unsaved, WhatChanged } from "@/components/what-changed";
import { aboutScore, belowScore, checkChanged, costs, partName, partWords, rowWords, runningWords, scoreLabel, startWords, unfinished, useCheck } from "@/lib/ai-check";
import { api, ApiError, failureWords, type AiCheck, type CheckPart, type SubmissionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { missingNames, stillOpen } from "@/lib/next-step";
import { useTopicLink } from "@/lib/url-state";
import { NotSaved } from "@/lib/use-change";
import { lastChange, scoreText, useLastChange } from "@/lib/what-changed";

import { refusedHere, type PanelProps } from "./shared";

export function ScoreLabel({ file }: { file: string }) {
  const check = useCheck(file);
  if (!check.isSuccess) return null;
  return <span className="text-xs text-muted-foreground"><Marks file={file} of="label" now={scoreLabel(check.data)} /></span>;
}

export function BelowScore({ submission: s, score, overview }: { submission: SubmissionDetail; score: string; overview?: boolean }) {
  const check = useCheck(s.id);
  const where = s.stage === "in_review" && overview ? "overview" : ["in_review", "triaged"].includes(s.stage) ? "triage" : "left";
  const words = check.isError ? where !== "overview" && "Could not load the AI check." : check.data && belowScore(check.data, score, where);
  return words ? <p className="text-xs text-muted-foreground">{words}</p> : null;
}

function useFigures(id: string) {
  const { data } = useQuery({ queryKey: ["triage", id], queryFn: () => api.triage(id) });
  const value = data?.structure === 2 ? data.score : null;
  return {
    score: value?.state === "scored" ? scoreText(value) : null,
    missing: value?.state === "needs_information" ? missingNames(data) || "more information" : undefined,
    declines: value?.state === "decline_suggested",
    flagsAt: data?.flags?.passages.some(p => p.counted && p.spotted.length) ? "playbook-flags" : "score",
  };
}

export function Preliminary({ file, open, named, warnings }: { file: string; open?: number; named: number; warnings: number }) {
  const { score } = useFigures(file);
  const { data } = useCheck(file);
  const words = stillOpen(open, data?.gap ? score : null, named, warnings);
  return words && <p className="w-full">{words}</p>;
}

export function StopsCheck({ file, action }: { file: string; action: string }) {
  return useCheck(file).data?.running ? <p className="w-full">The AI check is still running. {action} stops it, and what it has cost so far is still charged.</p> : null;
}

export function AiCheckRow({ submission: s, can }: PanelProps) {
  const query = useCheck(s.id);
  const figures = useFigures(s.id);
  const topic = useTopicLink("agent"), triage = useTopicLink("triage");
  const { user } = useAuth();
  if (query.isError) return <Failed what="the AI check" error={query.error} retry={() => void query.refetch()} />;
  const c = query.data;
  if (!c) return <Loading what="the AI check" />;
  const may = can("run_agent"), flags = c.red + c.green;
  const runs = c.id && (c.gap !== "incomplete" || c.parts.some(p => ["casualty", "property"].includes(p.part) && p.state !== "unavailable"));
  const link = c.running ? "See the progress" : may && c.ai_on && unfinished(c).length ? "See what it does and costs" : runs && "What the agents found";
  return <div className="space-y-1 border-t border-subtle pt-3">
    <h3 className="type-subheading">AI check</h3>
    <p>{rowWords(c, figures.score, figures, may, user?.id)}</p>
    <div className="flex flex-wrap gap-x-4 gap-y-1 empty:hidden">
      {link && <Link className="link" {...topic()}>{link}</Link>}
      {!c.running && flags > 0 && <Link className="link" {...triage(figures.flagsAt)}>{flags === 1 ? "The flag" : "The flags"} in Triage</Link>}
    </div>
  </div>;
}

const AGAIN = { casualty: "Run the casualty agent", property: "Run the property agent", playbook: "Check the documents", summary: "Write the summary" };
type Start = (parts: CheckPart[], again: boolean, button: HTMLButtonElement) => void;

function PaidButton({ parts, again, disabled, start, words, cost }: { cost: string; parts: CheckPart[]; again: boolean; disabled: boolean; start: Start; words: string }) {
  const visible = useContext(NextVisible);
  const button = useRef<HTMLButtonElement>(null);
  const shown = useRef(0);
  useLayoutEffect(() => {
    const opened = () => { shown.current = performance.now(); };
    opened();
    const fold = button.current?.closest("details");
    fold?.addEventListener("toggle", opened);
    return () => fold?.removeEventListener("toggle", opened);
  }, [visible, disabled, words]);
  return <Button ref={button} aria-describedby={cost} disabled={disabled} className="h-auto min-h-9 max-w-full py-1 whitespace-normal" onClick={e => {
    if (e.detail > 1 || (e.detail && performance.now() - shown.current < 600)) return;
    start(parts, again, e.currentTarget);
  }}><CircleDollarSign aria-hidden />{words} (paid)</Button>;
}

function Offer({ check: c, score, start, disabled }: { check: AiCheck; score: string | null; start: Start; disabled: boolean }) {
  const id = useId();
  const todo = unfinished(c).map(p => p.part);
  const done = c.parts.filter(p => !p.unavailable && (p.state === "done" || p.state === "review")).map(p => p.part);
  const { lead, steps } = startWords(c, score);
  const price = (parts: CheckPart[], again: boolean) => <ul id={id + (again ? "-again" : "-cost")} className="space-y-1 text-sm text-muted-foreground">
    {costs(c, parts, again).map(line => <li key={line}>{line}</li>)}
  </ul>;
  return <>
    {!!todo.length && <>
      <p>{lead}</p>
      <ol className="list-decimal space-y-1 pl-5">{steps.map(line => <li key={line}>{line}</li>)}</ol>
      <p>The AI decides nothing and changes no value in the file.</p>
      <Next on paid bar={{ sentence: "The AI check is optional and costs money.", go: "See its button and what it costs" }}>
        {({ thing }) => <div {...thing} tabIndex={-1} className="space-y-2">
          <PaidButton cost={id + "-heading " + id + "-cost"} parts={todo} again={false} disabled={disabled} start={start} words={c.id ? "Run the AI check again" : "Run the AI check"} />
          <h3 id={id + "-heading"} className="type-subheading">What it costs</h3>
          {price(todo, false)}
        </div>}
      </Next>
    </>}
    {!!done.length && <details className="space-y-3">
      <summary className="link cursor-pointer">Run a part again</summary>
      <div className="flex flex-wrap gap-2">{done.map(name => {
        const action = name === "playbook" && c.unchecked === "no_documents" ? "Check what was found outside" : AGAIN[name];
        return <PaidButton key={name} cost={id + "-again"} parts={[name]} again disabled={disabled} start={start} words={action + " again"} />;
      })}</div>
      {price(done, true)}
    </details>}
  </>;
}

function Parts({ check: c, offer, flagsAt }: { check: AiCheck; offer: boolean; flagsAt: string }) {
  const triage = useTopicLink("triage"), overview = useTopicLink("overview");
  const parts = c.id || c.parts.some(p => p.stands) ? c.parts : offer ? c.parts.filter(p => p.state !== "missing") : [];
  const count = c.red + c.green;
  return parts.length ? <ul className="space-y-1">{parts.map(p =>
    <li key={p.part}><span className="type-label">{partName(p).slice(4).replace(/^./, c => c.toUpperCase())}: </span>
      {p.state === "working" ? <Working>Working</Working> : p.state === "empty" ? partWords(c, p) : <span>{partWords(c, p)}</span>}
      {p.part === "playbook" && p.state === "done" && count > 0 && <> <Link className="link" {...triage(flagsAt)}>See {count === 1 ? "it" : "them"} in Triage</Link></>}
      {p.part === "summary" && p.state === "done" && <> <Link className="link" {...overview("summary")}>Read it on the Overview</Link></>}
    </li>)}</ul> : null;
}

function refresh(client: QueryClient, id: string) {
  return client.invalidateQueries({ predicate: ({ queryKey: [key, file] }) =>
    (file === id && key !== "ai-check") || key === "submissions" });
}

function announce(client: QueryClient, file: string, stage: SubmissionDetail["stage"], before: AiCheck, current: AiCheck) {
  // A colleague can end the review between polls. Read the refreshed file before replacing a decision.
  const latest = client.getQueryState<SubmissionDetail>(["submission", file]);
  if (latest?.status === "error" || (latest?.data?.stage ?? stage) !== "in_review") return;
  // A recovered response and the file watcher can see the same finish.
  if (!current.id || lastChange.get()?.check === current.id) return;
  lastChange.set({ file, check: current.id, version: current.version, time: Date.now(), at: "agent/check", followed: [], seen: {}, ...checkChanged(before, current) });
}

export function AiCheckCard({ submission: s, can }: PanelProps) {
  const query = useCheck(s.id), client = useQueryClient();
  const { score, flagsAt } = useFigures(s.id);
  const overview = useTopicLink("overview");
  const { user } = useAuth();
  const heading = useRef<HTMLHeadingElement>(null);
  const locked = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ failure: NotSaved; focus: boolean } | null>(null);
  if (query.isError) return <Failed what="the AI check" error={query.error} retry={() => void query.refetch()} />;
  const c = query.data;
  if (!c) return <Loading what="the AI check" />;
  const review = s.stage === "in_review";
  const why = !c.running && aboutScore(c, score, review);
  const refusal = s.stage === "triaged" ? "The AI check can run once the review has started."
    : !review ? !c.id && "The AI check was not run on this file."
    : !c.ai_on ? "Not available here: AI is off. The review and the hand-off work without it."
    : !can("run_agent") && (refusedHere(s, ["run_agent"]) || "Your access does not include starting the AI check.");
  const offer = review && !refusal && !c.running;

  const start: Start = async (parts, again, button) => {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError(null);
    const queryKey = ["ai-check", s.id];
    const previous = lastChange.get();
    let refused = false;
    let message = "";
    let result: AiCheck | undefined;
    try {
      result = await api.startAiCheck(s.id, parts, c.id, again);
      await client.cancelQueries({ queryKey });
      client.setQueryData(queryKey, result);
    } catch (e) {
      refused = e instanceof ApiError && e.status < 500 && e.hasDetail;
      const look = async () => {
        await client.cancelQueries({ queryKey });
        const fresh = await query.refetch();
        return fresh.isSuccess ? fresh.data : undefined;
      };
      result = await look();
      if (!refused && (!result || result.id === c.id)) {
        await new Promise(resolve => setTimeout(resolve, 3000));
        result = await look();
      }
      if (refused && !result?.running) message = "Nothing was started. " + failureWords(e);
      else if (result && result.id === c.id) message = "Nothing was started so far. The workbench did not answer. You can try again: it starts only once.";
    }
    if (result?.id && result.id !== c.id) {
      if (!refused && previous?.file === s.id && previous.check && lastChange.get()?.time === previous.time) {
        lastChange.set(null);
      }
      await refresh(client, s.id);
      if (!result.running && heading.current) announce(client, s.id, s.stage, c, result);
    }
    locked.current = false;
    setBusy(false);
    const focus = document.activeElement === document.body || document.activeElement === button;
    if (message) setError({ failure: new NotSaved(message), focus });
    else if (result && focus) heading.current?.focus({ preventScroll: true });
  };
  return <Card>
    <CardHeader><CardTitle ref={heading} tabIndex={-1}>AI check</CardTitle></CardHeader>
    <CardContent className="measure space-y-3">
      {why && <p>{why}</p>}
      {c.running ? <p>{runningWords(c, user?.id)}</p> : refusal && <p>{refusal}</p>}
      <Parts check={c} offer={offer} flagsAt={flagsAt} />
      <WhatChanged at="agent/check" file={s.id} />
      <Unsaved error={error?.failure ?? null} focus={error?.focus} />
      {busy && <Working>Starting</Working>}
      {offer && <Offer check={c} score={score} disabled={busy} start={start} />}
      {review && <Link className="link inline-block" {...overview()}>Back to the review</Link>}
    </CardContent>
  </Card>;
}

export function AiCheckWatch({ submission: { id, version, stage }, shown }: { submission: SubmissionDetail; shown: string }) {
  // A file still arriving has no check to ask for.
  const { data } = useCheck(id, true, !["received", "extracted", "cleared"].includes(stage));
  const client = useQueryClient();
  const previous = useRef<AiCheck>(undefined);
  const change = useLastChange(id);
  // The end of a check is told where it was started; all other news on the overview.
  const here = change?.at === shown + "/check";
  const row = useTopicLink(here ? shown : "overview")();
  useEffect(() => {
    if (!data) return;
    const before = previous.current;
    previous.current = data;
    if (before === data) return;
    const ended = before && !data.running && data.id && (before.running || before.id !== data.id);
    const ready = data.version > version || ended ? refresh(client, id) : Promise.resolve();
    if (ended) void ready.then(() => { if (previous.current === data) announce(client, id, stage, before, data); });
  }, [data, client, id, version, stage]);
  useEffect(() => {
    if (data && version > data.version) void client.invalidateQueries({ queryKey: ["ai-check", id] });
  }, [data, client, id, version]);
  // Where the row stands, it says first whether it is in the window.
  const away = change?.line ? change.line === "unread" : shown !== "overview" && !here;
  const slot = change?.bar && away && document.getElementById("next-bar");
  return <>
    <span role="status" className="sr-only">{data?.running && "The AI check is running."}</span>
    {slot && createPortal(<div className="order-first flex flex-wrap items-center gap-x-4 rounded-lg border bg-card px-3 py-2">
      <span>{change.bar}</span><Link {...row} to={`/submissions/${id}${row.to}`} className="link"
        onClick={() => lastChange.add(change, { line: "asked" })}>See what changed</Link>
      <button className="link" onClick={() => lastChange.add(change, { line: "closed" })}>Close</button>
    </div>, slot)}
  </>;
}

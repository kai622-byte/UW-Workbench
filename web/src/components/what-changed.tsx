import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router";

import { Notice } from "@/components/ui/marks";
import { follow, type NotSaved } from "@/lib/use-change";
import { fullStop, lastChange, useLastChange, type Change, type Mark, type Words } from "@/lib/what-changed";

export function Value({ mark: { was, now }, children }: { mark: Mark; children?: ReactNode }) {
  return <>
    {was === undefined ? "New: " : <>
      <span className="sr-only">before </span><del className="text-muted-foreground">{was}</del>
      <span className="sr-only">, now</span>{" "}
    </>}
    <ins className={children ? "inline-flex items-center no-underline" : "rounded bg-accent px-0.5 font-semibold text-foreground no-underline"}>{children ?? now}</ins>
  </>;
}

export function Marks({ file, of, now, children }: { file: string; of: string; now: string; children?: ReactNode }) {
  const mark = useLastChange(file)?.marks[of];
  return mark?.now === now ? <Value mark={mark}>{children}</Value> : children ?? now;
}

const messages = {
  waiting: " The score is being worked out again.",
  unscored: " The value is saved, but the score could not be worked out.",
  failed: " The new score is not there yet.",
};

function Say({ words, file }: { words: Words; file?: string }) {
  const { search, key } = useLocation();
  const params = new URLSearchParams(search);
  params.set("topic", "triage");
  return words.map((word, i) => typeof word === "string" ? word : (
    <span key={i}>
      <Value mark={word} />
      {file && word.why && <> <Link className="link" to={`/submissions/${file}?${params}#line-${word.why}`}
        state={{ topicLink: key }}>See why</Link></>}
    </span>
  ));
}

function Results({ change }: { change: Change }) {
  // Stable keys let the live region insert a late result without repeating the others.
  return Object.entries(change.results ?? {}).map(([name, words]) =>
    <span key={name}><Say words={words} /></span>);
}

export function SpokenChange() {
  const file = useLocation().pathname.match(/^\/submissions\/([^/]+)/)?.[1];
  const change = useLastChange(file);
  if (!file) return null;
  const assigned = change?.marks.assigned;
  const after = change?.followed;
  return (
    <div role="status" aria-atomic="false" className="sr-only">
      {change && <p key={change.time}><Say words={change.did.length || !assigned ? change.did : ["Underwriter: ", assigned, fullStop(assigned.now)]} /></p>}
      {change?.results && <Results change={change} />}
      {after && after !== "waiting" && <p>{Array.isArray(after) ? <Say words={after} /> : messages[after]}</p>}
    </div>
  );
}

export function WhatChanged({ file, page, at, children, className }: {
  file: string; page?: string; at?: string; children?: ReactNode; className?: string;
}) {
  const change = useLastChange(file);
  if (!change?.did.length) return null;
  const inPlace = (at ?? page) === change.at;
  if (change.bar && !inPlace && page !== "overview") return null;
  if (!inPlace && (!page || change.at === "header" || page === change.at.split("/")[0])) return null;
  return <Row key={change.time} change={change} here={inPlace && !change.bar} className={className}>{children}</Row>;
}

/** Below the header, which stays, and above the bar at the lower edge. */
function inWindow(row: Element, room = 0) {
  const { top, bottom } = row.getBoundingClientRect();
  const header = document.querySelector("main header")?.getBoundingClientRect().bottom ?? 0;
  const bar = document.getElementById("next-bar")?.getBoundingClientRect().top ?? Infinity;
  return top >= Math.max(0, header) && bottom <= Math.min(window.innerHeight - room, bar);
}

function Row({ change, here, children, className }: { change: Change; here: boolean; children?: ReactNode; className?: string }) {
  const client = useQueryClient();
  const { followed, time, trigger } = change;
  // The same button can submit a different outcome once the list refreshes.
  const repeatable = change.at === "triage/score" || (change.at === "endorsements/run" && change.seen.endorsements != null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [moving, setMoving] = useState(() => Date.now() - time < 700);
  useLayoutEffect(() => {
    if (!moving) return;
    const timer = window.setTimeout(() => setMoving(false), 700);
    let frame = requestAnimationFrame(focus);
    function focus() {
      const node = heading.current;
      if (!here || !node || node.closest("[hidden]")) return;
      const part = node.closest("details");
      if (part) part.open = true;
      const button = trigger?.deref();
      if (document.activeElement !== document.body && document.activeElement !== button) return;
      const target = repeatable && button?.isConnected && !button.closest("[hidden]") ? button : node;
      if (target instanceof HTMLButtonElement && target.disabled) {
        frame = requestAnimationFrame(focus);
        return;
      }
      target.focus({ preventScroll: true });
      node.parentElement!.scrollIntoView({ block: "nearest" });
    }
    return () => { clearTimeout(timer); cancelAnimationFrame(frame); };
  }, [here, moving, repeatable, trigger]);
  const { search } = useLocation();
  const [mounted] = useState(Date.now);
  useEffect(() => {
    if (!change.bar) return;
    const row = heading.current!.parentElement!;
    const look = () => {
      const { line } = change, shown = !row.closest("[hidden]"), settling = shown && Date.now() - mounted < 1000;
      // With room for the bar. Header and bar can still grow after a page has opened, and cover the row.
      if (shown && line === "asked" && !inWindow(row, 160)) row.scrollIntoView({ block: "center" });
      const next = line === "asked" || line === "closed" ? line : shown && inWindow(row) ? "read"
        : !line || (line === "read" && settling) ? "unread" : line;
      if (next !== line) lastChange.add(change, { line: next });
    };
    look();
    const layout = new ResizeObserver(look);
    document.querySelectorAll("main header, #next-bar").forEach((part) => layout.observe(part));
    const end = new AbortController(), heard = { capture: true, signal: end.signal };
    window.addEventListener("scroll", look, heard);
    // The page never moves under the reader's hand.
    const leave = () => { if (change.line === "asked") lastChange.add(change, { line: "closed" }); };
    for (const hand of ["pointerdown", "wheel", "touchmove", "keydown"]) window.addEventListener(hand, leave, heard);
    const settled = setTimeout(leave, 1100);
    return () => { layout.disconnect(); clearTimeout(settled); end.abort(); };
  }, [change, mounted, search]);
  return (
    <div data-changed={moving ? "moving" : ""} className={`type-body w-full min-w-0 border-l-[3px] border-link py-1 pl-3 wrap-anywhere ${className ?? "scroll-mb-px"}`}>
      <h3 className="type-subheading" ref={heading} tabIndex={-1}>What changed</h3>
      <Say file={change.file} words={change.did} />
      {Array.isArray(followed) ? <Say file={change.file} words={followed} /> : messages[followed]}
      {(followed === "failed" || followed === "unscored") &&
        <> <button type="button" className="link" onClick={() => void follow(client, change, true)}>Refresh</button></>}
      <Results change={change} />
      {children}
    </div>
  );
}

export function Unsaved({ error, focus = true }: { error: NotSaved | null; focus?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!error) return;
    const part = ref.current?.closest("details");
    if (part) part.open = true;
    if (focus) ref.current?.focus();
  }, [error, focus]);
  return error && <Notice kind="failed" role="alert" data-refused ref={ref} tabIndex={-1}>
    {error.message}
    {error.again && <> <button type="button" className="link" onClick={error.again}>Try again</button></>}
  </Notice>;
}

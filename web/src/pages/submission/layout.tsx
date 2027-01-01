/**
 * The submission file (`docs/screens.md` section 12): the open files as tabs, the topics
 * down the side, and one topic's part of the page at a time, beside its name, fetched when
 * it is first chosen. The topics themselves are registered in `index.tsx`.
 */

import { useQueries } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, X } from "lucide-react";
import {
  useCallback,
  useEffect,
  useEffectEvent,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
} from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";

import { useLastChange } from "@/lib/what-changed";
import { Marks } from "@/components/what-changed";
import { Next } from "@/components/next";
import { Marked, Notice, Working } from "@/components/ui/marks";
import { api, ApiError, installed, type Stage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useNeedsYou } from "@/lib/needs-you";
import { UrlScope } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import type { PanelProps, Topic, TopicPart } from "./shared";

// ---------------------------------------------------------------------------
// Open files as tabs

/** The address keeps the open files (`files=id,id`); the browser tab keeps them between pages. */
const FILES_PARAM = "files";
const STORE = "uw.open-files";

function remembered(): string[] {
  if (installed) return [];
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(STORE) ?? "[]");
    return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
  } catch {
    return [];
  }
}

function remember(ids: string[]) {
  if (installed) return;
  try {
    if (ids.length) sessionStorage.setItem(STORE, JSON.stringify(ids));
    else sessionStorage.removeItem(STORE);
  } catch {
    // Without storage the address alone keeps the tabs.
  }
}

function parse(value: string | null): string[] {
  return value ? [...new Set(value.split(",").filter(Boolean))] : [];
}

/**
 * The files open as tabs, with the one shown. Opening a file that is already open
 * switches to its tab; any other is added at the end. A link from elsewhere in the
 * workbench carries no `files`, so the tabs open in this browser tab are kept.
 */
export function useFileTabs(current: string) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { hash, search } = useLocation();
  const asked = params.get(FILES_PARAM);
  // Rewrites the open files in the address, keeping the rest of it (a topic, a place in
  // it after `#`).
  const setFiles = useCallback(
    (open: string[]) => {
      const next = new URLSearchParams(search);
      next.set(FILES_PARAM, open.join(","));
      navigate({ search: `?${next.toString()}`, hash }, { replace: true });
    },
    [navigate, search, hash],
  );
  const listed = asked !== null ? parse(asked) : remembered();
  const ids = listed.includes(current) ? listed : [...listed, current];
  const joined = ids.join(",");

  // The address says which files are open, so a reload keeps them.
  useEffect(() => {
    remember(joined.split(","));
    if (asked !== joined) setFiles(joined.split(","));
  }, [asked, joined, setFiles]);

  const href = (id: string, open: string[] = ids) => `/submissions/${id}?${FILES_PARAM}=${open.join(",")}`;

  /** Close a tab. Closing the one shown moves to the tab beside it; the last returns to the queue. */
  function close(id: string) {
    const at = ids.indexOf(id);
    const rest = ids.filter((other) => other !== id);
    remember(rest);
    if (rest.length === 0) {
      navigate("/queue");
      return;
    }
    if (id !== current) {
      setFiles(rest);
      return;
    }
    const beside = ids[at + 1] ?? ids[at - 1]!;
    navigate(href(beside, rest));
  }

  return { ids, href, close };
}

/** The tabs above the header: one per open file, named by its insured. */
export function FileTabs({ current, tabs }: { current: string; tabs: ReturnType<typeof useFileTabs> }) {
  const files = useQueries({
    // The page owns the current file's initial read, which may include the overview.
    queries: tabs.ids.map((id) => ({ queryKey: ["submission", id], queryFn: () => api.submission(id), enabled: id !== current })),
  });
  // A file the API says is not there (deleted, or not this person's) leaves the tabs; a
  // passing fault (the network, a server error) does not. The file shown says why itself
  // and is closed by the person.
  const gone = tabs.ids.filter((id, i) => {
    const error = files[i]?.error;
    return id !== current && error instanceof ApiError && (error.status === 404 || error.status === 403);
  });
  const mine = useNeedsYou(useAuth().user, false).data?.files;
  const { close } = tabs;
  const goneKey = gone.join(",");
  const closeGone = useEffectEvent((ids: string[]) => {
    for (const id of ids) close(id);
  });
  useEffect(() => {
    if (goneKey) closeGone(goneKey.split(","));
  }, [goneKey]);

  return (
    <nav aria-label="Open files" className="flex min-w-0 flex-wrap items-center gap-1">
      {tabs.ids.map((id, i) => {
        const file = files[i]?.data;
        const name = file?.insured.legal_name ?? null;
        const shown = id === current;
        // Of a file open here but not in front: what came back on it, or that its AI check runs.
        const now = shown ? undefined : mine?.find((f) => f.id === id && (f.new || f.running));
        return (
          <div
            key={id}
            className={cn(
              "flex items-center rounded-md border text-xs",
              now ? "max-w-72" : "max-w-64",
              shown ? "bg-accent text-foreground" : "text-muted-foreground",
            )}
          >
            <Link
              to={tabs.href(id)}
              aria-current={shown ? "page" : undefined}
              className="flex min-w-0 items-center gap-2 py-1 pl-2.5 pr-1 hover:text-foreground"
              title={file ? `${name} · ${file.reference}` : undefined}
            >
              <span className="truncate">{name ?? <span className="text-faint">Opening…</span>}</span>
              {now && (
                <span className="flex h-4 shrink-0 text-foreground">
                  {now.new ? <Marked kind={now.failed ? "failed" : "waiting"}>{now.title}</Marked> : <Working>AI check running</Working>}
                </span>
              )}
            </Link>
            <button
              type="button"
              aria-label={`Close ${name ?? "this file"}`}
              onClick={() => close(id)}
              className="rounded-md p-1 text-faint hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring outline-none"
            >
              <X className="size-3.5" aria-hidden />
            </button>
          </div>
        );
      })}
    </nav>
  );
}

// ---------------------------------------------------------------------------
// One topic at a time

const sectionId = (key: string) => `topic-${key}`;

/**
 * Which topic, and which of its parts, a key in the address names: a topic by its key or
 * an earlier key of it, which opens its first part with something for this submission; or
 * a part by its own key. Null when no available topic or part has the key.
 */
function resolve(asked: string, topics: Topic[], available: (part: TopicPart) => boolean) {
  for (const topic of topics) {
    const parts = (topic.parts ?? []).filter(available);
    if (topic.key === asked || topic.aliases?.includes(asked)) {
      return { shown: topic.key, part: topic.parts ? (parts[0]?.key ?? null) : null };
    }
    if (parts.some((part) => part.key === asked)) return { shown: topic.key, part: asked };
  }
  return null;
}

/**
 * The topic shown, its part shown where it has parts, and the topics and parts drawn. The
 * address names the topic or the part (`?topic=`); with none, or one that is not among
 * this file's, the first topic (the overview) is shown. A topic or part once shown stays
 * drawn, hidden, while the file is open, so what a person typed in it survives going to
 * another and back; one never shown is not drawn and fetches nothing. Another topic, part
 * or file opens with the page at its top, unless the address names a place inside it
 * (`#rule-…`), which it scrolls to itself once it is drawn.
 */
export function useShownTopic(file: string, topics: Topic[], available: (part: TopicPart) => boolean) {
  const [params] = useSearchParams();
  const { hash } = useLocation();
  const asked = params.get("topic") ?? "";
  const { shown, part } = resolve(asked, topics, available) ?? { shown: topics[0]?.key ?? "", part: null };
  const opened = [shown, part].filter((key): key is string => !!key);

  const [visited, setVisited] = useState({ file, keys: [] as string[] });
  if (opened.length && (visited.file !== file || opened.some((key) => !visited.keys.includes(key)))) {
    const before = visited.file === file ? visited.keys : [];
    setVisited({ file, keys: [...before, ...opened.filter((key) => !before.includes(key))] });
  }

  useLayoutEffect(() => {
    if (!hash) window.scrollTo?.(0, 0);
  }, [file, shown, part, hash]);

  const drawn = (key: string) => opened.includes(key) || (visited.file === file && visited.keys.includes(key));
  return { shown, part, drawn };
}

const FROM_THE_TOP = new Set(["overview", "triage", "endorsements", "outcomes"]);

/** How far the band reaches beyond its cards; a centred band keeps as much from the window's foot. */
const BAND_EDGE = 12;

/**
 * The room above the shown topic's part, so that its boxes sit beside its name. Where they
 * fit on the screen, their middle is level with the name, kept so that no box is off the
 * screen; where they do not, the first box is at the top and the page scrolls through the
 * rest. It is worked out for the page at its top, where every topic opens, so the list
 * never has to move. Where the address names a place inside the topic, the list is not
 * beside the topics (below `md`), the name is not in the list's view, or nothing has a size
 * (tests), there is no room added.
 */
export function useBoxesBesideName(file: string, shown: string, part: string | null = null) {
  const ref = useRef<HTMLDivElement>(null);
  const [padding, setPadding] = useState(0);
  // A place inside the topic in the address (`#rule-…`) is scrolled to as the topic's data
  // arrives; room taken away after that would carry the place up under the header.
  const place = useLocation().hash !== "";
  const measure = useCallback(() => {
    const wrapper = ref.current;
    const section = document.getElementById(sectionId(shown));
    const nav = wrapper?.parentElement?.querySelector('nav[aria-label="Topics"]');
    const button = nav?.querySelector(`[data-topic="${shown}"]`);
    if (FROM_THE_TOP.has(shown) || place || !wrapper || !section || !nav || !button) {
      setPadding(0);
      return;
    }
    const w = wrapper.getBoundingClientRect();
    const n = nav.getBoundingClientRect();
    const b = button.getBoundingClientRect();
    const band = section.getBoundingClientRect().height;
    // In the page's own coordinates, so the answer does not depend on where it is scrolled.
    const rowTop = w.top + window.scrollY;
    const bandTop = rowTop - BAND_EDGE;
    const room = window.innerHeight - BAND_EDGE - band - bandTop;
    const beside = n.width > 0 && b.height > 0 && n.right <= w.left + 1 && b.top >= n.top && b.bottom <= n.bottom;
    if (room < 0 || !beside) {
      setPadding(0);
      return;
    }
    // The list begins above its row, by the room it keeps for the rings.
    const nameCentre = rowTop + (b.top + b.bottom) / 2 - n.top - (parseFloat(getComputedStyle(nav).paddingTop) || 0);
    setPadding(Math.max(0, Math.min(nameCentre - band / 2 - bandTop, room)));
  }, [shown, place]);

  // Another file, or another part of the topic, draws new boxes under the same topic's
  // key: measured before they are painted.
  useLayoutEffect(measure, [measure, file, part]);

  useEffect(() => {
    let frame: number | null = null;
    const schedule = () => {
      if (frame !== null) return;
      frame = requestAnimationFrame(() => {
        frame = null;
        measure();
      });
    };
    window.addEventListener("resize", schedule);
    // A topic grows as its data arrives; a name in the list gains a line when its topic
    // needs a person.
    const nav = ref.current?.parentElement?.querySelector('nav[aria-label="Topics"]');
    const observed = [document.getElementById(sectionId(shown)), nav, nav?.firstElementChild];
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(schedule) : null;
    for (const element of observed) if (element) observer?.observe(element);
    return () => {
      if (frame !== null) cancelAnimationFrame(frame);
      window.removeEventListener("resize", schedule);
      observer?.disconnect();
    };
  }, [measure, shown, file, part]);

  return { ref, padding };
}

/**
 * The height of the header that stays in view, for the list and the topics to sit below.
 * A callback ref, since the header is drawn only once the file has loaded.
 */
export function useHeight<T extends HTMLElement>() {
  const [height, setHeight] = useState(0);
  const observer = useRef<ResizeObserver | null>(null);
  const ref = useCallback((element: T | null) => {
    observer.current?.disconnect();
    observer.current = null;
    if (!element) return;
    setHeight(element.offsetHeight);
    if (typeof ResizeObserver === "undefined") return;
    observer.current = new ResizeObserver(() => setHeight(element.offsetHeight));
    observer.current.observe(element);
  }, []);
  return { ref, height };
}

/** The band's corner radius: the name joins the band only where the band's side is straight. */
const BAND_CORNER = 8;

/**
 * Whether the band of the topic being read lies straight beside its name in the list, so
 * the name can reach across to it. Below `md`, where the list stacks above the topics, and
 * wherever nothing has a size (tests), it does not.
 */
function useBesideBand(reading: string, navRef: RefObject<HTMLElement | null>): boolean {
  const [beside, setBeside] = useState(false);
  const measure = useCallback(() => {
    const nav = navRef.current;
    const button = nav?.querySelector("[aria-current]");
    const band = document.getElementById(sectionId(reading));
    if (!nav || !button || !band) {
      setBeside(false);
      return;
    }
    const n = nav.getBoundingClientRect();
    const b = button.getBoundingClientRect();
    const s = band.getBoundingClientRect();
    setBeside(
      s.width > 0 &&
        Math.abs(n.right - s.left) <= 1 &&
        s.top + BAND_CORNER <= b.top &&
        b.bottom <= s.bottom - BAND_CORNER,
    );
  }, [reading, navRef]);

  // On every drawing of the list, not only when the topic changes: the room set above the
  // topic's part (`useBoxesBesideName`) moves the band after the list has been drawn.
  useLayoutEffect(measure);

  useEffect(() => {
    let frame: number | null = null;
    const schedule = () => {
      if (frame !== null) return;
      frame = requestAnimationFrame(() => {
        frame = null;
        measure();
      });
    };
    const nav = navRef.current;
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    nav?.addEventListener("scroll", schedule, { passive: true });
    const wrapper = document.getElementById(sectionId(reading))?.parentElement;
    const observer = wrapper && typeof ResizeObserver !== "undefined" ? new ResizeObserver(schedule) : null;
    if (wrapper) observer?.observe(wrapper);
    if (nav?.firstElementChild) observer?.observe(nav.firstElementChild);
    return () => {
      if (frame !== null) cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      nav?.removeEventListener("scroll", schedule);
      observer?.disconnect();
    };
  }, [measure, reading, navRef]);

  return beside;
}

/** A brief pointer pause previews the list. Activating the disclosure pins it until closed. */
function TopicGroup({
  unavailable = false,
  topics,
  reading,
  choice,
}: {
  unavailable?: boolean;
  topics: Topic[];
  reading: string;
  choice: (topic: Topic) => ReactNode;
}) {
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const [mode, setMode] = useState<"closed" | "preview" | "pinned">("closed");
  const open = mode !== "closed";
  const Chevron = open ? ChevronDown : ChevronRight;

  useEffect(() => () => window.clearTimeout(timer.current), []);
  useEffect(() => {
    if (mode === "closed") return;
    const escape = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape") return;
      const button = trigger.current;
      const inside = button?.parentElement?.contains(document.activeElement);
      if (inside) button?.focus();
      if (inside || mode === "preview") setMode("closed");
    };
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [mode]);

  // A deep link or a closed disclosure must still name the topic being read.
  const current = !open && topics.find((topic) => topic.key === reading);
  return (
    <>
      <li
        className={open ? "max-md:w-full" : undefined}
        onPointerEnter={(event) => {
          if (event.pointerType === "mouse" && !open) {
            timer.current = window.setTimeout(() => setMode("preview"), 280);
          }
        }}
        onPointerLeave={() => {
          window.clearTimeout(timer.current);
          setMode((mode) => (mode === "preview" ? "closed" : mode));
        }}
      >
        <button
          type="button"
          ref={trigger}
          className={cn("link flex items-center gap-1 px-3 py-2 md:mr-3", unavailable && "text-faint")}
          aria-expanded={open}
          aria-controls={id}
          onClick={() => {
            window.clearTimeout(timer.current);
            setMode(mode === "pinned" ? "closed" : "pinned");
          }}
        >
          {unavailable ? "Unavailable" : "More topics"} ({topics.length})
          <Chevron className="size-4" aria-hidden />
        </button>
        <ul
          id={id}
          inert={!open}
          aria-hidden={!open}
          onFocus={() => setMode("pinned")}
          // Reserve the text width even when folded, so the topic cards never shift sideways.
          className={open
            ? "animate-enter max-md:flex max-md:flex-wrap max-md:gap-0.5 md:space-y-0.5"
            : "invisible h-0 overflow-hidden max-md:hidden"
          }
        >
          {topics.filter((topic) => topic !== current).map(choice)}
        </ul>
      </li>
      {current && choice(current)}
    </>
  );
}

export function TopicList(props: {
  file: string;
  next: string | null;
  stage: Stage;
  topics: Topic[];
  available: (topic: Topic) => boolean;
  attention: (topic: Topic) => string | null;
  reading: string;
  onChoose: (key: string) => void;
  top: number;
}) {
  const change = useLastChange(props.file);
  const navRef = useRef<HTMLElement>(null);
  const beside = useBesideBand(props.reading, navRef);
  const priority = ["overview", "findings", "triage", "coverages", "loss_runs", "drafts", "outcomes"];
  if (props.stage === "in_review") priority.push("endorsements");
  if (props.stage === "extracted") priority.push("clearance");
  const available = props.topics.filter(props.available);
  const unavailable = props.topics.filter((topic) => !props.available(topic));
  const main = priority.flatMap((key) => available.filter((topic) => topic.key === key));
  const more: Topic[] = [];
  for (const topic of available) {
    if (main.includes(topic)) continue;
    if (props.attention(topic)) main.push(topic);
    else more.push(topic);
  }

  function choice(topic: Topic) {
    const enabled = available.includes(topic);
    const why = enabled ? props.attention(topic) : null;
    const current = enabled && topic.key === props.reading;
    const joined = current && beside;
    const next = enabled && topic.key === props.next;
    const fresh = !why && change?.marks[`topic:${topic.key}`];
    const count = topic.key === "findings" && why?.match(/^([0-9]+) items? to review$/)?.[1];
    return (
      <li key={topic.key} className="flex flex-col">
        <Next on={next} behind>{({ tag, thing: { "aria-describedby": step, ...ring } }) => <button
          type="button"
          disabled={!enabled}
          aria-current={current ? "location" : undefined}
          aria-describedby={step}
          data-topic={topic.key}
          data-joined={joined || undefined}
          title={enabled ? (why ?? undefined) : "Nothing here for this submission"}
          onClick={() => props.onChoose(topic.key)}
          // Joined, the button trades its right margin for padding: its words keep the
          // same width, so nothing re-wraps and no height changes.
          className={cn(
            "flex flex-col items-start gap-0.5 rounded-md px-3 py-2 text-left",
            joined ? "md:mr-0 md:rounded-r-none md:pr-6" : "md:mr-3",
            current ? "bg-reading font-semibold text-foreground" : "text-body",
            "enabled:hover:text-foreground disabled:cursor-default disabled:text-faint",
          )}
        >
          {/* A name that can be chosen takes the room of its chosen, heavier form, so
              choosing it re-wraps no name and moves none below it. */}
          <span {...ring} className={cn("grid items-center rounded-md", next && "grid-cols-[1fr_auto] gap-x-2")}>
            <span className="col-start-1 row-start-1">{next ? <span className="link">{topic.label}</span> : topic.label}</span>
            {next && <span className="-my-0.5 flex">{tag}</span>}
            {enabled && (
              <span aria-hidden data-room className="invisible col-start-1 row-start-1 font-semibold">
                {topic.label}
              </span>
            )}
          </span>
          {fresh && <span className="relative h-0 w-full -mt-0.5">
            <span className="type-meta absolute top-0 right-0 bg-accent font-semibold text-foreground">New</span>
          </span>}
          {why && (
            <Marked kind="waiting" className="text-xs text-muted-foreground">
              {count ? <Marks file={props.file} of="open" now={count}>{why}</Marks> : why}
            </Marked>
          )}
        </button>}</Next>
      </li>
    );
  }

  return (
    <nav
      ref={navRef}
      aria-label="Topics"
      // The list scrolls by itself and cuts off what lies outside it: the 4px are for the rings
      // around its topics, and move none of them.
      className="-my-1 -ml-1 shrink-0 overflow-y-auto py-1 pl-1 md:sticky md:w-max md:max-w-[216px] md:self-start"
      style={{ top: props.top + 12, maxHeight: `max(10.5rem, calc(100vh - ${props.top + 24}px))` }}
    >
      <ul className="max-md:flex max-md:flex-wrap max-md:items-start max-md:gap-0.5 md:space-y-0.5">
        {main.map(choice)}
        {more.length > 0 && (
          <TopicGroup topics={more} reading={props.reading} choice={choice} />
        )}
        {unavailable.length > 0 && (
          <TopicGroup unavailable topics={unavailable} reading={props.reading} choice={choice} />
        )}
      </ul>
    </nav>
  );
}

/** Where a topic of parts is: the part shown, which parts are drawn, which can be chosen. */
export interface PartsShown {
  part: string | null;
  drawn: (key: string) => boolean;
  available: (part: TopicPart) => boolean;
  onChoose: (key: string) => void;
}

/**
 * One topic's part of the page, drawn on the band; hidden, not removed, while another topic
 * is shown. Its state in the address is kept under its own key. A topic of parts draws its
 * tabs, then each part chosen so far, under the part's own key.
 */
export function TopicSection(props: {
  topic: Topic;
  shown: boolean;
  attention: string | null;
  panel: PanelProps;
  parts?: PartsShown;
}) {
  const { topic, panel } = props;
  return (
    <section
      id={sectionId(topic.key)}
      aria-label={topic.label}
      hidden={!props.shown}
      data-reading={props.shown || undefined}
      // The band reaches 12px beyond the cards on every side; the margin keeps the cards in
      // their place.
      className="-m-3 space-y-4 rounded-lg bg-reading p-3"
    >
      {topic.parts && props.parts ? (
        <Parts topic={topic} parts={topic.parts} shown={props.parts} panel={panel} />
      ) : (
        <>
          {/* The section is named by its label already; the topic's own cards carry its headings. */}
          {props.attention && <Notice kind="waiting">{props.attention}</Notice>}
          <UrlScope.Provider value={topic.key}>
            <Fetched part={topic} id={panel.submission.id}>
              <topic.content {...panel} />
            </Fetched>
          </UrlScope.Provider>
        </>
      )}
    </section>
  );
}

const tabId = (key: string) => `part-tab-${key}`;
const panelId = (key: string) => `part-${key}`;

function Parts({ topic, parts, shown, panel }: { topic: Topic; parts: TopicPart[]; shown: PartsShown; panel: PanelProps }) {
  const s = panel.submission;
  return (
    <>
      <PartTabs label={topic.label} parts={parts} shown={shown} />
      {parts
        .filter((part) => shown.available(part) && shown.drawn(part.key))
        .map((part) => {
          const why = part.attention?.(s) ?? null;
          return (
            <div
              key={part.key}
              id={panelId(part.key)}
              role="tabpanel"
              aria-labelledby={tabId(part.key)}
              hidden={part.key !== shown.part}
              className="space-y-4"
            >
              {why && <Notice kind="waiting">{why}</Notice>}
              <UrlScope.Provider value={part.key}>
                <Fetched part={part} id={s.id}>
                  <part.content {...panel} />
                </Fetched>
              </UrlScope.Provider>
            </div>
          );
        })}
    </>
  );
}

/**
 * The tabs over a topic's parts: a tab list, so the arrow keys, Home and End move between
 * the parts that can be chosen and choose them. A part with nothing for this submission is
 * greyed and cannot be chosen, as a topic is in the list.
 */
function PartTabs({ label, parts, shown }: { label: string; parts: TopicPart[]; shown: PartsShown }) {
  const enabled = parts.filter(shown.available);
  function move(event: KeyboardEvent<HTMLButtonElement>, key: string) {
    const at = enabled.findIndex((part) => part.key === key);
    const to =
      event.key === "ArrowRight"
        ? enabled[(at + 1) % enabled.length]
        : event.key === "ArrowLeft"
          ? enabled[(at - 1 + enabled.length) % enabled.length]
          : event.key === "Home"
            ? enabled[0]
            : event.key === "End"
              ? enabled[enabled.length - 1]
              : undefined;
    if (!to) return;
    event.preventDefault();
    shown.onChoose(to.key);
    document.getElementById(tabId(to.key))?.focus();
  }
  return (
    <div role="tablist" aria-label={label} className="flex flex-wrap gap-0.5">
      {parts.map((part) => {
        const can = shown.available(part);
        const chosen = can && part.key === shown.part;
        return (
          <button
            key={part.key}
            id={tabId(part.key)}
            type="button"
            role="tab"
            aria-selected={chosen}
            aria-controls={chosen || shown.drawn(part.key) ? panelId(part.key) : undefined}
            tabIndex={chosen ? 0 : -1}
            disabled={!can}
            title={can ? undefined : "Nothing here for this submission"}
            onClick={() => shown.onChoose(part.key)}
            onKeyDown={(event) => move(event, part.key)}
            // no token yet: a tab's hover is the selected surface at 60%, as the queue's tabs.
            className={cn(
              "rounded-md px-3 py-2 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring",
              chosen ? "bg-accent font-semibold text-foreground" : "text-body hover:bg-accent/60 hover:text-foreground",
              "disabled:cursor-default disabled:text-disabled disabled:hover:bg-transparent",
            )}
          >
            {/* Each tab takes the room of its chosen, heavier form, so choosing one re-wraps nothing. */}
            <span className="grid">
              <span className="col-start-1 row-start-1">{part.label}</span>
              {can && (
                <span aria-hidden data-room className="invisible col-start-1 row-start-1 font-semibold">
                  {part.label}
                </span>
              )}
            </span>
          </button>
        );
      })}
    </div>
  );
}

/** Starts a topic's or part's queries together, before its content asks for them one by one. */
function Fetched({ part, id, children }: { part: TopicPart; id: string; children: ReactNode }) {
  useQueries({ queries: part.content.queries?.(id) ?? [] });
  return <div className="animate-enter">{children}</div>;
}

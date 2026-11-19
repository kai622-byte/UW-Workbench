/**
 * The submission file as one long page (`docs/screens.md` section 12): the open files as
 * tabs, the topics down the side following the reader, and each topic's part of the page
 * fetched as the reader nears it. The topics themselves are registered in `index.tsx`.
 */

import { useQueries } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";

import { Marked, Notice, Working } from "@/components/ui/marks";
import { api, ApiError } from "@/lib/api";
import { UrlScope } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import type { PanelProps, Topic } from "./shared";

// ---------------------------------------------------------------------------
// Open files as tabs

/** The address keeps the open files (`files=id,id`); the browser tab keeps them between pages. */
const FILES_PARAM = "files";
const STORE = "uw.open-files";

function remembered(): string[] {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(STORE) ?? "[]");
    return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
  } catch {
    return [];
  }
}

function remember(ids: string[]) {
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
    queries: tabs.ids.map((id) => ({ queryKey: ["submission", id], queryFn: () => api.submission(id) })),
  });
  // A file the API says is not there (deleted, or not this person's) leaves the tabs; a
  // passing fault (the network, a server error) does not. The file shown says why itself
  // and is closed by the person.
  const gone = tabs.ids.filter((id, i) => {
    const error = files[i]?.error;
    return id !== current && error instanceof ApiError && (error.status === 404 || error.status === 403);
  });
  const { close } = tabs;
  useEffect(() => {
    for (const id of gone) close(id);
    // Close each once; `close` changes with every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gone.join(",")]);

  return (
    <nav aria-label="Open files" className="flex min-w-0 flex-wrap items-center gap-1">
      {tabs.ids.map((id, i) => {
        const file = files[i]?.data;
        const name = file?.insured.legal_name ?? null;
        const shown = id === current;
        return (
          <div
            key={id}
            className={cn(
              "flex max-w-64 items-center rounded-md border text-xs",
              shown ? "bg-accent text-foreground" : "text-muted-foreground",
            )}
          >
            <Link
              to={tabs.href(id)}
              aria-current={shown ? "page" : undefined}
              className="min-w-0 truncate py-1 pl-2.5 pr-1 hover:text-foreground"
              title={file ? `${name} · ${file.reference}` : undefined}
            >
              {name ?? <span className="text-faint">Opening…</span>}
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
// The topics on one page

const sectionId = (key: string) => `topic-${key}`;

/** How far ahead of the reader a topic's data is fetched. */
const AHEAD = "800px 0px";

/**
 * Which topic is being read, and a way to go to one. The topic being read is the last
 * whose start has passed under the header; one the person chose stays chosen until they
 * scroll by themselves (a short topic at the end may never reach the top).
 */
export function useLongPage(file: string, keys: string[], headerHeight: number) {
  const [reading, setReading] = useState(keys[0] ?? "");
  const chosen = useRef<string | null>(null);
  const joined = keys.join(",");

  // Another file opens at its top, with nothing chosen from the one before (a topic the
  // address names is gone to after this).
  const [shownFile, setShownFile] = useState(file);
  if (shownFile !== file) {
    setShownFile(file);
    setReading(keys[0] ?? "");
  }
  useEffect(() => {
    chosen.current = null;
    window.scrollTo?.(0, 0);
  }, [file]);

  useEffect(() => {
    const list = joined.split(",");
    let frame = 0;
    function measure() {
      frame = 0;
      if (chosen.current) return setReading(chosen.current);
      const line = headerHeight + 24;
      let found = list[0] ?? "";
      for (const key of list) {
        const element = document.getElementById(sectionId(key));
        if (element && element.getBoundingClientRect().top <= line) found = key;
      }
      const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
      if (atEnd && window.scrollY > 0) found = list[list.length - 1] ?? found;
      setReading(found);
    }
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };
    // The person scrolling by themselves lets the list follow them again.
    const release = () => {
      chosen.current = null;
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("wheel", release, { passive: true });
    window.addEventListener("touchmove", release, { passive: true });
    window.addEventListener("keydown", release);
    // Dragging the scroll bar sends no wheel or key: a press anywhere lets go too (a
    // press on a topic in the list chooses it again as it lands).
    window.addEventListener("pointerdown", release);
    measure();
    return () => {
      if (frame) cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("wheel", release);
      window.removeEventListener("touchmove", release);
      window.removeEventListener("keydown", release);
      window.removeEventListener("pointerdown", release);
    };
  }, [joined, headerHeight]);

  const goTo = useCallback((key: string) => {
    chosen.current = key;
    setReading(key);
    const align = () => {
      if (chosen.current !== key) return;
      document.getElementById(sectionId(key))?.scrollIntoView({ block: "start" });
    };
    align();
    // The topics above it fill in as they are fetched; keep the chosen one in place
    // while they do, unless the person has moved on.
    for (const wait of [150, 400, 800, 1400]) setTimeout(align, wait);
  }, []);

  return { reading, goTo };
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

/** The list down the side: choosing a topic goes to it; the one being read is selected. */
export function TopicList(props: {
  topics: Topic[];
  available: (topic: Topic) => boolean;
  attention: (topic: Topic) => string | null;
  reading: string;
  onChoose: (key: string) => void;
  top: number;
}) {
  return (
    <nav
      aria-label="Topics"
      className="shrink-0 md:sticky md:w-52 md:self-start md:overflow-y-auto"
      style={{ top: props.top + 16, maxHeight: `calc(100vh - ${props.top + 32}px)` }}
    >
      <ul className="space-y-0.5">
        {props.topics.map((topic) => {
          const enabled = props.available(topic);
          const why = enabled ? props.attention(topic) : null;
          const current = enabled && topic.key === props.reading;
          return (
            <li key={topic.key}>
              <button
                type="button"
                disabled={!enabled}
                aria-current={current ? "location" : undefined}
                title={enabled ? (why ?? undefined) : "Nothing here for this submission"}
                onClick={() => props.onChoose(topic.key)}
                className={cn(
                  "flex w-full flex-col items-start gap-0.5 rounded-md px-3 py-1.5 text-left",
                  current ? "bg-accent text-foreground" : "text-muted-foreground",
                  "hover:text-foreground disabled:cursor-default disabled:text-disabled",
                )}
              >
                <span>{topic.label}</span>
                {why && (
                  <Marked kind="waiting" className="text-xs text-muted-foreground">
                    {why}
                  </Marked>
                )}
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/**
 * Whether the element is near the reader yet; once near, it stays so. Without a way to
 * tell (no IntersectionObserver), only what is asked for is drawn.
 */
function useNear<T extends HTMLElement>(asked: boolean) {
  const ref = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  // Once asked for, a topic stays drawn when the person moves on.
  if (asked && !seen) setSeen(true);
  const near = seen || asked;
  useEffect(() => {
    if (near || typeof IntersectionObserver === "undefined") return;
    const element = ref.current;
    if (!element) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) setSeen(true);
      },
      { rootMargin: AHEAD },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [near]);
  return { ref, near };
}

/**
 * One topic's part of the page. Its data is fetched, and its content drawn, when the
 * reader comes near it; its state in the address is kept under its own key.
 */
export function TopicSection(props: {
  topic: Topic;
  first: boolean;
  /** Drawn now, whether near or not: the first topic, or the one the person went to. */
  eager: boolean;
  attention: string | null;
  offset: number;
  panel: PanelProps;
}) {
  const { topic, panel } = props;
  const { ref, near } = useNear<HTMLElement>(props.eager);
  const Content = topic.content;
  return (
    <section
      ref={ref}
      id={sectionId(topic.key)}
      aria-label={topic.label}
      className={cn("space-y-4", !props.first && "border-t pt-4")}
      style={{ scrollMarginTop: props.offset + 16 }}
    >
      {/* The section is named by its label already; the topic's own card titles are its headings. */}
      {!props.first && (
        <p aria-hidden className="text-xs text-faint">
          {topic.label}
        </p>
      )}
      {props.attention && <Notice kind="waiting">{props.attention}</Notice>}
      {near ? (
        <UrlScope.Provider value={topic.key}>
          <Fetched topic={topic} id={panel.submission.id}>
            <Content {...panel} />
          </Fetched>
        </UrlScope.Provider>
      ) : (
        <p className="min-h-32 text-muted-foreground">
          <Working>Loading…</Working>
        </p>
      )}
    </section>
  );
}

/** Starts the topic's queries together, before its content asks for them one by one. */
function Fetched({ topic, id, children }: { topic: Topic; id: string; children: ReactNode }) {
  useQueries({ queries: topic.content.queries?.(id) ?? [] });
  return <div className="animate-enter">{children}</div>;
}

/** Scroll to the topic the address names when it first names it, or names another. */
export function useTopicInAddress(file: string, available: string[], goTo: (key: string) => void) {
  const [params] = useSearchParams();
  const { hash } = useLocation();
  const asked = params.get("topic") ?? "";
  const ready = available.includes(asked);
  useEffect(() => {
    if (!ready || asked === "overview") return;
    // A link to a place inside a topic (`#rule-…`): the page goes to the topic, so its
    // content is drawn, and the topic scrolls to the place itself.
    if (!hash) {
      goTo(asked);
      return;
    }
    // A place inside the topic: the topic first, so it is drawn; then the place, again as
    // the topics above it fill in, until the person moves by themselves.
    let moved = false;
    const stop = () => {
      moved = true;
    };
    const events = ["wheel", "touchmove", "keydown", "pointerdown"] as const;
    for (const name of events) window.addEventListener(name, stop, { passive: true });
    const align = () => {
      if (moved) return;
      const place = document.getElementById(decodeURIComponent(hash.slice(1)));
      (place ?? document.getElementById(sectionId(asked)))?.scrollIntoView({ block: "start" });
    };
    align();
    const timers = [150, 400, 800, 1400, 2200].map((wait) => setTimeout(align, wait));
    return () => {
      timers.forEach(clearTimeout);
      for (const name of events) window.removeEventListener(name, stop);
    };
  }, [file, asked, ready, hash, goTo]);
}

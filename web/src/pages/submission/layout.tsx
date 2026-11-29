/**
 * The submission file (`docs/screens.md` section 12): the open files as tabs, the topics
 * down the side, and one topic's part of the page at a time, beside its name, fetched when
 * it is first chosen. The topics themselves are registered in `index.tsx`.
 */

import { useQueries } from "@tanstack/react-query";
import { X } from "lucide-react";
import {
  useCallback,
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";

import { Marked, Notice } from "@/components/ui/marks";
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
// One topic at a time

const sectionId = (key: string) => `topic-${key}`;

/**
 * The topic shown, and the topics drawn. The address names the topic (`?topic=`); with
 * none, or one that is not among this file's topics, the first (the overview) is shown.
 * A topic once shown stays drawn, hidden, while the file is open, so what a person typed
 * in it survives going to another topic and back; one never shown is not drawn and fetches
 * nothing. Another topic or file opens with the page at its top, unless the address names
 * a place inside the topic (`#rule-…`), which the topic scrolls to itself once it is drawn.
 */
export function useShownTopic(file: string, keys: string[]) {
  const [params] = useSearchParams();
  const { hash } = useLocation();
  const asked = params.get("topic") ?? "";
  const shown = keys.includes(asked) ? asked : (keys[0] ?? "");

  const [visited, setVisited] = useState({ file, keys: [] as string[] });
  if (shown && (visited.file !== file || !visited.keys.includes(shown))) {
    setVisited({ file, keys: visited.file === file ? [...visited.keys, shown] : [shown] });
  }

  useLayoutEffect(() => {
    if (!hash) window.scrollTo?.(0, 0);
  }, [file, shown, hash]);

  const drawn = (key: string) => key === shown || (visited.file === file && visited.keys.includes(key));
  return { shown, drawn };
}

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
export function useBoxesBesideName(file: string, shown: string) {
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
    if (place || !wrapper || !section || !nav || !button) {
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
    const nameCentre = rowTop + (b.top + b.bottom) / 2 - n.top;
    setPadding(Math.max(0, Math.min(nameCentre - band / 2 - bandTop, room)));
  }, [shown, place]);

  // Another file draws new sections under the same topic's key.
  useLayoutEffect(measure, [measure, file]);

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
  }, [measure, shown, file]);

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

/** The list down the side: choosing a topic goes to it; the one being read is selected. */
export function TopicList(props: {
  topics: Topic[];
  available: (topic: Topic) => boolean;
  attention: (topic: Topic) => string | null;
  reading: string;
  onChoose: (key: string) => void;
  top: number;
}) {
  const navRef = useRef<HTMLElement>(null);
  const beside = useBesideBand(props.reading, navRef);
  return (
    <nav
      ref={navRef}
      aria-label="Topics"
      className="shrink-0 md:sticky md:w-max md:max-w-[212px] md:self-start md:overflow-y-auto"
      style={{ top: props.top + 16, maxHeight: `calc(100vh - ${props.top + 32}px)` }}
    >
      <ul className="space-y-0.5">
        {props.topics.map((topic) => {
          const enabled = props.available(topic);
          const why = enabled ? props.attention(topic) : null;
          const current = enabled && topic.key === props.reading;
          const joined = current && beside;
          return (
            <li key={topic.key} className="flex flex-col">
              <button
                type="button"
                disabled={!enabled}
                aria-current={current ? "location" : undefined}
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
                  "hover:text-foreground disabled:cursor-default disabled:text-disabled",
                )}
              >
                {/* A name that can be chosen takes the room of its chosen, heavier form, so
                    choosing it re-wraps no name and moves none below it. */}
                <span className="grid">
                  <span className="col-start-1 row-start-1">{topic.label}</span>
                  {enabled && (
                    <span aria-hidden data-room className="invisible col-start-1 row-start-1 font-semibold">
                      {topic.label}
                    </span>
                  )}
                </span>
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
 * One topic's part of the page, drawn on the band; hidden, not removed, while another topic
 * is shown. Its state in the address is kept under its own key.
 */
export function TopicSection(props: { topic: Topic; shown: boolean; attention: string | null; panel: PanelProps }) {
  const { topic, panel } = props;
  const Content = topic.content;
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
      {/* The section is named by its label already; the topic's own cards carry its headings. */}
      {props.attention && <Notice kind="waiting">{props.attention}</Notice>}
      <UrlScope.Provider value={topic.key}>
        <Fetched topic={topic} id={panel.submission.id}>
          <Content {...panel} />
        </Fetched>
      </UrlScope.Provider>
    </section>
  );
}

/** Starts the topic's queries together, before its content asks for them one by one. */
function Fetched({ topic, id, children }: { topic: Topic; id: string; children: ReactNode }) {
  useQueries({ queries: topic.content.queries?.(id) ?? [] });
  return <div className="animate-enter">{children}</div>;
}

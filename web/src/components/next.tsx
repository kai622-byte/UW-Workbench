import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useLayoutEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { useAuth } from "@/lib/auth";
import { useNextLabels } from "@/lib/knows-way";
import { cn } from "@/lib/utils";
import { lastChange } from "@/lib/what-changed";

export const nextLink = "link inline-flex min-h-9 items-center gap-2";
type Direction = "up" | "down" | "left" | "right";

function NextTag({ points, hidden, moving }: { points: Direction; hidden?: boolean; moving?: true }) {
  return (
    <span aria-hidden="true" data-next-tag={points} data-moving={moving}
      className={cn("next-tag type-label shrink-0", hidden && "invisible")}>
      Next
    </span>
  );
}

// The topic says whether it is shown, because the observer cannot: hiding something that is
// already out of the window changes nothing it reports, and a bar would stay behind on the
// next topic. A stand-in observer in a unit test does not show this.
export const NextVisible = createContext(true);

export function NextScope({ visible, children }: { visible: boolean; children: ReactNode }) {
  return <NextVisible value={visible}>{children}</NextVisible>;
}

export function NextBar() {
  // The second tap can land on a decision, even on another page. The bar's
  // container outlives the link that moved the page or the keyboard focus.
  useEffect(() => {
    let timer: number | undefined;
    let holding = false;
    const inBar = (e: Event) => e.target instanceof Element && !!e.target.closest("#next-bar a, #next-bar button");
    function enter(e: KeyboardEvent) {
      if (e.key !== "Enter") return;
      if (!e.repeat) holding = timer !== undefined || inBar(e);
      else if (holding) e.preventDefault();
    }
    function resume() {
      delete document.body.dataset.settling;
      timer = undefined;
    }
    function click(e: MouseEvent) {
      if (timer !== undefined) {
        e.preventDefault();
        e.stopImmediatePropagation();
      } else if (inBar(e)) {
        document.body.dataset.settling = "true";
        timer = window.setTimeout(resume, 600);
      }
    }
    window.addEventListener("click", click, true);
    window.addEventListener("keydown", enter, true);
    return () => {
      window.removeEventListener("click", click, true);
      window.removeEventListener("keydown", enter, true);
      window.clearTimeout(timer);
      resume();
    };
  }, []);

  return (
    <>
      <span id="next-step" hidden>Next step</span>
      <div id="next-bar" className="sticky bottom-0 z-20 flex flex-col" />
    </>
  );
}

type Place = "here" | "up" | "down" | null;
type Parts = {
  tag: ReactNode;
  thing: {
    ref?: (node: HTMLElement | null) => void;
    "aria-describedby"?: string;
    "data-moving"?: true;
  };
};

function watch(element: HTMLElement, report: (place: Place) => void) {
  const header = document.querySelector<HTMLElement>("main header");
  let observer: IntersectionObserver;
  let live = true;
  function measure() {
    const covered = header && getComputedStyle(header).position === "sticky" ? header.offsetHeight : 0;
    observer?.disconnect();
    observer = new IntersectionObserver(([entry]) => {
      if (!live) return;
      const { width, top } = entry!.boundingClientRect;
      if (!width) report(null);
      else if (entry!.intersectionRatio >= 0.9) report("here");
      else report(top < window.innerHeight / 2 ? "up" : "down");
    }, { threshold: [0, 0.9], rootMargin: `-${covered}px 0px 0px` });
    observer.observe(element);
  }
  const size = new ResizeObserver(measure);
  if (header) size.observe(header);
  else measure();
  return () => {
    live = false;
    observer?.disconnect();
    size.disconnect();
  };
}

const STANDS = 500, TYPED = 3000, CHANGED = 1500;
// Kept for the whole window: the first key in a box can hand the label on to its button.
let typed = 0;

/** Whether the page still says no to something this person did. Nothing else stops the label: an agent
 * that failed, or a card that could not be loaded, can stand on a file for days. */
function refused(client: QueryClient) {
  const said = (all: { state: { error: Error | null } }[]) => all.flatMap(({ state }) => state.error?.message || []);
  const unread = said(client.getQueryCache().getAll());
  const answers = said(client.getMutationCache().getAll()).filter((words) => !unread.includes(words));
  return [...document.querySelectorAll("[role=alert]")].some((message) => !message.closest("[hidden], details:not([open])")
    && (message.matches("[data-refused]") || answers.some((words) => message.textContent!.includes(words))));
}

/** Whether the thing, or the bar while it is away, moves: from when the page stands still, without end.
 * The rhythm is in `index.css`. Ring and label carry the mark together, so they never run apart. */
function useMoving(play: boolean, here: boolean) {
  const [moving, move] = useState(false);
  const client = useQueryClient();
  // Before the browser paints: what moved in the bar would flash at the thing.
  useLayoutEffect(() => {
    if (!play) return;
    let timer: number | undefined;
    let changed = lastChange.get()?.time ?? 0;
    function wait() {
      const now = Date.now();
      window.clearTimeout(timer);
      timer = window.setTimeout(look, Math.max(STANDS, typed + TYPED - now, changed + CHANGED - now));
    }
    // Twice a second from then on: a message can come, go or be folded away anywhere on the page.
    function look() {
      move(!refused(client));
      wait();
    }
    function rest() {
      move(false);
      wait();
    }
    // Heard twice. On the way in it only keeps the time, before the first letter takes the label away
    // and this with it. A state changed there is drawn before React has read the letter: it is lost.
    function type({ target, eventPhase }: Event) {
      if (!(target as Element).matches("textarea, input:not([type=checkbox], [type=radio])")) return;
      if (eventPhase === Event.CAPTURING_PHASE) typed = Date.now();
      else rest();
    }
    // The ring gives way to the focus ring. Once the keyboard is gone both begin again.
    function leave({ target }: Event) {
      const left = target as Element;
      if (left.matches("[data-moving]") || left.querySelector(":scope > [data-moving]")) rest();
    }
    const forget = lastChange.subscribe(() => {
      const time = lastChange.get()?.time ?? changed;
      if (time === changed) return;
      changed = time;
      rest();
    });
    wait();
    window.addEventListener("scroll", wait, true);
    window.addEventListener("input", type, true);
    window.addEventListener("input", type);
    window.addEventListener("focusout", leave, true);
    return () => {
      forget();
      window.clearTimeout(timer);
      window.removeEventListener("scroll", wait, true);
      window.removeEventListener("input", type, true);
      window.removeEventListener("input", type);
      window.removeEventListener("focusout", leave, true);
      move(false);
    };
  }, [play, here, client]);
  return moving || undefined;
}

export function Next({ on, bar, paid, behind, reserve, children }: {
  on: boolean;
  bar?: { sentence: string; go?: string };
  paid?: boolean;
  behind?: boolean;
  reserve?: boolean;
  children: (parts: Parts) => ReactNode;
}) {
  const { user } = useAuth();
  const labels = useNextLabels(user);
  const [target, ref] = useState<HTMLElement | null>(null);
  const [place, setPlace] = useState<Place>(null);
  useLayoutEffect(() => {
    if (!target) return;
    const unwatch = watch(target, setPlace);
    return () => {
      unwatch();
      setPlace(null);
    };
  }, [target]);

  const active = useContext(NextVisible) && (labels || paid) && on;
  const here = active && place === "here";
  const away = active && bar && (place === "down" || (!paid && place === "up"));
  // A single scroll can skip over the target without changing its intersection.
  useEffect(() => {
    if (!away || !target) return;
    // Losing the bar shortens the page. Its last scroll can arrive before cleanup,
    // with no further report from the observer to take the bar away.
    const turn = () => setPlace((was) => was === "here" ? was : target.getBoundingClientRect().top < window.innerHeight / 2 ? "up" : "down");
    window.addEventListener("scroll", turn, true);
    return () => window.removeEventListener("scroll", turn, true);
  }, [away, target]);
  const moving = useMoving(!paid && !!(here || away), !!here);

  function lead() {
    const node = target!;
    node.scrollIntoView({ block: "center" });
    (node.hasAttribute("tabindex") ? node : node.querySelector<HTMLElement>("button") ?? node).focus({ preventScroll: true });
  }

  const mark = { "aria-describedby": "next-step", "data-moving": moving };
  const slot = away && document.getElementById("next-bar");
  const arrow = away && !paid && <NextTag points={place} moving={moving} />;
  return (
    <>
      {children({
        tag: labels && (on || reserve) && (
          <NextTag points={behind ? "left" : "right"} hidden={!here} moving={here ? moving : undefined} />
        ),
        thing: { ref: active ? ref : undefined, ...here && !paid && mark },
      })}
      {slot && createPortal(
        <div className={cn("flex flex-wrap items-center gap-x-5 gap-y-1 rounded-lg border bg-card px-3 py-2", paid && "absolute inset-x-0 bottom-0 not-only:static")}>
          <span>{bar.sentence}</span>
          {bar.go
            ? <button type="button" className={nextLink} onClick={lead} {...!paid && mark}>{arrow}{bar.go}</button>
            : children({ tag: arrow, thing: mark })}
        </div>,
        slot,
      )}
    </>
  );
}

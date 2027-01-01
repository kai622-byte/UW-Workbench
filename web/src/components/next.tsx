import { createContext, useContext, useEffect, useLayoutEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { useAuth } from "@/lib/auth";
import { useKnowsWay } from "@/lib/knows-way";
import { cn } from "@/lib/utils";

export const nextLink = "link inline-flex min-h-9 items-center gap-2";
type Direction = "up" | "down" | "left" | "right";
type Moving = true | "once" | undefined;

export function NextTag({ points, hidden, moving }: { points: Direction; hidden?: boolean; moving?: Moving }) {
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
    "data-moving"?: Moving;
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

export function Next({ on, bar, paid, behind, once, still, reserve, children }: {
  on: boolean;
  bar?: { sentence: string; go?: string };
  paid?: boolean;
  behind?: boolean;
  once?: boolean;
  still?: boolean;
  reserve?: boolean;
  children: (parts: Parts) => ReactNode;
}) {
  const { user } = useAuth();
  const { labels, moves } = useKnowsWay(user);
  const [target, ref] = useState<HTMLElement | null>(null);
  const [place, setPlace] = useState<Place>(null);
  const [stopped, stop] = useState<"bar" | "both">();
  useLayoutEffect(() => {
    if (!target) return;
    const unwatch = watch(target, (where) => {
      setPlace(where);
      if (!where) stop(undefined);
    });
    return () => {
      unwatch();
      setPlace(null);
      stop(undefined);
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
  const play = moves && !still && (here ? stopped !== "both" : away && !stopped);
  useEffect(() => {
    if (!play) return;
    const end = () => stop(here ? "both" : "bar");
    const events = ["pointerdown", "keydown", "wheel", "touchmove", "click"];
    for (const event of events) window.addEventListener(event, end, true);
    return () => {
      for (const event of events) window.removeEventListener(event, end, true);
    };
  }, [play, here]);

  function lead() {
    const node = target!;
    node.scrollIntoView({ block: "center" });
    (node.hasAttribute("tabindex") ? node : node.querySelector<HTMLElement>("button") ?? node).focus({ preventScroll: true });
  }

  const moving: Moving = play ? once ? "once" : true : undefined;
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

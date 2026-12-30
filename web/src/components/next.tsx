import { useEffect, useLayoutEffect, useState, type ReactNode } from "react";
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

export function NextBar() {
  return (
    <>
      <span id="next-step" hidden>Next step</span>
      <div id="next-bar" className="sticky bottom-0 z-20" />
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
  function measure() {
    const covered = header && getComputedStyle(header).position === "sticky" ? header.offsetHeight : 0;
    observer?.disconnect();
    observer = new IntersectionObserver(([entry]) => {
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
    observer?.disconnect();
    size.disconnect();
  };
}

export function Next({ on, bar, behind, once, still, reserve, children }: {
  on: boolean;
  bar?: { sentence: string; go?: string };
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
    if (target) return watch(target, (where) => {
      setPlace(where);
      if (!where) stop(undefined);
    });
  }, [target]);

  const active = labels && on;
  const here = active && place === "here";
  const away = active && bar && (place === "up" || place === "down");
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
    (node.querySelector<HTMLElement>("button") ?? node).focus({ preventScroll: true });
  }

  const moving: Moving = play ? once ? "once" : true : undefined;
  const mark = { "aria-describedby": "next-step", "data-moving": moving };
  const slot = away && document.getElementById("next-bar");
  const arrow = away && <NextTag points={place} moving={moving} />;
  return (
    <>
      {children({
        tag: labels && (on || reserve) && (
          <NextTag points={behind ? "left" : "right"} hidden={!here} moving={here ? moving : undefined} />
        ),
        thing: { ref: active ? ref : undefined, ...here && mark },
      })}
      {slot && createPortal(
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 rounded-lg border bg-card px-3 py-2">
          <span>{bar.sentence}</span>
          {bar.go
            ? <button type="button" className={nextLink} onClick={lead} {...mark}>{arrow}{bar.go}</button>
            : children({ tag: arrow, thing: mark })}
        </div>,
        slot,
      )}
    </>
  );
}

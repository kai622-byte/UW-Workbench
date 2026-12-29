import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation, useSearchParams } from "react-router";

/**
 * The part of the address a screen's state is kept under. The submission file keeps every
 * topic a person has opened, so each topic keeps its own state under its key
 * (`premises.sort`, `loss_runs.page`) and two topics' tables do not move each other.
 * `topic` itself is the page's, never a topic's. Outside a scope keys are used as given.
 */
export const UrlScope = createContext("");

/** The address a link opens a topic of the submission file with, with that topic's state. */
export function topicSearch(topic: string, state: Record<string, string> = {}): string {
  const params = new URLSearchParams({ topic });
  for (const [key, value] of Object.entries(state)) if (value) params.set(`${topic}.${key}`, value);
  return `?${params.toString()}`;
}

/** Keep the open files and each topic's state when linking within a submission. */
export function useTopicLink(topic: string) {
  const { search, key } = useLocation();
  return (place?: string) => {
    const next = new URLSearchParams(search);
    next.set("topic", topic);
    return { to: `?${next}${place ? "#" + place : ""}`, state: { topicLink: key } };
  };
}

/**
 * A screen's state in the address bar, so a view can be bookmarked, shared or saved.
 * Changes are applied to the latest parameters, not the ones from the render that
 * scheduled them, so a delayed update (a search box) cannot undo a newer change.
 */
export function useUrlState() {
  const scope = useContext(UrlScope);
  const prefix = scope ? `${scope}.` : "";
  const named = (key: string) => (key === "topic" ? key : prefix + key);
  const [params, setParams] = useSearchParams();
  const latest = useRef(params);
  // How many times the whole state was replaced (a saved view applied), so delayed
  // updates scheduled before it can tell they are out of date.
  const replacements = useRef(0);
  useEffect(() => {
    latest.current = params;
  }, [params]);

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(latest.current);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(named(key), value);
      else next.delete(named(key));
    }
    latest.current = next;
    setParams(next, { replace: true });
  }

  /** Replace every parameter of this screen at once (applying a saved view). */
  function replace(state: Record<string, string>) {
    let next: URLSearchParams;
    if (prefix) {
      // Only this topic's own state: the rest of the page keeps its address.
      next = new URLSearchParams(latest.current);
      for (const key of [...next.keys()]) if (key.startsWith(prefix)) next.delete(key);
      for (const [key, value] of Object.entries(state)) if (key !== "topic") next.set(prefix + key, value);
    } else {
      next = new URLSearchParams(state);
    }
    replacements.current += 1;
    latest.current = next;
    setParams(next, { replace: true });
  }

  function all(): Record<string, string> {
    if (!prefix) return Object.fromEntries(params.entries());
    return Object.fromEntries(
      [...params.entries()]
        .filter(([key]) => key.startsWith(prefix))
        .map(([key, value]) => [key.slice(prefix.length), value]),
    );
  }

  return {
    params,
    get: (key: string) => params.get(named(key)) ?? "",
    update,
    replace,
    /** A number that changes whenever the whole state is replaced. */
    replacements: () => replacements.current,
    /** Every parameter of this screen, for saving as a view. */
    all,
  };
}

export type UrlState = ReturnType<typeof useUrlState>;

/** How long the search box waits after the last keystroke before it writes to the address. */
const SEARCH_DELAY_MS = 250;

/**
 * A screen's search box over its state in the address: the text in the box, and the search
 * the API is asked for (`q`), which follows a moment after typing stops and starts the list
 * again from its first page. The search itself is the API's.
 *
 * It takes the screen's own `useUrlState()`, the one its `SavedViews` gets, since the count
 * of replacements is that instance's. The box's own search coming back from the address
 * leaves the text as it is: spaces included, and whatever has been typed since. Any other
 * search the address comes to hold (a saved view, a cleared filter, a link, Back) is shown
 * in the box, and a search that still waits is dropped: a saved view wins over it.
 */
export function useUrlSearch(url: UrlState) {
  const q = url.get("q");
  const replaced = url.replacements();
  // The box: its text; the address it was last set against (its search and the count of
  // replacements); the search the box wrote itself and has not yet seen come back; and
  // how many times the address has reset the text.
  const [box, setBox] = useState({ text: q, q, replaced, wrote: null as string | null, resets: 0 });
  if (q !== box.q || replaced !== box.replaced) {
    const own = replaced === box.replaced && q === box.wrote;
    setBox({ text: own ? box.text : q, q, replaced, wrote: null, resets: box.resets + (own ? 0 : 1) });
  }
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  // Nothing waits past a reset of the text, or past the screen. A layout effect, so the
  // search is dropped in the same commit that resets the text, not a frame later.
  useLayoutEffect(() => () => clearTimeout(timer.current), [box.resets]);

  /** The box's text changed: show it now, and search for it once typing has stopped. */
  function type(value: string) {
    setBox((now) => ({ ...now, text: value }));
    clearTimeout(timer.current);
    // Typed onto the text of this many replacements: a saved view applied since, shown
    // yet or not, makes the search out of date.
    const replacedAt = box.replaced;
    timer.current = setTimeout(() => {
      if (url.replacements() !== replacedAt) return;
      setBox((now) => ({ ...now, wrote: value.trim() }));
      url.update({ q: value.trim(), page: "" });
    }, SEARCH_DELAY_MS);
  }

  /**
   * For "Clear filters": empty the box and drop a search that still waits, at once. The
   * screen clears the search in the address together with its other filters.
   */
  function clear() {
    clearTimeout(timer.current);
    setBox((now) => ({ ...now, text: "", wrote: null }));
  }

  return { q, text: box.text, type, clear };
}

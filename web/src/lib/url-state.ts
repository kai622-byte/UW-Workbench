import { createContext, useContext, useEffect, useRef } from "react";
import { useSearchParams } from "react-router";

/**
 * The part of the address a screen's state is kept under. The submission file shows
 * every topic on one page, so each topic keeps its own state under its key
 * (`premises.sort`, `loss_runs.page`) and two tables on the page do not move each other.
 * `topic` itself is the page's, never a topic's. Outside a scope keys are used as given.
 */
export const UrlScope = createContext("");

/** The address a link opens a topic of the submission file with, with that topic's state. */
export function topicSearch(topic: string, state: Record<string, string> = {}): string {
  const params = new URLSearchParams({ topic });
  for (const [key, value] of Object.entries(state)) if (value) params.set(`${topic}.${key}`, value);
  return `?${params.toString()}`;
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

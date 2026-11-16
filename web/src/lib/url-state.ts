import { useEffect, useRef } from "react";
import { useSearchParams } from "react-router";

/**
 * A screen's state in the address bar, so a view can be bookmarked, shared or saved.
 * Changes are applied to the latest parameters, not the ones from the render that
 * scheduled them, so a delayed update (a search box) cannot undo a newer change.
 */
export function useUrlState() {
  const [params, setParams] = useSearchParams();
  const latest = useRef(params);
  useEffect(() => {
    latest.current = params;
  }, [params]);

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(latest.current);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    latest.current = next;
    setParams(next, { replace: true });
  }

  /** Replace every parameter at once (applying a saved view). */
  function replace(state: Record<string, string>) {
    const next = new URLSearchParams(state);
    latest.current = next;
    setParams(next, { replace: true });
  }

  return {
    params,
    get: (key: string) => params.get(key) ?? "",
    update,
    replace,
    /** Every parameter, for saving as a view. */
    all: (): Record<string, string> => Object.fromEntries(params.entries()),
  };
}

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
  // How many times the whole state was replaced (a saved view applied), so delayed
  // updates scheduled before it can tell they are out of date.
  const replacements = useRef(0);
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
    replacements.current += 1;
    latest.current = next;
    setParams(next, { replace: true });
  }

  return {
    params,
    get: (key: string) => params.get(key) ?? "",
    update,
    replace,
    /** A number that changes whenever the whole state is replaced. */
    replacements: () => replacements.current,
    /** Every parameter, for saving as a view. */
    all: (): Record<string, string> => Object.fromEntries(params.entries()),
  };
}

import { useSyncExternalStore } from "react";

import type { Me } from "@/lib/api";

const key = (user: Me) => `uw.next-step.${user.organisation.id}.${user.id}`;
const temporary = new Map<string, string>();
const changed = new EventTarget();

// Saved under this name before, with a count of files that switched the labels off by itself.
// Nobody can tell whose choice an "off" was, so everybody starts with them on.
try {
  for (const name of Object.keys(localStorage)) if (name.startsWith("uw.next.")) localStorage.removeItem(name);
} catch {
  // A browser that refuses its storage has nothing saved.
}

function read(name: string) {
  try {
    return temporary.get(name) ?? localStorage.getItem(name) ?? "";
  } catch {
    return "";
  }
}

export function showNextStep(user: Me, on: boolean) {
  const name = key(user), choice = on ? "" : "off";
  try {
    localStorage.setItem(name, choice);
    // A browser can also refuse reads independently of writes.
    localStorage.getItem(name);
    temporary.delete(name);
  } catch {
    temporary.set(name, choice);
  }
  changed.dispatchEvent(new Event("change"));
}

function subscribe(notify: () => void) {
  changed.addEventListener("change", notify);
  window.addEventListener("storage", notify);
  return () => {
    changed.removeEventListener("change", notify);
    window.removeEventListener("storage", notify);
  };
}

/** Whether this browser shows the person the label "Next". */
export function useNextLabels(user: Me | null) {
  return useSyncExternalStore(subscribe, () => user ? read(key(user)) : "off") !== "off";
}

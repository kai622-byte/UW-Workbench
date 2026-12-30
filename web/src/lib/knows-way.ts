import { useSyncExternalStore } from "react";

import type { Me } from "@/lib/api";

const key = (user: Me) => `uw.next.${user.organisation.id}.${user.id}`;
const temporary = new Map<string, string>();
const changed = new EventTarget();
let justOff: string | undefined;

function read(name: string) {
  try {
    return temporary.get(name) ?? localStorage.getItem(name) ?? "";
  } catch {
    return "";
  }
}

function write(name: string, files: string) {
  try {
    localStorage.setItem(name, files);
    // A browser can also refuse reads independently of writes.
    localStorage.getItem(name);
    temporary.delete(name);
  } catch {
    temporary.set(name, files);
  }
  changed.dispatchEvent(new Event("change"));
}

export function showNextStep(user: Me, on: boolean) {
  justOff = undefined;
  write(key(user), on ? "" : "off");
}

export function decidedOn(user: Me, id: string) {
  const name = key(user);
  const files = read(name).split(",").filter(Boolean);
  if (files.includes("off") || files.includes(id)) return;
  files.push(id);
  if (files.length < 10) return write(name, files.join(","));

  justOff = name;
  document.addEventListener("click", () => {
    justOff = undefined;
    changed.dispatchEvent(new Event("change"));
  }, { capture: true, once: true });
  write(name, "off");
}

function subscribe(notify: () => void) {
  changed.addEventListener("change", notify);
  window.addEventListener("storage", notify);
  return () => {
    changed.removeEventListener("change", notify);
    window.removeEventListener("storage", notify);
  };
}

export function useKnowsWay(user: Me | null) {
  const name = user && key(user);
  const files = useSyncExternalStore(subscribe, () => name ? read(name) : "off");
  const labels = files !== "off";
  const message = useSyncExternalStore(subscribe, () => justOff === name);
  return { labels, moves: labels && files.split(",").length < 3, justOff: !labels && message };
}

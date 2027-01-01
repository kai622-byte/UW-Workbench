import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { Me } from "@/lib/api";

const person = (id: string) => ({ id, organisation: { id: "o1", name: "Test Carrier" } }) as Me;
const priya = person("priya");

let program: typeof import("./knows-way");
/** The program as a browser loads it that has this saved. */
async function load(saved: Record<string, string> = {}) {
  for (const [name, value] of Object.entries(saved)) localStorage.setItem(name, value);
  vi.resetModules();
  program = await import("./knows-way");
}
const show = (user: Me | null = priya) => renderHook(() => program.useNextLabels(user)).result;
const choose = (on: boolean) => act(() => program.showNextStep(priya, on));

beforeEach(() => load());
afterEach(() => { vi.restoreAllMocks(); });

const files = (count: number) => Array.from({ length: count }, (_, n) => `file-${n + 1}`).join(",");
it.each([["three files", files(3)], ["ten files", files(10)], ["“off”", "off"]])("begins with the labels on for everybody, whatever was saved before: %s", async (_what, saved) => {
  await load({ "uw.next.o1.priya": saved, "uw.next.o1.halima": "off", "uw.start.o1.priya": "queue" });
  expect(show().current).toBe(true);
  expect(show(person("halima")).current).toBe(true);
  expect({ ...localStorage }).toEqual({ "uw.start.o1.priya": "queue" });
});

it("keeps the choice when the program is loaded again, for one person of one organisation", async () => {
  choose(false);
  await load();
  expect(show().current).toBe(false);
  expect(show(person("halima")).current).toBe(true);
  expect(show({ ...priya, organisation: { id: "o2", name: "Other" } } as Me).current).toBe(true);
  choose(true);
  await load();
  expect(show().current).toBe(true);
});

it("follows the switch in another window", () => {
  const shown = show();
  for (const choice of ["off", ""]) {
    act(() => {
      localStorage.setItem("uw.next-step.o1.priya", choice);
      window.dispatchEvent(new StorageEvent("storage"));
    });
    expect(shown.current).toBe(choice === "");
  }
});

it("shows no label without a signed-in reader", () => {
  expect(show(null).current).toBe(false);
});

it.each(["getItem", "setItem"] as const)("still switches, until the page is loaded again, where the browser refuses %s", (refused) => {
  vi.spyOn(Storage.prototype, refused).mockImplementation(() => { throw new Error("refused"); });
  const shown = show();
  expect(shown.current).toBe(true);
  choose(false);
  expect(shown.current).toBe(false);
});

it("loads where the browser refuses its storage altogether", async () => {
  vi.stubGlobal("localStorage", new Proxy({}, { get() { throw new Error("refused"); }, ownKeys() { throw new Error("refused"); } }));
  try {
    await load();
    const shown = show();
    expect(shown.current).toBe(true);
    choose(false);
    expect(shown.current).toBe(false);
  } finally {
    vi.unstubAllGlobals();
  }
});

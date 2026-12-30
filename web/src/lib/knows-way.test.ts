import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { Me } from "@/lib/api";

import { decidedOn, showNextStep, useKnowsWay } from "./knows-way";

const person = (id: string) => ({ id, organisation: { id: "o1", name: "Test Carrier" } }) as Me;
const priya = person("priya");
const show = (user = priya) => renderHook(() => useKnowsWay(user)).result;
const decide = (from: number, to: number, user = priya) =>
  act(() => { for (let n = from; n <= to; n += 1) decidedOn(user, `file-${n}`); });

afterEach(() => {
  act(() => showNextStep(priya, true));
  vi.restoreAllMocks();
});

it("moves for three files and labels for ten, each file once, then says so until the next click", () => {
  const way = show();
  decide(1, 2);
  decide(1, 2);
  expect(way.current).toEqual({ labels: true, moves: true, justOff: false });
  decide(3, 3);
  expect(way.current).toEqual({ labels: true, moves: false, justOff: false });
  decide(4, 9);
  expect(way.current).toEqual({ labels: true, moves: false, justOff: false });
  decide(10, 10);
  expect(way.current).toEqual({ labels: false, moves: false, justOff: true });
  // Nothing about the files is kept once the labels are gone.
  expect(Object.values(localStorage)).toEqual(["off"]);
  act(() => document.body.click());
  expect(way.current).toEqual({ labels: false, moves: false, justOff: false });
  decide(11, 11);
  expect(way.current.labels).toBe(false);
});

it("withdraws the sentence when another window brings the labels back", () => {
  const way = show();
  decide(1, 10);
  expect(way.current.justOff).toBe(true);
  act(() => {
    localStorage.setItem("uw.next.o1.priya", "");
    window.dispatchEvent(new StorageEvent("storage"));
  });
  expect(way.current).toEqual({ labels: true, moves: true, justOff: false });
});

it("stays off when switched off, and begins from the first file when switched on", () => {
  const way = show();
  decide(1, 5);
  act(() => showNextStep(priya, false));
  expect(way.current).toEqual({ labels: false, moves: false, justOff: false });
  act(() => showNextStep(priya, true));
  expect(way.current).toEqual({ labels: true, moves: true, justOff: false });
  decide(1, 3);
  expect(way.current.moves).toBe(false);
});

it("shows neither a step nor a message without a signed-in reader", () => {
  expect(renderHook(() => useKnowsWay(null)).result.current).toEqual({ labels: false, moves: false, justOff: false });
});

it("counts for one person of one organisation", () => {
  decide(1, 10);
  expect(show().current.labels).toBe(false);
  expect(show(person("halima")).current).toEqual({ labels: true, moves: true, justOff: false });
  expect(show({ ...priya, organisation: { id: "o2", name: "Other" } } as Me).current.labels).toBe(true);
});

it("adds to what another window has counted meanwhile, and follows it", () => {
  const way = show();
  decide(1, 1);
  const key = Object.keys(localStorage)[0]!;
  act(() => {
    localStorage.setItem(key, "file-1,file-8,file-9");
    window.dispatchEvent(new StorageEvent("storage", { key }));
  });
  expect(way.current.moves).toBe(false);
  decide(3, 3);
  expect(localStorage.getItem(key)).toBe("file-1,file-8,file-9,file-3");
});

it("without the browser's storage still counts, and the switch holds until the page is loaded again", () => {
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("full"); });
  const way = show();
  decide(1, 3);
  expect(way.current).toEqual({ labels: true, moves: false, justOff: false });
  act(() => showNextStep(priya, false));
  expect(way.current.labels).toBe(false);
  expect(localStorage).toHaveLength(0);
});

it("reads again before writing even while another window's event is queued", () => {
  const way = show();
  decide(1, 1);
  const key = "uw.next.o1.priya";
  localStorage.setItem(key, "file-1,file-8");
  decide(2, 2);
  expect(way.current.moves).toBe(false);
  expect(localStorage.getItem(key)).toBe("file-1,file-8,file-2");
  localStorage.setItem(key, "off");
  decide(3, 3);
  expect(localStorage.getItem(key)).toBe("off");
});

it("still switches when the browser refuses even a read", () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw Error(); });
  const way = show();
  expect(way.current.labels).toBe(true);
  act(() => showNextStep(priya, false));
  expect(way.current.labels).toBe(false);
});

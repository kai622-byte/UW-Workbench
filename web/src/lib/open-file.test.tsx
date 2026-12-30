import { act, render, renderHook, screen } from "@testing-library/react";
import { MemoryRouter, useNavigate } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { api, type SubmissionDetail } from "./api";
import { useForgetChange, useOpenFile } from "./open-file";
import { lastChange, type Change } from "./what-changed";

let user = { id: "priya" };
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user }) }));

const change: Change = { file: "s1", at: "overview", time: 1, did: ["Saved."], followed: [], marks: {}, seen: {} };
function Shell({ to }: { to: string }) {
  useForgetChange();
  const go = useNavigate();
  return <button onClick={() => void go(to)}>Go</button>;
}
const shell = (to = "/queue") => <MemoryRouter initialEntries={["/submissions/s1"]}><Shell to={to} /></MemoryRouter>;

beforeEach(() => { user = { id: "priya" }; });
afterEach(() => act(() => lastChange.set(null)));

it.each([
  ["another topic", "/submissions/s1?topic=triage", true],
  ["the values", "/submissions/s1/review", true],
  ["another file", "/submissions/s2", false],
  ["the work queue", "/queue", false],
])("a change on the way to %s", (_where, path, kept) => {
  render(shell(path));
  act(() => lastChange.set(change));
  act(() => screen.getByRole("button").click());
  expect(lastChange.get() !== null).toBe(kept);
});

it("a change is not there for the next person at this window", () => {
  const { rerender } = render(shell());
  act(() => lastChange.set(change));
  rerender(shell());
  expect(lastChange.get()).not.toBeNull();
  user = { id: "constance" };
  rerender(shell());
  expect(lastChange.get()).toBeNull();
});

const saved = { id: "s1", version: 2, stage_label: "In review", assigned_underwriter: { id: "priya", name: "Priya" } } as SubmissionDetail;
it.each([
  ["the same file read again", {}, true],
  ["a reading from before the click", { version: 1, stage_label: "Triaged" }, true],
  ["a colleague's change that leaves both", { version: 3 }, true],
  ["a colleague's hand-off", { version: 3, stage_label: "Ready for rating" }, false],
  ["a colleague who takes the file", { version: 3, assigned_underwriter: { id: "halima", name: "Halima" } }, false],
])("a change of the stage or the underwriter, and then %s", (_what, more, kept) => {
  vi.spyOn(api, "fileOpened").mockResolvedValue(undefined as never);
  act(() => lastChange.set({ ...change, version: 2, marks: { stage: { was: "Triaged", now: "In review" }, assigned: { was: "nobody", now: "Priya" } } }));
  const { rerender } = renderHook((file: SubmissionDetail) => useOpenFile("s1", { data: file, dataUpdatedAt: file.version }), { initialProps: saved });
  expect(lastChange.get()).not.toBeNull();
  rerender({ ...saved, ...more } as SubmissionDetail);
  expect(lastChange.get() !== null).toBe(kept);
});

it.each([
  ["neither", { confirmed: { was: "0", now: "1" } }, true],
  ["only the stage, as after a start", { stage: { was: "Triaged", now: "In review" } }, true],
  ["only the underwriter, whom a colleague has replaced", { assigned: { was: "nobody", now: "Priya" } }, false],
  ["nobody as underwriter, and somebody has the file now", { assigned: { was: "Priya", now: "Unassigned" } }, false],
])("a change that names %s, when a colleague has given the file to somebody", (_what, marks, kept) => {
  act(() => lastChange.set({ ...change, version: 2, marks }));
  act(() => lastChange.check({ ...saved, version: 3, assigned_underwriter: { id: "halima", name: "Halima", title: null } }));
  expect(lastChange.get() !== null).toBe(kept);
});

it("a change to nobody stands while nobody has the file", () => {
  act(() => lastChange.set({ ...change, version: 2, marks: { assigned: { was: "Priya", now: "Unassigned" } } }));
  act(() => lastChange.check({ ...saved, version: 3, assigned_underwriter: null }));
  expect(lastChange.get()).not.toBeNull();
});

it("another submission cannot undo this one's change even at a later version", () => {
  const mine = { ...change, marks: { stage: { was: "Triaged", now: "In review" } } };
  lastChange.set(mine);
  lastChange.check({ id: "s2", version: 8, stage_label: "Triaged" } as SubmissionDetail);
  expect(lastChange.get()).toBe(mine);
  lastChange.check({ id: "s1", version: 8, stage_label: "Triaged" } as SubmissionDetail);
  expect(lastChange.get()).toBeNull();
});

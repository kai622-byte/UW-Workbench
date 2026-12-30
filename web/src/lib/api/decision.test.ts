import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { api, openFile } from "@/lib/api";

let close: () => void;
const heard = vi.fn();
let stop: () => void;
beforeEach(() => {
  close = openFile.open("s1");
  openFile.saw("s1", 7);
  stop = openFile.onChanged(heard);
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(Response.json({ detail: "changed", code: "file_changed", submission_id: "s1" }, { status: 409 }))));
});
afterEach(() => { close(); stop(); heard.mockReset(); vi.unstubAllGlobals(); });

/** Every action that says beside its button why nothing was saved: the shell does not say it too. */
it.each([
  ["confirm a value", () => api.confirmFact("f1")],
  ["correct a value", () => api.overrideFact("f1", "2", "Wrong", undefined)],
  ["confirm several values", () => api.confirmFacts("s1", ["f1"])],
  ["enter a value", () => api.enterValue("s1", "insured.sic_code", "7642")],
  ["re-score", () => api.rescore("s1")],
  ["drop a line", () => api.dropLine("s1", "excess", "Placed elsewhere")],
  ["restore a line", () => api.restoreLine("s1", "excess")],
  ["confirm a flag", () => api.confirmFlag("s1", "g1")],
  ["dismiss a flag", () => api.dismissFlag("s1", "g1", "Not so")],
  ["change an endorsement", () => api.adjustEndorsement("s1", { line: "excess", endorsement_code: "1", selected: false, reason: "No" })],
  ["run the recommendations again", () => api.runEndorsementsAgain("s1")],
  ["record an outcome", () => api.recordOutcome("s1", {} as never)],
  ["record a wait", () => api.setWaitingOn("s1", "broker", "loss runs", null)],
  ["end a wait", () => api.clearWaitingOn("s1")],
  ["take the file", () => api.claim("s1")],
  ["assign the file", () => api.assign("s1", "u2")],
])("%s: goes out on the version on the page, and says a refusal once", async (_name, act) => {
  await expect(act()).rejects.toMatchObject({ code: "file_changed" });
  expect(new Headers(vi.mocked(fetch).mock.calls[0]![1]!.headers).get("X-Submission-Version")).toBe("7");
  expect(heard).toHaveBeenCalledExactlyOnceWith("s1", true);
});

it.each([
  ["a value", () => api.enterValue("s1", "a", "7"), { path: "a", value: "7" }],
  ["an estimate", () => api.enterValue("s1", "a", "7", true), { path: "a", value: "7", estimated: true }],
  ["a wait with a date", () => api.setWaitingOn("s1", "broker", "loss runs", "2027-01-06"), { party: "broker", thing: "loss runs", due_on: "2027-01-06" }],
  ["a wait without one", () => api.setWaitingOn("s1", "broker", "loss runs", ""), { party: "broker", thing: "loss runs", due_on: null }],
  ["the end of a wait with a note", () => api.clearWaitingOn("s1", "They wrote"), { note: "They wrote" }],
  ["the end of a wait without one", () => api.clearWaitingOn("s1", ""), { note: null }],
])("sends %s as the person gave it", async (_name, act, body) => {
  await expect(act()).rejects.toThrow();
  expect(JSON.parse(vi.mocked(fetch).mock.calls[0]![1]!.body as string)).toEqual(body);
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api, type ActivityEvent } from "@/lib/api";
import { NotSaved } from "@/lib/use-change";
import { lastChange, type Change } from "@/lib/what-changed";
import { changes, marked } from "@/test/changed";

import { Marks, SpokenChange, Unsaved, WhatChanged } from "./what-changed";

const change = (over: Partial<Change> = {}): Change => ({
  file: "s1", at: "triage/lines", time: Date.now(), seen: {}, marks: { score: { was: "50", now: "35" } },
  did: ["You dropped excess. Lines: ", { was: "3", now: "2" }, "."], followed: [" Score: ", { was: "50", now: "35" }, "."], ...over,
});
const wrap = (children: React.ReactNode, path = "/submissions/s1") => (
  <QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={[path]}>{children}</MemoryRouter></QueryClientProvider>
);
afterEach(() => { act(() => lastChange.set(null)); vi.restoreAllMocks(); });

describe("the row “What changed”", () => {
  it("shows the old value crossed out and the new one beside it, in words for a screen reader too", () => {
    lastChange.set(change());
    render(wrap(<WhatChanged file="s1" at="triage/lines" />));
    expect(changes()).toEqual(["You dropped excess. Lines: ~~3~~ **2**. Score: ~~50~~ **35**."]);
    expect(document.querySelector("[data-changed]")).toHaveTextContent("Lines: before 3, now 2.");
    expect(document.querySelectorAll("del")).toHaveLength(2);
  });

  it("gives words the look of a new value, and leaves a mark that has its own", () => {
    lastChange.set(change({ marks: { tier: { was: "Considered", now: "Undesirable" } } }));
    render(wrap(<><Marks file="s1" of="tier" now="Undesirable" /><Marks file="s1" of="tier" now="Undesirable"><b>Undesirable</b></Marks></>));
    const [words, own] = document.querySelectorAll("ins");
    expect(words).toHaveClass("bg-accent", "font-semibold");
    expect(own).not.toHaveClass("bg-accent");
  });

  it.each([
    ["at the control that was used", "triage/lines", { at: "triage/lines" }, 1],
    ["not at another control", "triage/lines", { at: "triage/missing" }, 0],
    ["at the top of another page", "triage/lines", { page: "overview" }, 1],
    ["not at the top of its own page, where the control shows it", "triage/lines", { page: "triage", at: "triage/decisions" }, 0],
    ["not twice when the header shows it", "header", { page: "overview" }, 0],
    ["at the top for the place that is the top", "triage/decisions", { page: "triage", at: "triage/decisions" }, 1],
  ])("stands %s", (_where, at, place, rows) => {
    lastChange.set(change({ at }));
    render(wrap(<WhatChanged file="s1" {...place} />));
    expect(changes()).toHaveLength(rows);
  });

  it("stands on no other file, and nowhere for a change that is only marked", () => {
    lastChange.set(change({ at: "header" }));
    const { rerender } = render(wrap(<WhatChanged file="s2" at="header" />));
    expect(changes()).toEqual([]);
    act(() => lastChange.set(change({ at: "header", did: [] })));
    rerender(wrap(<WhatChanged file="s1" at="header" />));
    expect(changes()).toEqual([]);
  });

  it.each([
    ["waiting", "The score is being worked out again.", false],
    ["unscored", "The value is saved, but the score could not be worked out.", true],
    ["failed", "The new score is not there yet.", true],
  ] as const)("says where the score is: %s", (followed, words, refresh) => {
    lastChange.set(change({ followed }));
    render(wrap(<WhatChanged file="s1" at="triage/lines" />));
    expect(changes()[0]).toContain(words);
    expect(screen.queryAllByRole("button", { name: "Refresh" })).toHaveLength(refresh ? 1 : 0);
  });

  it("“Refresh” names nothing once a colleague has changed the file", async () => {
    vi.spyOn(api, "activity").mockResolvedValue([{ action: "fact.overridden", actor_type: "user", actor_name: "Halima Osei" } as ActivityEvent]);
    lastChange.set(change({ followed: "failed", entry: /^fact\.confirmed$/, by: "Priya Venkataraman" }));
    render(wrap(<WhatChanged file="s1" at="triage/lines" />));
    act(() => screen.getByRole("button", { name: "Refresh" }).click());
    await waitFor(() => expect(changes()).toEqual(["You dropped excess. Lines: ~~3~~ **2**. The file has been changed again since."]));
  });

  it("moves only while it is new, and not again when the topic is shown again", async () => {
    lastChange.set(change({ time: Date.now() - 5_000 }));
    render(wrap(<WhatChanged file="s1" at="triage/lines" />));
    expect(document.querySelector("[data-changed]")).toHaveAttribute("data-changed", "");
    act(() => lastChange.set(change()));
    expect(document.querySelector("[data-changed]")).toHaveAttribute("data-changed", "moving");
    await waitFor(() => expect(document.querySelector("[data-changed]")).toHaveAttribute("data-changed", ""));
  });

  it("leaves the keyboard alone when it is only shown again", async () => {
    lastChange.set(change({ time: Date.now() - 5_000 }));
    render(wrap(<details data-detail="tier"><WhatChanged file="s1" at="triage/lines" /></details>));
    await new Promise((resolve) => setTimeout(resolve, 80));
    expect(document.body).toHaveFocus();
    expect(document.querySelector("details")).not.toHaveAttribute("open");
  });

  it("takes the keyboard's place only when that is lost, and opens the part it stands in", async () => {
    const page = (row: boolean) => wrap(
      <><button>Drop</button><details data-detail="tier"><WhatChanged file="s1" at="triage/lines" /></details>{!row && <input autoFocus aria-label="reason" />}</>,
    );
    const { rerender } = render(page(false));
    screen.getByRole("button", { name: "Drop" }).focus();
    act(() => lastChange.set(change()));
    await new Promise((resolve) => setTimeout(resolve, 80));
    expect(screen.getByRole("button", { name: "Drop" })).toHaveFocus();
    expect(document.querySelector("details")).toHaveAttribute("open");
    // The form that had the focus closes just after the row has appeared.
    screen.getByLabelText("reason").focus();
    act(() => lastChange.set(change({ time: Date.now() + 1 })));
    rerender(page(true));
    await waitFor(() => expect(document.activeElement).toHaveTextContent(/^What changed$/));
  });

  it("leads to the line the guide now suggests declining", () => {
    lastChange.set(change({ followed: [" ", { now: "the guide suggests declining XS.", why: "excess" }] }));
    render(wrap(<WhatChanged file="s1" at="triage/lines" />));
    expect(screen.getByRole("link", { name: "See why" })).toHaveAttribute("href", "/submissions/s1?topic=triage#line-excess");
  });
});

describe("a mark at a value elsewhere", () => {
  const show = (now: string) => render(wrap(<p>Score <Marks file="s1" of="score" now={now} /></p>)).container;

  it("stands while the value is the one the click led to, and goes when it moves on", () => {
    lastChange.set(change());
    expect(marked(show("35"))).toBe("Score ~~50~~ **35**");
    // Somebody else's change, or the night's work: the value is shown, and claimed for nobody.
    expect(marked(show("45"))).toBe("Score 45");
  });
});

describe("what a screen reader hears", () => {
  it("is the change once, then what followed, in a place that was there before", () => {
    render(wrap(<SpokenChange />));
    const region = screen.getByRole("status");
    expect(region).toBeEmptyDOMElement();
    const now = change({ followed: "waiting" });
    act(() => lastChange.set(now));
    expect(region).toHaveTextContent(/^You dropped excess\. Lines: before 3, now 2\.$/);
    const first = region.firstChild;
    act(() => lastChange.add(now, { followed: [" Score: ", { was: "50", now: "35" }, "."] }));
    expect(region).toHaveTextContent("Score: before 50, now 35.");
    // The first part is the same node: it is not read out again.
    expect(region.firstChild).toBe(first);
    expect(region).toHaveAttribute("aria-atomic", "false");
  });

  it.each([
    ["unscored", "The value is saved, but the score could not be worked out."],
    ["failed", "The new score is not there yet."],
  ] as const)("is also that there is no new score: %s", (followed, words) => {
    render(wrap(<SpokenChange />));
    act(() => lastChange.set(change({ followed })));
    expect(screen.getByRole("status").lastElementChild).toHaveTextContent(words);
  });

  it("holds no link that only the keyboard would find", () => {
    render(wrap(<SpokenChange />));
    act(() => lastChange.set(change({ followed: [" ", { now: "the guide suggests declining XS.", why: "excess" }] })));
    expect(screen.getByRole("status")).toHaveTextContent("New: the guide suggests declining XS.");
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("has its place only on a file's pages, where a click changes something", () => {
    render(wrap(<SpokenChange />, "/queue"));
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("names the underwriter when only the header changes", () => {
    render(wrap(<SpokenChange />));
    act(() => lastChange.set(change({ did: [], followed: [], marks: { assigned: { was: "nobody", now: "Halima Osei" } } })));
    expect(screen.getByRole("status")).toHaveTextContent(/^Underwriter: before nobody, now Halima Osei\.$/);
  });
});

describe("nothing saved", () => {
  it("says why, and offers another try only when it is not known", async () => {
    const again = vi.fn();
    const { rerender } = render(wrap(<Unsaved error={new NotSaved("Nothing changed. The file is closed.")} />));
    expect(screen.getByRole("alert")).toHaveTextContent(/^Nothing changed\. The file is closed\.$/);
    await waitFor(() => expect(document.activeElement).toHaveTextContent("Nothing changed."));
    rerender(wrap(<Unsaved error={new NotSaved("Could not confirm whether this was saved.", again)} />));
    screen.getByRole("button", { name: "Try again" }).click();
    expect(again).toHaveBeenCalledTimes(1);
  });
});

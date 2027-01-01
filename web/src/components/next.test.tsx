import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render as draw, screen } from "@testing-library/react";
import { useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";

import type { Me } from "@/lib/api";
import { showNextStep } from "@/lib/knows-way";
import { lastChange, type Change } from "@/lib/what-changed";
import { testClock } from "@/test/clock";
import { nexts } from "@/test/next";

import { Next, NextBar } from "./next";

const me = { id: "priya", organisation: { id: "o1" } } as Me;
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { id: "priya", organisation: { id: "o1" } } }) }));

/** Moves the thing in and out of the window: the share of it that is seen, and where it is. */
let see: (share: number, top?: number, width?: number) => void;
let margin: string | undefined;
beforeEach(() => {
  vi.stubGlobal("IntersectionObserver", class {
    constructor(report: IntersectionObserverCallback, options?: IntersectionObserverInit) {
      margin = options?.rootMargin;
      see = (intersectionRatio, top = 10, width = 100) =>
        act(() => report([{ intersectionRatio, boundingClientRect: { top, width, height: 20 } } as IntersectionObserverEntry], this as never));
    }
    observe() {}
    disconnect() {}
  });
});
afterEach(() => {
  act(() => showNextStep(me, true));
  vi.unstubAllGlobals();
});

const press = vi.fn();
const client = new QueryClient();
const render = (page: ReactNode) => draw(page, { wrapper: ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider> });
afterEach(() => client.clear());
type Props = Partial<Parameters<typeof Next>[0]>;
const tree = (props: Props = {}, message?: ReactNode) => (
  <main>
    {message}
    <Next on bar={{ sentence: "Look through them.", go: "Go to the hand-off" }} {...props}>
      {({ tag, thing }) => <>{tag}<button type="button" onClick={press} {...thing}>Hand off</button></>}
    </Next>
    <NextBar />
  </main>
);
const button = () => screen.getByRole("button", { name: "Hand off" });
const moving = () => [...document.querySelectorAll("[data-moving]")].map((e) => e.textContent);

describe("the label", () => {
  it("is there once it is known where the thing is, and names it for a screen reader", () => {
    render(tree());
    expect(document.querySelector("[data-next-tag]")).toHaveClass("invisible");
    expect(moving()).toEqual([]);
    see(1);
    expect(nexts()).toEqual(["Hand off"]);
    expect(button()).toHaveAccessibleDescription("Next step");
    expect(button()).toHaveAccessibleName("Hand off");
  });

  it("leaves its room where it is asked to, and nothing for somebody who has switched it off", () => {
    const { rerender } = render(tree());
    rerender(tree({ on: false, reserve: true }));
    expect(nexts()).toEqual([]);
    expect(document.querySelectorAll("[data-next-tag]")).toHaveLength(1);
    rerender(tree({ on: false }));
    expect(document.querySelectorAll("[data-next-tag]")).toHaveLength(0);
    act(() => showNextStep(me, false));
    rerender(tree({ reserve: true }));
    expect(document.querySelectorAll("[data-next-tag]")).toHaveLength(0);
    expect(button()).not.toHaveAccessibleDescription();
    see(0, 5000);
    expect(document.querySelector("#next-bar")).toBeEmptyDOMElement();
  });
});

describe("the bar", () => {
  it("leads to a decision that is out of the window, and never makes it", () => {
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    render(tree());
    see(0, 5000);
    expect(document.querySelector("#next-bar [data-next-tag=down]")).toBeVisible();
    expect(nexts()).toEqual(["Go to the hand-off"]);
    expect(screen.getByText("Look through them.")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Go to the hand-off" }));
    expect(scroll).toHaveBeenCalledOnce();
    expect(button()).toHaveFocus();
    expect(press).not.toHaveBeenCalled();
    see(1);
    expect(screen.queryByText("Look through them.")).toBeNull();
    expect(nexts()).toEqual(["Hand off"]);
    see(0, -500);
    expect(document.querySelector("#next-bar [data-next-tag=up]")).toBeVisible();
  });

  it("holds the link itself where the step only opens a page", () => {
    render(tree({ bar: { sentence: "Decide in Triage." } }));
    see(0, 5000);
    expect(screen.getAllByRole("button", { name: "Hand off" })).toHaveLength(2);
    expect(nexts()).toEqual(["Hand off"]);
  });

  it.each([["sticky", "-120px 0px 0px"], ["static", "-0px 0px 0px"]] as const)("counts what a %s header of the file covers as out of the window", (position, expected) => {
    render(<main><header style={{ position }} ref={(e) => { if (e) Object.defineProperty(e, "offsetHeight", { value: 120 }); }} />{tree()}</main>);
    expect(margin).toBe(expected);
  });

  it("watches only a real target and offers no bar for an open form", () => {
    const watch = vi.spyOn(IntersectionObserver.prototype, "observe");
    try {
      const { rerender } = render(tree({ bar: undefined }));
      expect(watch).toHaveBeenCalledExactlyOnceWith(button());
      see(0, 5000);
      expect(nexts()).toEqual([]);
      expect(document.querySelector("#next-bar")).toBeEmptyDOMElement();
      see(1);
      expect(nexts()).toEqual(["Hand off"]);
      watch.mockClear();
      rerender(<div>{tree({ on: false })}</div>);
      expect(watch).not.toHaveBeenCalled();
    } finally {
      watch.mockRestore();
    }
  });

  it("is not there for a topic that is not shown", () => {
    render(tree());
    see(0, 0, 0);
    expect(document.querySelector("#next-bar")).toBeEmptyDOMElement();
    expect(nexts()).toEqual([]);
  });
});

describe("the movement", () => {
  beforeEach(() => testClock());
  afterEach(() => act(() => lastChange.set(null)));
  const pass = (ms: number) => act(() => vi.advanceTimersByTime(ms));
  const change = (file = "s1") => act(() => lastChange.set(
    { file, time: Date.now(), at: "endorsements/list", did: [], seen: {}, marks: {}, followed: [] } as Change));
  const thing = ["Next", "Hand off"];
  const inBar = ["NextGo to the hand-off", "Next"];
  /** Nothing for so long and then, to the millisecond, all of it. */
  function beginsAfter(ms: number, what = thing) {
    pass(ms - 1);
    expect(moving()).toEqual([]);
    pass(1);
    expect(moving()).toEqual(what);
  }

  it("begins half a second after the thing has come into the window", () => {
    render(tree());
    see(1);
    beginsAfter(500);
  });

  it("begins after the glide that brought the thing into the window, however long it goes on", () => {
    render(tree());
    see(0, 5000);
    beginsAfter(500, inBar);
    // The fingers have long left the trackpad, and the page is still running out.
    for (let n = 0; n < 40; n += 1) {
      fireEvent.wheel(document.body);
      fireEvent.scroll(window);
      if (n === 20) see(1);
      expect(moving()).toEqual(n < 20 ? inBar : []);
      if (n < 39) pass(40);
    }
    expect(nexts()).toEqual(["Hand off"]);
    beginsAfter(500);
  });

  it.each(["pointerDown", "click", "keyDown", "wheel", "touchMove", "scroll"] as const)("goes on after a %s elsewhere", (event) => {
    render(tree());
    see(1);
    pass(500);
    fireEvent[event](document.body);
    expect(moving()).toEqual(thing);
    pass(60_000);
    expect(moving()).toEqual(thing);
  });

  it.each([["fourth", "a,b,c"], ["eleventh", "off"]])("is there on the %s file, whatever was saved before", (_file, saved) => {
    localStorage.setItem("uw.next.o1.priya", saved);
    render(tree());
    see(1);
    pass(500);
    expect(nexts()).toEqual(["Hand off"]);
    expect(moving()).toEqual(thing);
  });

  it("rests while somebody types, also when the first key hands the label on", () => {
    const page = (on: boolean) => <>{tree({ on })}<input aria-label="Note" /><textarea aria-label="Reason" /></>;
    const { rerender } = render(page(true));
    see(1);
    pass(500);
    for (const field of ["Note", "Reason"]) {
      fireEvent.input(screen.getByLabelText(field), { target: { value: "a" } });
      beginsAfter(3000);
    }
    fireEvent.input(screen.getByLabelText("Note"), { target: { value: "b" } });
    rerender(page(false));
    rerender(page(true));
    see(1);
    beginsAfter(3000);
  });

  it("leaves a box the letter that hands the label on, and rests after it", () => {
    function Reason() {
      const [words, setWords] = useState("");
      return (
        <>
          <Next on={!words}>{({ thing }) => <input {...thing} value={words} onChange={(e) => setWords(e.target.value)} />}</Next>
          <Next on={!!words}>{({ tag, thing }) => <>{tag}<button type="button" {...thing}>Hand off</button></>}</Next>
        </>
      );
    }
    // A browser draws what is waiting between two listeners of one event. A test's event does not.
    const draw = () => flushSync(() => {});
    for (const inward of [true, false]) {
      document.addEventListener("input", draw, inward);
      onTestFinished(() => document.removeEventListener("input", draw, inward));
    }
    render(<Reason />);
    see(1);
    pass(500);
    expect(screen.getByRole("textbox")).toHaveAttribute("data-moving");
    fireEvent.input(screen.getByRole("textbox"), { target: { value: "N" } });
    expect(screen.getByRole("textbox")).toHaveValue("N");
    see(1);
    beginsAfter(3000);
  });

  it("goes on after a tick, a choice and a key outside a field", () => {
    render(<>{tree()}<input type="checkbox" /><input type="radio" /><select><option>A</option><option>B</option></select></>);
    see(1);
    pass(500);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("radio"));
    fireEvent.input(screen.getByRole("combobox"), { target: { value: "B" } });
    fireEvent.keyDown(document.body, { key: "Shift" });
    expect(moving()).toEqual(thing);
  });

  it("lets what a click changed move first, and goes on when that goes", () => {
    render(tree());
    see(1);
    pass(500);
    change();
    beginsAfter(1500);
    // What is added to the same change later, as a new score, is no movement of its own.
    act(() => lastChange.add(lastChange.get()!, { followed: ["Score: 70."] }));
    expect(moving()).toEqual(thing);
    act(() => lastChange.set(null));
    expect(moving()).toEqual(thing);
    change();
    pass(100);
    see(0, 0, 0);
    see(1);
    beginsAfter(1400);
  });

  it("begins again, ring and label together, when the keyboard leaves the thing", () => {
    render(tree());
    see(1);
    pass(500);
    act(() => button().focus());
    expect(moving()).toEqual(thing);
    act(() => button().blur());
    beginsAfter(500);
  });

  it("does the same where the ring runs inside the button, and not for a button in a frame", () => {
    render(<main>
      <Next on>{({ tag, thing: { "aria-describedby": step, ...ring } }) =>
        <button aria-describedby={step}><span {...ring}>Overview{tag}</span></button>}</Next>
    </main>);
    see(1);
    pass(500);
    expect(moving()).toEqual(["OverviewNext", "Next"]);
    act(() => screen.getByRole("button").focus());
    act(() => screen.getByRole("button").blur());
    beginsAfter(500, ["OverviewNext", "Next"]);
    cleanup();
    render(<main>
      <Next on>{({ tag, thing }) => <>{tag}<div role="group" {...thing}><button>Start</button></div></>}</Next>
    </main>);
    see(1);
    pass(500);
    act(() => screen.getByRole("button").focus());
    act(() => screen.getByRole("button").blur());
    expect(moving()).toEqual(["Next", "Start"]);
  });

  /** Somebody did something, and the answer was no. */
  const refuse = () => act(() => client.getMutationCache().build(client, { mutationFn: () => Promise.reject(new Error("Not now")) }).execute(undefined).catch(() => {}));
  const message = (words: string, more = {}) => <p role="alert" {...more}>{words}</p>;

  it("is not there while the page says that something was refused, wherever it says so", async () => {
    await refuse();
    const { rerender } = render(tree({}, message("Nothing changed. Not now.")));
    see(1);
    pass(60_000);
    expect(nexts()).toEqual(["Hand off"]);
    expect(moving()).toEqual([]);
    rerender(tree());
    pass(500);
    expect(moving()).toEqual(thing);
    rerender(tree({}, message("Not now")));
    pass(500);
    expect(nexts()).toEqual(["Hand off"]);
    expect(moving()).toEqual([]);
    rerender(tree({}, message("Only 4 pictures", { "data-refused": true })));
    pass(60_000);
    expect(moving()).toEqual([]);
  });

  it.each<[string, ReactNode]>([
    ["that is on a topic not shown", <div hidden>{message("Not now")}</div>],
    ["that is folded away", <details><summary>Flags</summary>{message("Not now")}</details>],
    ["that something could not be loaded", message("Could not load findings. The workbench did not answer.")],
    ["that an agent failed", message("The model is overloaded.")],
  ])("goes on beside a message %s, also after a refusal", async (_what, words) => {
    await refuse();
    render(tree({}, words));
    see(1);
    pass(500);
    expect(moving()).toEqual(thing);
    pass(60_000);
    expect(moving()).toEqual(thing);
  });

  it("goes on where the connection was lost and a card says the same as the refusal before it", async () => {
    await refuse();
    await act(() => client.fetchQuery({ queryKey: ["card"], retry: false, queryFn: () => Promise.reject(new Error("Not now")) }).catch(() => {}));
    render(tree({}, message("Could not load the premises: Not now")));
    see(1);
    pass(500);
    expect(moving()).toEqual(thing);
  });

  it("begins anew between the bar and the thing, and not where the bar only turns its arrow", () => {
    render(tree());
    see(0, 5000);
    pass(500);
    see(0, -500);
    expect(document.querySelector("#next-bar [data-next-tag=up]")).toBeVisible();
    expect(moving()).toEqual(inBar);
    see(1);
    beginsAfter(500);
    see(0, 5000);
    beginsAfter(500, inBar);
  });

  it("begins anew on a topic opened again and after the switch is turned off and on", () => {
    render(tree());
    see(1);
    pass(500);
    see(0, 0, 0);
    expect(moving()).toEqual([]);
    see(1);
    beginsAfter(500);
    act(() => showNextStep(me, false));
    expect(moving()).toEqual([]);
    act(() => showNextStep(me, true));
    see(1);
    beginsAfter(500);
  });

  it("never comes to a paid button", () => {
    render(tree({ paid: true }));
    see(0, 5000);
    pass(60_000);
    expect(screen.getByText("Look through them.")).toBeVisible();
    see(1);
    pass(60_000);
    expect(moving()).toEqual([]);
  });
});

it("points back at a name it stands behind", () => {
  const { rerender } = render(tree({ behind: true }));
  see(1);
  expect(document.querySelector("[data-next-tag]")).toHaveAttribute("data-next-tag", "left");
  rerender(tree());
  expect(document.querySelector("[data-next-tag]")).toHaveAttribute("data-next-tag", "right");
});

it("needs nine tenths in view and looks up only above the middle of the window", () => {
  render(tree());
  see(.9);
  expect(nexts()).toEqual(["Hand off"]);
  see(.899, innerHeight / 2);
  expect(document.querySelector("#next-bar [data-next-tag=down]")).toBeVisible();
  see(.899, innerHeight / 2 - 1);
  expect(document.querySelector("#next-bar [data-next-tag=up]")).toBeVisible();
});

it("measures again when the sticky header changes height, and observes no header without one", () => {
  const observe = vi.spyOn(ResizeObserver.prototype, "observe");
  const { unmount } = render(tree());
  expect(observe).not.toHaveBeenCalled();
  unmount();
  render(<main><header />{tree()}</main>);
  expect(observe).toHaveBeenCalledWith(document.querySelector("header"));
  observe.mockRestore();
});

it("stops watching when the page closes", () => {
  const ends = vi.spyOn(IntersectionObserver.prototype, "disconnect");
  const sizes = vi.spyOn(ResizeObserver.prototype, "disconnect");
  const { unmount } = render(<main><header />{tree()}</main>);
  see(1);
  ends.mockClear();
  sizes.mockClear();
  unmount();
  expect(ends).toHaveBeenCalledOnce();
  expect(sizes).toHaveBeenCalledOnce();
  vi.restoreAllMocks();
});

it("leads to the first button in a group", () => {
  render(<main>
    <Next on bar={{ sentence: "Choose.", go: "Go to your decision" }}>
      {({ tag, thing }) => <>{tag}<div role="group" {...thing}><button>Start</button><button>Decline</button></div></>}
    </Next>
    <NextBar />
  </main>);
  see(0, 5000);
  fireEvent.click(screen.getByRole("button", { name: "Go to your decision" }));
  expect(screen.getByText("Start")).toHaveFocus();
});

it("leads to the box itself where it takes the focus, so that a second Enter presses nothing in it", () => {
  render(<main>
    <Next on bar={{ sentence: "It costs money.", go: "See its button" }}>
      {({ thing: { ref } }) => <div ref={ref} tabIndex={-1}><button>Pay</button></div>}
    </Next>
    <NextBar />
  </main>);
  see(0, 5000);
  fireEvent.click(screen.getByRole("button", { name: "See its button" }));
  expect(screen.getByText("Pay").parentElement).toHaveFocus();
});

it("forgets a bar as soon as its target goes, even if the observer has no new entry", () => {
  const { rerender } = render(tree());
  see(0, 5000);
  expect(nexts()).toEqual(["Go to the hand-off"]);
  const late = see;
  rerender(tree({ on: false }));
  late(0, 5000);
  rerender(tree());
  expect(nexts()).toEqual([]);
  see(1);
  expect(nexts()).toEqual(["Hand off"]);
});

it.each(["the window", "a list that scrolls by itself"])("turns the arrow when a scroll of %s jumps past the target without crossing an observer threshold", (what) => {
  render(tree());
  see(0, 5000);
  const scrolls = what === "the window" ? window : screen.getByRole("main");
  const rect = vi.spyOn(button(), "getBoundingClientRect");
  for (const [top, points] of [[-80, "up"], [5000, "down"]] as const) {
    rect.mockReturnValue(new DOMRect(0, top, 100, 30));
    fireEvent.scroll(scrolls);
    expect(document.querySelector("#next-bar [data-next-tag]")).toHaveAttribute("data-next-tag", points);
  }
  rect.mockRestore();
});

it("keeps the bar away when the page scrolls once more just as the thing has come into view", () => {
  render(tree());
  see(0, 5000);
  expect(document.querySelector("#next-bar")).toHaveTextContent("Go to the hand-off");
  // The bar takes room at the end of the page: without it a short page moves back by that much.
  act(() => {
    see(1, 600);
    fireEvent.scroll(window);
  });
  expect(document.querySelector("#next-bar")).toBeEmptyDOMElement();
});

it("lets a bar link open its page, then blocks clicks there for 600 milliseconds", () => {
  vi.useFakeTimers();
  try {
    const go = vi.fn();
    const { rerender } = render(<main>
      <Next on bar={{ sentence: "Open the file." }}>
        {({ tag, thing }) => <a href="#file" {...thing} onClick={(e) => { e.preventDefault(); go(); }}>{tag}Open</a>}
      </Next>
      <NextBar />
    </main>);
    see(0, 5000);
    fireEvent.click(document.querySelector("#next-bar a")!);
    expect(go).toHaveBeenCalledOnce();
    const decide = vi.fn();
    rerender(<main><button onClick={decide}>Decide</button><NextBar /></main>);
    act(() => vi.advanceTimersByTime(599));
    fireEvent.click(screen.getByText("Decide"));
    expect(decide).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(1));
    fireEvent.click(screen.getByText("Decide"));
    expect(decide).toHaveBeenCalledOnce();
  } finally {
    vi.useRealTimers();
  }
});

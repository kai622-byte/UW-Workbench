import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Me } from "@/lib/api";
import { decidedOn, showNextStep } from "@/lib/knows-way";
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
type Props = Partial<Parameters<typeof Next>[0]>;
const tree = (props: Props = {}) => (
  <main>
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
    expect(moving()).toEqual(["Next", "Hand off"]);
    fireEvent.pointerDown(document.body);
    expect(moving()).toEqual([]);
  });

  it.each([["sticky", "-120px 0px 0px"], ["static", "-0px 0px 0px"]] as const)("counts what a %s header of the file covers as out of the window", (position, expected) => {
    render(<main><header style={{ position }} ref={(e) => { if (e) Object.defineProperty(e, "offsetHeight", { value: 120 }); }} />{tree()}</main>);
    expect(margin).toBe(expected);
  });

  it("watches only a real target and offers no bar for an open form", () => {
    const watch = vi.spyOn(IntersectionObserver.prototype, "observe");
    try {
      const { rerender } = render(tree({ bar: undefined, still: true }));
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
  it.each(["pointerDown", "keyDown", "wheel", "touchMove"] as const)("stops with the first %s, and comes once more where the thing stands", (event) => {
    render(tree());
    see(0, 5000);
    expect(moving()).toEqual(["NextGo to the hand-off", "Next"]);
    fireEvent[event](document.body);
    expect(moving()).toEqual([]);
    see(1);
    expect(moving()).toEqual(["Next", "Hand off"]);
    fireEvent[event](document.body);
    see(0, 5000);
    expect(moving()).toEqual([]);
    see(1);
    expect(moving()).toEqual([]);
  });

  it("comes again when the topic is opened again", () => {
    render(tree());
    see(1);
    fireEvent.pointerDown(document.body);
    expect(moving()).toEqual([]);
    see(0, 0, 0);
    see(1);
    expect(moving()).toEqual(["Next", "Hand off"]);
  });

  it("is not there after a refusal, nor for somebody who has decided on three files", () => {
    const { rerender } = render(tree({ still: true }));
    see(1);
    expect(moving()).toEqual([]);
    rerender(tree());
    expect(moving()).toHaveLength(2);
    act(() => ["a", "b", "c"].forEach((file) => decidedOn(me, file)));
    expect(moving()).toEqual([]);
    expect(nexts()).toEqual(["Hand off"]);
  });

  it("runs once around a name that is pointed at", () => {
    const { rerender } = render(tree({ once: true, behind: true }));
    see(1);
    expect(button()).toHaveAttribute("data-moving", "once");
    // Behind a name the arrow points back at it.
    expect(document.querySelector("[data-next-tag]")).toHaveAttribute("data-next-tag", "left");
    rerender(tree());
    expect(button()).toHaveAttribute("data-moving", "true");
    expect(document.querySelector("[data-next-tag]")).toHaveAttribute("data-next-tag", "right");
  });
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

it("listens for the end of the movement only while it moves", () => {
  const listen = vi.spyOn(window, "addEventListener");
  render(tree({ still: true }));
  see(1);
  expect(listen.mock.calls.filter(([type]) => type === "wheel")).toHaveLength(0);
  listen.mockRestore();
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

it("plays again after the switch is turned off and on in the same window", () => {
  render(tree());
  see(1);
  fireEvent.keyDown(document.body);
  expect(moving()).toEqual([]);
  act(() => showNextStep(me, false));
  act(() => showNextStep(me, true));
  see(1);
  expect(moving()).toEqual(["Next", "Hand off"]);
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

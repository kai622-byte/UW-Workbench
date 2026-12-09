import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BarChart } from "@/components/ui/chart";
import { FeedbackControl } from "@/components/ui/feedback";
import { LineTierMark, LineTierWord, RuleMark, ruleMarkKind, TierLegend, TierMark } from "@/components/ui/marks";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import { session } from "@/lib/api";

let sent: { method: string; body: unknown }[];

beforeEach(() => {
  sent = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const body = init?.body ? JSON.parse(String(init.body)) : null;
      sent.push({ method: init?.method ?? "GET", body });
      return new Response(
        JSON.stringify({ id: "f1", ...body, submission_id: "s1", user: null, updated_at: "" }),
        { status: 200 },
      );
    }),
  );
});

function wrap(children: ReactNode) {
  const client = new QueryClient();
  return render(<QueryClientProvider client={client}>{children}</QueryClientProvider>);
}

const TIERS = [
  ["preferred", "Preferred", "bg-tier-preferred", "text-tier-preferred"],
  ["considered", "Considered", "bg-tier-considered", "text-tier-considered"],
  ["undesirable", "Undesirable", "bg-tier-undesirable", "text-tier-undesirable"],
  ["na", "N/A", "bg-tier-na", "text-tier-na"],
] as const;

/** A line's tier is text in the tier's colour: no fill, no chip, no chip's ink. */
function expectInColourWithoutFill(mark: HTMLElement, colour: string) {
  expect(mark).toHaveClass(colour, "text-xs", "whitespace-nowrap");
  expect(mark.className).not.toMatch(/\bbg-|\brounded-chip\b|\bborder\b|\bpx-|\btext-tier-ink\b/);
}

describe("TierMark", () => {
  it.each(TIERS)("draws the submission's tier %s in its own fill, always with its word", (tier, word, fill, colour) => {
    render(<TierMark tier={tier} />);
    const mark = screen.getByText(word);
    expect(mark).toHaveAttribute("data-tier", tier);
    expect(mark).toHaveClass(fill, "text-tier-ink", "rounded-chip");
    expect(mark).not.toHaveClass(colour);
    // Not a signal: no signal icon beside it.
    expect(mark.querySelector("[data-mark]")).toBeNull();
  });

  it("draws an unknown tier plainly, in words", () => {
    render(<TierMark tier="none" />);
    const mark = screen.getByText("Unknown");
    expect(mark).toHaveAttribute("data-tier", "none");
    expect(mark.className).not.toMatch(/bg-tier/);
  });
});

describe("LineTierWord", () => {
  it.each(TIERS)("writes a line's tier %s in the tier's colour, with no fill", (tier, word, _fill, colour) => {
    render(<LineTierWord tier={tier} />);
    const mark = screen.getByText(word);
    expect(mark).toHaveAttribute("data-tier", tier);
    expect(mark).toHaveClass("font-semibold");
    expectInColourWithoutFill(mark, colour);
    expect(mark.querySelector("[data-mark]")).toBeNull();
  });

  it.each(TIERS)("writes a line's code before the word of %s, the code at 500, all in the tier's colour", (tier, word, _fill, colour) => {
    render(<LineTierWord tier={tier} label="GL" />);
    const mark = screen.getByText("GL").closest<HTMLElement>("[data-tier]")!;
    expect(mark).toHaveTextContent(new RegExp(`^GL ${word}$`));
    expect(screen.getByText("GL")).toHaveClass("font-medium");
    expectInColourWithoutFill(mark, colour);
  });

  it("draws an unknown tier plainly, in words", () => {
    render(<LineTierWord tier="none" />);
    const mark = screen.getByText("Unknown");
    expect(mark).toHaveAttribute("data-tier", "none");
    expect(mark).toHaveClass("text-muted-foreground");
    expect(mark.className).not.toMatch(/tier-/);
  });
});

describe("LineTierMark", () => {
  it.each(TIERS)("writes only the code in %s's colour, the word on hover and for a screen reader", (tier, word, _fill, colour) => {
    render(<LineTierMark tier={tier} code="GL" name="General liability" />);
    const mark = screen.getByRole("img", { name: `General liability: ${word}` });
    expect(mark).toHaveTextContent(/^GL$/);
    expect(mark).toHaveAttribute("title", `General liability: ${word}`);
    expect(mark).toHaveAttribute("data-tier", tier);
    expect(mark).toHaveClass("font-semibold");
    expectInColourWithoutFill(mark, colour);
    expect(screen.queryByText(word)).not.toBeInTheDocument();
  });

  it("draws a line of unknown tier as its code in plain words, and says the tier is unknown", () => {
    render(<LineTierMark tier="none" code="XS" name="Excess" />);
    const mark = screen.getByLabelText("Excess: tier unknown");
    expect(mark).toHaveTextContent(/^XS$/);
    expect(mark).toHaveAttribute("title", "Excess: tier unknown");
    expect(mark).toHaveClass("text-muted-foreground");
    expect(mark.className).not.toMatch(/bg-tier/);
  });
});

describe("TierLegend", () => {
  it("says what a line's colour means: each tier's swatch with its word beside it, in the guide's order", () => {
    render(<TierLegend />);
    const legend = screen.getByRole("figure", { name: "Color represents appetite tier" });
    expect(within(legend).getByText("Color represents appetite tier").tagName).toBe("FIGCAPTION");
    const entries = within(legend).getAllByRole("listitem");
    expect(entries.map((entry) => entry.textContent)).toEqual(["Preferred", "Considered", "Undesirable", "N/A"]);
    const fills = ["bg-tier-preferred", "bg-tier-considered", "bg-tier-undesirable", "bg-tier-na"];
    entries.forEach((entry, index) => {
      const swatch = entry.querySelector("[data-tier-swatch]")!;
      expect(swatch).toHaveAttribute("aria-hidden");
      expect(swatch).toHaveClass(fills[index]!);
      expect(swatch).toBeEmptyDOMElement();
      // The word stands beside the fill, never on it.
      const word = within(entry).getByText(entry.textContent!);
      expect(word.className).not.toMatch(/bg-tier/);
      expect(word.closest("[data-tier], [data-tier-swatch]")).toBeNull();
    });
    expect(legend.querySelectorAll("[data-tier-swatch]")).toHaveLength(4);
    // A key, not marks: no tier chip, no signal, no unknown tier.
    expect(legend.querySelector("[data-tier], [data-mark]")).toBeNull();
    expect(within(legend).queryByText("Unknown")).not.toBeInTheDocument();
  });
});

describe("RuleMark", () => {
  const gave = (outcome: string, tier: string | null, on_submission: boolean, word: string) => ({
    outcome,
    tier,
    on_submission,
    word,
  });

  it("holds a decline on the submission itself, and nothing else", () => {
    const { container } = render(<RuleMark rule={gave("decline", "undesirable", true, "Decline suggested")} />);
    expect(screen.getByText("Decline suggested")).toBeInTheDocument();
    expect(container.querySelector('[data-mark="held"]')).not.toBeNull();
    expect(container.querySelector("[data-tier]")).toBeNull();
    expect(ruleMarkKind({ outcome: "decline", on_submission: false })).toBeNull();
  });

  it.each(TIERS)("draws the tier %s a rule gives as its word in the tier's colour, as a line's tier is drawn", (tier, word, _fill, colour) => {
    const outcome = tier === "undesirable" ? "decline" : tier === "preferred" ? "prefer" : tier === "considered" ? "consider" : "na";
    const { container } = render(<RuleMark rule={gave(outcome, tier, false, word)} />);
    const mark = screen.getByText(word);
    expect(mark).toHaveAttribute("data-tier", tier);
    expectInColourWithoutFill(mark, colour);
    expect(container.querySelector("[data-mark]")).toBeNull();
  });

  it("marks a red flag as waiting, as a chip when asked", () => {
    const { container } = render(<RuleMark rule={gave("flag", null, false, "Red flag")} chip />);
    expect(screen.getByText("Red flag")).toHaveClass("rounded-chip");
    expect(container.querySelector('[data-mark="waiting"]')).not.toBeNull();
  });

  it("words a green flag and a Note plainly", () => {
    const { container } = render(
      <>
        <RuleMark rule={gave("prefer", null, false, "Green flag")} />
        <RuleMark rule={gave("comment", "none", true, "Note")} />
      </>,
    );
    expect(screen.getByText("Green flag")).toBeInTheDocument();
    expect(screen.getByText("Note")).toBeInTheDocument();
    expect(container.querySelector("[data-mark], [data-tier]")).toBeNull();
  });
});

describe("FeedbackControl", () => {
  it("sends a thumbs up, then a comment with it", async () => {
    const user = userEvent.setup();
    wrap(<FeedbackControl subjectType="score" subjectId="sc1" />);
    await user.click(screen.getByRole("button", { name: "Thumbs up" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({
      method: "PUT",
      body: { subject_type: "score", subject_id: "sc1", verdict: "up" },
    });
    await user.type(screen.getByLabelText("What was right or wrong (optional)"), "fair");
    await user.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]!.body).toMatchObject({ verdict: "up", comment: "fair" });
    expect(await screen.findByText("Thank you")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Thumbs up" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
});

describe("WrittenByAI", () => {
  it("labels the text with the words, the model and when", () => {
    render(
      <WrittenByAI model="claude-opus-5-5" writtenAt="2026-11-16T09:14:00Z">
        <p>A summary.</p>
      </WrittenByAI>,
    );
    const region = screen.getByRole("region", { name: "Written by AI" });
    expect(region).toHaveTextContent("Written by AI · claude-opus-5-5");
    expect(region).toHaveTextContent("A summary.");
  });
});

describe("BarChart", () => {
  const data = [
    { key: "oh", label: "OH", value: 5, display: "5", slot: 1 as const, detail: "5 submissions" },
    { key: "ny", label: "NY", value: 3, display: "3", slot: 1 as const },
  ];

  it("shows a bar's details over the page, not inside its card, and keeps them on scroll", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <MemoryRouter>
        <div className="overflow-hidden">
          <BarChart label="Submissions by state" data={data} />
        </div>
      </MemoryRouter>,
    );
    await user.hover(screen.getByText("OH"));
    const card = screen.getByRole("tooltip");
    expect(card).toHaveTextContent("5 OH · 5 submissions");
    // Drawn on the page (a portal), so a card that clips its corners cannot cut it off.
    expect(container.contains(card)).toBe(false);
    fireEvent.scroll(window);
    expect(screen.getByRole("tooltip")).toBeInTheDocument();
    await user.unhover(screen.getByText("OH"));
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    // A bar without details has no card.
    await user.hover(screen.getByText("NY"));
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });
});

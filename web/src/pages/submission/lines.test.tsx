import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Line, Tier } from "@/lib/api";

import { LineMark, RequestedLines } from "./lines";

const gl = (tier: Tier) => [{ line: "general_liability" as Line, label: "General liability", tier }];

describe("LineMark", () => {
  it("draws a line triage has not tiered as a plain tag of its code, named by the line alone", () => {
    render(<LineMark line="general_liability" tiers={[]} />);
    const mark = screen.getByRole("img", { name: "General liability" });
    expect(mark).toHaveTextContent(/^GL$/);
    expect(mark).toHaveAttribute("title", "General liability");
    expect(mark.querySelector("[data-tier]")).toBeNull();
  });

  it("draws a line's tier as the code alone in the tier's colour, with no fill, the word its name", () => {
    render(<LineMark line="general_liability" tiers={gl("preferred")} />);
    const mark = screen.getByRole("img", { name: "General liability: Preferred" });
    expect(mark).toHaveTextContent(/^GL$/);
    expect(mark).toHaveClass("text-tier-preferred");
    expect(mark.className).not.toMatch(/\bbg-tier-/);
  });

  it("says a line's tier is unknown without a fill", () => {
    render(<LineMark line="general_liability" tiers={gl("none")} />);
    const mark = screen.getByRole("img", { name: "General liability: tier unknown" });
    expect(mark).toHaveTextContent(/^GL$/);
    expect(mark.className).not.toMatch(/\bbg-tier-/);
  });

  it("writes a tier of the earlier structure beside the code, since it has no fill", () => {
    render(<LineMark line="general_liability" tiers={gl("caution")} />);
    const mark = screen.getByRole("img", { name: "General liability: Caution" });
    expect(mark).toHaveTextContent(/^GL Caution$/);
    expect(mark).toHaveAttribute("title", "General liability: Caution");
  });
});

describe("RequestedLines", () => {
  it("draws every requested line as LineMark does, the list's hover text joining their words", () => {
    render(
      <RequestedLines
        lines={["general_liability", "commercial_auto", "excess"]}
        tiers={[
          { line: "general_liability", label: "General liability", tier: "considered" },
          { line: "commercial_auto", label: "Commercial auto", tier: "none" },
        ]}
      />,
    );
    const list = screen.getByRole("list", { name: "Lines" });
    const items = within(list).getAllByRole("listitem");
    expect(items.map((item) => within(item).getByRole("img").getAttribute("aria-label"))).toEqual([
      "General liability: Considered",
      "Commercial auto: tier unknown",
      "Excess",
    ]);
    expect(list).toHaveAttribute("title", "General liability: Considered, Commercial auto: tier unknown, Excess");
  });
});

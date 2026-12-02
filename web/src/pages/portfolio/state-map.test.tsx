import { readFileSync } from "node:fs";
import { join } from "node:path";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MAP_INK, rampRanges, rampStep, rampSteps } from "@/components/ui/chart";

import { CountyMap, StateMap, type StateFigure } from "./state-map";

const ATLAS = readFileSync(join(__dirname, "../../assets/maps/us-counties-10m.json"), "utf8");

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(ATLAS, { status: 200 })),
  );
});

const money = (value: number) => `$${Math.round(value / 1e6)}M`;

const FIGURES: StateFigure[] = [
  { state: "FL", figure: "$170M", value: 170e6, words: "Florida: $170M across 12 risks, 60% of the total shown" },
  { state: "TX", figure: "$100M", value: 100e6, words: "Texas: $100M across 4 risks, 35% of the total shown" },
  { state: "IA", figure: "$1M", value: 1e6, words: "Iowa: $1M across 1 risk, 5% of the total shown" },
  { state: "OH", figure: "unknown", value: null, words: "Ohio: unknown across 2 risks, 2 without an amount" },
];

describe("the ramp's steps", () => {
  it("puts the largest state at step 5, a tiny one at step 1 and leaves an unknown one unshaded", () => {
    const steps = rampSteps(Object.fromEntries(FIGURES.map((f) => [f.state, f.value])));
    expect(steps).toEqual({ FL: 5, TX: 3, IA: 1 });
    expect(steps).not.toHaveProperty("OH");
  });

  it("takes equal fifths of the largest, the boundary in the lower step", () => {
    expect(rampStep(20, 100)).toBe(1);
    expect(rampStep(20.01, 100)).toBe(2);
    expect(rampStep(80, 100)).toBe(4);
    expect(rampStep(100, 100)).toBe(5);
    expect(rampStep(0, 100)).toBeNull();
    expect(rampStep(5, 0)).toBeNull();
  });
});

describe("StateMap", () => {
  it("shades each state by its step, writes every figure, and gives the ranges low to high", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <StateMap label="Total insured value by state" measure="total insured value" figures={FIGURES} format={money} />
      </QueryClientProvider>,
    );
    const svg = await screen.findByRole("img", { name: "Total insured value by state" });
    const shaded = (step: 1 | 2 | 3 | 4 | 5) => svg.querySelectorAll(`path.${MAP_INK.step[step]}`).length;
    expect([shaded(1), shaded(2), shaded(3), shaded(4), shaded(5)]).toEqual([1, 0, 1, 0, 1]);
    const labels = [...svg.querySelectorAll("text")].map((t) => t.textContent);
    expect(labels).toEqual(expect.arrayContaining(["FL$170M", "TX$100M", "IA$1M", "OHunknown"]));
    expect(screen.getByText("Florida: $170M across 12 risks, 60% of the total shown", { selector: "li" })).toBeInTheDocument();
    expect(screen.getByText("Shade by total insured value: low to high")).toBeInTheDocument();
    expect(
      [...document.querySelectorAll("figure ol li")].map((li) => li.textContent),
    ).toEqual(["up to $34M", "$34M to $68M", "$68M to $102M", "$102M to $136M", "$136M and over"]);
  });
});

describe("the legend's ranges", () => {
  const count = (value: number) => value.toLocaleString("en-US", { maximumFractionDigits: 0 });
  const dollars = (value: number, digits: number) =>
    new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", minimumFractionDigits: 0, maximumFractionDigits: digits }).format(value);

  it("names the whole numbers a count's steps hold, and leaves out a step none can fall in", () => {
    expect(rampRanges(3, count, true)).toEqual([
      { step: 2, words: "1" },
      { step: 4, words: "2" },
      { step: 5, words: "3" },
    ]);
    expect(rampRanges(3, count, true).map((r) => r.step)).toEqual([1, 2, 3].map((v) => rampStep(v, 3)));
    expect(rampRanges(10, count, true).map((r) => r.words)).toEqual(["1 to 2", "3 to 4", "5 to 6", "7 to 8", "9 to 10"]);
  });

  it("writes a sum of money under $1M with enough digits that no two bounds read the same", () => {
    expect(rampRanges(250_000, dollars).map((r) => r.words)).toEqual([
      "up to $50K",
      "$50K to $100K",
      "$100K to $150K",
      "$150K to $200K",
      "$200K and over",
    ]);
    expect(rampRanges(0.3, dollars).map((r) => r.words)).toEqual([
      "up to $0.06",
      "$0.06 to $0.12",
      "$0.12 to $0.18",
      "$0.18 to $0.24",
      "$0.24 and over",
    ]);
  });
});

describe("the county map", () => {
  it("adds two parts on one county together: one shaded county with the summed figure and no count of risks", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <CountyMap
          label="Sales by county"
          measure="sales"
          format={money}
          unknownRisks={0}
          figures={[
            { state: "TX", county: "harris", label: "Harris, TX", value: 3e6, unknown: 0, risks: 2 },
            { state: "TX", county: "Harris County", label: "Harris County, TX", value: 1e6, unknown: 0, risks: 1 },
            { state: "IA", county: "polk", label: "Polk, IA", value: 1e6, unknown: 0, risks: 1 },
          ]}
        />
      </QueryClientProvider>,
    );
    const svg = await screen.findByRole("img", { name: "Sales by county" });
    const titles = [...svg.querySelectorAll("path > title")].map((t) => t.textContent);
    expect(titles).toHaveLength(2);
    expect(titles).toContain("Harris, TX: $4M, 80% of the total shown");
    expect(titles).toContain("Polk, IA: $1M across 1 risk, 20% of the total shown");
    expect(svg.querySelectorAll(`path.${MAP_INK.step[5]}`)).toHaveLength(1);
    expect(screen.getByText(/2 counties on the map\./)).toBeInTheDocument();
  });
});

describe("outlines that fail to load", () => {
  it("say so on the screen for either map", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("", { status: 503 })),
    );
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <StateMap label="By state" measure="sales" figures={FIGURES} format={money} />
        <CountyMap label="By county" measure="sales" figures={[]} format={money} unknownRisks={0} />
      </QueryClientProvider>,
    );
    expect(await screen.findAllByText(/Could not load the map's outlines: the map outlines answered 503/)).toHaveLength(2);
  });
});

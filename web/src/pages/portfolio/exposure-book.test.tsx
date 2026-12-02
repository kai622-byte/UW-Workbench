import { readFileSync } from "node:fs";
import { join } from "node:path";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type BookChart, type BookPart, type PortfolioExposureBook } from "@/lib/api";
import { useUrlState } from "@/lib/url-state";

import { ExposureBookView } from "./exposure-book";

const ATLAS = readFileSync(join(__dirname, "../../assets/maps/us-counties-10m.json"), "utf8");

const amount = (value: number, rows = 1) => ({ value: String(value), known: String(value), unknown: 0, rows });
const part = (key: string, label: string, value: number, risks = 1, rows = 1): BookPart => ({
  key,
  label,
  amount: amount(value, rows),
  risks,
  share: null,
  cut: `x:${key}`,
});
const unknown: BookPart = {
  key: "unknown",
  label: "unknown",
  amount: { value: "0", known: null, unknown: 0, rows: 0 },
  risks: 0,
  share: null,
  cut: "x:unknown",
};
const chart = (dim: string, parts: BookPart[], extra: Partial<BookChart> = {}): BookChart => ({
  dim,
  title: dim === "state" ? "By state" : "By county",
  parts,
  folded: 0,
  every_part: dim === "county" ? parts : null,
  placed_by_insured: 0,
  ...extra,
});

function book(charts: BookChart[]): PortfolioExposureBook {
  return {
    risks: 3,
    holding: 3,
    synthetic: 0,
    options: [{ line: "general_liability", measure: "sales", unit: "", label: "Sales", kind: "money", risks: 3 }],
    lines: [],
    measure: {
      line: "general_liability",
      measure: "sales",
      unit: "",
      label: "Sales",
      kind: "money",
      total: amount(6_000_000, 3),
      risks: { key: "risks", label: "Risks", count: 3, queue: { cut: "x:all" } },
      charts,
      renewals: [],
      bands: null,
    },
  };
}

let answer: PortfolioExposureBook;

beforeEach(() => {
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("us-counties")) return new Response(ATLAS, { status: 200 });
      return new Response(JSON.stringify(answer), { status: 200 });
    }),
  );
});

function Page() {
  const url = useUrlState();
  return (
    <>
      <ExposureBookView bar={{}} url={url} />
      <output data-testid="address">{useLocation().search}</output>
    </>
  );
}

function show(at = "/portfolio/exposures") {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[at]}>
        <Page />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const STATES = chart("state", [part("IA", "Iowa", 4_000_000, 2, 2), part("TX", "Texas", 2_000_000), unknown], {
  placed_by_insured: 2,
});
const COUNTIES = chart("county", [part("IA:polk", "Polk, IA", 4_000_000, 2, 2), part("TX:harris", "Harris, TX", 2_000_000), unknown], {
  placed_by_insured: 2,
});

describe("the map by state or by county", () => {
  it("draws states with no county lines by default and says how many rows the insured's address placed", async () => {
    answer = book([STATES, COUNTIES]);
    show();
    const map = await screen.findByRole("img", { name: "Sales by state" });
    expect(screen.getByRole("group", { name: "Map by" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "By state" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "By county" })).toHaveAttribute("aria-pressed", "false");
    // One mesh of state lines and the shaded states; no county outline or line.
    expect(map.querySelectorAll("g[fill=none] path")).toHaveLength(1);
    // Under the map, and under the By county bars among the other charts.
    expect(screen.getAllByText(/2 of 3 rows name no state of their own and are placed by the insured's address\./)).toHaveLength(2);
    const byCounty = screen.getByRole("region", { name: "By county" });
    expect(byCounty).toHaveTextContent("2 of 3 rows name no state of their own and are placed by the insured's address.");
  });

  it("keeps the choice in the address and shades counties, naming each on hover", async () => {
    answer = book([STATES, COUNTIES]);
    show();
    await screen.findByRole("img", { name: "Sales by state" });
    await userEvent.click(screen.getByRole("button", { name: "By county" }));
    const map = await screen.findByRole("img", { name: "Sales by county" });
    expect(new URLSearchParams(screen.getByTestId("address").textContent ?? "").get("map")).toBe("county");
    expect(screen.getByRole("button", { name: "By county" })).toHaveAttribute("aria-pressed", "true");
    const titles = [...map.querySelectorAll("path > title")].map((t) => t.textContent);
    expect(titles).toEqual(expect.arrayContaining([expect.stringMatching(/^Polk, IA: \$4M across 2 risks/)]));
    expect(screen.getByText(/2 counties on the map\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zoom in" })).toBeEnabled();
  });

  it("opens on counties from the address and counts a county that matches no outline", async () => {
    answer = book([STATES, chart("county", [part("IA:polk", "Polk, IA", 4_000_000), part("IA:Nowhere", "Nowhere, IA", 1_000_000), unknown])]);
    show("/portfolio/exposures?map=county");
    await screen.findByRole("img", { name: "Sales by county" });
    expect(screen.getByText(/1 county on the map; 1 county not found on the map\./)).toBeInTheDocument();
  });

  it("offers no county view when no county is known", async () => {
    answer = book([STATES, chart("county", [{ ...unknown, risks: 3 }])]);
    show("/portfolio/exposures?map=county");
    await screen.findByRole("img", { name: "Sales by state" });
    expect(screen.queryByRole("group", { name: "Map by" })).toBeNull();
  });

  it("keeps saying no state is known when nothing places a row", async () => {
    answer = book([chart("state", [{ ...unknown, risks: 3 }])]);
    show();
    expect(await screen.findByText(/No state is known for any of these rows/)).toBeInTheDocument();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type PortfolioPremium } from "@/lib/api";
import { useUrlState } from "@/lib/url-state";

import { PremiumView } from "./premium";

const count = (n: number) => ({ key: "k", label: "k", count: n, queue: { cut: "x" } });

function premium(placed: number): PortfolioPremium {
  return {
    of: "bound",
    by: "state",
    line: "general_liability",
    measure: "Sales",
    outcomes: 2,
    reported: 2,
    lacking: 0,
    premium: "24000",
    rows: [
      {
        key: "IA",
        label: "IA",
        lines: count(2),
        reported: 2,
        lacking: count(0),
        premium: "24000",
        share_of_premium: "1",
        share_of_exposure: "1",
      },
    ],
    per_unit: null,
    synthetic: 0,
    exposure_rows: 4,
    exposure_placed_by_insured: placed,
  };
}

let answer: PortfolioPremium;

beforeEach(() => {
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      const body = url.includes("/portfolio/premium") ? answer : { risks: 0, holding: 0, synthetic: 0, options: [], lines: [], measure: null };
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function Page() {
  return <PremiumView bar={{}} url={useUrlState()} />;
}

function show() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/portfolio/exposures?x=premium&premium_by=state&premium_measure=general_liability|sales|"]}>
        <Page />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("the premium by state beside a measure", () => {
  it("says how many exposure rows the insured's address placed", async () => {
    answer = premium(3);
    show();
    expect(await screen.findByText(/3 of 4 rows name no state of their own and are placed by the insured's address\./)).toBeInTheDocument();
  });

  it("says nothing of it when none were", async () => {
    answer = premium(0);
    show();
    expect(await screen.findByText(/we use the premises’ state and then the insured’s address\./)).toBeInTheDocument();
    expect(screen.queryByText(/placed by the insured's address/)).toBeNull();
  });
});

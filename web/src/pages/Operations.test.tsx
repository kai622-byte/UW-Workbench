import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type Operations, type PortfolioFilterOptions } from "@/lib/api";

import { OperationsPage } from "./Operations";

const options: PortfolioFilterOptions = {
  today: "2026-11-25",
  underwriters: [],
  brokers: [],
  offices: [],
  producers: [],
  lines: ["property"],
  industry_types: [],
  segments: [],
  states: [],
  stages: [],
};

const emptyCount = (key: string, label: string) => ({ key, label, count: 0, queue: {} });
const emptyRatio = { value: null, part: 0, whole: 0 };
const emptySpread = {
  known: emptyCount("known", "Known"),
  unknown: emptyCount("unknown", "Unknown"),
  median: null,
  low: null,
  high: null,
};

const operationsData: Operations = {
  by: "line",
  milestones: ["received", "quoted"],
  labels: { received: "Received", quoted: "Quoted" },
  whole: {
    key: "whole",
    label: "All",
    submissions: emptyCount("all", "All"),
    times: { quoted: emptySpread },
    waiting: { waited: emptyCount("waiting", "Waited"), median: null },
    quoted: emptyCount("quoted", "Quoted"),
    bound: emptyCount("bound", "Bound"),
    quote_rate: emptyRatio,
    bind_rate: emptyRatio,
    indications: {
      indicated: emptyCount("indicated", "Indicated"),
      indicated_quoted: emptyCount("indicated_quoted", "Indicated to quoted"),
      indicated_bound: emptyCount("indicated_bound", "Indicated to bound"),
      quoted: emptyCount("quoted", "Quoted"),
      to_quoted: emptyRatio,
      to_bound: emptyRatio,
      quoted_per_indication: emptyRatio,
    },
  },
  rows: [],
  steps: [],
  synthetic: 0,
};

let requests: URL[];

beforeEach(() => {
  requests = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      requests.push(url);
      let body: unknown = {};
      if (url.pathname === "/api/portfolio/filters") body = options;
      else if (url.pathname === "/api/operations") body = operationsData;
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

describe("OperationsPage filter toolbar", () => {
  it("omits Saved views and renders only the single left filter container", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/operations"]}>
          <OperationsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const effectiveDate = await screen.findByRole("combobox", { name: "Effective date" });
    await screen.findByRole("table", { name: "Days from received to each milestone" });

    expect(screen.queryByRole("combobox", { name: "Saved views" })).not.toBeInTheDocument();
    expect(requests.some((url) => url.pathname === "/api/views")).toBe(false);

    const leftContainer = effectiveDate.parentElement?.parentElement as HTMLElement;
    const toolbar = leftContainer.parentElement as HTMLElement;
    expect(toolbar).toHaveClass("justify-between");
    expect(toolbar.children).toHaveLength(1);
    expect(leftContainer.children.length).toBeGreaterThan(1);
  });
});

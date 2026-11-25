import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type PortfolioFilterOptions, type ProducerPage, type SavedView } from "@/lib/api";

import { PortfolioPage } from "./index";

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

const view = (id: string, name: string, state: Record<string, string>): SavedView => ({
  id,
  screen: "portfolio",
  name,
  state,
  created_at: "2026-11-20T09:00:00Z",
});
const views = [
  view("alder", "Aldergate", { q: "alder", line: "property" }),
  view("property", "Property", { line: "property" }),
];

let requests: URL[];

beforeEach(() => {
  requests = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      requests.push(url);
      let body: unknown;
      if (url.pathname === "/api/views") body = views;
      else if (url.pathname === "/api/portfolio/filters") body = options;
      else body = { items: [], total: 0, page: 1, page_size: 25, synthetic: 0 } satisfies ProducerPage;
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function AddressProbe() {
  return <output data-testid="address">{useLocation().search}</output>;
}
const address = () => new URLSearchParams(screen.getByTestId("address").textContent ?? "");
const brokerRequests = () => requests.filter((url) => url.pathname === "/api/portfolio/brokers");
const lastRequest = () => brokerRequests().at(-1)!.searchParams;
const box = () => screen.getByRole("textbox", { name: "Search brokers" });
/** Longer than the search box waits before it writes to the address. */
const afterTheDelay = () => new Promise((resolve) => setTimeout(resolve, 400));

async function renderProducers(search = "") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/portfolio/producers${search}`]}>
        <AddressProbe />
        <Routes>
          <Route path="/portfolio/:view" element={<PortfolioPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await screen.findByRole("option", { name: "Aldergate" });
  await screen.findByRole("textbox", { name: "Search brokers" });
}

describe("ProducersView search", () => {
  it("lets a saved view applied mid-search win: its search is in the box and in the request", async () => {
    await renderProducers();
    // Typed, and a view applied before the box has written to the address.
    fireEvent.change(box(), { target: { value: "zz" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Saved views" }), { target: { value: "alder" } });
    await afterTheDelay();

    await waitFor(() => expect(lastRequest().get("q")).toBe("alder"));
    expect(lastRequest().get("line")).toBe("property");
    expect(box()).toHaveValue("alder");
    expect(address().get("q")).toBe("alder");
    // The search typed before the view was never asked for.
    expect(brokerRequests().some((url) => url.searchParams.get("q") === "zz")).toBe(false);
  });

  it("empties the box when the view applied mid-search has no search", async () => {
    await renderProducers();
    fireEvent.change(box(), { target: { value: "zz" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Saved views" }), { target: { value: "property" } });
    await afterTheDelay();

    await waitFor(() => expect(lastRequest().get("line")).toBe("property"));
    expect(lastRequest().get("q")).toBeNull();
    expect(box()).toHaveValue("");
    expect(address().get("q")).toBeNull();
    expect(brokerRequests().some((url) => url.searchParams.get("q") === "zz")).toBe(false);
  });

  it("still searches a moment after typing stops, from the first page", async () => {
    const user = userEvent.setup();
    await renderProducers("?page=3&line=property");
    await user.type(box(), " alder ");
    await waitFor(() => expect(lastRequest().get("q")).toBe("alder"));
    expect(address().get("q")).toBe("alder");
    expect(address().get("page")).toBeNull();
    expect(address().get("line")).toBe("property");
    expect(box()).toHaveValue(" alder ");
  });
});

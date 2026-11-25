import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type Losses, type SavedView, type SubmissionDetail } from "@/lib/api";
import { UrlScope } from "@/lib/url-state";

import { LossRunsPanel } from "./loss-runs";

const submission = { id: "s1", reference: "SUB-2026-00001" } as SubmissionDetail;

const view = (id: string, name: string, state: Record<string, string>): SavedView => ({
  id,
  screen: "loss_runs",
  name,
  state,
  created_at: "2026-11-20T09:00:00Z",
});
const views = [view("fire", "Fire claims", { q: "fire", sort: "paid" }), view("paid", "By paid", { sort: "paid" })];

let requests: URL[];

beforeEach(() => {
  requests = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      requests.push(url);
      if (url.pathname === "/api/views") return new Response(JSON.stringify(views), { status: 200 });
      const losses: Losses = {
        effective_date: null,
        grid: null,
        totals: {},
        unplaced: 0,
        outside_years: 0,
        excluded: 0,
        claims: [],
        total: 0,
        matched: 0,
        page: 1,
        page_size: 25,
      };
      return new Response(JSON.stringify(losses), { status: 200 });
    }),
  );
});

function AddressProbe() {
  return <output data-testid="address">{useLocation().search}</output>;
}
const address = () => new URLSearchParams(screen.getByTestId("address").textContent ?? "");
const lossRequests = () => requests.filter((url) => url.pathname === "/api/submissions/s1/losses");
const lastSearch = () => lossRequests().at(-1)!.searchParams.get("q");
const box = () => screen.getByRole("textbox", { name: "Search claims" });
/** Longer than the search box waits before it writes to the address. */
const afterTheDelay = () => new Promise((resolve) => setTimeout(resolve, 400));

async function renderPanel(search = "?topic=loss_runs") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/submissions/s1${search}`]}>
        <AddressProbe />
        <UrlScope value="loss_runs">
          <LossRunsPanel submission={submission} can={() => false} onChanged={() => {}} />
        </UrlScope>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await screen.findByRole("option", { name: "Fire claims" });
}

describe("LossRunsPanel search", () => {
  it("lets a saved view applied mid-search win: its search is in the box and in the request", async () => {
    await renderPanel();
    // Typed, and a view applied before the box has written to the address.
    fireEvent.change(box(), { target: { value: "zz" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Saved views" }), { target: { value: "fire" } });
    await afterTheDelay();

    await waitFor(() => expect(lastSearch()).toBe("fire"));
    expect(box()).toHaveValue("fire");
    expect(address().get("loss_runs.q")).toBe("fire");
    expect(address().get("loss_runs.sort")).toBe("paid");
    // The search typed before the view was never asked for.
    expect(lossRequests().some((url) => url.searchParams.get("q") === "zz")).toBe(false);
  });

  it("empties the box when the view applied mid-search has no search", async () => {
    await renderPanel();
    fireEvent.change(box(), { target: { value: "zz" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Saved views" }), { target: { value: "paid" } });
    await afterTheDelay();

    await waitFor(() => expect(lossRequests().at(-1)!.searchParams.get("sort")).toBe("paid"));
    expect(lastSearch()).toBeNull();
    expect(box()).toHaveValue("");
    expect(address().get("loss_runs.q")).toBeNull();
    expect(lossRequests().some((url) => url.searchParams.get("q") === "zz")).toBe(false);
  });

  it("shows a view's search in the box when nothing was being typed", async () => {
    const user = userEvent.setup();
    await renderPanel();
    await user.selectOptions(screen.getByRole("combobox", { name: "Saved views" }), "fire");
    await waitFor(() => expect(lastSearch()).toBe("fire"));
    expect(box()).toHaveValue("fire");
  });

  it("still searches a moment after typing stops, under the topic's own keys, from the first page", async () => {
    const user = userEvent.setup();
    await renderPanel("?topic=loss_runs&loss_runs.page=3&q=other");
    await user.type(box(), " roof ");
    await waitFor(() => expect(lastSearch()).toBe("roof"));
    expect(address().get("loss_runs.q")).toBe("roof");
    expect(address().get("loss_runs.page")).toBeNull();
    // Another table's search on the page is not this topic's to change.
    expect(address().get("q")).toBe("other");
    expect(box()).toHaveValue(" roof ");
  });

  it("goes on searching after a view: what is typed next is applied", async () => {
    const user = userEvent.setup();
    await renderPanel();
    fireEvent.change(box(), { target: { value: "zz" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Saved views" }), { target: { value: "fire" } });
    await waitFor(() => expect(box()).toHaveValue("fire"));
    await user.type(box(), "place");
    await waitFor(() => expect(lastSearch()).toBe("fireplace"));
    expect(address().get("loss_runs.sort")).toBe("paid");
  });
});

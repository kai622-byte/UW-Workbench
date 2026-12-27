import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  session,
  type Claim,
  type ExposureView,
  type Losses,
  type SavedView,
  type SubmissionDetail,
  type SummaryView,
} from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { UrlScope } from "@/lib/url-state";

import { EXPOSURE_TOPIC } from "../exposure";
import { SUMMARY_CARD } from "../summary";
import { LossRunsPanel } from "./loss-runs";

const submission = { id: "s1", reference: "SUB-2026-00001", lines: ["general_liability"] } as unknown as SubmissionDetail;

const view = (id: string, name: string, state: Record<string, string>): SavedView => ({
  id,
  screen: "loss_runs",
  name,
  state,
  created_at: "2026-11-20T09:00:00Z",
});
const views = [view("fire", "Fire claims", { q: "fire", sort: "paid" }), view("paid", "By paid", { sort: "paid" })];

let requests: URL[];
/** How long the API takes to answer for the losses, in milliseconds. */
let answerAfter: number;
let claims: Claim[];
/** The summary's `stale_since`: set once a claim's own POST has succeeded. */
let changedSince: string | null;
/** How each request for the summary was made: GET reads it, POST asks for a new one. */
let summaryMethods: string[];

/** A written summary whose one sentence cites a loss. */
const sentence = "One fall claim is on the loss runs.";
const writtenSummary = (staleSince: string | null): SummaryView => ({
  model_configured: true,
  requested_by: null,
  my_feedback: null,
  earlier: 0,
  summary: {
    id: "sum1",
    model: "claude-opus-5-5",
    prompt_version: "summary-1",
    written_at: "2026-11-17T09:14:00Z",
    stale_since: staleSince,
    sections: {
      opening: [{ text: sentence, cites: ["C1"] }],
      lines: [],
      missing: [],
      sources: { C1: { kind: "claim", label: "Claim GL-1", text: "Slip and fall", ref: { loss_id: "c1" } } },
      dropped: 0,
      dropped_reasons: [],
      limited: true,
    },
  },
});

const exposure = {
  effective_date: "2027-01-01",
  lines: [
    { line: "general_liability", requested: true, totals: [], figures: [], rows: [], years: [], classes: 0, classes_unknown: 0 },
  ],
  vehicles: null,
  tower: null,
  property: null,
  property_years: [],
  insured_totals: { annual_revenue: null, annual_payroll: null, employees: null },
} as ExposureView;

beforeEach(() => {
  requests = [];
  answerAfter = 0;
  claims = [];
  changedSince = null;
  summaryMethods = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      requests.push(url);
      if (url.pathname === "/api/views") return new Response(JSON.stringify(views), { status: 200 });
      if (url.pathname === "/api/submissions/s1/exposure") return new Response(JSON.stringify(exposure), { status: 200 });
      if (url.pathname === "/api/me") return new Response(JSON.stringify({ permissions: [] }), { status: 200 });
      if (url.pathname === "/api/submissions/s1/summary") {
        summaryMethods.push(init?.method ?? "GET");
        return new Response(JSON.stringify(writtenSummary(changedSince)), { status: 200 });
      }
      // Leaving out, putting back and adding a claim. Nothing has changed until it answers.
      if (init?.method === "POST" && /^\/api\/submissions\/s1\/claims(\/c1\/exclude)?$/.test(url.pathname)) {
        await new Promise((resolve) => setTimeout(resolve, 20));
        changedSince = "2026-11-17T10:00:00Z";
      }
      if (url.pathname === "/api/submissions/s1/rows/exposures") {
        return new Response(JSON.stringify({ kind: "exposures", id: "e1", removed_at: null, removed_reason: null }), {
          status: 200,
        });
      }
      if (answerAfter) await new Promise((resolve) => setTimeout(resolve, answerAfter));
      const losses: Losses = {
        effective_date: null,
        grid: null,
        totals: {},
        unplaced: 0,
        outside_years: 0,
        excluded: 0,
        claims,
        total: claims.length,
        matched: claims.length,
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
const loadingClaims = () => screen.queryByText(/Loading the claims/);
const noClaims = () => screen.queryByText(/No claims\. A loss run/);
/** Longer than the search box waits before it writes to the address. */
const afterTheDelay = () => new Promise((resolve) => setTimeout(resolve, 400));

/** The last request is the one expected, and its answer is the one on screen. */
async function answered(asked: () => void) {
  await waitFor(
    () => {
      asked();
      expect(loadingClaims()).toBeNull();
      expect(noClaims()).toBeInTheDocument();
    },
    { timeout: 3000 },
  );
}

function mountPanel(search = "?topic=loss_runs", can: (action: string) => boolean = () => false, beside?: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/submissions/s1${search}`]}>
        <AddressProbe />
        <UrlScope value="loss_runs">
          <LossRunsPanel submission={submission} can={can} onChanged={() => {}} />
        </UrlScope>
        {beside}
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

async function renderPanel(search?: string, can?: (action: string) => boolean, beside?: ReactNode) {
  mountPanel(search, can, beside);
  await screen.findByRole("option", { name: "Fire claims" }, { timeout: 3000 });
}

describe.each([
  ["an answer at once", 0],
  ["a slow answer", 150],
])("LossRunsPanel search, with %s", (_, delay) => {
  beforeEach(() => {
    answerAfter = delay;
  });

  it("lets a saved view applied mid-search win: its search is in the box and in the request", async () => {
    await renderPanel();
    // Typed, and a view applied before the box has written to the address.
    fireEvent.change(box(), { target: { value: "zz" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Saved views" }), { target: { value: "fire" } });
    await afterTheDelay();

    await answered(() => expect(lastSearch()).toBe("fire"));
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

    await answered(() => expect(lossRequests().at(-1)!.searchParams.get("sort")).toBe("paid"));
    expect(lastSearch()).toBeNull();
    expect(box()).toHaveValue("");
    expect(address().get("loss_runs.q")).toBeNull();
    expect(lossRequests().some((url) => url.searchParams.get("q") === "zz")).toBe(false);
  });

  it("shows a view's search in the box when nothing was being typed", async () => {
    const user = userEvent.setup();
    await renderPanel();
    await user.selectOptions(screen.getByRole("combobox", { name: "Saved views" }), "fire");
    await answered(() => expect(lastSearch()).toBe("fire"));
    expect(box()).toHaveValue("fire");
  });

  it("still searches a moment after typing stops, under the topic's own keys, from the first page", async () => {
    const user = userEvent.setup();
    await renderPanel("?topic=loss_runs&loss_runs.page=3&q=other");
    await user.type(box(), " roof ");
    await answered(() => expect(lastSearch()).toBe("roof"));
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
    await answered(() => expect(lastSearch()).toBe("fireplace"));
    expect(address().get("loss_runs.sort")).toBe("paid");
  });
});

describe("LossRunsPanel while an answer is on its way", () => {
  it("says it is loading the loss runs when there is nothing to show yet", async () => {
    answerAfter = 500;
    mountPanel();
    expect(await screen.findByText(/Loading the loss runs/)).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Search claims" })).toBeNull();
    await answered(() => expect(lastSearch()).toBeNull());
  });

  it("keeps the box, what is typed, the views and the table, and does not count the claims before as the answer", async () => {
    const user = userEvent.setup();
    await renderPanel();
    await answered(() => expect(lastSearch()).toBeNull());
    answerAfter = 500;
    await user.type(box(), "roof");
    await waitFor(() => expect(lastSearch()).toBe("roof"));

    expect(box()).toHaveFocus();
    expect(screen.getByRole("table", { name: "Claims" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Saved views" })).toBeInTheDocument();
    expect(loadingClaims()).toBeInTheDocument();
    expect(noClaims()).toBeNull();
    expect(screen.queryByText(/^0 claims/)).toBeNull();

    await user.type(box(), "ing");
    expect(box()).toHaveValue("roofing");
    await answered(() => expect(lastSearch()).toBe("roofing"));
    expect(box()).toHaveValue("roofing");
    expect(screen.getByText(/^0 claims/)).toBeInTheDocument();
  });
});

describe("LossRunsPanel views", () => {
  const developedRequests = () => requests.filter((url) => url.pathname === "/api/submissions/s1/losses/developed");
  const tab = (name: string) => screen.getByRole("button", { name });

  it("opens on the losses developed and trended, and the address asks for the view as reported", async () => {
    const user = userEvent.setup();
    await renderPanel();
    expect(tab("Developed and trended")).toHaveAttribute("aria-current", "page");
    expect(tab("As reported: undeveloped, untrended")).not.toHaveAttribute("aria-current");
    expect(developedRequests().length).toBeGreaterThan(0);
    expect(address().get("loss_runs.view")).toBeNull();

    await user.click(tab("As reported: undeveloped, untrended"));
    expect(address().get("loss_runs.view")).toBe("reported");
    expect(tab("As reported: undeveloped, untrended")).toHaveAttribute("aria-current", "page");

    await user.click(tab("Developed and trended"));
    expect(address().get("loss_runs.view")).toBeNull();
  });

  it("reads the losses by policy year again once a claim is excluded", async () => {
    const user = userEvent.setup();
    claims = [
      {
        id: "c1",
        line: "general_liability",
        policy_year: 2025,
        policy_period_start: null,
        policy_period_end: null,
        carrier: null,
        claim_number: "GL-1",
        date_of_loss: "2025-03-01",
        date_reported: null,
        description: "Slip and fall",
        paid: "1000.00",
        reserved: "0.00",
        incurred: "1000.00",
        status: "closed",
        valuation_date: null,
        excluded: false,
        excluded_reason: null,
        source: { kind: "person", label: "A person", document_id: null, filename: null, page: null, quote: null, cell: null, anchors: [] },
        excluded_by: null,
        excluded_at: null,
        proposed: [],
      },
    ];
    await renderPanel(undefined, (action) => action === "exclude_claim");
    await waitFor(() => expect(developedRequests().length).toBeGreaterThan(0));
    const before = developedRequests().length;

    await user.click(await screen.findByRole("button", { name: "Exclude" }));
    const form = screen.getByRole("form", { name: /Exclude claim GL-1/ });
    await user.type(within(form).getByRole("textbox"), "Duplicate of another claim");
    await user.click(within(form).getByRole("button", { name: "Exclude" }));

    await waitFor(() => expect(developedRequests().length).toBeGreaterThan(before));
  });

  it("reads the losses by policy year again once an exposure row is added in Casualty exposures", async () => {
    const user = userEvent.setup();
    const ExposureByLine = EXPOSURE_TOPIC.parts!.find((p) => p.key === "liability_classes")!.content;
    await renderPanel(
      undefined,
      undefined,
      <ExposureByLine submission={submission} can={(action) => action === "add_row"} onChanged={() => {}} />,
    );
    await waitFor(() => expect(developedRequests().length).toBeGreaterThan(0));
    const before = developedRequests().length;

    await user.click(await screen.findByRole("button", { name: "Add an exposure row" }));
    const form = screen.getByRole("form", { name: "Add an exposure row to general liability" });
    await user.selectOptions(within(form).getByRole("combobox", { name: /Measured by/ }), "sales");
    await user.click(within(form).getByRole("button", { name: "Add" }));

    await waitFor(() => expect(requests.some((url) => url.pathname === "/api/submissions/s1/rows/exposures")).toBe(true));
    await waitFor(() => expect(developedRequests().length).toBeGreaterThan(before));
  });
});

describe("LossRunsPanel and the summary", () => {
  const claim: Claim = {
    id: "c1",
    line: "general_liability",
    policy_year: 2025,
    policy_period_start: null,
    policy_period_end: null,
    carrier: null,
    claim_number: "GL-1",
    date_of_loss: "2025-03-01",
    date_reported: null,
    description: "Slip and fall",
    paid: "1000.00",
    reserved: "0.00",
    incurred: "1000.00",
    status: "closed",
    valuation_date: null,
    excluded: false,
    excluded_reason: null,
    source: { kind: "person", label: "A person", document_id: null, filename: null, page: null, quote: null, cell: null, anchors: [] },
    excluded_by: null,
    excluded_at: null,
    proposed: [],
  };
  it.each([
    ["left out", false, "Exclude", /Exclude claim GL-1/],
    ["put back", true, "Include", /Include claim GL-1/],
    ["added", false, "Add a claim", /Add a claim/],
  ])("asks for the summary again after a claim is %s", async (_, excluded, button, form) => {
    const user = userEvent.setup();
    claims = [{ ...claim, excluded }];
    const Card = SUMMARY_CARD.card;
    const can = (action: string) => action === "exclude_claim" || action === "add_claim";
    await renderPanel(
      undefined,
      can,
      <AuthProvider>
        <Card submission={submission} can={can} onChanged={() => {}} />
      </AuthProvider>,
    );
    const outOfDate = /A value it cites has changed since it was written/;
    await screen.findByText(sentence);
    expect(screen.queryByText(outOfDate)).toBeNull();

    await user.click(await screen.findByRole("button", { name: button }));
    const dialog = screen.getByRole("form", { name: form });
    if (button === "Add a claim") {
      await user.type(within(dialog).getByRole("textbox", { name: /Claim number/ }), "GL-2");
      await user.click(within(dialog).getByRole("button", { name: "Add the claim" }));
    } else {
      await user.type(within(dialog).getByRole("textbox"), "Duplicate of another claim");
      await user.click(within(dialog).getByRole("button", { name: button }));
    }

    expect(await screen.findByText(outOfDate)).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Written by AI" })).getByText(sentence)).toBeInTheDocument();
    expect(summaryMethods).toEqual(["GET", "GET"]);
  });
});

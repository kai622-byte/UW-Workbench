import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { openFile, session, type SubmissionDetail } from "@/lib/api";
import { SubmissionPage } from "@/pages/submission";

import { byKey } from "./shared";

const submission: SubmissionDetail = {
  id: "s1",
  reference: "SUB-2026-00001",
  insured: {
    id: "i1",
    legal_name: "Larchmere Kitchen LLC",
    dba: null,
    tax_id: "00-1234567",
    industry_code: "722511",
    industry_description: "Full-service restaurants",
    year_established: 2009,
    street: "12 Harbor St",
    city: "Savannah",
    state: "GA",
    postal_code: "31401",
    annual_revenue: "4100000",
    annual_payroll: null,
    employees: 40,
    sic_code: "7642",
  },
  broker: { id: "b1", name: "Aldergate Risk Partners", appointed: true,
    kind: "retailer", city: "Tulsa", state: "OK" },
  producer: null,
  lines: ["general_liability"],
  effective_date: "2027-01-01",
  expiration_date: "2028-01-01",
  stage: "triaged",
  stage_label: "Triaged",
  version: 1,
  stage_entered_at: new Date(Date.now() - 3_600_000).toISOString(),
  received_at: "2026-11-10T09:00:00Z",
  assigned_underwriter: null,
  waiting_on_broker_since: "2026-11-12T09:00:00Z",
  waiting_reason: "Asked for loss runs",
  sic_code: "5812",
  is_renewal: true,
  simulated: false,
  industry_type: { key: "restaurants", name: "Restaurants", segment: "Hospitality" },
  industry_missing: null,
  score: null,
  score_state: null,
  tier: null,
  reasons: [],
  prior_carrier: null,
  originating_email: null,
  requested_coverage: {
    general_liability: {
      each_occurrence: "1000000",
      general_aggregate: "2000000",
      products_aggregate: "2000000",
      deductible: "0",
      governing_state: "GA",
    },
  },
  total_insured_value: null,
  known_insured_value: "0",
  locations: [],
  exposures: [],
  exposure_periods: [],
  underlying_policies: [],
  named_insureds: [],
  vehicles: [],
  office: null,
  retail_broker: null,
  dropped_lines: [],
  losses: [],
  vehicle_groups: [],
  loss_periods: [],
  conflict_count: 1,
  custom_values: {},
  renewal_of_submission_id: null,
  fact_counts: { proposed: 12, confirmed: 0, overridden: 0 },
  attention: [
    { code: "values_disagree", severity: "warning", message: "Revenue differs", fields: [] },
  ],
  document_count: 2,
  allowed_actions: [],
};

/** What the API answers for the file; a test may change it. */
let shown: SubmissionDetail;

// The Key figures card's answer: the API's, drawn as it comes.
const amount = (value: string | null, known = value, unknown = 0) => ({ value, known, unknown, rows: 1 });
const keyFigures = {
  as_of: "2026-11-23",
  unknown: 0,
  losses_basis: "losses as reported: undeveloped, untrended",
  submission: [
    { key: "annual_revenue", label: "annual revenue, the insured's own", unit: "money", amounts: [amount("2100000")],
      note: null, topic: "insured", unconfirmed: false, out_of_line: null },
  ],
  lines: [
    {
      line: "property", label: "Property", asked_for: [], losses:
        { key: "property.losses", label: "losses", unit: "money", amounts: [amount(null)], note: "5 years with no loss run",
          topic: "loss_runs", unconfirmed: false, out_of_line: null },
      exposure: [
        { key: "property.insured_value", label: "insured value", unit: "money", amounts: [amount(null, "2500000", 1)],
          note: "1 premises, 2 buildings", topic: "insured_values", unconfirmed: false, out_of_line: null },
      ],
    },
  ],
}; // prettier-ignore

beforeEach(() => {
  shown = submission;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      const body =
        url.pathname === "/api/submissions/s1"
          ? shown
          : url.pathname.endsWith("/clearance")
            ? { findings: [], earlier: [], cleared_at: null, cleared_by: null }
            : url.pathname.endsWith("/waiting-on")
              ? {
                  current: {
                    party: "broker", party_words: "the broker", thing: "Asked for loss runs",
                    due_on: null, since: "2026-11-12T09:00:00Z", set_by: null, overdue: false,
                  },
                  parties: [],
                } // prettier-ignore
              : url.pathname.endsWith("/renewal")
              ? { is_renewal: true, renewal_of: null, comparison: null, largest: [], candidates: [] }
              : url.pathname.endsWith("/key-figures")
              ? keyFigures
              : [];
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function renderFile(path = "/submissions/s1") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route
            path="/submissions/:id"
            element={
              <>
                <SubmissionPage />
                <Address />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

/** The address's query, for a test to read what the page wrote into it. */
function Address() {
  return <output data-testid="address" hidden>{useLocation().search}</output>;
}
const topicInAddress = () => new URLSearchParams(screen.getByTestId("address").textContent ?? "").get("topic");

const rect = (left: number, top: number, right: number, bottom: number) =>
  ({ left, top, right, bottom, width: right - left, height: bottom - top, x: left, y: top, toJSON: () => ({}) }) as DOMRect;

describe("the submission file", () => {
  it("opens on the overview with the header and its cards", async () => {
    renderFile();
    expect(await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" })).toBeInTheDocument();
    // The header's line, and the overview's waiting card.
    const waits = await screen.findAllByText(/Waiting on the broker for/);
    expect(waits[0]).toHaveTextContent("Asked for loss runs");
    expect(screen.getByRole("region", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByText("1 thing to check across the documents")).toBeInTheDocument();
    // Property is not requested, so there is no insured-values card.
    // (The Insured values topic is still listed, greyed.)
    expect(screen.queryByRole("heading", { name: "Insured values" })).not.toBeInTheDocument();
    // The Key figures card holds what was asked for and the revenue (depth contract 19, K8):
    // no Coverages requested card, no metric row, and the Insured card does not repeat them.
    expect(await screen.findByRole("heading", { name: "Key figures" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Coverages requested" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "At a glance" })).not.toBeInTheDocument();
    const insured = screen.getByRole("heading", { name: "Insured" }).closest("section")!;
    expect(insured).not.toHaveTextContent(/Revenue/);
  });

  it("says Simulated in the header of a demonstration case, and nothing on any other", async () => {
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    expect(screen.queryByText("Simulated")).not.toBeInTheDocument();
    cleanup();
    shown = { ...submission, simulated: true };
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const mark = screen.getByText("Simulated");
    expect(mark).toHaveClass("text-muted-foreground");
    expect(mark.closest("[data-mark]")).toBeNull();
  });

  it("greys out topics with nothing in them and marks one that needs attention", async () => {
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const topics = screen.getByRole("navigation", { name: "Topics" });
    // Premises stays open on general liability, to add the first one (depth
    // contract 4.4); Insured values needs a property line.
    expect(screen.getByRole("button", { name: "Insured values" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Loss runs" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Vehicles" })).toBeDisabled();
    // In the header, among the topics and as an overview card.
    expect(screen.getAllByText("Renewal").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /^Files/ })).toHaveTextContent("1 thing to check");
    expect(topics).toBeInTheDocument();
  });

  it("keeps the room of a name's chosen form only for a name that can be chosen", async () => {
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const topics = within(screen.getByRole("navigation", { name: "Topics" }));
    const room = (name: string) => topics.getByRole("button", { name }).querySelector("[data-room]");
    // Greyed: nothing for this submission, so never chosen and never heavier.
    expect(topics.getByRole("button", { name: "Insured values" })).toBeDisabled();
    expect(room("Insured values")).toBeNull();
    expect(room("Coverages")).toHaveTextContent("Coverages");
    expect(room("Coverages")).toHaveAttribute("aria-hidden");
    expect(room("Coverages")).toHaveClass("invisible", "font-semibold");
  });

  it("opens a topic and keeps it in the address", async () => {
    const user = userEvent.setup();
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    await user.click(screen.getByRole("button", { name: "Insured" }));
    const region = screen.getByRole("region", { name: "Insured" });
    expect(region).toHaveTextContent("00-1234567");
    expect(region).toHaveTextContent("Annual payrollunknown");
    expect(region).toHaveTextContent("Industry typeRestaurants · Hospitality");
    expect(region).toHaveTextContent("SIC code7642");
  });

  describe("one topic at a time", () => {
    const drawn = () => [...document.querySelectorAll("section[id^='topic-']")];
    const visible = () => drawn().filter((section) => !section.hasAttribute("hidden"));

    it("shows the overview alone at first and draws no other topic", async () => {
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      expect(drawn()).toHaveLength(1);
      expect(visible()[0]).toBe(screen.getByRole("region", { name: "Overview" }));
      expect(visible()[0]).toHaveAttribute("data-reading");
    });

    it("shows the chosen topic's part alone, on the reading fill, and names it in the address", async () => {
      const user = userEvent.setup();
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      const topics = within(screen.getByRole("navigation", { name: "Topics" }));
      await user.click(topics.getByRole("button", { name: "Insured" }));
      const insured = screen.getByRole("region", { name: "Insured" });
      expect(visible()).toEqual([insured]);
      expect(screen.queryByRole("region", { name: "Overview" })).not.toBeInTheDocument();
      expect(insured).toHaveAttribute("data-reading");
      expect(insured).toHaveClass("-m-3", "p-3", "bg-reading");
      expect(topics.getByRole("button", { name: "Insured" })).toHaveAttribute("aria-current", "location");
      expect(topics.getByRole("button", { name: "Insured" })).toHaveClass("bg-reading");
      expect(topicInAddress()).toBe("insured");

      await user.click(topics.getByRole("button", { name: "Coverages" }));
      const coverages = screen.getByRole("region", { name: "Coverages" });
      expect(visible()).toEqual([coverages]);
      expect(insured).toHaveAttribute("hidden");
      expect(insured).not.toHaveAttribute("data-reading");
      expect(topics.getByRole("button", { name: "Insured" })).not.toHaveClass("bg-reading");
      expect(topicInAddress()).toBe("coverages");

      // The overview is not named in the address: it is what a file opens on.
      await user.click(topics.getByRole("button", { name: "Overview" }));
      expect(visible()).toEqual([screen.getByRole("region", { name: "Overview" })]);
      expect(topicInAddress()).toBeNull();
    });

    it("opens the topic the address names, alone", async () => {
      renderFile("/submissions/s1?topic=coverages");
      const region = await screen.findByRole("region", { name: "Coverages" });
      expect(region).toHaveTextContent("$1M each occurrence");
      expect(region).toHaveTextContent("General liability · governing state GA");
      expect(drawn()).toEqual([region]);
    });

    it.each([
      ["a topic the file does not have", "nonsense"],
      ["a topic with nothing for this submission", "vehicles"],
    ])("shows the overview for %s", async (_, key) => {
      renderFile(`/submissions/s1?topic=${key}`);
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      expect(visible()).toEqual([screen.getByRole("region", { name: "Overview" })]);
    });

    it("keeps a topic drawn, with what was typed in it, after going to another and back", async () => {
      const user = userEvent.setup();
      shown = {
        ...submission,
        allowed_actions: [
          { name: "add_note", label: "Add note", needs_person: true, allowed: true, reason: null, role_allows: true },
        ],
      };
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      const topics = within(screen.getByRole("navigation", { name: "Topics" }));
      await user.click(topics.getByRole("button", { name: "Activity" }));
      await user.type(await screen.findByRole("textbox", { name: "Note" }), "Called the broker");
      const activity = screen.getByRole("region", { name: "Activity" });

      await user.click(topics.getByRole("button", { name: "Coverages" }));
      expect(activity).toHaveAttribute("hidden");
      await user.click(topics.getByRole("button", { name: "Activity" }));
      expect(screen.getByRole("region", { name: "Activity" })).toBe(activity);
      expect(screen.getByRole("textbox", { name: "Note" })).toHaveValue("Called the broker");
    });

    it("fetches nothing for a topic never chosen, except what the list needs to say it needs a person", async () => {
      const user = userEvent.setup();
      const asked = () => vi.mocked(fetch).mock.calls.map(([input]) => new URL(String(input), "http://localhost").pathname);
      renderFile();
      await screen.findByRole("heading", { name: "Key figures" });
      expect(asked()).not.toContain("/api/submissions/s1/activity");
      // Findings' count of things for a person to look at, beside its name in the list.
      await waitFor(() => expect(asked()).toContain("/api/submissions/s1/findings"));
      await user.click(within(screen.getByRole("navigation", { name: "Topics" })).getByRole("button", { name: "Activity" }));
      await waitFor(() => expect(asked()).toContain("/api/submissions/s1/activity"));
    });
  });

  it("joins the current topic's name to its band only while the band lies straight beside it", async () => {
    const user = userEvent.setup();
    let bandBottom = 900;
    const rects = vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
      if (this.matches("nav[aria-label='Topics']")) return rect(0, 0, 212, 800);
      if (this.matches("nav[aria-label='Topics'] [aria-current]")) return rect(0, 200, 212, 236);
      if (this.matches("section[data-reading]")) return rect(212, 100, 1000, bandBottom);
      return rect(0, 0, 0, 0);
    });
    try {
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      const topics = within(screen.getByRole("navigation", { name: "Topics" }));
      await user.click(topics.getByRole("button", { name: "Coverages" }));
      const coverages = topics.getByRole("button", { name: "Coverages" });
      await waitFor(() => expect(coverages).toHaveAttribute("data-joined"));
      expect(coverages).toHaveClass("md:rounded-r-none", "md:mr-0");
      expect(topics.getByRole("button", { name: "Insured" })).not.toHaveAttribute("data-joined");

      bandBottom = 220;
      window.dispatchEvent(new Event("scroll"));
      await waitFor(() => expect(coverages).not.toHaveAttribute("data-joined"));
      expect(coverages).not.toHaveClass("md:rounded-r-none");
      expect(coverages).toHaveClass("md:mr-3");
    } finally {
      rects.mockRestore();
    }
  });

  it("joins nothing where nothing has a size", async () => {
    const user = userEvent.setup();
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const topics = within(screen.getByRole("navigation", { name: "Topics" }));
    await user.click(topics.getByRole("button", { name: "Coverages" }));
    expect(topics.getByRole("button", { name: "Coverages" })).toHaveAttribute("aria-current", "location");
    expect(document.querySelectorAll("[data-joined]")).toHaveLength(0);
  });

  describe("the room above a topic's part, so its boxes sit beside its name", () => {
    // jsdom lays nothing out, and the page stays at its top: the topics' row starts at 200,
    // so the band's top is 188 with no room added, and the window is 768px (jsdom's own).
    // The boxes fit when the band is at most 768 - 188 - 12 = 568px tall.
    let name = { top: 400, bottom: 436 };
    let band = 300;
    let list = { left: 0, top: 200, right: 200, bottom: 768 };
    let row = { left: 212, top: 200 };
    let rects: { mockRestore: () => void } | null = null;

    function layOut() {
      rects = vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
        if (this.matches("nav[aria-label='Topics']")) return rect(list.left, list.top, list.right, list.bottom);
        if (this.matches("nav[aria-label='Topics'] [data-topic='coverages']")) return rect(0, name.top, 200, name.bottom);
        if (this.id === "topic-coverages") return rect(row.left - 12, 0, 1000, band);
        if (this.tagName === "DIV" && this.querySelector(":scope > section[id^='topic-']")) {
          return rect(row.left, row.top, 1000, row.top + band);
        }
        return rect(0, 0, 0, 0);
      });
    }
    beforeEach(() => {
      name = { top: 400, bottom: 436 };
      band = 300;
      list = { left: 0, top: 200, right: 200, bottom: 768 };
      row = { left: 212, top: 200 };
    });
    afterEach(() => {
      rects?.mockRestore();
      rects = null;
    });

    async function roomAboveCoverages() {
      const user = userEvent.setup();
      renderFile();
      await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
      await user.click(within(screen.getByRole("navigation", { name: "Topics" })).getByRole("button", { name: "Coverages" }));
      const wrapper = screen.getByRole("region", { name: "Coverages" }).parentElement!;
      // Worked out once the topic is drawn: wait for the layout effect's answer to settle.
      await new Promise((done) => requestAnimationFrame(done));
      return wrapper.style.paddingTop;
    }

    it("puts the middle of boxes that fit level with the name", async () => {
      layOut();
      // The name's centre is 418, so the band's top goes to 418 - 150 = 268: 80px of room.
      expect(await roomAboveCoverages()).toBe("80px");
    });

    it("adds no room where centring would put the first box above where it starts", async () => {
      layOut();
      name = { top: 200, bottom: 236 };
      // Centred, the band's top would be at 68, above its own top of 188.
      expect(await roomAboveCoverages()).toBe("");
    });

    it("keeps the last box on the screen where centring would put it below", async () => {
      layOut();
      name = { top: 700, bottom: 736 };
      // Centred, the band's top would be at 568; its foot is held 12px above the window's:
      // 768 - 12 - 300 - 188 = 268.
      expect(await roomAboveCoverages()).toBe("268px");
    });

    it("adds no room where the boxes are too tall to fit", async () => {
      layOut();
      name = { top: 700, bottom: 736 };
      band = 569;
      expect(await roomAboveCoverages()).toBe("");
    });

    it("adds no room where the list is above the topics, not beside them", async () => {
      layOut();
      list = { left: 0, top: 200, right: 1000, bottom: 800 };
      row = { left: 0, top: 820 };
      name = { top: 400, bottom: 436 };
      expect(await roomAboveCoverages()).toBe("");
    });

    it("adds no room where the name is out of the list's view", async () => {
      layOut();
      list = { left: 0, top: 200, right: 200, bottom: 600 };
      name = { top: 700, bottom: 736 };
      expect(await roomAboveCoverages()).toBe("");
    });

    it("adds no room where the address names a place inside the topic", async () => {
      layOut();
      renderFile("/submissions/s1?topic=coverages#limits");
      const wrapper = (await screen.findByRole("region", { name: "Coverages" })).parentElement!;
      await new Promise((done) => requestAnimationFrame(done));
      expect(wrapper.style.paddingTop).toBe("");
    });

    it("adds no room where nothing has a size", async () => {
      expect(await roomAboveCoverages()).toBe("");
    });
  });
});

describe("opening the file", () => {
  it("records the opening once, even when React mounts the page twice, and holds the version", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { unmount } = render(
      <StrictMode>
        <QueryClientProvider client={client}>
          <MemoryRouter initialEntries={["/submissions/s1"]}>
            <Routes>
              <Route path="/submissions/:id" element={<SubmissionPage />} />
            </Routes>
          </MemoryRouter>
        </QueryClientProvider>
      </StrictMode>,
    );
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const calls = vi.mocked(fetch).mock.calls.filter(
      ([input, init]) => String(input) === "/api/submissions/s1/opened" && init?.method === "POST",
    );
    expect(calls).toHaveLength(1);
    expect(openFile.current).toEqual({ id: "s1", version: 1 });
    unmount();
    expect(openFile.current).toBeNull();
  });
});

describe("insured values", () => {
  it("leaves its total to the Key figures card, which says what is known", async () => {
    Object.assign(submission, {
      lines: ["property"],
      total_insured_value: null,
      known_insured_value: "2500000",
    });
    renderFile();
    await screen.findByRole("heading", { name: "Larchmere Kitchen LLC" });
    const card = screen.getByRole("heading", { name: "Insured values" }).closest("section")!;
    // The overview shows each figure once (depth contract 19, K8).
    expect(card).not.toHaveTextContent("$");
    expect(card).not.toHaveTextContent(/premises, \d+ building/);
    const figures = (await screen.findByRole("heading", { name: "Key figures" })).closest("section")!;
    expect(await within(figures).findByText(/at least \$2.5M/)).toBeInTheDocument();
    expect(figures).toHaveTextContent("insured value, 1 unknown, 1 premises, 2 buildings");
    Object.assign(submission, { lines: ["general_liability"], known_insured_value: "0" });
  });
});

describe("byKey", () => {
  it("lets a later entry replace an earlier one in its place", () => {
    const entries = byKey([
      { key: "a", v: 1 },
      { key: "b", v: 2 },
      { key: "a", v: 3 },
    ]);
    expect(entries).toEqual([
      { key: "a", v: 3 },
      { key: "b", v: 2 },
    ]);
  });
});

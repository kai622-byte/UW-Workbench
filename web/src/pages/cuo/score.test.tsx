import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type Me, type ScoreSettings, type SettingsOverview, type SettingsVersion, type Version } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";

import { ScoreSettingsPanel } from "./score";

const version = (id: string, number: number, status: Version["status"]): Version => ({
  id,
  kind: "score_settings",
  number,
  status,
  origin: "manual",
  based_on_version_id: null,
  created_by: null,
  created_at: "2026-11-26T09:00:00Z",
  approved_at: status === "approved" ? "2026-11-26T10:00:00Z" : null,
  approvals: [],
});

const structure2 = (id: string): ScoreSettings => ({
  version_id: id,
  structure: 2,
  components: [
    { key: "flags", label: "Flag score", on: true, available: true, always_on: true, weight: "100" },
    { key: "hit_ratio", label: "Hit ratio", on: false, available: true, always_on: false, weight: "0" },
    { key: "likelihood_to_bind", label: "Likelihood to bind", on: false, available: false, always_on: false, weight: "0" },
    { key: "profitability", label: "Profitability", on: false, available: false, always_on: false, weight: "0" },
  ],
  tier_values: { preferred: "3", considered: "2", undesirable: "1" },
  points_prefer: "10",
  points_flag: "15",
  hit_ratio_k: "10",
  hit_ratio_min_quotes: 10,
  weight_appetite: null,
  weight_profitability: null,
  weight_hit_ratio: null,
  tier_points: null,
});

const current: SettingsVersion = {
  version: version("v1", 1, "approved"),
  settings: {
    version_id: "v1",
    structure: 1,
    components: [],
    tier_values: {},
    points_prefer: "10",
    points_flag: "15",
    hit_ratio_k: "10",
    hit_ratio_min_quotes: 10,
    weight_appetite: "50",
    weight_profitability: "30",
    weight_hit_ratio: "20",
    tier_points: { "1": "80", "2": "65" },
  },
  words: ["The score is the weighted average of three factors."],
  blockers: [],
};

const draft: SettingsVersion = {
  version: version("v2", 2, "draft"),
  settings: structure2("v2"),
  words: [],
  blockers: [],
};

const overview: SettingsOverview = { current, waiting: draft, earlier: [], can_edit: true };

const sent: { method: string; url: string; body: unknown }[] = [];

beforeEach(() => {
  sent.length = 0;
  overview.waiting = draft;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      sent.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : null });
      const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
      if (url.endsWith("/api/config")) return json({ owner_title: "Chief underwriting officer", approver_title: "Head of profit centre", waiting: 1 });
      return json(overview);
    }),
  );
});

function Address() {
  const location = useLocation();
  return <output aria-label="Address">{location.pathname + location.search}</output>;
}

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["me"], { permissions: ["config:edit"] } as unknown as Me);
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AuthProvider>
          <ScoreSettingsPanel />
          <Address />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("How the score is worked out", () => {
  it("offers the components: the flag score always ticked, the likelihood to bind and profitability not available yet", async () => {
    renderPanel();
    expect(await screen.findByRole("heading", { name: "How the score is worked out" })).toBeInTheDocument();
    const form = screen.getByRole("form", { name: "Draft score settings" });

    const flags = within(within(form).getByRole("listitem", { name: "Flag score" }));
    expect(flags.getByRole("checkbox")).toBeChecked();
    expect(flags.getByRole("checkbox")).toBeDisabled();
    expect(flags.getByRole("textbox", { name: "Flag score weight" })).toHaveValue("100");

    for (const name of ["Likelihood to bind", "Profitability"]) {
      const item = within(within(form).getByRole("listitem", { name }));
      expect(item.getByRole("checkbox")).not.toBeChecked();
      expect(item.getByRole("checkbox")).toBeDisabled();
      expect(item.getByRole("textbox")).toBeDisabled();
      expect(item.getByText("Not available yet")).toBeInTheDocument();
    }

    const hit = within(within(form).getByRole("listitem", { name: "Hit ratio" }));
    expect(hit.getByRole("checkbox")).toBeEnabled();
    expect(hit.getByRole("textbox")).toBeDisabled();

    // The value of each tier; N/A has none.
    expect(within(form).getByRole("textbox", { name: "Preferred value" })).toHaveValue("3");
    expect(within(form).getByRole("textbox", { name: "Considered value" })).toHaveValue("2");
    expect(within(form).getByRole("textbox", { name: "Undesirable value" })).toHaveValue("1");
    expect(within(form).getByText(/N\/A has no value/)).toBeInTheDocument();
  });

  it("ticks the hit ratio with a weight and saves the components as the API takes them", async () => {
    const user = userEvent.setup();
    renderPanel();
    const form = await screen.findByRole("form", { name: "Draft score settings" });
    const hit = within(within(form).getByRole("listitem", { name: "Hit ratio" }));
    await user.click(hit.getByRole("checkbox"));
    await user.type(hit.getByRole("textbox", { name: "Hit ratio weight" }), "20");
    await user.click(within(form).getByRole("button", { name: "Save the draft" }));
    await waitFor(() => expect(sent.some((r) => r.method === "PUT")).toBe(true));
    expect(sent.find((r) => r.method === "PUT")).toEqual({
      method: "PUT",
      url: "/api/triage/settings/v2",
      body: {
        components: [
          { key: "flags", on: true, weight: "100" },
          { key: "hit_ratio", on: true, weight: "20" },
          { key: "likelihood_to_bind", on: false, weight: "0" },
          { key: "profitability", on: false, weight: "0" },
        ],
        tier_values: { preferred: "3", considered: "2", undesirable: "1" },
        points_prefer: "10",
        points_flag: "15",
        hit_ratio_k: "10",
        hit_ratio_min_quotes: 10,
      },
    });
  });

  it("takes each component's label, availability and whether it is always ticked from the API alone", async () => {
    const own = structure2("v2");
    own.components = [
      { key: "hit_ratio", label: "Broker hit ratio", on: true, available: true, always_on: true, weight: "60" },
      { key: "flags", label: "Flags", on: true, available: false, always_on: false, weight: "40" },
    ];
    overview.waiting = { ...draft, settings: own };
    renderPanel();
    const form = await screen.findByRole("form", { name: "Draft score settings" });
    expect(within(form).getAllByRole("listitem").map((li) => li.getAttribute("aria-label"))).toEqual(["Broker hit ratio", "Flags"]);
    const hit = within(within(form).getByRole("listitem", { name: "Broker hit ratio" }));
    expect(hit.getByRole("checkbox")).toBeDisabled();
    expect(hit.getByText("Always ticked, with a weight above zero")).toBeInTheDocument();
    const flags = within(within(form).getByRole("listitem", { name: "Flags" }));
    expect(flags.getByText("Not available yet")).toBeInTheDocument();
    expect(flags.queryByText("Always ticked, with a weight above zero")).not.toBeInTheDocument();
  });

  it("holds the submit back until a replay holds the numbers, and offers to replay this draft", async () => {
    const user = userEvent.setup();
    const blocker =
      "replay it first: no finished replay holds the numbers it holds now, so its effect on the order has not been seen";
    overview.waiting = { ...draft, blockers: [blocker] };
    renderPanel();
    const form = await screen.findByRole("form", { name: "Draft score settings" });
    expect(within(form).getByText(`Not ready to submit: ${blocker}`)).toBeInTheDocument();
    expect(within(form).getByRole("button", { name: "Submit for approval" })).toBeDisabled();

    // What is on screen is saved first, so the replay holds the numbers shown.
    await user.click(within(form).getByRole("button", { name: "Save and replay this draft" }));
    await waitFor(() => expect(screen.getByRole("status", { name: "Address" })).toHaveTextContent("/cuo/replays?score_settings=v2"));
    expect(sent.filter((r) => r.method !== "GET").map((r) => `${r.method} ${r.url}`)).toEqual(["PUT /api/triage/settings/v2"]);
  });

  it("leaves the submit to the API when no replay is wanted, with no offer to replay", async () => {
    overview.waiting = { ...draft, blockers: ["the weights of the ticked components add up to 90, not 100"] };
    renderPanel();
    const form = await screen.findByRole("form", { name: "Draft score settings" });
    expect(within(form).getByText(/Not ready to submit: the weights/)).toBeInTheDocument();
    expect(within(form).getByRole("button", { name: "Submit for approval" })).toBeEnabled();
    expect(within(form).queryByRole("button", { name: "Save and replay this draft" })).not.toBeInTheDocument();
  });

  it("opens a draft of the earlier structure from the values the API starts it from", async () => {
    const user = userEvent.setup();
    const starts = structure2("v2");
    starts.points_prefer = "12";
    overview.waiting = {
      ...draft,
      settings: { ...current.settings, version_id: "v2" },
      starts_from: starts,
      blockers: ["it is of the earlier structure: edit it or discard it"],
    };
    renderPanel();
    const form = await screen.findByRole("form", { name: "Draft score settings" });
    expect(within(form).getByText(/This draft is of the earlier structure/)).toBeInTheDocument();
    expect(within(within(form).getByRole("listitem", { name: "Flag score" })).getByRole("textbox")).toHaveValue("100");
    expect(within(form).getByRole("textbox", { name: "Preferred value" })).toHaveValue("3");
    await user.click(within(form).getByRole("button", { name: "Save the draft" }));
    await waitFor(() => expect(sent.some((r) => r.method === "PUT")).toBe(true));
    expect(sent.find((r) => r.method === "PUT")?.body).toEqual({
      components: [
        { key: "flags", on: true, weight: "100" },
        { key: "hit_ratio", on: false, weight: "0" },
        { key: "likelihood_to_bind", on: false, weight: "0" },
        { key: "profitability", on: false, weight: "0" },
      ],
      tier_values: { preferred: "3", considered: "2", undesirable: "1" },
      points_prefer: "12",
      points_flag: "15",
      hit_ratio_k: "10",
      hit_ratio_min_quotes: 10,
    });
  });

  it("shows a version of the earlier structure read only, marked as such", async () => {
    renderPanel();
    const kept = await screen.findByRole("region", { name: "Current score settings" });
    expect(within(kept).getByText(/Of the earlier structure/)).toBeInTheDocument();
    // A routine state in plain words, not a notice that waits.
    expect(within(kept).getByText(/Of the earlier structure/).closest("[data-notice]")).toBeNull();
    expect(within(kept).getByText(/no submission is scored under it/)).toBeInTheDocument();
    expect(within(kept).queryByRole("textbox")).not.toBeInTheDocument();
  });
});

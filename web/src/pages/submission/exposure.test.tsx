import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type ExposureView, type SubmissionDetail, type VehicleRow } from "@/lib/api";

import { EXPOSURE_TOPIC } from "./exposure";

const submission = {
  id: "s1",
  stage: "in_review",
  lines: ["commercial_auto"],
  allowed_actions: [],
} as unknown as SubmissionDetail;

const source = { kind: "document", label: "vehicles.pdf", document_id: null, page: 1, quote: null } as VehicleRow["source"];

function vehicle(vin: string, make: string | null, model: string | null, proposed: string[] = []): VehicleRow {
  return {
    id: vin,
    vin,
    model_year: 2020,
    model_year_from: "vin",
    make,
    model,
    age: 7,
    proposed,
    group_id: null,
    checks: [],
    source,
    removed_at: null,
    removed_reason: null,
  };
}

const none = { value: null, known: null, unknown: 0, rows: 0 };

const view = {
  effective_date: "2027-01-01",
  lines: [
    { line: "commercial_auto", requested: true, totals: [], figures: [], rows: [], years: [], classes: 0, classes_unknown: 0 },
  ],
  vehicles: {
    power_units: none,
    trailers: none,
    stated: 2,
    listed: 2,
    without_age: 0,
    without_make: 1,
    without_model: 1,
    fleet: false,
    oldest: 7,
    newest: 7,
    by_type: [],
    by_radius: [],
    by_use: [],
    garaged: [],
    by_age: [],
    groups: [],
    vehicles: [vehicle("0SWTEST0000000001", "Kenworth", "T680", ["make"]), vehicle("0SWTEST0000000002", null, null)],
  },
  tower: null,
  property: null,
  property_years: [],
  grades: [],
  grades_synthetic: false,
  grades_fetched_at: null,
  insured_totals: {},
} as unknown as ExposureView;

beforeEach(() => {
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(view), { status: 200 })),
  );
});

describe("the list of vehicles", () => {
  it("shows each vehicle's make and model, unknown when missing, and counts the missing", async () => {
    const Topic = EXPOSURE_TOPIC.content;
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <Topic submission={submission} can={() => false} onChanged={vi.fn()} />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const known = (await screen.findByText("0SWTEST0000000001")).closest("tr")!;
    expect(within(known).getByText("Kenworth")).toBeInTheDocument();
    expect(within(known).getByText("T680")).toBeInTheDocument();
    // The make a reader gave carries the AI mark; nothing else in the row does.
    expect(within(known).getAllByTitle(/From AI/)).toHaveLength(1);
    const missing = screen.getByText("0SWTEST0000000002").closest("tr")!;
    expect(within(missing).getAllByText(/unknown/i)).toHaveLength(2);
    expect(screen.getByText("1 vehicle with no make")).toBeInTheDocument();
    expect(screen.getByText("1 vehicle with no model")).toBeInTheDocument();
  });
});

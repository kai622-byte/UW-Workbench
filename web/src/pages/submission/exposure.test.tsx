import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { rowTint } from "@/components/ui/marks";
import { session, type ExposureView, type Figure, type SubmissionDetail, type VehicleRow } from "@/lib/api";

import { EXPOSURE_TOPIC } from "./exposure";
import { LargestPremisesCard } from "./property/exposure-cards";
import { FigureValue } from "./risk/rows";
import type { Panel } from "./shared";

const submission = {
  id: "s1",
  stage: "in_review",
  lines: ["commercial_auto"],
  vehicle_groups: [],
  allowed_actions: [],
} as unknown as SubmissionDetail;

const part = (key: string) => EXPOSURE_TOPIC.parts!.find((p) => p.key === key)!;

const source = { kind: "document", label: "vehicles.pdf", document_id: null, page: 1, quote: null } as VehicleRow["source"];

function vehicle(
  vin: string,
  make: string | null,
  model: string | null,
  proposed: string[] = [],
  attention: string[] = [],
  checks: string[] = [],
): VehicleRow {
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
    checks,
    attention,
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
    vehicles: [
      vehicle("0SWTEST0000000009", "Ferrari", "Roma", [], ["High-value make or model"]),
      vehicle("0SWTEST0000000003", "Kenworth", "W900", [], [], ["The model year differs from the number's"]),
      vehicle("0SWTEST0000000001", "Kenworth", "T680", ["make"]),
      vehicle("0SWTEST0000000002", null, null),
    ],
  },
  tower: null,
  property: null,
  property_years: [],
  insured_totals: {},
} as unknown as ExposureView;

function renderTopic(Topic: Panel = part("vehicles").content, shown: SubmissionDetail = submission) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <Topic submission={shown} can={() => false} onChanged={vi.fn()} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

let answered: ExposureView = view;

beforeEach(() => {
  answered = view;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(answered), { status: 200 })),
  );
});

const money = (value: string) => ({ value, known: value, unknown: 0, rows: 1 });
const figureOf = (key: string, label: string, value: string, unit: "money" | "ratio" = "money") =>
  ({ key, label, value, unit, why: null, out_of_line: null }) as Figure;

const withProperty = {
  ...view,
  lines: [],
  vehicles: null,
  property: {
    premises: 2,
    insured_value: money("9000000"),
    largest_premises: figureOf("largest", "Largest premises, of the whole", "0.6", "ratio"),
    value_per_square_foot: figureOf("per_sq_ft", "Value a square foot", "210"),
  },
  property_years: [
    { id: "y1", measure: "insured_value", kind: "money", period_start: "2025-01-01", period_end: "2026-01-01",
      amount: "8500000", stated_as: "audited", change: null, source, removed_at: null, removed_reason: null },
  ],
} as unknown as ExposureView; // prettier-ignore

describe("property in Casualty exposures", () => {
  it("keeps one row for property, opening Insured values, and no property card", async () => {
    answered = withProperty;
    renderTopic(part("liability_classes").content, { ...submission, lines: ["property"] } as SubmissionDetail);
    const link = await screen.findByRole("link", { name: "$9M" });
    expect(link).toHaveAttribute("href", "/?topic=insured_values");
    expect(screen.queryByRole("heading", { name: "Largest premises and earlier years" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Catastrophe · crime" })).not.toBeInTheDocument();
  });

  it("is not available for property alone", () => {
    const only = { ...submission, lines: ["property"], exposures: [], exposure_periods: [], vehicle_groups: [],
      underlying_policies: [] } as unknown as SubmissionDetail; // prettier-ignore
    expect(EXPOSURE_TOPIC.hasData!(only)).toBe(false);
  });
});

describe("the property card under Property exposures", () => {
  it("draws the largest premises and the earlier years of insured value under Insured values", async () => {
    answered = withProperty;
    renderTopic(LargestPremisesCard);
    const card = (await screen.findByRole("heading", { name: "Largest premises and earlier years" })).closest("section")!;
    expect(card).toHaveTextContent("Value a square foot$210");
    expect(within(card).getByRole("table", { name: "Earlier years" })).toHaveTextContent("Insured value$8.5Maudited");
    expect(card).toHaveTextContent("Premises and buildings are added, corrected and removed under Premises.");
  });
});

describe("the list of vehicles", () => {
  it("shows each vehicle's make and model, unknown when missing, and counts the missing", async () => {
    renderTopic();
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

  it("tints a vehicle the API says needs a look, gives its reason, and keeps the API's order", async () => {
    renderTopic();
    const first = (await screen.findByText("0SWTEST0000000009")).closest("tr")!;
    expect(first.className).toContain(rowTint("waiting"));
    expect(within(first).getByText("High-value make or model")).toBeInTheDocument();
    const plain = screen.getByText("0SWTEST0000000001").closest("tr")!;
    expect(plain.className).not.toContain(rowTint("waiting"));
    const vins = within(first.closest("tbody")!)
      .getAllByRole("row")
      .map((row) => row.textContent?.match(/0SWTEST\d+/)?.[0]);
    expect(vins).toEqual(["0SWTEST0000000009", "0SWTEST0000000003", "0SWTEST0000000001", "0SWTEST0000000002"]);
    // Every row tinted is counted: a reason to look, or a flagged value.
    expect(screen.getByText("0SWTEST0000000003").closest("tr")!.className).toContain(rowTint("waiting"));
    expect(screen.getByText("2 vehicles to look at, listed first")).toBeInTheDocument();
  });
});

describe("the two parts of Casualty exposures", () => {
  const group = (id: string, vehicle_type: string, count: number) =>
    ({ id, vehicle_type, truck_size: null, radius: "local", count, removed_at: null }) as SubmissionDetail["vehicle_groups"][number];
  const withGroups = {
    ...submission,
    vehicle_groups: [group("g1", "private_passenger", 7), group("g2", "special", 9)],
  } as SubmissionDetail;

  it("draws no vehicles under Exposure by line; its summary's power units open Vehicles", async () => {
    renderTopic(part("liability_classes").content);
    const link = await screen.findByRole("link", { name: "unknown power units" });
    expect(link).toHaveAttribute("href", "/?topic=vehicles");
    expect(screen.getByRole("heading", { name: "Commercial auto" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Commercial auto · vehicles" })).not.toBeInTheDocument();
    expect(screen.queryByText("0SWTEST0000000001")).not.toBeInTheDocument();
  });

  it("draws the vehicle groups above the list of vehicles under Vehicles", async () => {
    renderTopic(part("vehicles").content, withGroups);
    const list = await screen.findByRole("heading", { name: "Commercial auto · vehicles" });
    const groups = screen.getByRole("heading", { name: "Vehicles" });
    expect(groups.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(groups.closest("section")).toHaveTextContent("16 vehicles in 2 groups");
    expect(screen.queryByRole("heading", { name: "Exposure summary" })).not.toBeInTheDocument();
  });

  it("offers Vehicles with commercial auto asked for, or a vehicle group held, and not otherwise", () => {
    const has = part("vehicles").hasData!;
    expect(has(submission)).toBe(true);
    expect(has({ ...withGroups, lines: ["general_liability"] } as SubmissionDetail)).toBe(true);
    expect(has({ ...submission, lines: ["general_liability"] } as SubmissionDetail)).toBe(false);
  });
});

describe("a worked-out figure", () => {
  const figure: Figure = {
    key: "drivers_per_power_unit",
    label: "Drivers per power unit",
    value: "1.4",
    unit: "ratio",
    why: null,
    out_of_line: null,
  };

  it("is drawn plain when the API does not hold it out of line", () => {
    const { container } = render(<FigureValue figure={figure} />);
    expect(container.querySelector("[data-hot]")).toBeNull();
    expect(screen.getByText("1.4")).toBeInTheDocument();
  });

  it("is drawn out of line, with the API's reason in words beside it, only when the API says so", () => {
    const { container } = render(<FigureValue figure={{ ...figure, value: "1.0", out_of_line: "201 drivers on 200 power units" }} />);
    const hot = container.querySelector("[data-hot]")!;
    expect(hot).not.toBeNull();
    expect(hot.getAttribute("title")).toBe("201 drivers on 200 power units");
    expect(hot.textContent).toBe("1");
    const why = screen.getByText("201 drivers on 200 power units");
    expect(why).toHaveClass("type-meta");
    expect(container).toHaveTextContent("1 201 drivers on 200 power units");
  });
});

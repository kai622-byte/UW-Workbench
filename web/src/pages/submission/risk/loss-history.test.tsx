import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type Developed, type DevelopedCell, type Losses } from "@/lib/api";

import { LossHistoryCard } from "./loss-history";

const year = (y: number, cell: Partial<DevelopedCell>): DevelopedCell => ({
  year: y,
  count: 0,
  open: 0,
  paid: "0.00",
  reserved: "0.00",
  incurred: "0.00",
  period_start: `${y}-01-01`,
  period_end: `${y + 1}-01-01`,
  valuation_date: "2026-09-30",
  age_months: 12,
  development_factor: "1.5",
  factor_months: 12,
  trend_rate: "0.05",
  trend_years: "1.50",
  trend_factor: "1.0759",
  developed_trended: "0.00",
  exposure: null,
  per_unit: null,
  missing: [],
  loss_runs: [],
  ...cell,
});

const sales = (amount: string, trended: string) => ({
  measure: "sales",
  kind: "money" as const,
  period_start: "2026-01-01",
  period_end: "2027-01-01",
  amount,
  stated_as: "estimated",
  trend_rate: "0.03",
  trend_years: "0.50",
  trended,
  as_reported: false,
});

const powerUnits = (amount: string) => ({
  measure: "power_units",
  kind: "count" as const,
  period_start: "2026-01-01",
  period_end: "2027-01-01",
  amount,
  stated_as: "stated",
  trend_rate: null,
  trend_years: null,
  trended: amount,
  as_reported: true,
});

const autoYears = (newestValued: string | null) =>
  ([[2022, "7.00"], [2023, "8.00"], [2024, "8.00"], [2025, "10.00"], [2026, "8.00"]] as const).map(([y, units]) =>
    year(y, { exposure: powerUnits(units), valuation_date: y === 2026 ? newestValued : "2025-09-30" }),
  );

const developed: Developed = {
  load_number: 3,
  load_synthetic: true,
  load_filename: "factors.csv",
  load_id: "f1",
  effective_date: "2027-01-01",
  years: [2022, 2023, 2024, 2025, 2026],
  lines: [
    {
      line: "general_liability",
      measure: "sales",
      measures: ["payroll", "sales"],
      scale: "per 1M of sales",
      cells: [
        year(2022, { count: 1, open: 1, paid: null, reserved: null, incurred: null, valuation_date: null, missing: ["no loss run"] }),
        year(2023, {}),
        year(2024, { count: 1, open: 0, paid: "5000.00", reserved: "0.00", incurred: "5000.00", developed_trended: null, missing: ["no development factor"] }),
        year(2025, { count: 1, open: 0, paid: "12000.00", reserved: "0.00", incurred: "12000.00", developed_trended: "14100.00", missing: ["periods differ"] }),
        year(2026, { count: 2, open: 1, paid: "30000.00", reserved: "18000.00", incurred: "48000.00", developed_trended: "71300.00", exposure: sales("800000.00", "812000.00"), per_unit: "87807.88" }),
      ],
      total: { count: 5, open: 2, paid: null, reserved: null, incurred: null, state: "no_loss_run" },
      developed_total: null,
      reported_exposure_total: null,
      exposure_years_known: 1,
    },
    {
      line: "commercial_auto",
      measure: "power_units",
      measures: ["power_units"],
      scale: "per power unit",
      cells: autoYears("2026-11-15"),
      total: { count: 0, open: 0, paid: "0.00", reserved: "0.00", incurred: "0.00", state: "known" },
      developed_total: "0.00",
      reported_exposure_total: "41.00",
      exposure_years_known: 5,
    },
    {
      line: "excess",
      measure: null,
      measures: [],
      scale: null,
      cells: [2022, 2023, 2024, 2025, 2026].map((y) => year(y, y === 2025 ? { count: 1, paid: "400.00", incurred: "400.00", developed_trended: "500.00" } : {})),
      total: { count: 1, open: 0, paid: "400.00", reserved: "0.00", incurred: "400.00", state: "known" },
      developed_total: "500.00",
      reported_exposure_total: null,
      exposure_years_known: 0,
    },
  ],
};

const losses = { excluded: 1, unplaced: 0, outside_years: 0 } as Losses;

beforeEach(() => {
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(developed), { status: 200 })),
  );
});

function mount(view: "developed" | "reported", onMeasure = vi.fn()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <LossHistoryCard
          submissionId="s1"
          lineTiers={[{ line: "general_liability", label: "General liability", tier: "preferred" }]}
          losses={losses}
          view={view}
          measures={{}}
          onMeasure={onMeasure}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return onMeasure;
}

const table = (name: string) => screen.findByRole("table", { name });
const rowOf = (t: HTMLElement, header: string) => within(t).getByRole("rowheader", { name: header }).closest("tr")!;
const columns = (t: HTMLElement) => within(t).getAllByRole("columnheader").map((h) => h.textContent);

describe("LossHistoryCard, developed and trended", () => {
  it("heads each line's table with its short name in its tier's colour, its full name and tier in words", async () => {
    mount("developed");
    await table("General liability losses by policy year");
    const gl = screen.getByRole("heading", { name: "General liability: Preferred" });
    expect(gl).toHaveTextContent(/^GL$/);
    expect(within(gl).getByRole("img")).toHaveClass("text-tier-preferred");
    expect(within(gl).getByRole("img").className).not.toMatch(/\bbg-tier-/);
    expect(screen.getByRole("heading", { name: "Excess" })).toHaveTextContent(/^XS$/);
  });

  it("sets out each line as a table of policy years, newest first, then the five-year total", async () => {
    mount("developed");
    const gl = await table("General liability losses by policy year");
    expect(columns(gl)).toEqual([
      "Year",
      "Exposure",
      "Open claims",
      "Reported claims",
      "Paid as reported",
      "Reserved as reported",
      "Developed and trended loss",
      "Loss evaluation date",
    ]);
    expect(within(gl).getAllByRole("rowheader").map((h) => h.textContent)).toEqual([
      "2026",
      "2025",
      "2024",
      "2023",
      "2022",
      "5 years",
    ]);
    const latest = rowOf(gl, "2026");
    expect(within(latest).getAllByRole("cell").map((c) => c.textContent)).toEqual([
      "$812,000",
      "1",
      "2",
      "$30,000",
      "$18,000",
      "$71,300",
      "Sep 30, 2026",
    ]);
    expect(screen.getByText(/factor table 3/)).toBeInTheDocument();
    expect(screen.getByText(/never a premium/)).toBeInTheDocument();
  });

  it("says what is missing, and never counts it as zero", async () => {
    mount("developed");
    const gl = await table("General liability losses by policy year");
    expect(rowOf(gl, "2022")).toHaveTextContent("no loss run · 1 claim listed");
    const noFactor = within(rowOf(gl, "2024")).getAllByRole("cell")[5];
    expect(noFactor).toHaveTextContent("unknown");
    expect(noFactor).toHaveTextContent("no development factor");
    expect(within(rowOf(gl, "2025")).getAllByRole("cell")[0]).toHaveTextContent("periods differ");
    const total = within(rowOf(gl, "5 years")).getAllByRole("cell").map((c) => c.textContent);
    expect(total).toEqual(["-", "unknown", "unknown5 claims listed", "unknown", "unknown", "unknown", "-"]);
  });

  it("gives the total row no exposure and no date, even where every year's exposure is known", async () => {
    mount("developed");
    const ca = await table("Commercial auto losses by policy year");
    const total = within(rowOf(ca, "5 years")).getAllByRole("cell").map((c) => c.textContent);
    expect(total[0]).toBe("-");
    expect(total[6]).toBe("-");
  });

  it("totals a line whose every year has its figure, and shows excess has no exposure of its own", async () => {
    mount("developed");
    const xs = await table("Excess losses by policy year");
    expect(within(rowOf(xs, "5 years")).getAllByRole("cell")[5]).toHaveTextContent("$500");
    expect(within(rowOf(xs, "2026")).getAllByRole("cell")[0]).toHaveTextContent("-");
    expect(screen.getByText("no exposure of its own")).toBeInTheDocument();
  });

  it("sets a line against another of its measures", async () => {
    const user = userEvent.setup();
    const onMeasure = mount("developed");
    await table("General liability losses by policy year");
    await user.selectOptions(screen.getByRole("combobox", { name: "Set general liability against" }), "payroll");
    expect(onMeasure).toHaveBeenCalledWith("general_liability", "payroll");
  });
});

describe("LossHistoryCard without an effective date", () => {
  it("says the five policy years cannot be set out, and draws no line's table", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ ...developed, effective_date: null }), { status: 200 })),
    );
    mount("developed");
    expect(
      await screen.findByText("The effective date is unknown, so the five policy years cannot be set out."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});

describe("LossHistoryCard, as reported", () => {
  it("shows incurred and the exposure as given, undeveloped and untrended", async () => {
    mount("reported");
    const gl = await table("General liability losses by policy year");
    expect(columns(gl)).toContain("Incurred");
    expect(columns(gl)).toContain("Paid");
    expect(columns(gl)).not.toContain("Developed and trended loss");
    expect(within(rowOf(gl, "2026")).getAllByRole("cell").map((c) => c.textContent)).toEqual([
      "$800,000",
      "1",
      "2",
      "$30,000",
      "$18,000",
      "$48,000",
      "Sep 30, 2026",
    ]);
    expect(within(rowOf(gl, "2024")).getAllByRole("cell")[5]).toHaveTextContent("$5,000");
    expect(screen.getByText(/as reported: undeveloped, untrended/)).toBeInTheDocument();
    expect(screen.getByText(/1 excluded claim is left out/)).toBeInTheDocument();
  });

  it("totals the five years' exposure as given, with the newest year's loss evaluation date", async () => {
    mount("reported");
    const ca = await table("Commercial auto losses by policy year");
    const total = within(rowOf(ca, "5 years")).getAllByRole("cell").map((c) => c.textContent);
    expect(total[0]).toBe("41");
    expect(total[6]).toBe("Nov 15, 2026");
  });

  it("says the exposure total is unknown, with the years known, unless every year's exposure is known", async () => {
    mount("reported");
    const gl = await table("General liability losses by policy year");
    const total = within(rowOf(gl, "5 years")).getAllByRole("cell").map((c) => c.textContent);
    expect(total[0]).toBe("unknown1 of 5 years known");
    expect(total[6]).toBe("Sep 30, 2026");
    const xs = await table("Excess losses by policy year");
    expect(within(rowOf(xs, "5 years")).getAllByRole("cell").map((c) => c.textContent)[0]).toBe("-");
  });

  it("says the total's loss evaluation date is unknown when the newest year has none", async () => {
    const auto = { ...developed.lines[1], cells: autoYears(null) };
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ ...developed, lines: [auto] }), { status: 200 })),
    );
    mount("reported");
    const ca = await table("Commercial auto losses by policy year");
    const total = within(rowOf(ca, "5 years")).getAllByRole("cell").map((c) => c.textContent);
    expect(total[0]).toBe("41");
    expect(total[6]).toBe("unknown");
  });
});

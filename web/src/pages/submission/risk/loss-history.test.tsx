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

describe("LossHistoryCard, a year of two loss runs", () => {
  // A change of carrier on April 1, 2026. The factor at 12 months is 1.5, and trend is 5% a year
  // from the middle of each loss run's period to January 1, 2027:
  // 120,000 x 1.5 x 1.0187 = 183,366 and 80,000 x 1.5 x 1.0439 = 125,268, together 308,634.
  const fromApril = year(2026, {
    count: 1,
    incurred: "120000.00",
    paid: "120000.00",
    period_start: "2026-04-01",
    valuation_date: "2026-12-01",
    age_months: 8,
    trend_years: "0.38",
    trend_factor: "1.0187",
    developed_trended: "183366.00",
  });
  const toApril = year(2026, {
    count: 1,
    incurred: "80000.00",
    paid: "80000.00",
    period_end: "2026-04-01",
    valuation_date: "2026-11-01",
    age_months: 10,
    trend_years: "0.88",
    trend_factor: "1.0439",
    developed_trended: "125268.00",
  });
  const HEADER = "incurred $200,000 as reported, from 2 loss runs";
  const FROM_APRIL =
    "Dec 1, 2026 (covers Apr 1, 2026 to Jan 1, 2027): incurred $120,000 · factor 1.5 at 12 months (8 months old) · trend ×1.0187 over 0.38 years";
  const TO_APRIL =
    "(covers Jan 1, 2026 to Apr 1, 2026): incurred $80,000 · factor 1.5 at 12 months (10 months old) · trend ×1.0439 over 0.88 years";

  /** Commercial auto, the second line, with `shared` as a year of several loss runs. The year's
   * age and trend are those of the run that covers most of it, and the line's totals hold the
   * year. `older` and `line` change the 2024 cell and the line, for a second shared year. */
  function serve(runs: DevelopedCell[], cell: Partial<DevelopedCell> = {}, shared = 2026, older: Partial<DevelopedCell> = {}, line: Partial<Developed["lines"][number]> = {}) {
    const figures = {
      count: 2,
      incurred: "200000.00",
      paid: "200000.00",
      valuation_date: "2026-12-01",
      age_months: 8,
      trend_years: "0.38",
      trend_factor: "1.0187",
      developed_trended: "308634.00",
      ...cell,
    };
    const cells = autoYears("2026-11-15").map((c) => {
      if (c.year === shared) return { ...c, ...figures, loss_runs: runs };
      return c.year === 2024 ? { ...c, ...older } : c;
    });
    const total = { count: figures.count, open: 0, paid: "200000.00", reserved: "0.00", incurred: figures.incurred, state: "known" };
    const lines = developed.lines.map((l) =>
      l.line === "commercial_auto" ? { ...l, cells, total, developed_total: figures.developed_trended, ...line } : l,
    );
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ ...developed, lines }), { status: 200 })),
    );
  }

  const autoTable = () => table("Commercial auto losses by policy year");
  const cellsOf = (t: HTMLElement, row: string) => within(rowOf(t, row)).getAllByRole("cell");
  const dateCell = (t: HTMLElement, row: string) => cellsOf(t, row)[6]!;
  /** The date cell's lines, each a line of its own in the cell's own ink and size. A line is
   * positioned so that the word only a screen reader hears, which is taken out of the flow,
   * stays inside the table's scroll box; loose, it widens a narrow page. */
  const dates = (t: HTMLElement, row: string) => {
    const cell = dateCell(t, row);
    const lines = [...cell.children];
    for (const line of lines) expect(line.className).toBe("relative block");
    return (lines.length ? lines : [cell]).map((line) => line.textContent);
  };
  const hover = (t: HTMLElement, row: string) => (cellsOf(t, row)[5]!.firstElementChild as HTMLElement).title.split("\n");
  const note = () => screen.getByText(/^Where more than one/);

  it("shows both dates, names each loss run in the hover and says so under the tables", async () => {
    serve([fromApril, toApril]);
    mount("developed");
    const ca = await autoTable();
    expect(dates(ca, "2026")).toEqual(["Dec 1, 2026", "and Nov 1, 2026"]);
    expect(within(dateCell(ca, "2026")).getByText("and")).toHaveClass("sr-only");
    expect(dates(ca, "2025")).toEqual(["Sep 30, 2025"]);
    expect(hover(ca, "2026")).toEqual([HEADER, FROM_APRIL, `Nov 1, 2026 ${TO_APRIL}`]);
    for (const row of ["2026", "5 years"]) expect(cellsOf(ca, row)[5]).toHaveTextContent(/^\$308,634$/);
    expect(hover(ca, "2025")).toEqual(["incurred $0 as reported · factor 1.5 at 12 months (12 months old) · trend ×1.0759 over 1.50 years"]);
    expect(cellsOf(ca, "5 years")[6]).toHaveTextContent(/^-$/);
    expect(note().textContent).toBe(
      "Where more than one loss run covers a year, each claim is developed and trended from its own loss run, and each loss evaluation date is shown.",
    );
    expect(note().previousElementSibling).toHaveTextContent(/^Developed and trended loss:/);
    expect(note().nextElementSibling).toHaveTextContent(/^A year no loss run covers/);
  });

  it("shows both dates as reported, in the five-year row too, with the shorter note", async () => {
    serve([fromApril, toApril]);
    mount("reported");
    const ca = await autoTable();
    for (const row of ["2026", "5 years"]) {
      expect(dates(ca, row)).toEqual(["Dec 1, 2026", "and Nov 1, 2026"]);
      expect(within(dateCell(ca, row)).getByText("and")).toHaveClass("sr-only");
      expect(cellsOf(ca, row)[5]).toHaveTextContent(/^\$200,000$/);
    }
    expect(note().textContent).toBe("Where more than one loss run covers a year, each loss evaluation date is shown.");
    expect(note().nextElementSibling).toHaveTextContent(/^A year no loss run covers/);
  });

  it("shows a date that two loss runs have once, and both in the hover", async () => {
    // 2024 is shared too, by two loss runs with no claim.
    const empty = [
      year(2024, { period_start: "2024-04-01", valuation_date: "2025-09-30", age_months: 17, trend_years: "2.38", trend_factor: "1.1231" }),
      year(2024, { period_end: "2024-04-01", valuation_date: "2025-01-01", trend_years: "2.88", trend_factor: "1.1509" }),
    ];
    serve([fromApril, { ...toApril, valuation_date: "2026-12-01" }], {}, 2026, { loss_runs: empty });
    mount("developed");
    const ca = await autoTable();
    expect(dates(ca, "2026")).toEqual(["Dec 1, 2026"]);
    expect(hover(ca, "2026")).toEqual([HEADER, FROM_APRIL, `Dec 1, 2026 ${TO_APRIL}`]);
    expect(dates(ca, "2024")).toEqual(["Sep 30, 2025", "and Jan 1, 2025"]);
    expect(hover(ca, "2024")[0]).toBe("incurred $0 as reported, from 2 loss runs");
  });

  it("shows each date once and every loss run in the hover, newest first, in every shared year", async () => {
    // 2026: the old carrier's loss run to August 1 covers most of it and is the older one; a
    // short policy and one from October 1 follow, both valued on December 1. 150,000, 40,000
    // and 10,000 come to 232,920, 61,002 and 15,096, together 309,018.
    const threeRuns = [
      year(2026, { count: 1, incurred: "10000.00", paid: "10000.00", developed_trended: "15096.00", period_start: "2026-10-01", valuation_date: "2026-12-01", age_months: 2, trend_years: "0.13", trend_factor: "1.0064" }),
      year(2026, { count: 1, incurred: "40000.00", paid: "40000.00", developed_trended: "61002.00", period_start: "2026-08-01", period_end: "2026-10-01", valuation_date: "2026-12-01", age_months: 4, trend_years: "0.34", trend_factor: "1.0167" }),
      year(2026, { count: 2, incurred: "150000.00", paid: "150000.00", developed_trended: "232920.00", period_end: "2026-08-01", valuation_date: "2026-11-01", age_months: 10, trend_years: "0.71", trend_factor: "1.0352" }),
    ];
    // 2024: the change of carrier on April 1. 100,000 x 3.1500 x 1.1827 = 372,550.50 up to it,
    // 60,000 x 1.9200 x 1.1488 = 132,341.76 from it, together 504,892.26.
    const fromApril2024 = { period_start: "2024-04-01", valuation_date: "2026-12-01", age_months: 32, development_factor: "1.9200", factor_months: 24, trend_rate: "0.06", trend_years: "2.38", trend_factor: "1.1488" };
    const older = {
      ...fromApril2024,
      count: 2,
      incurred: "160000.00",
      paid: "160000.00",
      developed_trended: "504892.26",
      loss_runs: [
        year(2024, { ...fromApril2024, count: 1, incurred: "60000.00", paid: "60000.00", developed_trended: "132341.76" }),
        year(2024, { count: 1, incurred: "100000.00", paid: "100000.00", developed_trended: "372550.50", period_end: "2024-04-01", valuation_date: "2025-01-01", development_factor: "3.1500", trend_rate: "0.06", trend_years: "2.88", trend_factor: "1.1827" }),
      ],
    };
    const main = { count: 4, period_end: "2026-08-01", valuation_date: "2026-11-01", age_months: 10, trend_years: "0.71", trend_factor: "1.0352" };
    const line = {
      total: { count: 6, open: 0, paid: "360000.00", reserved: "0.00", incurred: "360000.00", state: "known" as const },
      developed_total: "813910.26",
    };
    serve(threeRuns, { ...main, developed_trended: "309018.00" }, 2026, older, line);
    mount("developed");
    const ca = await autoTable();
    expect(dates(ca, "2026")).toEqual(["Dec 1, 2026", "and Nov 1, 2026"]);
    expect(hover(ca, "2026")).toEqual([
      "incurred $200,000 as reported, from 3 loss runs",
      "Dec 1, 2026 (covers Oct 1, 2026 to Jan 1, 2027): incurred $10,000 · factor 1.5 at 12 months (2 months old) · trend ×1.0064 over 0.13 years",
      "Dec 1, 2026 (covers Aug 1, 2026 to Oct 1, 2026): incurred $40,000 · factor 1.5 at 12 months (4 months old) · trend ×1.0167 over 0.34 years",
      "Nov 1, 2026 (covers Jan 1, 2026 to Aug 1, 2026): incurred $150,000 · factor 1.5 at 12 months (10 months old) · trend ×1.0352 over 0.71 years",
    ]);
    expect(dates(ca, "2024")).toEqual(["Dec 1, 2026", "and Jan 1, 2025"]);
    expect(hover(ca, "2024")).toEqual([
      "incurred $160,000 as reported, from 2 loss runs",
      "Dec 1, 2026 (covers Apr 1, 2024 to Jan 1, 2025): incurred $60,000 · factor 1.9200 at 24 months (32 months old) · trend ×1.1488 over 2.38 years",
      "Jan 1, 2025 (covers Jan 1, 2024 to Apr 1, 2024): incurred $100,000 · factor 3.1500 at 12 months (12 months old) · trend ×1.1827 over 2.88 years",
    ]);
    expect(cellsOf(ca, "2026")[5]).toHaveTextContent(/^\$309,018$/);
    expect(cellsOf(ca, "2024")[5]).toHaveTextContent(/^\$504,892$/);
    expect(cellsOf(ca, "5 years")[5]).toHaveTextContent(/^\$813,910$/);
  });

  it("shows a missing loss evaluation date as unknown, and the figure as unknown with the reason", async () => {
    serve([fromApril, { ...toApril, valuation_date: null, development_factor: null, developed_trended: null }], {
      developed_trended: null,
      missing: ["no valuation date"],
    });
    mount("developed");
    const ca = await autoTable();
    expect(dates(ca, "2026")).toEqual(["Dec 1, 2026", "and unknown"]);
    expect(within(dateCell(ca, "2026")).getByText("unknown")).toHaveClass("text-faint");
    expect(cellsOf(ca, "2026")[5]).toHaveTextContent("unknownno valuation date");
    expect(note()).toBeInTheDocument();
  });

  it("says so when only an older year is shared, and the five-year row keeps the newest date", async () => {
    serve([fromApril, toApril], {}, 2024);
    mount("reported");
    const ca = await autoTable();
    expect(dates(ca, "2024")).toEqual(["Dec 1, 2026", "and Nov 1, 2026"]);
    expect(dates(ca, "5 years")).toEqual(["Nov 15, 2026"]);
    expect(note()).toBeInTheDocument();
  });

  it.each(["developed", "reported"] as const)("says nothing of shared years where there is none (%s)", async (view) => {
    mount(view);
    const gl = await table("General liability losses by policy year");
    expect(screen.queryByText(/Where more than one/)).not.toBeInTheDocument();
    expect(dates(gl, "2026")).toEqual(["Sep 30, 2026"]);
    if (view === "developed") {
      expect(hover(gl, "2026")).toEqual([
        "incurred $48,000 as reported · factor 1.5 at 12 months (12 months old) · trend ×1.0759 over 1.50 years · $87,808 per 1M of sales",
      ]);
    } else {
      expect(dates(gl, "5 years")).toEqual(["Sep 30, 2026"]);
    }
  });
});

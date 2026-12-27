import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type ExposureRow, type PortfolioExposures } from "@/lib/api";
import { useUrlState } from "@/lib/url-state";

import { ExposuresView } from "./exposures";

/** A row of one breakdown, with that breakdown's own queue filter, as the API gives it. */
const rowOf =
  (by: "state" | "industry_type") =>
  (key: string, label: string, value: string | null, lacking: number, submissions: number): ExposureRow => ({
    key,
    label,
    segment: null,
    submissions,
    value,
    lacking,
    queue: { [by]: key },
    lacking_queue: { [by]: key, lacking: "total_insured_value" },
  });
const inState = rowOf("state");
const inIndustry = rowOf("industry_type");

type Total = Pick<PortfolioExposures, "submissions" | "value" | "lacking" | "not_applicable">;

function insured(total: Total, states: ExposureRow[], industries: ExposureRow[]): PortfolioExposures {
  return {
    measure: "total_insured_value",
    label: "Total insured value",
    money: true,
    lacking_queue: { lacking: "total_insured_value" },
    applies_to: "property",
    synthetic: 0,
    by_state: states,
    by_industry_type: industries,
    segments: [],
    ...total,
  };
}

let answer: PortfolioExposures;

beforeEach(() => {
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(answer), { status: 200 })),
  );
});

/** The page's address and its filter bar, both of which a count's link carries. */
const PAGE = "/portfolio/exposures?x=insured&insured_measure=total_insured_value";
const BAR = { broker_id: "b1", effective_from: "2026-01-01" };
const QUEUE = {
  path: "/queue",
  tab: "all",
  broker: "b1",
  effective_from: "2026-01-01",
  underwriter: "anyone",
  returnTo: PAGE,
};

/** Where a link leads: the address's path and each of its parameters. */
function leadsTo(link: HTMLElement) {
  const url = new URL(link.getAttribute("href")!, "http://localhost");
  return { path: url.pathname, ...Object.fromEntries(url.searchParams) };
}

function Page() {
  return <ExposuresView bar={BAR} url={useUrlState()} />;
}

async function show(found: PortfolioExposures) {
  answer = found;
  const rendered = render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[PAGE]}>
        <Page />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await screen.findByRole("region", { name: "By governing state" });
  return rendered;
}

const headline = () => screen.getByText(/^Total insured value:/);
const note = () => screen.getByText(/so the total is|Every submission it applies to/);

/** The table and the chart of the breakdown "By governing state" or "By industry type". */
function breakdown(by: string) {
  const section = within(screen.getByRole("region", { name: `By ${by}` }));
  const name = `Total insured value by ${by}`;
  return {
    table: within(section.getByRole("table", { name })),
    chart: within(section.getByRole("figure", { name })),
  };
}

const cells = (by: string, label: string) =>
  within(breakdown(by).table.getByRole("row", { name: new RegExp(`^${label} `) })).getAllByRole("cell");

/** The row's line in the chart, whether or not it is a link. */
const barRow = (by: string, label: string) => breakdown(by).chart.getByText(label).closest("li")!;

/**
 * A row of two submissions of which one lacks the amount: what is read, and that the chart
 * opens the row's submissions and "Lacking it" only the one without the amount.
 */
async function readsUnknown(by: string, label: string, filter: Record<string, string>) {
  const user = userEvent.setup();
  const row = cells(by, label);
  expect(row.map((cell) => cell.textContent)).toEqual([label, "unknown", "2", "1"]);
  expect(within(row[1]!).getByText("unknown")).toHaveClass("text-faint");
  const lacking = within(row[3]!).getByRole("link", { name: `1 lacking total insured value, ${label}: open in the work queue` });
  expect(leadsTo(lacking)).toEqual({ ...QUEUE, ...filter, lacking: "total_insured_value" });

  const bar = breakdown(by).chart.getByRole("link", {
    name: `${label}: unknown, 2 submissions · 1 lacking it. Open in the work queue`,
  });
  expect(bar).toHaveTextContent(new RegExp(`^${label}unknown$`));
  expect(bar.querySelector<HTMLElement>("[aria-hidden]")!.style.width).toBe("0%"); // no bar
  expect(leadsTo(bar)).toEqual({ ...QUEUE, ...filter });
  await user.hover(bar);
  expect(screen.getByRole("tooltip")).toHaveTextContent(`unknown ${label} · 2 submissions · 1 lacking it`);
  await user.unhover(bar);
}

/** A $0 row: it reads $0 and there is nothing to open in the chart. */
function readsZero(by: string, label: string) {
  expect(barRow(by, label)).toHaveTextContent(new RegExp(`^${label}\\$0$`));
  expect(within(barRow(by, label)).queryByRole("link")).toBeNull();
}

describe("The insured's figures with no known amount", () => {
  it("says unknown for a group with no known amount and keeps 0", async () => {
    // One Georgia submission did not ask for property. Of two in Vermont one did, and lacks the value.
    const first = await show(
      insured(
        { submissions: 3, value: null, lacking: 1, not_applicable: 2 },
        [inState("GA", "GA", "0", 0, 1), inState("VT", "VT", null, 1, 2)],
        [inIndustry("construction", "Construction", "0", 0, 1), inIndustry("retail", "Retail", null, 1, 2)],
      ),
    );

    expect(headline()).toHaveTextContent(/^Total insured value: unknown\s*across 3 submissions$/);
    expect(within(headline()).getByText("unknown")).toHaveClass("text-faint");
    expect(note()).toHaveTextContent(
      "1 of 1 submission it applies to lacks it, so the total is unknown. " +
        "2 more do not request property, so it does not apply to them.",
    );
    expect(cells("governing state", "GA").map((cell) => cell.textContent)).toEqual(["GA", "$0", "1", "none"]);
    readsZero("governing state", "GA");
    await readsUnknown("governing state", "VT", { state: "VT" });
    await readsUnknown("industry type", "Retail", { industry_type: "retail" });
    first.unmount();

    // Some of the amounts are known: the total and its note stay.
    const some = await show(
      insured(
        { submissions: 3, value: "2000000", lacking: 1, not_applicable: 0 },
        [inState("OH", "OH", "2000000", 1, 3)],
        [inIndustry("retail", "Retail", "2000000", 1, 3)],
      ),
    );
    expect(headline()).toHaveTextContent(/^Total insured value: \$2M\s*across 3 submissions$/);
    expect(note()).toHaveTextContent("1 of 3 submissions it applies to lacks it, so the total is short of the whole.");
    some.unmount();

    // A known amount of 0 beside a missing one is still a 0, and its row is as any other $0 row.
    const zero = await show(
      insured(
        { submissions: 2, value: "0", lacking: 1, not_applicable: 0 },
        [inState("OH", "OH", "0", 1, 2)],
        [inIndustry("retail", "Retail", "0", 1, 2)],
      ),
    );
    expect(headline()).toHaveTextContent(/^Total insured value: \$0\s*across 2 submissions$/);
    expect(note()).toHaveTextContent("1 of 2 submissions it applies to lacks it, so the total is short of the whole.");
    readsZero("governing state", "OH");
    zero.unmount();

    // It applies to nobody: nothing is missing, so it is still $0.
    await show(
      insured(
        { submissions: 1, value: "0", lacking: 0, not_applicable: 1 },
        [inState("GA", "GA", "0", 0, 1)],
        [inIndustry("construction", "Construction", "0", 0, 1)],
      ),
    );
    expect(headline()).toHaveTextContent(/^Total insured value: \$0\s*across 1 submission$/);
    expect(note()).toHaveTextContent("Every submission it applies to has a value.");
  });
});

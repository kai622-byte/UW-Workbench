import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type ExposureRow, type PortfolioExposures } from "@/lib/api";
import { useUrlState } from "@/lib/url-state";

import { ExposuresView } from "./exposures";

const row = (key: string, value: string | null, lacking: number): ExposureRow => ({
  key,
  label: key,
  segment: null,
  submissions: 1,
  value,
  lacking,
  queue: { and_state: key },
  lacking_queue: { and_state: key, lacking: "total_insured_value" },
});

function insured(total: Partial<PortfolioExposures>, rows: ExposureRow[]): PortfolioExposures {
  return {
    measure: "total_insured_value",
    label: "Total insured value",
    money: true,
    submissions: 2,
    value: null,
    lacking: 1,
    lacking_queue: { lacking: "total_insured_value" },
    not_applicable: 1,
    applies_to: "property",
    synthetic: 0,
    by_state: rows,
    by_industry_type: rows,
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

function Page() {
  return <ExposuresView bar={{}} url={useUrlState()} />;
}

async function show(found: PortfolioExposures) {
  answer = found;
  const rendered = render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/portfolio/exposures?x=insured&insured_measure=total_insured_value"]}>
        <Page />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await screen.findByRole("region", { name: "By governing state" });
  return rendered;
}

const headline = () => screen.getByText(/^Total insured value:/);
const note = () => screen.getByText(/so the total is|Every submission it applies to/);

describe("The insured's figures with no known amount", () => {
  it("says unknown for a group with no known amount and keeps 0", async () => {
    const user = userEvent.setup();
    // Nobody in Georgia asked for property; the one Vermont submission that did lacks the value.
    const first = await show(insured({}, [row("GA", "0", 0), row("VT", null, 1)]));

    expect(headline()).toHaveTextContent(/^Total insured value: unknown\s*across 2 submissions$/);
    expect(within(headline()).getByText("unknown")).toHaveClass("text-faint");
    expect(note()).toHaveTextContent(
      "1 of 1 submission it applies to lacks it, so the total is unknown. " +
        "1 more do not request property, so it does not apply to them.",
    );

    const state = within(screen.getByRole("region", { name: "By governing state" }));
    const table = within(state.getByRole("table", { name: "Total insured value by governing state" }));
    const cells = (name: string) => within(table.getByRole("row", { name: new RegExp(`^${name} `) })).getAllByRole("cell");
    expect(cells("GA").map((cell) => cell.textContent)).toEqual(["GA", "$0", "1", "none"]);
    expect(cells("VT").map((cell) => cell.textContent)).toEqual(["VT", "unknown", "1", "1"]);
    expect(within(cells("VT")[1]!).getByText("unknown")).toHaveClass("text-faint");
    expect(within(cells("VT")[3]!).getByRole("link", { name: "1 lacking total insured value, VT: open in the work queue" }))
      .toBeInTheDocument(); // prettier-ignore

    const chart = within(state.getByRole("figure", { name: "Total insured value by governing state" }));
    const vermont = chart.getByRole("link", { name: "VT: unknown, 1 submission · 1 lacking it. Open in the work queue" });
    expect(within(vermont).getByText("unknown")).toBeInTheDocument();
    expect(vermont.querySelector<HTMLElement>("[aria-hidden]")!.style.width).toBe("0%"); // no bar
    expect(chart.getByText("$0")).toBeInTheDocument();
    expect(chart.queryByRole("link", { name: /^GA:/ })).toBeNull(); // nothing to open, as before
    await user.hover(vermont);
    expect(screen.getByRole("tooltip")).toHaveTextContent("unknown VT · 1 submission · 1 lacking it");
    first.unmount();

    // Some of the amounts are known: the total and its note stay.
    const some = await show(
      insured({ submissions: 3, value: "2000000", lacking: 1, not_applicable: 0 }, [row("OH", "2000000", 1)]),
    );
    expect(headline()).toHaveTextContent(/^Total insured value: \$2M\s*across 3 submissions$/);
    expect(note()).toHaveTextContent("1 of 3 submissions it applies to lacks it, so the total is short of the whole.");
    some.unmount();

    // A known amount of 0 beside a missing one is still a 0, and its row is as any other $0 row.
    const zero = await show(insured({ value: "0", lacking: 1, not_applicable: 0 }, [row("OH", "0", 1)]));
    expect(headline()).toHaveTextContent(/^Total insured value: \$0\s*across 2 submissions$/);
    expect(note()).toHaveTextContent("1 of 2 submissions it applies to lacks it, so the total is short of the whole.");
    expect(screen.queryByRole("link", { name: /^OH:/ })).toBeNull();
    zero.unmount();

    // It applies to nobody: nothing is missing, so it is still $0.
    await show(insured({ submissions: 1, value: "0", lacking: 0, not_applicable: 1 }, [row("GA", "0", 0)]));
    expect(headline()).toHaveTextContent(/^Total insured value: \$0\s*across 1 submission$/);
    expect(note()).toHaveTextContent("Every submission it applies to has a value.");
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type AmountSum, type KeyFigure, type KeyFigures, type SubmissionDetail } from "@/lib/api";

import { KEY_FIGURES_CARD } from "./key-figures";

const submission = {
  id: "s1",
  stage: "in_review",
  lines: ["general_liability", "commercial_auto"],
  exposures: [{ id: "e1" }],
  exposure_periods: [],
  vehicle_groups: [],
  underlying_policies: [],
  losses: [],
  loss_periods: [{ id: "p1" }],
  allowed_actions: [],
} as unknown as SubmissionDetail;

const one = (value: string | null): AmountSum =>
  value === null ? { value: null, known: null, unknown: 1, rows: 1 } : { value, known: value, unknown: 0, rows: 1 };

function figure(key: string, label: string, amounts: AmountSum[], more: Partial<KeyFigure> = {}): KeyFigure {
  return {
    key,
    label,
    unit: "money",
    amounts,
    note: null,
    topic: "coverages",
    unconfirmed: false,
    out_of_line: null,
    ...more,
  };
}

const answer: KeyFigures = {
  as_of: "2026-11-23",
  unknown: 3,
  losses_basis: "losses as reported: undeveloped, untrended",
  submission: [
    figure("days_to_effective", "to the effective date", [one("41")], { unit: "days" }),
    figure("years_in_business", "in business", [one(null)], { unit: "years", topic: "named_insureds" }),
    figure("annual_revenue", "annual revenue, the insured's own", [one("4600000")], { topic: "named_insureds", unconfirmed: true }),
  ],
  lines: [
    {
      line: "general_liability",
      label: "General liability",
      asked_for: [figure("general_liability.asked_for", "each occurrence / aggregate", [one("1000000"), one("2000000")])],
      exposure: [
        figure(
          "general_liability.payroll",
          "payroll",
          [{ value: null, known: "1200000", unknown: 1, rows: 3 }],
          { topic: "liability_classes" },
        ),
      ],
      losses: figure("general_liability.losses", "losses, 5 policy years", [one("60000")], {
        topic: "loss_runs",
        note: "3 claims, 1 open",
      }),
    },
    {
      line: "commercial_auto",
      label: "Commercial auto",
      asked_for: [figure("commercial_auto.asked_for", "liability limit", [one(null)])],
      exposure: [
        figure("commercial_auto.vehicles.power_units", "power units", [one("23")], {
          unit: "count",
          topic: "liability_classes",
          out_of_line: {
            kind: "playbook",
            tier: "flag",
            word: "Red flag",
            rule_id: "r1",
            rule_name: "Fleets",
            passage_id: "pb7",
            words: "On commercial auto, when power units is greater than 20: Red flag.",
          },
        }),
      ],
      losses: figure("commercial_auto.losses", "losses, 5 policy years", [one(null)], {
        topic: "loss_runs",
        note: "2 years with no loss run",
      }),
    },
  ],
};

beforeEach(() => {
  session.set("test-token");
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(answer), { status: 200 })));
});

function renderCard(client = new QueryClient({ defaultOptions: { queries: { retry: false } } }), shown = submission) {
  const Card = KEY_FIGURES_CARD.card;
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <Card submission={shown} can={() => false} onChanged={vi.fn()} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const cell = (key: string) => document.querySelector(`[data-figure="${key}"]`) as HTMLElement;

describe("the key figures card", () => {
  it("draws the submission's three, then each line, every figure stacked over its label", async () => {
    renderCard();
    expect(await screen.findByText("41 days")).toBeInTheDocument();
    expect(cell("days_to_effective")).toHaveTextContent("41 daysto the effective date");
    expect(cell("annual_revenue")).toHaveTextContent("$4.6M");
    expect(cell("general_liability.asked_for")).toHaveTextContent("$1M / $2M");
    // The losses' column names them; the cell says the counts.
    expect(cell("general_liability.losses")).toHaveTextContent("$60,0003 claims, 1 open");
    const table = screen.getByRole("table", { name: "Key figures by line" });
    expect(within(table).getByRole("rowgroup", { name: "Commercial auto" })).toBeInTheDocument();
    // Each figure opens the topic it lives in.
    expect(within(cell("general_liability.losses")).getByRole("link")).toHaveAttribute(
      "href",
      "/submissions/s1?topic=loss_runs",
    );
    // The losses are said as reported.
    expect(screen.getByText(/losses as reported: undeveloped, untrended/)).toBeInTheDocument();
  });

  it("keeps losses visible when the reader unfolds and collapses complete limits and exposures", async () => {
    const gl = answer.lines[0]!;
    const clean = { ...answer, lines: [{ ...gl, exposure: [figure("payroll", "payroll", [one("200000")])] }] };
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify(clean)));
    renderCard();
    const toggle = await screen.findByRole("button", { name: "Show limits and exposures" });
    expect(screen.queryByText("payroll")).not.toBeInTheDocument();
    expect(cell("general_liability.losses")).toBeVisible();
    await userEvent.click(toggle);
    expect(screen.getByText("payroll")).toBeVisible();
    await userEvent.click(toggle);
    expect(screen.queryByText("payroll")).not.toBeInTheDocument();
    expect(cell("general_liability.losses")).toBeVisible();
  });

  it("says unknown in place, never blank or zero, and counts it in the head", async () => {
    renderCard();
    expect(await screen.findByText(/3 unknown ·/)).toBeInTheDocument();
    expect(cell("years_in_business")).toHaveTextContent("unknownin business");
    expect(cell("commercial_auto.asked_for")).toHaveTextContent("unknownliability limit");
    expect(cell("commercial_auto.losses")).toHaveTextContent("unknown2 years with no loss run");
    // A total with a row missing is "at least", with how many are unknown.
    expect(cell("general_liability.payroll")).toHaveTextContent("at least $1.2Mpayroll, 1 unknown");
  });

  it("draws a figure a fired rule read as the out-of-line number with the tier's word, opening the rule", async () => {
    renderCard();
    await screen.findByText("41 days");
    const hot = cell("commercial_auto.vehicles.power_units");
    expect(hot.querySelector("[data-hot]")).toHaveTextContent("23");
    const rule = within(hot).getByRole("link", { name: /Red flag: Fleets/ });
    // A red flag opens its playbook passage, with the waiting mark.
    expect(rule).toHaveAttribute("href", "/submissions/s1?topic=triage#playbook-pb7");
    expect(rule).toHaveTextContent("Red flag");
    expect(rule.querySelector('[data-mark="waiting"]')).not.toBeNull();
    // Only there: nothing else on the card carries a signal.
    expect(document.querySelectorAll("[data-hot]")).toHaveLength(1);
  });

  it("marks a figure resting on a value no person has confirmed", async () => {
    renderCard();
    await screen.findByText("41 days");
    expect(cell("annual_revenue").querySelector('[data-mark="ai"]')).not.toBeNull();
    expect(cell("days_to_effective").querySelector('[data-mark="ai"]')).toBeNull();
    // An unknown figure carries no mark: nothing is given to confirm.
    expect(cell("years_in_business").querySelector('[data-mark="ai"]')).toBeNull();
  });
});

describe("the card's own reading", () => {
  it("draws an unknown figure a rule read as unknown, in the faint ink, with the rule beside it", async () => {
    const hot = answer.lines[1]!.exposure[0]!;
    const saved = hot.amounts;
    hot.amounts = [one(null)];
    renderCard();
    await screen.findByText("41 days");
    const figure = cell("commercial_auto.vehicles.power_units");
    expect(figure.querySelector("[data-hot]")).toBeNull();
    expect(within(figure).getByText("unknown")).toHaveClass("text-faint");
    expect(within(figure).getByRole("link", { name: /Red flag: Fleets/ })).toBeInTheDocument();
    hot.amounts = saved;
  });

  it("is read again when an answer it is read from is read again after a change", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderCard(client);
    await screen.findByText("41 days");
    const calls = () => vi.mocked(fetch).mock.calls.filter(([u]) => String(u).endsWith("/key-figures")).length;
    const before = calls();
    // The file's own answer, read for the first time: not a change.
    await act(async () => {
      client.setQueryData(["submission", "s1"], { id: "s1" });
    });
    await act(async () => {
      vi.advanceTimersByTime(300);
    });
    expect(calls()).toBe(before);
    // Read again (a value confirmed, a row removed): the card follows, once.
    await act(async () => {
      client.setQueryData(["submission", "s1"], { id: "s1", version: 2 });
      client.setQueryData(["triage", "s1"], { score: null });
      client.setQueryData(["triage", "s1"], { score: 1 });
    });
    await act(async () => {
      vi.advanceTimersByTime(300);
    });
    await vi.waitFor(() => expect(calls()).toBe(before + 1));
    vi.useRealTimers();
  });
});

describe("the rule beside an out-of-line figure", () => {
  const appetite = (on_submission: boolean, word: string) => ({
    kind: "appetite" as const,
    tier: "decline" as const,
    word,
    on_submission,
    rule_id: "r2",
    rule_name: "Hauling",
    passage_id: "p2",
    words: "On commercial auto, when the radius is more than 500 miles: Undesirable.",
  });

  function withRule(out: ReturnType<typeof appetite>) {
    const hot = answer.lines[1]!.exposure[0]!;
    const saved = hot.out_of_line;
    hot.out_of_line = out;
    renderCard();
    return () => {
      hot.out_of_line = saved;
    };
  }

  it("draws an Undesirable appetite rule in the tier's colour, opening the rule", async () => {
    const restore = withRule(appetite(false, "Undesirable"));
    await screen.findByText("41 days");
    const rule = within(cell("commercial_auto.vehicles.power_units")).getByRole("link", { name: /Undesirable: Hauling/ });
    expect(rule).toHaveAttribute("href", "/submissions/s1?topic=triage#rule-r2");
    expect(within(rule).getByText("Undesirable")).toHaveAttribute("data-tier", "undesirable");
    expect(within(rule).getByText("Undesirable")).toHaveClass("text-tier-undesirable");
    expect(rule.querySelector("[data-mark]")).toBeNull();
    restore();
  });

  it("holds a decline on the submission itself: Decline suggested", async () => {
    const restore = withRule(appetite(true, "Decline suggested"));
    await screen.findByText("41 days");
    const rule = within(cell("commercial_auto.vehicles.power_units")).getByRole("link", { name: /Decline suggested: Hauling/ });
    expect(rule.querySelector('[data-mark="held"]')).not.toBeNull();
    expect(rule.querySelector("[data-tier]")).toBeNull();
    restore();
  });
});

describe("where a figure leads", () => {
  it("opens no topic that has nothing for the file (greyed, not on the page)", async () => {
    // Past review, with no loss run or claim and no row: those topics are greyed.
    renderCard(undefined, { ...submission, stage: "bound", losses: [], loss_periods: [], exposures: [] } as SubmissionDetail);
    await screen.findByText("41 days");
    expect(within(cell("general_liability.losses")).queryByRole("link")).toBeNull();
    expect(within(cell("general_liability.payroll")).queryByRole("link")).toBeNull();
    // Coverages and Named insureds are always there.
    expect(within(cell("general_liability.asked_for")).getByRole("link")).toHaveAttribute(
      "href",
      "/submissions/s1?topic=coverages",
    );
    expect(within(cell("annual_revenue")).getByRole("link")).toHaveAttribute("href", "/submissions/s1?topic=named_insureds");
  });

  it("opens Exposure by line, a part of Casualty exposures, by the key it had as a topic", async () => {
    renderCard();
    await screen.findByText("41 days");
    expect(within(cell("general_liability.payroll")).getByRole("link")).toHaveAttribute(
      "href",
      "/submissions/s1?topic=liability_classes",
    );
  });

  it("opens a part of Property exposures as it opens a topic, only where the part has something", async () => {
    const insuredValue = figure("property.insured_value", "insured value", [one("2500000")], { topic: "insured_values" });
    const withProperty = { ...answer, lines: [{ ...answer.lines[0]!, exposure: [insuredValue] }] };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(withProperty), { status: 200 })));
    renderCard(undefined, { ...submission, lines: ["property"] } as SubmissionDetail);
    await screen.findByText("41 days");
    await userEvent.setup().click(screen.getByRole("button", { name: "Show limits and exposures" }));
    expect(within(cell("property.insured_value")).getByRole("link")).toHaveAttribute(
      "href",
      "/submissions/s1?topic=insured_values",
    );
  });

  it("leaves a figure plain where its part has nothing for the file", async () => {
    const insuredValue = figure("property.insured_value", "insured value", [one("2500000")], { topic: "insured_values" });
    const withProperty = { ...answer, lines: [{ ...answer.lines[0]!, exposure: [insuredValue] }] };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(withProperty), { status: 200 })));
    renderCard();
    await screen.findByText("41 days");
    await userEvent.setup().click(screen.getByRole("button", { name: "Show limits and exposures" }));
    expect(within(cell("property.insured_value")).queryByRole("link")).toBeNull();
  });
});

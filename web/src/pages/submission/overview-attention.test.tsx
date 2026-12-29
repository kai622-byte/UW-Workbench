import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { api, type Findings, type SubmissionDetail } from "@/lib/api";

import { OverviewAttention } from "./overview-attention";

const example: Findings = {
  triaged: true, state: "scored", appetite_version: 1,
  rules: [], comments: [], notes: [], unevaluated: [],
  missing: [
    { kind: "proposed_value", field: "sic", line: null, label: "SIC code is unconfirmed" },
    { kind: "loss_run_year", field: null, line: "excess", label: "Excess loss run for 2024" },
  ],
  documents: [{ kind: "document", field: null, line: null, label: "List of named insureds" }],
  proposed_total: 196, needs_attention: 7,
};

function Address() {
  return <p>{useLocation().search}</p>;
}

function show({ canCopy = true, answers = example, failed = false } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  if (failed) vi.spyOn(api, "findings").mockRejectedValueOnce(new Error("Please try again."));
  else client.setQueryData(["findings", "s1"], answers);
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/submissions/s1?loss_runs.page=2"]}>
        <OverviewAttention
          submission={{ id: "s1", stage: "triaged" } as SubmissionDetail}
          can={(action) => action === "copy_draft" && canCopy}
          onChanged={vi.fn()}
        />
        <Address />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Review items on the overview", () => {
  it("separates unconfirmed checks from missing information and opens the existing requests", async () => {
    show();
    expect(screen.getByText("7 items to review")).toBeVisible();
    expect(screen.getByText("Check in the file (1)")).toBeVisible();
    expect(screen.getByText("SIC code is unconfirmed")).toBeVisible();
    expect(screen.getAllByRole("link").map((link) => link.textContent)).toEqual(["Review broker requests"]);
    expect(screen.getByText("Missing information (2)")).toBeVisible();
    expect(screen.getByText("List of named insureds")).not.toBeVisible();
    await userEvent.click(screen.getByText("Show 1 more"));
    expect(screen.getByText("List of named insureds")).toBeVisible();
    await userEvent.click(screen.getByText("Review broker requests"));
    expect(screen.getByText("?loss_runs.page=2&topic=drafts")).toBeVisible();
  });

  it("has no link that repeats the menu, and none at all without a broker action", () => {
    show({ canCopy: false });
    expect(screen.getByText("7 items to review")).toBeVisible();
    expect(screen.queryAllByRole("link")).toEqual([]);
    expect(screen.queryAllByRole("button")).toEqual([]);
  });

  it("does not turn the total unconfirmed value count into a review alert", () => {
    show({ answers: { ...example, missing: [], documents: [], needs_attention: 0 } });
    expect(screen.queryByText(/to review/)).toBeNull();
  });

  it("reports when the review items could not be checked, and reads them again on demand", async () => {
    show({ failed: true });
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load findings. The workbench did not answer. Try again");
    vi.spyOn(api, "findings").mockResolvedValueOnce(example);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("7 items to review")).toBeVisible();
  });
});

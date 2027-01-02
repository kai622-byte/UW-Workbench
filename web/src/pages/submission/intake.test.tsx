import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";

import type { DocumentInfo, SubmissionDetail } from "@/lib/api";
import { DocumentsPanel } from "@/pages/submission/intake";

const paper = (id: string, filename: string, received: string | null) =>
  ({ id, filename, received, type: "application", latest_run: null }) as Partial<DocumentInfo>;

it("says when a paper came only beside a name that two papers share", async () => {
  const papers = [
    paper("d1", "application.pdf", "received Dec 12, 2026"),
    paper("d2", "application.pdf", "received Dec 14, 2026"),
    paper("d3", "loss_runs.xlsx", null),
  ];
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(papers), { status: 200 })));
  const file = { id: "s1", document_count: 3, attention: [], fact_counts: { proposed: 0, confirmed: 0, overridden: 0 } };
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <DocumentsPanel submission={file as unknown as SubmissionDetail} can={() => true} onChanged={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const rows = within(await screen.findByRole("list")).getAllByRole("listitem");
  expect(rows.map((row) => row.textContent)).toEqual([
    "Applicationapplication.pdf (received Dec 12, 2026)not read",
    "Applicationapplication.pdf (received Dec 14, 2026)not read",
    "Applicationloss_runs.xlsxnot read",
  ]);
});

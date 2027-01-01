import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { api, type SubmissionDetail } from "@/lib/api";

import { GradesPanel } from "./grades";

it("asks for the lists of files again once the public sources have answered", async () => {
  const grades = { working: true, cards: [], by_premises: [], rules: [], notes: [], synthetic: false, public: true, fetches: 0, fetched_at: null };
  const answer = vi.spyOn(api, "grades").mockResolvedValue(grades as never);
  const client = new QueryClient();
  const again = vi.spyOn(client, "invalidateQueries");
  render(
    <QueryClientProvider client={client}>
      <GradesPanel submission={{ id: "s1" } as SubmissionDetail} can={() => false} onChanged={vi.fn()} />
    </QueryClientProvider>,
  );
  await screen.findByText("Asking the public sources");
  expect(again).not.toHaveBeenCalled();
  answer.mockResolvedValue({ ...grades, working: false } as never);
  await act(() => client.refetchQueries());
  await waitFor(() => expect(again).toHaveBeenCalledWith({ queryKey: ["submissions"] }));
});

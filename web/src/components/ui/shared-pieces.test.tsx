import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { FeedbackControl } from "@/components/ui/feedback";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import { session } from "@/lib/api";

let sent: { method: string; body: unknown }[];

beforeEach(() => {
  sent = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const body = init?.body ? JSON.parse(String(init.body)) : null;
      sent.push({ method: init?.method ?? "GET", body });
      return new Response(
        JSON.stringify({ id: "f1", ...body, submission_id: "s1", user: null, updated_at: "" }),
        { status: 200 },
      );
    }),
  );
});

function wrap(children: ReactNode) {
  const client = new QueryClient();
  return render(<QueryClientProvider client={client}>{children}</QueryClientProvider>);
}

describe("FeedbackControl", () => {
  it("sends a thumbs up, then a comment with it", async () => {
    const user = userEvent.setup();
    wrap(<FeedbackControl subjectType="score" subjectId="sc1" />);
    await user.click(screen.getByRole("button", { name: "Thumbs up" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({
      method: "PUT",
      body: { subject_type: "score", subject_id: "sc1", verdict: "up" },
    });
    await user.type(screen.getByLabelText("What was right or wrong (optional)"), "fair");
    await user.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]!.body).toMatchObject({ verdict: "up", comment: "fair" });
    expect(await screen.findByText("Thank you")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Thumbs up" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
});

describe("WrittenByAI", () => {
  it("labels the text with the words, the model and when", () => {
    render(
      <WrittenByAI model="claude-opus-5-5" writtenAt="2026-11-16T09:14:00Z">
        <p>A summary.</p>
      </WrittenByAI>,
    );
    const region = screen.getByRole("region", { name: "Written by AI" });
    expect(region).toHaveTextContent("Written by AI · claude-opus-5-5");
    expect(region).toHaveTextContent("A summary.");
  });
});

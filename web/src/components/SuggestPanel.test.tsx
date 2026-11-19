import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SuggestPanel } from "@/components/SuggestPanel";
import { session, type Suggestion } from "@/lib/api";

let restated: Pick<Suggestion, "restated" | "subject" | "model">;
let posted: { path: string; body: unknown }[];

function suggestion(said: string, status: Suggestion["status"] = "drafted"): Suggestion {
  return {
    id: "g1",
    user: { id: "u1", name: "Priya Raman", title: null },
    screen: "/queue",
    said,
    prompt_version: restated.model ? "suggestion.restate/1" : null,
    status,
    created_at: "2026-11-19T10:00:00Z",
    kept_at: status === "kept" ? "2026-11-19T10:01:00Z" : null,
    ...restated,
  };
}

beforeEach(() => {
  posted = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
      if (init?.method === "POST") posted.push({ path, body });
      if (path === "/api/suggestions") {
        return new Response(JSON.stringify(suggestion(String(body?.said))), { status: 201 });
      }
      if (path === "/api/suggestions/g1/keep") {
        return new Response(
          JSON.stringify({ ...suggestion("x", "kept"), restated: body?.restated, subject: body?.subject }),
        );
      }
      if (path === "/api/suggestions/g1/withdraw") {
        return new Response(JSON.stringify(suggestion("x", "withdrawn")));
      }
      return new Response(JSON.stringify([]));
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/queue"]}>
        <SuggestPanel onClose={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("the Suggest panel", () => {
  it("shows the model's restating as written by AI, editable, and keeps the edited wording", async () => {
    restated = {
      restated: "Show the likelihood to bind in the work queue.",
      subject: "layout",
      model: "claude-test",
    };
    const user = userEvent.setup();
    renderPanel();
    await user.type(screen.getByLabelText("Your suggestion"), "put bind chance on the queue pls");
    await user.click(screen.getByRole("button", { name: "Send" }));
    const written = await screen.findByRole("region", { name: "Written by AI" });
    const wording = within(written).getByLabelText("Wording to keep");
    expect(wording).toHaveValue("Show the likelihood to bind in the work queue.");
    expect(screen.getByLabelText("Subject")).toHaveValue("layout");
    expect(posted[0]).toEqual({
      path: "/api/suggestions",
      body: { said: "put bind chance on the queue pls", screen: "/queue" },
    });

    await user.clear(wording);
    await user.type(wording, "Show the likelihood to bind as a queue column.");
    await user.click(screen.getByRole("button", { name: "Keep" }));
    expect(await screen.findByText("Kept. Thank you.")).toBeInTheDocument();
    expect(posted[1]).toEqual({
      path: "/api/suggestions/g1/keep",
      body: { restated: "Show the likelihood to bind as a queue column.", subject: "layout" },
    });
  });

  it("says plainly when no model restated it, and does not label the person's words as AI", async () => {
    restated = { restated: "the queue is slow", subject: "other", model: null };
    const user = userEvent.setup();
    renderPanel();
    await user.type(screen.getByLabelText("Your suggestion"), "the queue is slow");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(
      await screen.findByText("No model was available to restate it, so your words are kept as written."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Written by AI" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Wording to keep")).toHaveValue("the queue is slow");

    await user.click(screen.getByRole("button", { name: "Withdraw" }));
    expect(await screen.findByText("Withdrawn.")).toBeInTheDocument();
    expect(posted[1]?.path).toBe("/api/suggestions/g1/withdraw");
  });
});

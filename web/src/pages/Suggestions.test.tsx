import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { rowTint } from "@/components/ui/marks";
import { session, type Suggestion } from "@/lib/api";
import { SuggestionsPage } from "@/pages/Suggestions";

let kept: Suggestion[];
let asked: string[];

function suggestion(overrides: Partial<Suggestion>): Suggestion {
  return {
    id: "g1",
    user: { id: "u1", name: "Priya Raman", title: null },
    screen: "/queue",
    said: "Show the broker's office on the file",
    restated: "Show the broker's office on the file",
    model: null,
    status: "kept",
    created_at: "2026-12-09T10:00:00Z",
    kept_at: "2026-12-09T10:00:00Z",
    email: { state: "sent", reason: null },
    ...overrides,
  };
}

beforeEach(() => {
  kept = [];
  asked = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      asked.push(`${url.pathname}${url.search}`);
      return new Response(JSON.stringify(url.pathname === "/api/suggestions" ? kept : []));
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderList(address = "/suggestions") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[address]}>
        <SuggestionsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

async function rowWith(text: string): Promise<HTMLElement> {
  const cell = await screen.findByText(text);
  return cell.closest("tr")!;
}

describe("the readers' list of suggestions", () => {
  it("says what happened to each email, in plain words unless it failed", async () => {
    kept = [
      suggestion({ id: "a1", said: "Emailed one" }),
      suggestion({ id: "a2", said: "Unsent one", email: { state: "not_set_up", reason: null } }),
      suggestion({ id: "a3", said: "Older one", email: { state: "none", reason: null } }),
    ];
    renderList();
    const emailed = await rowWith("Emailed one");
    expect(emailed).toHaveTextContent("Emailed");
    const unsent = await rowWith("Unsent one");
    expect(unsent).toHaveTextContent("Not emailed: no mail set up");
    const older = await rowWith("Older one");
    expect(older).toHaveTextContent("No email on record");
    expect(older).not.toHaveTextContent("not sent");
    for (const row of [emailed, unsent, older]) {
      expect(row.querySelector("[data-mark]")).toBeNull();
      expect(row.className).not.toContain(rowTint("failed"));
    }
  });

  it("marks a row whose email failed, with its reason and the failed tint", async () => {
    kept = [
      suggestion({ id: "a1", said: "Failed one", email: { state: "failed", reason: "the mail server refused the sign-in" } }),
    ];
    renderList();
    const row = await rowWith("Failed one");
    expect(row).toHaveTextContent("Not emailed: the mail server refused the sign-in");
    expect(row.querySelector('[data-mark="failed"]')).not.toBeNull();
    expect(row.className).toContain(rowTint("failed"));
  });

  it("keeps a model's earlier wording as written by AI, with the person's own words beside it", async () => {
    kept = [
      suggestion({
        id: "a1",
        said: "why cant I see the office",
        restated: "Show the broker's office in the file's header.",
        model: "claude-test",
        email: { state: "none", reason: null },
      }),
      suggestion({ id: "a2", said: "The queue is slow" }),
    ];
    renderList();
    const restated = await rowWith("Show the broker's office in the file's header.");
    const written = within(restated).getByRole("region", { name: "Written by AI" });
    expect(written).toHaveTextContent("Show the broker's office in the file's header.");
    expect(written).not.toHaveTextContent("why cant I see the office");
    expect(restated).toHaveTextContent("In their words: why cant I see the office");
    expect(restated).toHaveTextContent("No email on record");

    const plain = await rowWith("The queue is slow");
    expect(within(plain).queryByRole("region", { name: "Written by AI" })).toBeNull();
    expect(plain).not.toHaveTextContent("In their words");
    expect(
      screen.getByText(
        "What people suggested about the workbench, as they wrote it, and whether it was emailed. A suggestion a model restated before 9 December 2026 keeps that wording, marked as written by AI. Nothing changes by itself.",
      ),
    ).toBeInTheDocument();
  });

  it("has no subject column or filter, and an address that names a subject lists every row", async () => {
    kept = [suggestion({ id: "a1", said: "Emailed one" }), suggestion({ id: "a2", said: "Another one" })];
    renderList("/suggestions?subject=layout");
    expect(await screen.findByText("Emailed one")).toBeInTheDocument();
    expect(screen.getByText("Another one")).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Suggestions" });
    expect(within(table).getAllByRole("columnheader").map((header) => header.textContent)).toEqual([
      "When",
      "Who",
      "Suggestion",
      "Email",
      "Screen",
    ]);
    expect(screen.queryByLabelText("Subject")).toBeNull();
    expect(asked).toContain("/api/suggestions");
    expect(asked.some((path) => path.includes("subject"))).toBe(false);
  });

  it("says so when nothing has been suggested", async () => {
    renderList();
    expect(await screen.findByText("No suggestions yet.")).toBeInTheDocument();
  });
});

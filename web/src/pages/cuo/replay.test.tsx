import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type Replays, type ReplayRun } from "@/lib/api";

import { ReplayPanel } from "./replay";

const replays: Replays = {
  runs: [],
  replayable: [
    { kind: "score_settings", kind_words: "Score settings", id: "ss3", number: 3, status: "draft" },
    { kind: "score_settings", kind_words: "Score settings", id: "ss2", number: 2, status: "approved" },
    { kind: "playbook", kind_words: "Playbook", id: "pb1", number: 1, status: "approved" },
  ],
  can_run: true,
};

const made: ReplayRun = {
  id: "r1",
  scope: "closed_history",
  status: "running",
  ran_at: "2026-11-26T09:00:00Z",
  requested_by: null,
  versions: [replays.replayable[0]!],
  counts: {},
};

const sent: { method: string; url: string; body: unknown }[] = [];

beforeEach(() => {
  sent.length = 0;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      sent.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : null });
      const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
      if (url.endsWith("/calibration-memo")) return json(null);
      if (method === "POST") return json(made);
      if (url.includes("/triage/replays/r1")) return json({ run: made, items: [], total: 0, page: 1, page_size: 50 });
      return json(replays);
    }),
  );
});

function renderPanel(address: string) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[address]}>
        <ReplayPanel />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Replays", () => {
  it("starts with the score settings version the address names chosen, and replays it", async () => {
    const user = userEvent.setup();
    renderPanel("/cuo/replays?score_settings=ss3");
    expect(await screen.findByRole("combobox", { name: "Score settings" })).toHaveValue("ss3");
    expect(screen.getByRole("option", { name: "Score settings v2 (Current)" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Playbook" })).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "Run the replay" }));
    await waitFor(() =>
      expect(sent.find((r) => r.method === "POST")).toEqual({
        method: "POST",
        url: "/api/triage/replays",
        body: { versions: { score_settings: "ss3" }, scope: "closed_history" },
      }),
    );
  });

  it("chooses nothing for a version the API does not list as replayable", async () => {
    renderPanel("/cuo/replays?score_settings=gone");
    expect(await screen.findByRole("combobox", { name: "Score settings" })).toHaveValue("");
    expect(screen.getByRole("button", { name: "Run the replay" })).toBeDisabled();
  });

  it("offers the changes alone only where the replay has something to compare with", async () => {
    const done = (compared_with: "approved" | "nothing"): ReplayRun => ({
      ...made,
      status: "done",
      counts: { submissions: 3, compared_with } as ReplayRun["counts"],
    });
    replays.runs = [done("nothing")];
    Object.assign(made, replays.runs[0]);
    const { unmount } = renderPanel("/cuo/replays?run=r1&changed=true");
    await waitFor(() => expect(sent.some((r) => r.url.includes("/triage/replays/r1"))).toBe(true));
    expect(screen.queryByRole("checkbox", { name: "Only those that change" })).not.toBeInTheDocument();
    const asked = new URL(sent.find((r) => r.url.includes("/triage/replays/r1"))!.url, "http://x");
    expect(asked.searchParams.get("changed")).not.toBe("true");
    unmount();
    replays.runs = [done("approved")];
    Object.assign(made, replays.runs[0]);
    renderPanel("/cuo/replays?run=r1&changed=true");
    expect(await screen.findByRole("checkbox", { name: "Only those that change" })).toBeChecked();
    replays.runs = [];
    Object.assign(made, { status: "running", counts: {} });
  });
});

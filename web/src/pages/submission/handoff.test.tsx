import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, type Findings, type Handoff, type SubmissionDetail } from "@/lib/api";

import { HANDOFF_TOPICS } from "./handoff";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { id: "priya", name: "Priya Venkataraman" } }) }));

const Endorsements = HANDOFF_TOPICS[0]!.content;
const file = (stage: string, version = 7) =>
  ({ id: "s1", stage, version, lines: [], allowed_actions: [{ name: "hand_off", allowed: true, role_allows: true, reason: null }] }) as unknown as SubmissionDetail;
const recommended = { lines: [], waiting: null, version_number: 3, current_version_number: 3, version_is_current: true, ran_at: "2026-12-29T15:00:00Z", stale: [], handed_off: null } as unknown as Handoff;

let client: QueryClient;
function show() {
  const onChanged = vi.fn();
  const onDecided = vi.fn();
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/submissions/s1?topic=endorsements"]}>
        <Endorsements submission={file("in_review")} can={(name) => name === "hand_off"} onChanged={onChanged} onDecided={onDecided} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { onChanged, onDecided };
}
const open = (needs_attention: number) => vi.spyOn(api, "findings").mockResolvedValue({ needs_attention, proposed_total: 31, missing: [], documents: [] } as unknown as Findings);

beforeEach(() => {
  open(2);
  vi.spyOn(api, "handoff").mockResolvedValue(recommended);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("the hand-off", () => {
  it.each([
    [4, "4 items are still open. You can hand off anyway."],
    [1, "1 item is still open. You can hand off anyway."],
    [0, null],
  ])("with %i findings open says so above the button", async (count, words) => {
    open(count);
    show();
    await screen.findByRole("button", { name: "Hand off ready for rating" });
    if (words) expect(await screen.findByText(words)).toBeVisible();
    else {
      expect(api.findings).toHaveBeenCalled();
      expect(screen.queryByText(/still open/)).toBeNull();
    }
  });

  it("leads on once handed off, with the note as typed", async () => {
    const send = vi.fn<typeof fetch>(async () => new Response(JSON.stringify(file("ready_for_rating", 8))));
    vi.stubGlobal("fetch", send);
    const { onDecided } = show();
    await userEvent.type(await screen.findByLabelText("Note for the log (optional)"), " Ready ");
    await userEvent.click(screen.getByRole("button", { name: "Hand off ready for rating" }));
    await waitFor(() => expect(onDecided).toHaveBeenCalledExactlyOnceWith({ started: false, already: false }));
    expect(send).toHaveBeenCalledExactlyOnceWith("/api/submissions/s1/hand-off", expect.objectContaining({ method: "POST", body: '{"note":"Ready"}' }));
  });

  it("refused says it once, keeps the note, and leads to what changed", async () => {
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ detail: "This file has changed", code: "file_changed" }), { status: 409 }));
    vi.spyOn(api, "submission").mockResolvedValue(file("in_review", 8));
    const { onDecided } = show();
    await userEvent.type(await screen.findByLabelText("Note for the log (optional)"), "Ready");
    expect(await screen.findByText("2 items are still open. You can hand off anyway.")).toBeVisible();
    open(9);
    await userEvent.click(screen.getByRole("button", { name: "Hand off ready for rating" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Not handed off. This file has changed since you opened it. It has been reloaded: check it and try again. Activity",
    );
    expect(screen.getAllByText(/has changed since you opened it/)).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Activity" })).toHaveAttribute("href", "/submissions/s1?topic=activity");
    expect(screen.getByLabelText("Note for the log (optional)")).toHaveValue("Ready");
    expect(await screen.findByText("9 items are still open. You can hand off anyway.")).toBeVisible();
    expect(onDecided).not.toHaveBeenCalled();
  });

  it("keeps the page and the note when a later read of the endorsements fails, and offers another try when the first does", async () => {
    vi.mocked(api.handoff).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const button = () => screen.queryByRole("button", { name: "Hand off ready for rating" });
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the endorsements. The workbench did not answer. Try again");
    expect(button()).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await userEvent.type(await screen.findByLabelText("Note for the log (optional)"), "Ready");
    expect(button()).toBeVisible();
    vi.mocked(api.handoff).mockRejectedValue(new TypeError("Failed to fetch"));
    await act(async () => {
      await client.refetchQueries({ queryKey: ["handoff", "s1"] });
      // The page hears of it one turn later.
      await new Promise((done) => setTimeout(done));
    });
    expect(client.getQueryState(["handoff", "s1"])!.status).toBe("error");
    expect(button()).toBeNull();
    expect(screen.getByLabelText("Note for the log (optional)")).toHaveValue("Ready");
  });
});

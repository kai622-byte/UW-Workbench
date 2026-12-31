import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { api, type Ask, type AskItemInfo, type DraftInfo, type SubmissionDetail } from "@/lib/api";
import { lastChange } from "@/lib/what-changed";
import { changes } from "@/test/changed";

import { DRAFTS_TOPIC } from "./drafts";

const user = { name: "Priya Venkataraman", permissions: [] as string[] };
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user }) }));
afterEach(() => { user.permissions = []; act(() => lastChange.set(null)); });

const file = (more: object = {}) => ({ id: "s1", ...more }) as SubmissionDetail;
function show(s: SubmissionDetail, drafts: DraftInfo[] = []) {
  const client = new QueryClient();
  vi.spyOn(api, "drafts").mockResolvedValue({ drafts, model_configured: false, templates: [] });
  const Panel = DRAFTS_TOPIC.content;
  render(<QueryClientProvider client={client}><MemoryRouter>
    <Panel submission={s} can={(action) => action === "copy_draft"} onChanged={vi.fn()} />
  </MemoryRouter></QueryClientProvider>);
  return client;
}

it("says what the optional greeting and closing cost before a person chooses them", async () => {
  vi.spyOn(api, "ask").mockResolvedValue({ items: [], missing: [] });
  vi.spyOn(api, "drafts").mockResolvedValue({
    drafts: [], model_configured: true,
    templates: [{ value: "missing_information", label: "Request information" }, { value: "follow_up", label: "Follow up" }],
  });
  const write = vi.spyOn(api, "writeDraft");
  const Panel = DRAFTS_TOPIC.content;
  render(<QueryClientProvider client={new QueryClient()}>
    <Panel submission={{ id: "s1" } as SubmissionDetail} can={action => action === "copy_draft"} onChanged={vi.fn()} />
  </QueryClientProvider>);
  await userEvent.selectOptions(await screen.findByRole("combobox"), "follow_up");
  expect(screen.getByRole("checkbox", { name: "Use AI for the greeting and closing (paid, about 2 cents)" })).not.toBeChecked();
  expect(write).not.toHaveBeenCalled();
});

it("ticks what arrived, and says without a tick what is only no longer missing", async () => {
  const item = { kind: "loss_run_year", field: null, line: "general_liability", asked_on: "2026-12-07", received_on: "2026-12-30", by_hand: null };
  vi.spyOn(api, "ask").mockResolvedValue({
    missing: [],
    items: [
      { ...item, id: "a", label: "General liability: no loss run for 2022", received_by: "email" },
      { ...item, id: "b", label: "General liability: no loss run for 2021", received_by: null },
    ],
  });
  vi.spyOn(api, "drafts").mockResolvedValue({ drafts: [], model_configured: false, templates: [] });
  const Panel = DRAFTS_TOPIC.content;
  render(<QueryClientProvider client={new QueryClient()}>
    <Panel submission={{ id: "s1" } as SubmissionDetail} can={() => false} onChanged={vi.fn()} />
  </QueryClientProvider>);
  const arrived = await screen.findByText("General liability: no loss run for 2022: received Dec 30, 2026 by email");
  const gone = screen.getByText("General liability: no loss run for 2021: no longer missing since Dec 30, 2026, but not received");
  expect(arrived.closest("li")!.querySelector("[data-mark=done]")).not.toBeNull();
  expect(gone.closest("li")!.querySelector("[data-mark]")).toBeNull();
});

it("marks a request as received with a button, holds it, and asks for it again", async () => {
  const label = "Loss runs by line of business: still missing for property";
  const open: AskItemInfo = { id: "a", kind: "loss_run_by_line", field: "loss_run", line: null, label, asked_on: "2026-12-07", received_on: null, received_by: null, by_hand: null };
  const asked = "Loss runs by line of business, with the policy periods for each line";
  const by_hand = "marked as received Dec 30, 2026 by a person. The file still does not have it.";
  const other: AskItemInfo = { ...open, id: "b", label: "Property: loss runs", received_on: "2026-12-29", received_by: "email" };
  const marked: Ask = { missing: [], items: [other, { ...open, label: asked, received_on: "2026-12-30", received_by: "person", by_hand }] };
  vi.spyOn(api, "ask").mockResolvedValue({ missing: [], items: [open, other] });
  const received = vi.spyOn(api, "askReceived").mockResolvedValue(marked);

  const client = show(file());
  const refreshed = vi.spyOn(client, "invalidateQueries");

  await userEvent.click(await screen.findByRole("button", { name: "Mark as received" }));
  await waitFor(() => expect(changes()).toEqual([`${asked}: ~~open request~~ **marked as received**. The next draft leaves it out.`]));
  expect(received).toHaveBeenCalledWith("s1", "a");
  expect(refreshed).toHaveBeenCalledWith({ queryKey: ["submission", "s1"] });
  expect(refreshed).toHaveBeenCalledWith({ queryKey: ["file-follow-up"] });
  const [first] = screen.getByText("Resolved").nextElementSibling!.children;
  expect(first).toHaveTextContent(`${asked}: ${by_hand}Ask again`);
  expect(first!.querySelector("[data-mark]")).toBeNull();
  expect(screen.queryByText("Not yet requested")).toBeNull();

  const again = vi.spyOn(api, "askItemAgain").mockResolvedValue({ missing: [], items: [open, other] });
  await userEvent.click(screen.getByRole("button", { name: "Ask again" }));
  await waitFor(() => expect(changes()).toEqual([`${label}: ~~marked as received~~ **open request**, still asked Dec 7, 2026.`]));
  expect(again).toHaveBeenCalledWith("s1", "a");
  expect(screen.getByRole("list", { name: "Open requests" })).toHaveTextContent("asked Dec 7, 2026");
});

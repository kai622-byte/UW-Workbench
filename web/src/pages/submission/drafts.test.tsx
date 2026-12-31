import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { api, ApiError, type Ask, type AskItemInfo, type DraftInfo, type SubmissionDetail } from "@/lib/api";
import { lastChange } from "@/lib/what-changed";
import { changes } from "@/test/changed";

import { DRAFTS_TOPIC } from "./drafts";

const user = { name: "Priya Venkataraman", permissions: [] as string[] };
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user }) }));
afterEach(() => { user.permissions = []; act(() => lastChange.set(null)); });

const file = (more: object = {}) => ({ id: "s1", follow_up_ready: false, ...more }) as SubmissionDetail;
function show(s: SubmissionDetail, drafts: DraftInfo[] = [], writes = true) {
  const client = new QueryClient();
  vi.spyOn(api, "drafts").mockResolvedValue({ drafts, model_configured: false, templates: [] });
  const Panel = DRAFTS_TOPIC.content;
  render(<QueryClientProvider client={client}><MemoryRouter>
    <Panel submission={s} can={(action) => writes && action === "copy_draft"} onChanged={vi.fn()} />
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

  user.permissions = ["submission:note"];
  vi.spyOn(api, "standingSwitch").mockResolvedValue({ on: true } as never);
  const contact = "Rosalind Lindqvist";
  const follow_up = { id: "f1", contact, files: [{ submission_id: "s1" }], body: "Hello", copied_at: null };
  vi.spyOn(api, "fileFollowUp")
    .mockResolvedValueOnce({ contact, last_copied_at: null, follow_up } as never)
    .mockResolvedValue({ contact, last_copied_at: null, follow_up: null, held_until: null, days_between: null });
  const client = show(file());
  expect(await screen.findByRole("button", { name: "Read and copy" })).toBeInTheDocument();
  const refreshed = vi.spyOn(client, "invalidateQueries");

  await userEvent.click(await screen.findByRole("button", { name: "Mark as received" }));
  await waitFor(() => expect(changes()).toEqual([`${asked}: ~~open request~~ **marked as received**. The next draft leaves it out.`]));
  expect(received).toHaveBeenCalledWith("s1", "a");
  expect(refreshed).toHaveBeenCalledWith({ queryKey: ["submission", "s1"] });
  expect(refreshed).toHaveBeenCalledWith({ queryKey: ["file-follow-up"] });
  await waitFor(() => expect(screen.queryByRole("button", { name: "Read and copy" })).toBeNull());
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

it("shows a person who may only read the requests, without a button and without the follow-up", async () => {
  const item: AskItemInfo = { id: "a", kind: "document", field: null, line: null, label: "Application", asked_on: "2026-12-07", received_on: null, received_by: null, by_hand: null };
  const by_hand = "marked as received Dec 30, 2026 by a person. The file still does not have it.";
  vi.spyOn(api, "ask").mockResolvedValue({ missing: [], items: [item, { ...item, id: "b", label: "Property: loss runs", received_on: "2026-12-30", received_by: "person", by_hand }] });
  vi.spyOn(api, "standingSwitch").mockResolvedValue({ on: true } as never);
  const followUp = vi.spyOn(api, "fileFollowUp").mockResolvedValue({ contact: "Rosalind Lindqvist", last_copied_at: null, follow_up: null, held_until: null, days_between: null });
  show(file(), [], false);
  expect(await screen.findByText("Application")).toBeInTheDocument();
  expect(screen.getByText(`Property: loss runs: ${by_hand}`)).toBeInTheDocument();
  expect(screen.queryAllByRole("button")).toEqual([]);
  expect(followUp).not.toHaveBeenCalled();
  expect(screen.queryByRole("group", { name: "Follow-up to the contact" })).toBeNull();
});

it.each([
  [3, "Follow-up ready to copyTo Rosalind Lindqvist, covering 3 filesRead and copy"],
  [1, "Follow-up ready to copyTo Rosalind LindqvistRead and copy"],
] as const)("says at the follow-up what the menu says, %i files", async (count, words) => {
  user.permissions = ["submission:note"];
  vi.spyOn(api, "ask").mockResolvedValue({ missing: [], items: [] });
  vi.spyOn(api, "standingSwitch").mockResolvedValue({ on: true } as never);
  const contact = "Rosalind Lindqvist";
  const files = Array.from({ length: count }, (_, n) => ({ submission_id: `s${n}` }));
  const follow_up = { id: "f1", contact, files, body: "Hello", copied_at: null };
  const copied_at = "2026-12-31T09:00:00Z";
  vi.spyOn(api, "fileFollowUp")
    .mockResolvedValueOnce({ contact, last_copied_at: null, follow_up } as never)
    .mockResolvedValue({ contact, last_copied_at: copied_at, follow_up: null } as never);
  const writeText = vi.fn<() => Promise<void>>();
  if (count === 3) writeText.mockRejectedValue(new Error("Clipboard unavailable"));
  else writeText.mockResolvedValue();
  Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
  const s = file({ follow_up_ready: true });
  const refreshed = vi.spyOn(show(s), "invalidateQueries");
  const entry = await screen.findByRole("group", { name: "Follow-up to the contact" });
  expect(entry).toHaveTextContent(words + "No follow-up to Rosalind Lindqvist has been copied yet");
  expect(entry.querySelector("[data-mark=waiting]")).not.toBeNull();
  expect(DRAFTS_TOPIC.attention!(s)).toBe("Follow-up ready to copy");
  // Copied, the mark in the menu goes at once: the file is asked again.
  vi.spyOn(api, "copyFollowUp").mockResolvedValue({ ...follow_up, copied_at } as never);
  await userEvent.click(screen.getByRole("button", { name: "Read and copy" }));
  expect(entry.textContent!.match(/To Rosalind Lindqvist/g)).toHaveLength(1);
  await userEvent.click(screen.getByRole("button", { name: "Copy" }));
  await waitFor(() => expect(refreshed).toHaveBeenCalledWith({ queryKey: ["submission"] }));
  await waitFor(() => expect(entry).not.toHaveTextContent("Follow-up ready to copy"));
  expect(entry).toHaveTextContent("was last copied");
  if (count === 3) {
    expect(entry).toHaveTextContent("select the text above and copy it by hand");
    expect(entry).toHaveTextContent("Hello");
    expect(screen.queryByRole("button", { name: "Copy" })).toBeNull();
  }
});

it("shows the new text when a copy is refused on the file", async () => {
  user.permissions = ["submission:note"];
  vi.spyOn(api, "ask").mockResolvedValue({ missing: [], items: [] });
  vi.spyOn(api, "standingSwitch").mockResolvedValue({ on: true } as never);
  const contact = "Rosalind Lindqvist";
  const follow_up = { id: "f1", contact, files: [{ submission_id: "s1" }], body: "Old request", copied_at: null };
  vi.spyOn(api, "fileFollowUp")
    .mockResolvedValueOnce({ contact, last_copied_at: null, follow_up } as never)
    .mockResolvedValue({ contact, last_copied_at: null, follow_up: { ...follow_up, body: "Just the roof report" } } as never);
  const copy = vi.spyOn(api, "copyFollowUp").mockRejectedValue(new ApiError(409, "Changed", "follow_up_changed"));
  show(file({ follow_up_ready: true }));
  await userEvent.click(await screen.findByRole("button", { name: "Read and copy" }));
  await userEvent.click(screen.getByRole("button", { name: "Copy" }));
  expect(copy).toHaveBeenCalledWith("f1", "Old request");
  expect(await screen.findByText("Just the roof report")).toBeInTheDocument();
  expect(screen.getByText(/It has been written again: read it and copy it again/)).toBeInTheDocument();
});

it("takes an open follow-up away once nothing in it is left to ask", async () => {
  user.permissions = ["submission:note"];
  vi.spyOn(api, "ask").mockResolvedValue({ missing: [], items: [] });
  vi.spyOn(api, "standingSwitch").mockResolvedValue({ on: true } as never);
  const follow_up = { id: "f1", contact: "Rosalind Lindqvist", files: [{ submission_id: "s1" }], body: "Hello", copied_at: null };
  const answer = { contact: "Rosalind Lindqvist", last_copied_at: null, held_until: null, days_between: null };
  vi.spyOn(api, "fileFollowUp").mockResolvedValueOnce({ ...answer, follow_up } as never).mockResolvedValue({ ...answer, follow_up: null });
  vi.spyOn(api, "copyFollowUp").mockRejectedValue(new ApiError(409, "Changed", "follow_up_changed"));
  show(file({ follow_up_ready: true }));
  await userEvent.click(await screen.findByRole("button", { name: "Read and copy" }));
  await userEvent.click(screen.getByRole("button", { name: "Copy" }));
  expect(await screen.findByText("No longer ready to copy.")).toBeInTheDocument();
  expect(screen.queryByText(/Hello|written again/)).toBeNull();
});

it("asks for the follow-up again after one of the person's own was copied", async () => {
  Object.defineProperty(navigator, "clipboard", { value: { writeText: vi.fn(async () => undefined) }, configurable: true });
  vi.spyOn(api, "ask").mockResolvedValue({ missing: [], items: [] });
  const draft = {
    id: "d1", template: "follow_up", template_words: "Follow up", body: "Hello", created_at: "2026-12-30T10:00:00Z", copied_at: null,
    items: [], written_by: "code", model: null, prompt_version: null, created_by: "Priya Venkataraman",
  } as const;
  const refreshed = vi.spyOn(show(file(), [{ ...draft, items: [] }]), "invalidateQueries");
  vi.spyOn(api, "copyDraft").mockResolvedValue({ drafts: [], model_configured: false, templates: [] });
  await userEvent.click(await screen.findByRole("button", { name: "Copy" }));
  await waitFor(() => expect(refreshed).toHaveBeenCalledWith({ queryKey: ["file-follow-up"] }));
  expect(refreshed).toHaveBeenCalledWith({ queryKey: ["submission"] });
});

it.each([
  [null, null, true, ""],
  ["2027-01-15", 7, true, "The next follow-up to Rosalind Lindqvist can go out on Jan 15. There are 7 days between two follow-ups to one contact. If it cannot wait, write one yourself below."],
  ["2027-01-15", 7, false, "The next follow-up to Rosalind Lindqvist can go out on Jan 15. There are 7 days between two follow-ups to one contact."],
  ["2027-01-09", 1, true, "The next follow-up to Rosalind Lindqvist can go out on Jan 9. There is 1 day between two follow-ups to one contact. If it cannot wait, write one yourself below."],
] as const)("offers no follow-up with nothing due, or held until %s, %s days, with the form below: %s", async (held_until, days_between, writes, words) => {
  user.permissions = ["submission:note"];
  vi.spyOn(api, "ask").mockResolvedValue({ missing: [], items: [] });
  vi.spyOn(api, "standingSwitch").mockResolvedValue({ on: true } as never);
  const contact = "Rosalind Lindqvist";
  vi.spyOn(api, "fileFollowUp").mockResolvedValue({ contact, last_copied_at: null, follow_up: null, held_until, days_between });
  show(file(), [], writes);
  expect(!!(await screen.findByText("No draft written yet.")) && !!screen.queryByRole("form", { name: "Write a draft" })).toBe(writes);
  const entry = await screen.findByRole("group", { name: "Follow-up to the contact" });
  expect(entry).toHaveTextContent(words + "No follow-up to Rosalind Lindqvist has been copied yet", { normalizeWhitespace: true });
  expect(entry.querySelector("button, [data-mark]")).toBeNull();
  expect(DRAFTS_TOPIC.attention!(file())).toBeNull();
});

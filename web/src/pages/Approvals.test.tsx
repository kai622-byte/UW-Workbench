import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { session } from "@/lib/api";
import { ApprovalsPage } from "./Approvals";
import { SkillFilesPanel } from "./cuo/skills";

vi.mock("@/lib/auth", () => ({
  useAuth: () => ({ user: { id: "reader", permissions: ["config:approve", "config:read"] } }),
}));

function version(round: number) {
  return {
    id: "v", number: 4, status: "submitted", kind: "skill_files", skills: 2, files: 4, agents: [],
    blockers: [], figures: [], created_at: "2026-01-10T12:00:00Z",
    approvals: Array.from({ length: round }, (_, index) => ({
      id: String(index + 1), round: index + 1, submitter_note: "revision " + (index + 1),
      submitted_by: { id: "writer", name: "Maker" }, submitted_at: "2026-01-10T12:00:00Z",
      decision: index + 1 === round ? "pending" : "returned",
    })),
  };
}

let current = version(1);
let unavailable = false;
let status = 409;
let attempts: unknown[];
let numbers = 1;
let settingsId = "v";
let listed = true;
const clientForPage = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

beforeEach(() => {
  session.set("viewer");
  current = version(1);
  listed = true;
  numbers = 1;
  settingsId = "v";
  status = 409;
  unavailable = false;
  attempts = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    if (init.method === "POST") {
      attempts.push(JSON.parse(String(init.body)));
      if (status === 200) return Response.json(current);
      return Response.json({ detail: "Reload" }, { status });
    }
    if (url.endsWith("/skill-files") || url.endsWith("/approvals")) return Response.json(listed ? [current] : []);
    if (url.endsWith("/triage/settings")) return Response.json({
      waiting: { version: { ...version(numbers), id: settingsId }, settings: { version_id: settingsId, structure: 1, weight_hit_ratio: String(numbers * 10) } },
    });
    if (url.endsWith("/agent/settings")) return Response.json({ run_cap: "1", can_edit: false });
    if (unavailable) throw new Error("read failed");
    return Response.json(current);
  }));
});

afterEach(() => {
  vi.unstubAllGlobals();
  session.clear();
});

function show(skill: boolean) {
  const client = clientForPage();
  const view = render(<QueryClientProvider client={client}>
    <MemoryRouter>{skill ? <SkillFilesPanel /> : <ApprovalsPage />}</MemoryRouter>
  </QueryClientProvider>);
  return { ...view, client };
}

const approve = () => screen.queryByRole("button", { name: "Approve" });
const note = () => screen.findByRole("textbox", { name: "Comment" });

for (const skill of [false, true]) {
  const page = skill ? "skill" : "approvals";

  it(page + " offers no decision without a displayed pending round", async () => {
    current = version(0);
    show(skill);
    await screen.findByText("Skill files v4");
    expect(approve()).toBeNull();
    expect(screen.queryByRole("button", { name: "Return" })).toBeNull();
  });

  it(page + " sends the displayed round once and awaits a fresh choice", async () => {
    show(skill);
    const input = await note();
    fireEvent.change(input, { target: { value: "draft" } });
    current = version(2);
    const button = approve()!;
    act(() => { button.click(); button.click(); });
    const notice = await screen.findByRole("heading", { name: /wasn’t applied/ });
    expect(notice).toHaveFocus();
    expect(attempts).toEqual([{ round: 1, comment: "draft" }]);
    expect(screen.getByText("draft")).toBeVisible();
    expect(await note()).toHaveValue("");
    expect(approve()).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Review round 2" }));
    expect(await note()).toHaveFocus();
    fireEvent.click(approve()!);
    await waitFor(() => expect(attempts).toHaveLength(2));
    expect(attempts[1]).toEqual({ round: 2, comment: null });
  });

  it(page + " never concludes from list removal or a failed read", async () => {
    const { client } = show(skill);
    await note();
    status = 503;
    listed = false;
    unavailable = true;
    fireEvent.click(approve()!);
    await screen.findByText(/couldn’t confirm your decision/);
    await act(async () => { await client.invalidateQueries({ queryKey: ["config", "approvals"] }); });
    expect(screen.queryByText(/no longer awaiting/)).toBeNull();
    expect(approve()).toBeNull();
    unavailable = false;
    current.status = "approved";
    current.approvals[0]!.decision = "approved";
    fireEvent.click(screen.getByRole("button", { name: "Check status" }));
    await screen.findByText(/no longer awaiting/);
    expect(approve()).toBeNull();
    expect(attempts).toHaveLength(1);
  });

  it(page + " drops an old note when the new answer omits the earlier round", async () => {
    const { client } = show(skill);
    fireEvent.change(await note(), { target: { value: "private" } });
    current = version(2);
    current.approvals.shift();
    await act(async () => { await client.invalidateQueries({ queryKey: ["config"] }); });
    await screen.findByRole("button", { name: "Review round 2" });
    expect(screen.queryByText("private")).toBeNull();
    expect(await note()).toHaveValue("");
    expect(attempts).toEqual([]);
  });
}

it("withholds the choice until score settings belong to the displayed round", async () => {
  current.kind = "score_settings";
  const { client } = show(false);
  await screen.findByText(/Hit ratio none → 10/);
  current = { ...version(2), kind: "score_settings" };
  await act(async () => { await client.invalidateQueries({ queryKey: ["config", "approvals"] }); });
  await screen.findByText(/revision 2/);
  await screen.findByRole("button", { name: "Check settings" });
  expect(screen.queryByText(/Hit ratio none → 10/)).toBeNull();
  expect(approve()).toBeNull();
  numbers = 2;
  await act(async () => { await client.invalidateQueries({ queryKey: ["config"] }); });
  await screen.findByText(/Hit ratio none → 20/);
  fireEvent.click(screen.getByRole("button", { name: "Review round 2" }));
  expect(approve()).toBeEnabled();
});

it("does not announce in a hidden tab, including after returning to the page", async () => {
  const visibility = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
  try {
    const { client, container } = show(false);
    (await note()).focus();
    current = version(2);
    await act(async () => { await client.invalidateQueries({ queryKey: ["config"] }); });
    await screen.findByRole("button", { name: "Review round 2" });
    visibility.mockReturnValue("visible");
    document.dispatchEvent(new Event("visibilitychange"));
    expect(screen.getByRole("heading", { name: /round 2/i })).not.toHaveFocus();
    expect(container.querySelector('[aria-live="polite"]')).toBeEmptyDOMElement();
  } finally {
    visibility.mockRestore();
  }
});

it("ignores a prior comment when a refetch changes the round number in place", async () => {
  const { client } = show(false);
  const field = await note();
  field.focus();
  fireEvent.change(field, { target: { value: "old" } });
  current.approvals[0]!.round = 2;
  await act(async () => { await client.invalidateQueries({ queryKey: ["config"] }); });
  await screen.findByText(/round 2/i, { selector: "span.text-muted-foreground" });
  expect(await note()).toHaveValue("");
  expect(screen.getByRole("heading", { name: /round 2/i })).toHaveFocus();
});

it("keeps the recovery notice focused while the displayed score round loads", async () => {
  current.kind = "score_settings";
  show(false);
  await note();
  current = { ...version(2), kind: "score_settings" };
  fireEvent.click(approve()!);
  const notice = await screen.findByRole("heading", { name: /wasn’t applied/ });
  expect(notice).toHaveFocus();
  expect(approve()).toBeNull();
  expect(screen.queryByText(/Hit ratio none → 10/)).toBeNull();
});

it("keeps the confirmed skill approval current when its new status arrives", async () => {
  show(true);
  await note();
  current.status = "approved";
  current.approvals[0]!.decision = "approved";
  status = 200;
  fireEvent.click(approve()!);
  await screen.findByText("Current");
  expect(screen.queryByText(/no longer awaiting/)).toBeNull();
});

it("does not treat an incomplete success response as an approval", async () => {
  show(true);
  await note();
  status = 200;
  unavailable = true;
  fireEvent.click(approve()!);
  await screen.findByText(/couldn’t confirm your decision/);
  expect(approve()).toBeNull();
});

it("withholds settings from a different version at the same round", async () => {
  current.kind = "score_settings";
  settingsId = "previous";
  show(false);
  await screen.findByRole("button", { name: "Check settings" });
  expect(screen.queryByText(/Hit ratio none → 10/)).toBeNull();
  expect(approve()).toBeNull();
});

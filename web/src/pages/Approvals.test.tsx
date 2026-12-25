import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { session } from "@/lib/api";
import { ApprovalsNavLabel, ApprovalsPage } from "./Approvals";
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
let readStatus = 200;
let holdRead: Promise<void> | undefined;
let reads = 0;
let refusal: unknown = "Reload";
let answer: (() => Promise<Response>) | undefined;
let settingsDown = false;
const clientForPage = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

beforeEach(() => {
  session.set("viewer");
  current = version(1);
  listed = true;
  readStatus = 200;
  holdRead = undefined;
  reads = 0;
  numbers = 1;
  settingsId = "v";
  status = 409;
  unavailable = false;
  refusal = "Reload";
  answer = undefined;
  settingsDown = false;
  attempts = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    if (init.method === "POST") {
      attempts.push(JSON.parse(String(init.body)));
      if (answer) return answer();
      if (status === 200) return Response.json(current);
      return Response.json({ detail: refusal }, { status });
    }
    if (url.endsWith("/skill-files"))
      return Response.json([current, { ...version(0), id: "old", status: "approved", number: 3 }]);
    if (url.endsWith("/approvals")) return Response.json(listed ? [current] : []);
    if (url.endsWith("/triage/settings")) return settingsDown ? Response.json({}, { status: 500 }) : Response.json({
      waiting: { version: { ...version(numbers), id: settingsId }, settings: { version_id: settingsId, structure: 1, weight_hit_ratio: String(numbers * 10) } },
    });
    if (url.endsWith("/agent/settings")) return Response.json({ run_cap: "1", can_edit: false });
    reads++;
    await holdRead;
    if (readStatus !== 200) return Response.json({}, { status: readStatus });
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
    <MemoryRouter><ApprovalsNavLabel />{skill ? <SkillFilesPanel /> : <ApprovalsPage />}</MemoryRouter>
  </QueryClientProvider>);
  return { ...view, client };
}

const approve = () => screen.queryByRole("button", { name: "Approve" });
const note = () => screen.findByRole("textbox", { name: "Comment" });

function returned() {
  listed = false;
  current.status = "draft";
  current.approvals.at(-1)!.decision = "returned";
}

async function poll(client: QueryClient, skill = false) {
  await act(async () => {
    await client.invalidateQueries({ queryKey: skill ? ["config", "skill-files", "v"] : ["config", "approvals"] });
  });
}

it("hides the draft and choices while confirming a missing row, then restores only a visible round", async () => {
  const { client } = show(false);
  const field = await note();
  field.focus();
  fireEvent.change(field, { target: { value: "private" } });
  let resolve!: () => void;
  holdRead = new Promise<void>(done => { resolve = done; });
  returned();
  await poll(client);
  await waitFor(() => expect(reads).toBe(1));
  expect(screen.queryByText("private")).toBeNull();
  expect(screen.queryByDisplayValue("private")).toBeNull();
  expect(approve()).toBeNull();
  expect(screen.queryByText(/no longer awaiting/)).toBeNull();
  resolve();
  const notice = await screen.findByRole("heading", { name: /^This version is no longer/ });
  expect(notice).toHaveFocus();
  expect(screen.getByText("private")).toBeVisible();
  expect(screen.getByText("0 waiting")).toBeVisible();
  expect(screen.queryByText(/Nothing waits/)).toBeNull();
  screen.getByRole("link", { name: "Open" }).focus();
  await poll(client);
  expect(notice).not.toHaveFocus();
  expect(reads).toBe(1);
  expect(attempts).toEqual([]);
});

it("does not display a removed round's note after the direct read omits it", async () => {
  const { client } = show(false);
  fireEvent.change(await note(), { target: { value: "secret" } });
  returned();
  current.approvals = [];
  await poll(client);
  await screen.findByRole("heading", { name: /no longer awaiting/ });
  expect(screen.queryByText("secret")).toBeNull();
  expect(approve()).toBeNull();
});

it.each(["wrong version", "wrong kind", "invalid history", "no status", "contradictory status", "no pending round"])(
  "withholds private text for a missing row with %s", async problem => {
    const { client } = show(false);
    fireEvent.change(await note(), { target: { value: "secret" } });
    returned();
    if (problem === "wrong version") current.id = "other";
    if (problem === "wrong kind") current.kind = "playbook";
    if (problem === "invalid history") Object.assign(current, { approvals: "" });
    if (problem === "no status") Reflect.deleteProperty(current, "status");
    if (problem === "contradictory status") current.approvals[0]!.decision = "pending";
    if (problem === "no pending round") current.status = "submitted";
    await poll(client);
    await screen.findByRole("button", { name: "Check status" });
    expect(screen.queryByText(/secret|no longer awaiting/)).toBeNull();
    expect(approve()).toBeNull();
  },
);

it("leaves focus outside a missing row when the reader moves during its direct read", async () => {
  const { client, container } = show(false);
  const field = await note();
  field.focus();
  fireEvent.change(field, { target: { value: "old" } });
  const elsewhere = document.createElement("input");
  elsewhere.value = "working elsewhere";
  container.prepend(elsewhere);
  let resolve!: () => void;
  holdRead = new Promise<void>(done => { resolve = done; });
  returned();
  await poll(client);
  await waitFor(() => expect(reads).toBe(1));
  elsewhere.focus();
  elsewhere.setSelectionRange(1, 5);
  resolve();
  await screen.findByRole("heading", { name: /no longer awaiting/ });
  expect(elsewhere).toHaveFocus();
  expect([elsewhere.selectionStart, elsewhere.selectionEnd]).toEqual([1, 5]);
  expect(container.querySelector('[aria-live="polite"]')).toHaveTextContent("This version is no longer awaiting a decision.");
});

it("checks current score facts when a missing row is confirmed as a new pending round", async () => {
  current.kind = "score_settings";
  const { client } = show(false);
  await screen.findByText(/Hit ratio none → 10/);
  fireEvent.change(await note(), { target: { value: "old" } });
  current = { ...version(2), kind: "score_settings" };
  listed = false;
  await poll(client);
  await screen.findByRole("button", { name: "Check settings" });
  expect(screen.queryByText(/Hit ratio none → 10/)).toBeNull();
  expect(approve()).toBeNull();
  numbers = 2;
  fireEvent.click(screen.getByRole("button", { name: "Check settings" }));
  await screen.findByText(/Hit ratio none → 20/);
  expect(approve()).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Review round 2" }));
  expect(await note()).toHaveValue("");
  expect(approve()).toBeEnabled();
  expect(attempts).toEqual([]);
});

it("keeps a passive missing row unresolved on read failure and checks status without deciding", async () => {
  const { client } = show(false);
  fireEvent.change(await note(), { target: { value: "private" } });
  listed = false;
  unavailable = true;
  await poll(client);
  await screen.findByRole("heading", { name: /^We couldn’t refresh the status\.$/ });
  expect(screen.queryByText(/private|no longer awaiting|wasn’t applied/)).toBeNull();
  expect(screen.queryByText(/Maker|revision 1/)).toBeNull();
  expect(approve()).toBeNull();
  unavailable = false;
  current = version(2);
  fireEvent.click(screen.getByRole("button", { name: "Check status" }));
  await screen.findByRole("button", { name: "Review round 2" });
  expect(await note()).toHaveValue("");
  expect(approve()).toBeDisabled();
  expect(screen.getByText("private")).toBeVisible();
  expect(screen.getByText("1 waiting")).toBeVisible();
  expect(attempts).toEqual([]);
});

it("uses the access-loss exit if the missing version cannot be seen", async () => {
  const leave = vi.fn();
  const unsubscribe = session.onChanged(leave);
  try {
    const { client } = show(false);
    fireEvent.change(await note(), { target: { value: "private" } });
    listed = false;
    readStatus = 404;
    await poll(client);
    await waitFor(() => expect(leave).toHaveBeenCalledOnce());
    expect(screen.queryByText(/private|no longer awaiting/)).toBeNull();
  } finally {
    unsubscribe();
  }
});

it("does not expose a stale skill draft or allow a decision after the detail poll fails", async () => {
  const { client } = show(true);
  const input = await note();
  input.focus();
  fireEvent.change(input, { target: { value: "private" } });
  returned();
  unavailable = true;
  await poll(client);
  await poll(client, true);
  const status = await screen.findByRole("heading", { name: /^We couldn’t refresh the status\.$/ });
  expect(status).toHaveFocus();
  expect(screen.queryByText("private")).toBeNull();
  expect(screen.queryByDisplayValue("private")).toBeNull();
  expect(screen.queryByText(/Maker|revision 1/)).toBeNull();
  expect(approve()).toBeNull();
  unavailable = false;
  fireEvent.click(screen.getByRole("button", { name: "Check status" }));
  await screen.findByText(/no longer awaiting/);
  expect(screen.getByText("private")).toBeVisible();
  expect(attempts).toEqual([]);
});

it("exits on a skill poll losing access even with a delayed decision response", async () => {
  const leave = vi.fn();
  const unsubscribe = session.onChanged(leave);
  try {
    const { client } = show(true);
    fireEvent.change(await note(), { target: { value: "private" } });
    let finish!: (response: Response) => void;
    vi.mocked(fetch).mockReturnValueOnce(new Promise<Response>(resolve => { finish = resolve; }));
    fireEvent.click(approve()!);
    readStatus = 404;
    await poll(client, true);
    await waitFor(() => expect(leave).toHaveBeenCalledOnce());
    const count = reads;
    await act(async () => { finish(Response.json({}, { status: 409 })); });
    expect(reads).toBe(count);
    expect(screen.queryByText(/wasn’t applied|no longer awaiting/)).toBeNull();
  } finally {
    unsubscribe();
  }
});

it.each(["summary", "detail"])("keeps the skill selector current when an earlier %s arrives late", async response => {
  const { client } = show(true);
  await note();
  let resolve!: (response: Response) => void;
  vi.mocked(fetch).mockReturnValueOnce(new Promise<Response>(done => { resolve = done; }));
  const key = response === "summary" ? ["config", "skill-files"] : ["config", "skill-files", "v"];
  const oldList = Response.json(client.getQueryData(key));
  const late = client.invalidateQueries({ queryKey: key, exact: true });
  returned();
  fireEvent.click(approve()!);
  await screen.findByRole("heading", { name: /no longer awaiting/ });
  await act(async () => { resolve(oldList); await late; });
  expect(client.getQueryData(key)).toMatchObject(response === "summary"
    ? [{ status: "draft" }, { id: "old" }] : { status: "draft" });
  await waitFor(() => expect(screen.getByRole("combobox")).toHaveDisplayValue("v4 (draft)"));
});

for (const skill of [false, true]) {
  const page = skill ? "skill" : "approvals";

  it(page + " ignores a late status read after leaving the page", async () => {
    const { client, unmount } = show(skill);
    fireEvent.change(await note(), { target: { value: "private" } });
    const before = reads;
    let resolve!: () => void;
    holdRead = new Promise<void>(done => { resolve = done; });
    returned();
    fireEvent.click(approve()!);
    await waitFor(() => expect(reads).toBe(before + 1));
    unmount();
    client.clear();
    await act(async () => { resolve(); await holdRead; });
    expect(client.getQueryCache().getAll()).toHaveLength(0);
    expect(screen.queryByText(/private|no longer awaiting/)).toBeNull();
    expect(attempts).toHaveLength(1);
  });

  it(page + " is silent on passive removal in a hidden tab", async () => {
    const { client, container } = show(skill);
    (await note()).focus();
    const visibility = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    try {
      returned();
      await poll(client, skill);
      const notice = await screen.findByRole("heading", { name: /no longer awaiting/ });
      visibility.mockReturnValue("visible");
      document.dispatchEvent(new Event("visibilitychange"));
      expect(notice).not.toHaveFocus();
      expect(container.querySelector('[aria-live="polite"]')).toBeEmptyDOMElement();
      expect(attempts).toEqual([]);
    } finally {
      visibility.mockRestore();
    }
  });

  it(page + " keeps place when a recovered round disappears without a decision", async () => {
    const { client } = show(skill);
    fireEvent.change(await note(), { target: { value: "earlier" } });
    current = version(2);
    await poll(client, skill);
    fireEvent.click(await screen.findByRole("button", { name: "Review round 2" }));
    fireEvent.change(await note(), { target: { value: "later" } });
    returned();
    await poll(client, skill);
    const status = await screen.findByRole("heading", { name: /^This version is no longer/ });
    expect(status).toHaveFocus();
    expect(screen.getByText("later")).toBeVisible();
    expect(screen.getByText("earlier")).toBeVisible();
    expect(approve()).toBeNull();
    expect(attempts).toEqual([]);
    if (skill) expect(screen.getByRole("combobox")).toHaveDisplayValue("v4 (draft)");
  });

  it.each([409, 503])(page + " reconciles counts and the version after a %i and a confirmed read", async code => {
    show(skill);
    await note();
    await screen.findByLabelText("1 waiting");
    status = code;
    returned();
    fireEvent.click(approve()!);
    await screen.findByText(/no longer awaiting/);
    await waitFor(() => expect(screen.queryByLabelText("1 waiting")).toBeNull());
    if (skill) expect(screen.getByRole("combobox")).toHaveDisplayValue("v4 (draft)");
    else expect(screen.getByText("0 waiting")).toBeVisible();
    expect(attempts).toHaveLength(1);
  });

  it(page + " ignores a late pending list after a confirmed return", async () => {
    const { client } = show(skill);
    await note();
    await screen.findByLabelText("1 waiting");
    let resolve!: (response: Response) => void;
    const delayed = new Promise<Response>(done => { resolve = done; });
    vi.mocked(fetch).mockReturnValueOnce(delayed);
    const oldList = Response.json([current]);
    const poll = client.invalidateQueries({ queryKey: ["config", "approvals"] });
    returned();
    fireEvent.click(approve()!);
    await screen.findByRole("heading", { name: /no longer awaiting/ });
    await act(async () => { resolve(oldList); await poll; });
    expect(client.getQueryData(["config", "approvals"])).toEqual([]);
    await waitFor(() => expect(screen.queryByLabelText("1 waiting")).toBeNull());
    expect(approve()).toBeNull();
  });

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

function decided(decision: "approved" | "returned", by = { id: "reader", name: "Me" }) {
  listed = false;
  current.status = decision === "approved" ? "approved" : "draft";
  Object.assign(current.approvals.at(-1)!, { decision, decided_by: by, decided_at: "2026-12-25T12:04:00" });
}

const box = () => screen.queryByRole<HTMLTextAreaElement>("textbox", { name: "Comment" });
const heading = (name: RegExp | string) => screen.findByRole("heading", { level: 3, name });
const announced = () => screen.getByRole("status").textContent;
const notes = () => screen.queryAllByText(/^Unsent note from round/).map(label => label.nextElementSibling?.textContent);

it.each([
  [409, "Not now: score settings version 4 is of the earlier structure: edit it.", "short",
    "Not now: score settings version 4 is of the earlier structure: edit it."],
  [422, [{ msg: "String should have at most 4000 characters" }], "x".repeat(4001),
    "A comment can be at most 4,000 characters."],
])("says why a %i refused a decision when the round is unchanged", async (code, detail, typed, reason) => {
  show(false);
  fireEvent.change(await note(), { target: { value: typed } });
  status = code;
  refusal = detail;
  fireEvent.click(approve()!);
  await heading("Your decision wasn’t applied. " + reason);
  expect(await note()).toHaveValue("");
  expect(approve()).toBeDisabled();
  expect(notes()).toEqual([typed]);
});

for (const skill of [false, true]) {
  const page = skill ? "skill" : "approvals";
  const own = () => screen.getByRole("heading", { name: skill ? "Skill files" : "Approvals" });

  it.each(["approved", "returned"] as const)(page + " says a version was %s and moves focus to its heading", async decision => {
    show(skill);
    fireEvent.change(await note(), { target: { value: "for the record" } });
    expect(announced()).toBe("");
    answer = async () => { decided(decision); return Response.json(current); };
    const button = screen.getByRole("button", { name: decision === "approved" ? "Approve" : "Return" });
    button.focus();
    fireEvent.click(button);
    await waitFor(() => expect(announced()).toBe(`Skill files v4 ${decision}.`));
    expect(own()).toHaveFocus();
    expect(screen.queryByText(/Unsent note|no longer awaiting|wasn’t applied/)).toBeNull();
  });

  it.each([503, 409])(page + " shows this person's own decision, read back after a %i, as done", async code => {
    show(skill);
    fireEvent.change(await note(), { target: { value: "for the record" } });
    status = code;
    answer = async () => { decided("returned"); return Response.json({}, { status: code }); };
    fireEvent.click(screen.getByRole("button", { name: "Return" }));
    await waitFor(() => expect(announced()).toBe("Skill files v4 returned."));
    expect(own()).toHaveFocus();
    expect(screen.queryByText(/Unsent note|no longer awaiting|wasn’t applied|couldn’t confirm/)).toBeNull();
    expect(approve()).toBeNull();
    await waitFor(() => expect(screen.queryByLabelText("1 waiting")).toBeNull());
  });

  it.each(["approved", "returned"] as const)(page + " names who %s the version first", async decision => {
    show(skill);
    fireEvent.change(await note(), { target: { value: "mine" } });
    answer = async () => {
      decided(decision, { id: "other", name: "Silas Ward" });
      return Response.json({ detail: "Reload" }, { status: 409 });
    };
    fireEvent.click(approve()!);
    await heading(`Your decision wasn’t applied. Silas Ward ${decision} this version on Dec 25, 12:04 PM.`);
    expect(notes()).toEqual(["mine"]);
    expect(announced()).toBe("");
  });

  it(page + " puts the comment back after a lost answer when the round still waits", async () => {
    show(skill);
    fireEvent.change(await note(), { target: { value: "long and considered" } });
    status = 503;
    fireEvent.click(approve()!);
    await heading("We couldn’t confirm your decision. Round 1 is awaiting a decision. Review it before deciding.");
    expect(box()).toHaveValue("long and considered");
    expect(box()).toBeEnabled();
    expect(approve()).toBeEnabled();
    expect(notes()).toEqual([]);
  });

  it(page + " keeps the comment while the read after a lost answer fails", async () => {
    show(skill);
    fireEvent.change(await note(), { target: { value: "long and considered" } });
    status = 503;
    unavailable = true;
    fireEvent.click(approve()!);
    const notice = await heading("We couldn’t confirm your decision or refresh the status. Don’t submit again.");
    expect(notice).toHaveAttribute("data-notice", "failed");
    expect(screen.getByText("Your comment is kept.")).toBeVisible();
    unavailable = false;
    fireEvent.click(screen.getByRole("button", { name: "Check status" }));
    await waitFor(() => expect(box()).toHaveValue("long and considered"));
    expect(approve()).toBeEnabled();
  });
}

it("puts the comment back when a failed background read is checked and the round is the same", async () => {
  const { client } = show(true);
  fireEvent.change(await note(), { target: { value: "long and considered" } });
  unavailable = true;
  await poll(client, true);
  const notice = await heading("We couldn’t refresh the status.");
  expect(notice).toHaveAttribute("data-notice", "failed");
  expect(screen.getByText("Your comment is kept.")).toBeVisible();
  expect(box()).toBeNull();
  unavailable = false;
  fireEvent.click(screen.getByRole("button", { name: "Check status" }));
  await waitFor(() => expect(box()).toHaveValue("long and considered"));
  expect(box()).toHaveFocus();
  expect(approve()).toBeEnabled();
  expect(screen.queryByText(/An approval changed|Unsent note|Review round|is kept/)).toBeNull();
});

it("puts the comment back when the next background read succeeds, and again after that", async () => {
  const { client } = show(true);
  fireEvent.change(await note(), { target: { value: "first" } });
  for (const typed of ["first", "first and more"]) {
    fireEvent.change(box()!, { target: { value: typed } });
    unavailable = true;
    await poll(client, true);
    await heading("We couldn’t refresh the status.");
    unavailable = false;
    await poll(client, true);
    await waitFor(() => expect(box()).toHaveValue(typed));
    expect(screen.queryByRole("heading", { level: 3 })).toBeNull();
  }
});

it("never replaces an older note with a newer comment", async () => {
  const { client } = show(true);
  fireEvent.change(await note(), { target: { value: "about round one" } });
  current = version(2);
  await poll(client, true);
  fireEvent.click(await screen.findByRole("button", { name: "Review round 2" }));
  fireEvent.change(await note(), { target: { value: "about round two" } });
  unavailable = true;
  await poll(client, true);
  await heading("We couldn’t refresh the status.");
  unavailable = false;
  fireEvent.click(screen.getByRole("button", { name: "Check status" }));
  await waitFor(() => expect(box()).toHaveValue("about round two"));
  expect(notes()).toEqual(["about round one"]);
  current = version(3);
  await poll(client, true);
  await screen.findByRole("button", { name: "Review round 3" });
  expect(notes()).toEqual(["about round one", "about round two"]);
});

it("catches the lists up after a decision confirmed once the reader has left the page", async () => {
  const client = clientForPage();
  const page = (open: boolean) => <QueryClientProvider client={client}>
    <MemoryRouter><ApprovalsNavLabel />{open && <ApprovalsPage />}</MemoryRouter>
  </QueryClientProvider>;
  const view = render(page(true));
  await note();
  await screen.findByLabelText("1 waiting");
  let finish!: () => void;
  answer = () => new Promise<Response>(resolve => {
    finish = () => { decided("approved"); resolve(Response.json(current)); };
  });
  fireEvent.click(approve()!);
  view.rerender(page(false));
  const invalidated = vi.spyOn(client, "invalidateQueries");
  await act(async () => { finish(); });
  await waitFor(() => expect(screen.queryByLabelText("1 waiting")).toBeNull());
  expect(invalidated).toHaveBeenCalledWith({ queryKey: ["config"] });
});

it("does nothing with an answer that arrives after another account signed in", async () => {
  const client = clientForPage();
  const page = (open: boolean) => <QueryClientProvider client={client}>
    <MemoryRouter><ApprovalsNavLabel />{open && <ApprovalsPage />}</MemoryRouter>
  </QueryClientProvider>;
  const view = render(page(true));
  await note();
  let finish!: () => void;
  answer = () => new Promise<Response>(resolve => {
    finish = () => { decided("approved"); resolve(Response.json(current)); };
  });
  fireEvent.click(approve()!);
  view.rerender(page(false));
  localStorage.setItem("uw.session.token", "another account");
  const invalidated = vi.spyOn(client, "invalidateQueries");
  await act(async () => { finish(); });
  expect(invalidated).not.toHaveBeenCalled();
});

it("draws score settings that fail to load as failed", async () => {
  current.kind = "score_settings";
  settingsDown = true;
  show(false);
  const check = await screen.findByRole("button", { name: "Check settings" });
  expect(check.closest("[data-notice]")).toHaveAttribute("data-notice", "failed");
  expect(screen.getByText(/Could not load the current score settings/)).toBeVisible();
  expect(approve()).toBeNull();
});

it("says nothing changed when a failed read is checked and the same round waits", async () => {
  const { client } = show(true);
  await note();
  unavailable = true;
  await poll(client, true);
  await heading("We couldn’t refresh the status.");
  unavailable = false;
  fireEvent.click(screen.getByRole("button", { name: "Check status" }));
  await waitFor(() => expect(approve()).toBeEnabled());
  expect(screen.queryByRole("heading", { level: 3 })).toBeNull();
});

it("still asks for a new round to be reviewed after a read of it fails", async () => {
  const { client } = show(true);
  await note();
  current = version(2);
  await poll(client, true);
  await screen.findByRole("button", { name: "Review round 2" });
  for (let failures = 0; failures < 2; failures++) {
    unavailable = true;
    await poll(client, true);
    await heading("We couldn’t refresh the status.");
    unavailable = false;
    fireEvent.click(screen.getByRole("button", { name: "Check status" }));
    await heading("An approval changed. Review round 2 before deciding.");
    expect(approve()).toBeDisabled();
  }
  expect(screen.getByRole("button", { name: "Review round 2" })).toBeVisible();
});

it("puts a row that left the list but still waits back in the count, with its comment", async () => {
  const { client } = show(false);
  const field = await note();
  field.focus();
  fireEvent.change(field, { target: { value: "still here" } });
  listed = false;
  await poll(client);
  await waitFor(() => expect(reads).toBe(1));
  await waitFor(() => expect(box()).toHaveFocus());
  expect(box()).toHaveValue("still here");
  expect(screen.getByLabelText("1 waiting")).toBeVisible();
  expect(screen.queryByRole("heading", { level: 3 })).toBeNull();
});

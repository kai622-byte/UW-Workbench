import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { session, type Me, type NeedsYou, type NeedsYouFile } from "@/lib/api";
import { AuthProvider, useAuth } from "@/lib/auth";
import { WorkQueuePage } from "@/pages/WorkQueue";
import { kinds } from "@/test/marks";
import { nexts } from "@/test/next";

const underwriter: Me = {
  id: "u1",
  name: "Priya Example",
  title: null,
  email: "priya@quillfeather.example",
  roles: [{ key: "underwriter", name: "Underwriter (from data)" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Quillfeather Insurance Company" },
  permissions: ["submission:read", "submission:claim"],
};

const file = (n: number, group: NeedsYouFile["group"], over: Partial<NeedsYouFile> = {}): NeedsYouFile => ({
  id: `s${n}`, reference: `SUB-2026-0000${n}`, insured: `Insured ${n} LLC`, stage: "in_review", group,
  fresh: false, title: "In review", text: "Last change on Dec 29", also: [], effective_date: "2027-02-01",
  score: "50.00", score_state: "scored", score_label: "preliminary", structure: 2, tier: "considered",
  waits: false, work: [], looked: false, new: false, failed: false, running: false, at: null, ...over,
});
const due = file(1, "needs_you", {
  title: "Past its date", text: "Waiting on the broker for loss runs · due 2 days ago", also: ["effective in 3 days"],
});
const soon = file(2, "needs_you", { title: "Effective soon", text: "Effective today", effective_date: null, tier: null, score_state: null });
const waits = file(3, "waiting", { waits: true, title: "Waiting on the broker", text: "For loss runs · since Dec 21 · due Jan 6" });
const fresh = file(4, "moving", { stage: "triaged", fresh: true, title: "Not started yet", text: "Assigned to you on Dec 29" });
const moving = file(5, "moving");
/** Their own pages lead back to the queue, though the date or the work on them stays: the first was looked at today. */
const done = file(7, "needs_you", { stage: "ready_for_rating", title: "Past its date", work: ["past_due"], looked: true });
const asks = file(8, "needs_you", { waits: true, title: "Effective soon" });

let me: Me;
let answer: NeedsYou;
let fails: boolean;
let pending: boolean;
let media: string[];
let client: QueryClient;
let asked: URL[];

const standing = (...files: NeedsYouFile[]): NeedsYou => ({
  on: true, today: "2026-12-31", files, unassigned: 7, quiet_days: 5,
  tabs: [
    { key: "arriving", label: "Arriving", count: 1 },
    { key: "to_work", label: "To work", count: 1 },
    { key: "waiting", label: "Waiting on broker", count: 2 },
    { key: "bound", label: "Bound", count: 3 },
  ],
});

beforeEach(() => {
  me = underwriter;
  answer = standing(due, soon, waits, fresh, moving);
  fails = pending = false;
  media = [];
  asked = [];
  session.set("test-token");
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: media.includes(query), addEventListener: vi.fn(), removeEventListener: vi.fn(),
  }));
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), "http://localhost");
    asked.push(url);
    if (url.pathname === "/api/submissions/needs-you" && pending) return new Promise<Response>(() => {});
    if (url.pathname === "/api/submissions/needs-you" && fails)
      return new Response(JSON.stringify({ detail: "The database does not answer" }), { status: 503 });
    const results = { items: [], total: 0, page: 1, page_size: 50 };
    const body =
      url.pathname === "/api/me" ? me
      : url.pathname === "/api/views" ? [{
        id: "old", name: "Quarries", created_at: "2026-12-01T13:00:00Z", state: { q: "quarry" },
      }]
      : url.pathname === "/api/submissions/needs-you" ? answer
      : url.pathname === "/api/submissions/queue"
        ? { filters: null, tabs: answer.tabs, tab: url.searchParams.get("tab") ?? "to_work", results, underwriter_id: null, sort: "priority", industries: [] }
      : results;
    return new Response(JSON.stringify(body));
  }));
});
afterEach(() => vi.unstubAllGlobals());

/** The app shows a page only once it knows who has signed in. */
const SignedIn = () => (useAuth().user ? <WorkQueuePage /> : null);
const Address = () => <output data-testid="address">{useLocation().search}</output>;
const address = () => screen.getByTestId("address").textContent;

function open(path = "/queue", kept?: QueryClient) {
  client = kept ?? new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Address />
        <AuthProvider><SignedIn /></AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
/** The next answer has these files. */
async function now(...files: NeedsYouFile[]) {
  answer = standing(...files);
  await act(() => client.invalidateQueries({ queryKey: ["submissions"] }));
}
const names = (list = "Needs you") =>
  within(screen.getByRole("table", { name: list })).getAllByRole("link").map((link) => link.textContent!.replace("Next", ""));

/** What the line above the list tells a screen reader, and mostly everyone. */
const line = () => document.querySelector("[data-files]")!.previousElementSibling as HTMLElement;
/** The line's button, while the list stands still although a newer answer is there. */
const offer = () => screen.queryByRole("button", { name: /^(Update the list|Show (it|them))$/ });

describe("the work queue's first view", () => {
  it("opens with the files that need the reader, why, and Next at the first name", async () => {
    open();
    const table = await screen.findByRole("table", { name: "Needs you" });
    const [head, first, second] = within(table).getAllByRole("row");
    expect(head!.textContent).toBe("Why it needs youInsuredScoreTierEffective");
    expect(first).toHaveTextContent("Past its dateWaiting on the broker for loss runs · due 2 days agoAlso: effective in 3 days");
    expect(first).toHaveTextContent("50PreliminaryConsideredFeb 1, 2027");
    expect(second).toHaveTextContent("Insured 2 LLCNot scoredunknownunknown");
    expect(within(first!).getByRole("link")).toHaveAttribute("href", "/submissions/s1");
    expect(nexts()).toEqual(["Insured 1 LLC"]);
    expect(screen.getByText(/open files are assigned/).closest("p")).toHaveTextContent(
      "5 open files are assigned to you: 2 need you · 1 waiting on others · 2 moving. 7 files ready to start are assigned to nobody",
    );
    expect(screen.getByRole("link", { name: "7 files ready to start are assigned to nobody" })).toHaveAttribute(
      "href", "/queue?tab=to_work&underwriter=unassigned",
    );
    expect(screen.getByText("News leaves when you open the file. Work leaves when it is done.")).toBeVisible();
    // The stage views are not asked for until somebody opens one.
    expect(asked.some((url) => url.pathname === "/api/submissions/queue")).toBe(false);
  });

  it("folds what waits on others and what moves, and keeps a group as the reader left it", async () => {
    const first = open();
    const others = await screen.findByRole("button", { name: /^Waiting on others/ });
    expect(others).toHaveTextContent("Waiting on others 1Nothing for you to do. A file comes up above as soon as it needs you, for example when its date passes.");
    const group = screen.getByRole("button", { name: /^Moving/ });
    expect(group).toHaveTextContent(
      "Moving 2In hand, nothing due. 1 not started yet.",
    );
    expect(group).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(group);
    expect(names("Moving")).toEqual(["Insured 4 LLC", "Insured 5 LLC"]);
    expect(screen.getAllByRole("columnheader", { name: "Where it stands" })).toHaveLength(1);
    expect(nexts()).toEqual(["Insured 1 LLC"]);
    // Half an hour in a file, and the group is still open.
    vi.useFakeTimers({ shouldAdvanceTime: true });
    first.unmount();
    await act(() => vi.advanceTimersByTimeAsync(30 * 60_000));
    vi.useRealTimers();
    open("/queue", client);
    expect(await screen.findByRole("table", { name: "Moving" })).toBeVisible();
    expect(screen.queryByRole("table", { name: "Waiting on others" })).not.toBeInTheDocument();
  });

  it("cannot open a group without a file", async () => {
    answer = standing(due);
    open();
    expect(await screen.findByRole("button", { name: "Moving 0" })).toBeDisabled();
    expect(screen.getByText("1 open file is assigned to you:").closest("p")).toHaveTextContent("1 needs you · 0 waiting on others · 0 moving.");
  });

  it("goes to a stage view and back, and only the first view has the triangle", async () => {
    open();
    const own = await screen.findByRole("navigation", { name: "Your files" });
    expect(within(own).getByRole("button")).toHaveAttribute("aria-current", "page");
    expect(own.querySelector("svg")).not.toBeNull();
    const stages = screen.getByRole("navigation", { name: "Queue tabs" });
    expect(stages).toHaveTextContent("Arriving 1To work 1Waiting on broker 2");
    expect(stages.querySelector("svg")).toBeNull();
    await userEvent.click(within(stages).getByRole("button", { name: /Waiting on broker/ }));
    expect(address()).toBe("?tab=waiting");
    expect(await screen.findByRole("navigation", { name: "Your files" })).toHaveTextContent("Needs you 2");
    expect(screen.queryByRole("table", { name: "Needs you" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Needs you/ }));
    expect(address()).toBe("");
    expect(await screen.findByRole("table", { name: "Needs you" })).toBeVisible();
  });

  it.each(["ready", "pending", "failed"])("keeps the stage view when its last filter goes and the first answer is %s", async state => {
    pending = state === "pending";
    fails = state === "failed";
    open("/queue?q=quarry");
    const search = await screen.findByRole("textbox", { name: /^Search/ });
    await screen.findByRole("navigation", { name: "Queue tabs" });
    await userEvent.clear(search);
    await waitFor(() => expect(address()).toBe("?tab=to_work"));
    expect(screen.queryByRole("table", { name: "Needs you" })).not.toBeInTheDocument();
    expect(search).toBeVisible();
  });

  it("keeps a saved view without a tab selected on To work", async () => {
    open("/queue?tab=waiting");
    await userEvent.click(await screen.findByRole("button", { name: "View options" }));
    const views = screen.getByRole("combobox", { name: "Saved views" });
    await userEvent.selectOptions(views, await screen.findByRole("option", { name: "Quarries" }));
    await waitFor(() => expect(address()).toContain("tab=to_work"));
    expect(views).toHaveValue("old");
    expect(screen.getByRole("button", { name: "Delete view" })).toBeVisible();
  });

  it("keeps the folds in memory without asking for them", async () => {
    const error = vi.spyOn(console, "error");
    try {
      open();
      await userEvent.click(await screen.findByRole("button", { name: /^Moving/ }));
      expect(screen.getByRole("table", { name: "Moving" })).toBeVisible();
      expect(error.mock.calls.flat().join(" ")).not.toContain("queue-fold");
    } finally {
      error.mockRestore();
    }
  });

  it("searches everybody's files, open and closed", async () => {
    open();
    await userEvent.type(await screen.findByRole("searchbox", { name: "Search all files" }), " quarry {Enter}");
    expect(address()).toBe("?tab=all&underwriter=anyone&q=quarry");
  });

  it("puts every other view in one choice where the window is small", async () => {
    media = ["(width < 74rem)"];
    open();
    const other = await screen.findByRole("combobox", { name: "Other views" });
    expect(within(other).getAllByRole("option").map((option) => option.textContent)).toEqual(
      ["Other views", "Arriving 1", "To work 1", "Waiting on broker 2", "Bound 3", "All 7"],
    );
    expect(screen.queryByRole("navigation", { name: "Queue tabs" })).not.toBeInTheDocument();
    const first = within(screen.getByRole("table", { name: "Needs you" })).getAllByRole("row")[1]!;
    expect(within(first).getAllByRole("cell")).toHaveLength(1);
    expect(first).toHaveTextContent("Insured 1 LLCNext50PreliminaryConsideredFeb 1, 2027");
    await userEvent.selectOptions(other, "all");
    expect(address()).toBe("?tab=all");
    expect(await screen.findByRole("combobox", { name: "Other views" })).toHaveValue("all");
  });
});

describe("where Next stands", () => {
  const news = { new: true, title: "Broker replied", at: "2026-12-30T13:00:00Z" };

  it.each([
    ["passes over a file that is handed off and was looked at today", [done, due], ["Insured 1 LLC"]],
    ["stands at it once a day, for the work on it", [{ ...done, looked: false }, due], ["Insured 7 LLC"]],
    ["stands at it also where it waits on somebody else besides", [{ ...done, looked: false, waits: true, work: ["follow_up_ready"] }, due], ["Insured 7 LLC"]],
    ["passes over a file that waits on somebody else", [asks, due], ["Insured 1 LLC"]],
    ["stands at a file handed off with something new", [{ ...done, ...news }, due], ["Insured 7 LLC"]],
    ["stands at a file that waits with something new", [{ ...asks, ...news }, due], ["Insured 8 LLC"]],
    ["passes over several, and stands at one", [done, asks, soon, due, moving], ["Insured 2 LLC"]],
    ["stands nowhere where all lead back", [done, asks], []],
    ["does not go on with one under Waiting on others", [done, waits], []],
  ])("%s", async (_, files, words) => {
    answer = standing(...files);
    open();
    expect(await screen.findByRole("table", { name: "Needs you" })).toBeVisible();
    expect(names()).toEqual(files.filter((f) => f.group === "needs_you").map((f) => f.insured));
    expect(nexts()).toEqual(words);
    expect(screen.queryByText(/^You could/)).not.toBeInTheDocument();
  });

  it.each([
    ["start", fresh, "Insured 4 LLC"],
    ["go on", moving, "Insured 5 LLC"],
  ])("goes on below the list where every file in it leads back: %s", async (way, first, insured) => {
    answer = standing(done, asks, { ...done, id: "s9", group: "moving" }, first);
    open();
    expect(await screen.findByText(new RegExp(`^You could ${way} with`))).toHaveTextContent(insured);
    expect(nexts()).toEqual([insured]);
    // These two files do need them.
    expect(screen.queryByText(/None of your files needs you/)).not.toBeInTheDocument();
  });

  it("stays where it is while the list is held, and moves with it", async () => {
    media = ["(pointer: coarse)"];
    answer = standing(due, soon);
    open();
    await screen.findByRole("table", { name: "Needs you" });
    await now({ ...due, waits: true }, soon);
    expect(await screen.findByRole("button", { name: "Update the list" })).toBeVisible();
    expect(nexts()).toEqual(["Insured 1 LLC"]);
    await userEvent.click(screen.getByRole("button", { name: "Update the list" }));
    expect(nexts()).toEqual(["Insured 2 LLC"]);
  });
});

describe("while nothing needs the reader", () => {
  it("says so, and what could be started", async () => {
    answer = standing(fresh, moving);
    open();
    expect(await screen.findByText("None of your files needs you right now.")).toBeVisible();
    expect(screen.getByText(/A file comes up here/)).toHaveTextContent("A file comes up here when the broker replies or another email arrives, when an AI check ends, when a date passes or is close, or when nothing has moved for 5 working days.");
    expect(screen.getByText(/^You could start with/)).toHaveTextContent("Insured 4 LLC");
    expect(nexts()).toEqual(["Insured 4 LLC"]);
    expect(screen.getByText(/^News leaves/)).toHaveClass("invisible");
    expect(screen.getByRole("button", { name: "Needs you 0" }).querySelector("svg")).toBeNull();
  });

  it.each([
    ["in review", moving, "Insured 5 LLC"],
    ["to work, with somebody's note", file(6, "moving", { stage: "triaged", title: "To work" }), "Insured 6 LLC"],
  ])("goes on with a file in hand when none is left to start: %s", async (_, begun, insured) => {
    answer = standing(begun);
    open();
    expect(await screen.findByText(/^You could go on with/)).toHaveTextContent(insured);
    expect(screen.getByRole("button", { name: /^Moving/ })).toHaveTextContent(/^Moving 1In hand, nothing due\.$/);
  });

  it.each([
    [[waits], "Your one file is waiting on others."],
    [[waits, { ...waits, id: "s9" }], "Both of your files are waiting on others."],
  ])("says that all wait on others, and points at nothing", async (files, words) => {
    answer = standing(...files);
    open();
    expect(await screen.findByText(words)).toBeVisible();
    expect(nexts()).toEqual([]);
  });

  it("tells somebody without a file how one comes to them", async () => {
    answer = standing();
    open();
    expect((await screen.findByText("No open file is assigned to you.")).parentElement).toHaveTextContent(
      "A file comes to you when somebody assigns it to you, or when you upload its email under Intake and choose “Assign to me”.",
    );
    expect(screen.getByRole("link", { name: "Show everyone's files" })).toHaveAttribute("href", "/queue?underwriter=anyone");
    expect(screen.queryByText(/assigned to you:/)).not.toBeInTheDocument();
  });

  const handed = (n: number, group: NeedsYouFile["group"] = "moving") =>
    file(n, group, { stage: "ready_for_rating", title: "Ready for rating", text: "Since Dec 31" });

  it("never leads back to a file that is handed off", async () => {
    answer = standing(handed(7), moving, handed(8));
    open();
    expect(await screen.findByText(/^You could go on with/)).toHaveTextContent("Insured 5 LLC");
    expect(nexts()).toEqual(["Insured 5 LLC"]);
    expect(screen.getByRole("button", { name: /^Moving/ })).toHaveTextContent("Moving 3In hand, nothing due. 2 handed off.");
  });

  it.each([
    ["some of each", [fresh, handed(7), handed(8)], "In hand, nothing due. 1 not started yet, 2 handed off."],
    ["only not started", [fresh, moving], "In hand, nothing due. 1 not started yet."],
    ["only handed off", [moving, handed(7)], "In hand, nothing due. 1 handed off."],
    ["neither", [moving], "In hand, nothing due."],
  ])("counts in the folded line only what there is: %s", async (_, files, words) => {
    answer = standing(due, ...files);
    open();
    expect((await screen.findByRole("button", { name: /^Moving/ })).textContent).toBe(`Moving ${files.length}${words}`);
  });

  it.each([
    ["one", [handed(7)], "Your one file is handed off.", "It comes back here when the broker replies"],
    ["both", [handed(7), handed(8, "waiting")], "Both of your files are handed off.", "One comes back here when the broker replies"],
    ["all", [handed(7), handed(8, "waiting"), handed(9)], "All 3 of your files are handed off.", "One comes back here when the broker replies"],
  ])("says that %s is handed off, and Next stands nowhere", async (_, files, title, words) => {
    answer = standing(...files);
    open();
    expect(await screen.findByText(title)).toBeVisible();
    expect(screen.getByText(/^Nothing to do right now/)).toHaveTextContent(words);
    expect(nexts()).toEqual([]);
  });

  it("tells those that wait from those handed off", async () => {
    answer = standing(waits, handed(7));
    open();
    expect(await screen.findByText("1 of your files is waiting on others, 1 handed off.")).toBeVisible();
    expect(nexts()).toEqual([]);
  });
});

describe("the list while it is in use", () => {
  async function held(words: string, ...files: NeedsYouFile[]) {
    vi.useFakeTimers();
    try {
      await now(...files);
      // Let the answer reach the page, then outlast both an immediate and a delayed update.
      await act(() => vi.advanceTimersByTimeAsync(10));
      await act(() => vi.advanceTimersByTimeAsync(2_000));
      expect(screen.getByText(words)).toBeVisible();
      expect(names()).toEqual(["Insured 1 LLC", "Insured 2 LLC"]);
    } finally {
      vi.useRealTimers();
    }
  }

  it("takes a newer answer at once when nobody is in it", async () => {
    open();
    await screen.findByRole("table", { name: "Needs you" });
    await now(soon, waits);
    await waitFor(() => expect(names()).toEqual(["Insured 2 LLC"]));
    // Nothing is left to click, and a screen reader hears what has moved.
    expect(offer()).toBeNull();
    expect(line()).toHaveTextContent("Insured 1 LLC no longer needs you.");
  });

  it("moves no row under a finger until the reader asks, while the number is already the new one", async () => {
    media = ["(pointer: coarse)"];
    open();
    await screen.findByRole("table", { name: "Needs you" });
    await held("Insured 1 LLC no longer needs you.", soon, waits);
    expect(screen.getByRole("button", { name: "Needs you 1" })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Update the list" }));
    expect(names()).toEqual(["Insured 2 LLC"]);
    expect(offer()).toBeNull();
    await waitFor(() => expect(screen.getByRole("link", { name: "Insured 2 LLC" })).toHaveFocus());
  });

  it("holds under the pointer, and follows a second after it has gone", async () => {
    let over = true;
    const matches = Element.prototype.matches;
    vi.spyOn(Element.prototype, "matches").mockImplementation(function (this: Element, selector) {
      return selector === ":hover" ? over : matches.call(this, selector);
    });
    open();
    const table = await screen.findByRole("table", { name: "Needs you" });
    try {
      await held("Insured 1 LLC no longer needs you.", soon, waits);
      vi.useFakeTimers();
      over = false;
      fireEvent.pointerLeave(table.closest("[data-files]")!.parentElement!);
      await act(() => vi.advanceTimersByTimeAsync(999));
      expect(names()).toEqual(["Insured 1 LLC", "Insured 2 LLC"]);
      await act(() => vi.advanceTimersByTimeAsync(1));
      expect(names()).toEqual(["Insured 2 LLC"]);
    } finally {
      vi.useRealTimers();
      vi.restoreAllMocks();
    }
  });

  it.each(["pointerLeave", "blur"] as const)("tells nobody of a change when there was none: %s", async (left) => {
    open();
    const table = await screen.findByRole("table", { name: "Needs you" });
    const area = table.closest("[data-files]")!.parentElement!;
    vi.useFakeTimers();
    try {
      fireEvent.pointerEnter(area);
      fireEvent[left](left === "blur" ? within(table).getAllByRole("link")[0]! : area);
      await act(() => vi.advanceTimersByTimeAsync(2_000));
      expect(line()).toHaveTextContent(/^News leaves when you open the file. Work leaves when it is done.$/);
    } finally {
      vi.useRealTimers();
    }
  });

  it("takes the first new answer after a visit to a file at once: nobody has aimed at a row yet", async () => {
    media = ["(pointer: coarse)"];
    const before = open();
    await screen.findByRole("table", { name: "Needs you" });
    before.unmount();
    answer = standing(soon, waits);
    open("/queue", client);
    expect(await screen.findByRole("table", { name: "Needs you" })).toBeVisible();
    await waitFor(() => expect(names()).toEqual(["Insured 2 LLC"]));
    expect(offer()).toBeNull();
    // From then on it stands still.
    await now(waits);
    expect(await screen.findByText("Insured 2 LLC no longer needs you.")).toBeVisible();
  });

  it("asks again every ten seconds, and not in a hidden tab", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const count = () => asked.filter((url) => url.pathname === "/api/submissions/needs-you").length;
      open();
      await screen.findByRole("table", { name: "Needs you" });
      expect(count()).toBe(1);
      answer = standing(soon);
      await act(() => vi.advanceTimersByTimeAsync(10_000));
      await waitFor(() => expect(names()).toEqual(["Insured 2 LLC"]));
      expect(count()).toBe(2);
      const tab = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
      await act(() => vi.advanceTimersByTimeAsync(60_000));
      expect(count()).toBe(2);
      tab.mockReturnValue("visible");
      act(() => void window.dispatchEvent(new Event("visibilitychange")));
      await waitFor(() => expect(count()).toBe(3));
      await now(due);
      expect(count()).toBe(4);
    } finally {
      vi.useRealTimers();
      vi.restoreAllMocks();
    }
  });

  it("holds while the keyboard is in it", async () => {
    open();
    await screen.findByRole("table", { name: "Needs you" });
    const target = screen.getByRole("link", { name: /Insured 2/ });
    for (let i = 0; i < 20 && target !== document.activeElement; i++) await userEvent.tab();
    expect(target).toHaveFocus();
    await held("2 files no longer need you.", waits);
    expect(target).toHaveFocus();
  });
});

describe("what came back and what the workbench is doing", () => {
  const at = () => new Date(Date.now() - 3 * 60_000).toISOString();
  const replied = (n: number, over: Partial<NeedsYouFile> = {}) =>
    file(n, "needs_you", { title: "Broker replied", text: "4 documents arrived", new: true, at: at(), ...over });
  const failed = file(7, "needs_you", {
    title: "AI check failed", text: "It took more than 10 minutes and was ended · nothing on the file has changed", failed: true, at: at(),
  });
  const checks = file(8, "waiting", { title: "AI check running", text: "Started", running: true, at: at() });

  it("marks news as new and a failure as failed, each with its time", async () => {
    answer = standing(replied(6, { also: ["missing: loss runs"] }), failed, due);
    open();
    const table = await screen.findByRole("table", { name: "Needs you" });
    const [, news, work, old] = within(table).getAllByRole("row");
    expect(news).toHaveTextContent("Broker repliedNew4 documents arrived · 3 minutes agoAlso: missing: loss runs");
    expect(within(news!).getByText("Broker replied").closest(".font-semibold")).not.toBeNull();
    expect(work).toHaveTextContent("AI check failedIt took more than 10 minutes and was ended · nothing on the file has changed · 3 minutes ago");
    expect(within(work!).getByText("AI check failed").closest(".font-semibold")).toBeNull();
    expect(within(work!).queryByText("New")).toBeNull();
    expect(kinds(table)).toEqual(["failed"]);
    expect(within(old!).queryByText("New")).toBeNull();
  });

  it("counts the time on without a new answer", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      answer = standing(replied(6));
      open();
      expect(await screen.findByText(/3 minutes ago/)).toBeVisible();
      await act(() => vi.advanceTimersByTimeAsync(60_000));
      expect(screen.getByText(/4 minutes ago/)).toBeVisible();
    } finally {
      vi.useRealTimers();
    }
  });

  it("says which checks run, in the folded line and in the row", async () => {
    answer = standing(due, checks, waits);
    open();
    const others = await screen.findByRole("button", { name: /^Waiting on others/ });
    expect(others).toHaveTextContent(
      "Waiting on others 21 AI check running · Nothing for you to do. A file comes up above as soon as it needs you, for example when its date passes.",
    );
    await userEvent.click(others);
    const [, first] = within(screen.getByRole("table", { name: "Waiting on others" })).getAllByRole("row");
    expect(first).toHaveTextContent("AI check runningStarted 3 minutes agoInsured 8 LLC");
    expect(first!.querySelectorAll('[data-mark="progress"]')).toHaveLength(3);
  });

  it.each([
    ["beside what else there is", ["effective in 3 days"], "Also: effective in 3 days · AI check running"],
    ["alone", [], "Also: AI check running"],
  ])("names a check that runs again beside the reason a file is there for: %s", async (_, also, words) => {
    answer = standing({ ...due, also, running: true });
    open();
    expect((await screen.findByText(/^Also:/)).textContent).toBe(words);
  });

  it.each([
    ["one file", () => [replied(6)], "Insured 6 LLC is back: Broker replied, 4 documents arrived.", "Show it"],
    ["an email nobody waited for", () => [replied(6, { title: "Email arrived", text: "With 2 documents" })],
      "Insured 6 LLC is back: Email arrived, with 2 documents.", "Show it"],
    ["one that failed", () => [failed],
      "Insured 7 LLC is back: AI check failed, it took more than 10 minutes and was ended, nothing on the file has changed.", "Show it"],
    ["more than one", () => [replied(6), failed], "2 files are back. The newest: Insured 6 LLC, Broker replied.", "Show them"],
  ])("says what has come back while the list stands still: %s", async (_, came, words, button) => {
    media = ["(pointer: coarse)"];
    open();
    await screen.findByRole("table", { name: "Needs you" });
    const more = came();
    await now(...more, due, soon, waits);
    await waitFor(() => expect(line()).toHaveTextContent(words));
    expect(names()).toEqual(["Insured 1 LLC", "Insured 2 LLC"]);
    await userEvent.click(screen.getByRole("button", { name: button }));
    expect(names().slice(0, more.length)).toEqual(more.map((f) => f.insured));
    expect(offer()).toBeNull();
  });

  it("names the one that came last, wherever it stands in the list, and leads to it", async () => {
    media = ["(pointer: coarse)"];
    const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();
    const given = (n: number, minutes: number) => replied(n, { title: "Assigned to you", text: "By Halima Osei", at: ago(minutes) });
    open();
    await screen.findByRole("table", { name: "Needs you" });
    await now(due, soon, given(6, 9), given(7, 2), given(9, 5), waits);
    await waitFor(() => expect(line()).toHaveTextContent("3 files are back. The newest: Insured 7 LLC, Assigned to you."));
    await userEvent.click(screen.getByRole("button", { name: "Show them" }));
    await waitFor(() => expect(screen.getByRole("link", { name: "Insured 7 LLC" })).toHaveFocus());
  });

  it("leads to the file that is back where another one stands first, and says it once", async () => {
    let over = false;
    const matches = Element.prototype.matches;
    vi.spyOn(Element.prototype, "matches").mockImplementation(function (this: Element, selector) {
      return selector === ":hover" ? over : matches.call(this, selector);
    });
    try {
      const old = replied(6);
      answer = standing(old, due);
      open();
      await screen.findByRole("table", { name: "Needs you" });
      await now(old);
      await waitFor(() => expect(line()).toHaveTextContent("Insured 1 LLC no longer needs you."));
      over = true;
      await now(old, soon);
      await waitFor(() => expect(line()).toHaveTextContent("Insured 2 LLC is back: Effective soon, effective today."));
      await userEvent.click(screen.getByRole("button", { name: "Show it" }));
      expect(names()).toEqual(["Insured 6 LLC", "Insured 2 LLC"]);
      await waitFor(() => expect(screen.getByRole("link", { name: "Insured 2 LLC" })).toHaveFocus());
      // Nor is what was said before it read out again.
      expect(line()).toHaveTextContent(/^News leaves when you open the file. Work leaves when it is done.$/);
    } finally {
      vi.restoreAllMocks();
    }
  });

  it.each(["revised_application.xlsx", "Application 2.pdf"])("keeps the name %s as it is written, in the row and in the line", async (name) => {
    media = ["(pointer: coarse)"];
    const text = `${name} differs from the file in 1 value: federal tax ID`;
    const differs = file(7, "needs_you", { title: "1 item needs attention", text });
    answer = standing(due, differs, replied(6, { text: "", at: new Date(Date.now() - 180_000).toISOString() }));
    open();
    await screen.findByRole("table", { name: "Needs you" });
    expect(screen.getByText(text)).not.toHaveClass("first-letter:uppercase");
    // A time alone is a sentence of ours.
    expect(screen.getByText("3 minutes ago")).toHaveClass("first-letter:uppercase");
    cleanup();
    answer = standing(due);
    open();
    await screen.findByRole("table", { name: "Needs you" });
    await now(due, differs);
    await waitFor(() => expect(line()).toHaveTextContent(`Insured 7 LLC is back: 1 item needs attention, ${text}.`));
  });

  it("says that a file already in the list has news again, but not that its days went on", async () => {
    media = ["(pointer: coarse)"];
    const old = replied(6);
    answer = standing(old, due);
    open();
    await screen.findByRole("table", { name: "Needs you" });
    await now(old, { ...due, text: "Waiting on the broker for loss runs · due 3 days ago" });
    await waitFor(() => expect(line()).toHaveTextContent("The list has changed."));
    await now({ ...old, title: "AI check done", text: "Score 62, now 58", at: new Date().toISOString() }, due);
    await waitFor(() => expect(line()).toHaveTextContent("Insured 6 LLC is back: AI check done, score 62, now 58."));
  });
});

describe("when the answer does not come", () => {
  it("says so, and offers the stage views", async () => {
    fails = true;
    open();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load your files: The database does not answer");
    expect(screen.getByRole("link", { name: "Open To work" })).toHaveAttribute("href", "/queue?tab=to_work");
    fails = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("table", { name: "Needs you" })).toBeVisible();
  });

  it("keeps the last list and says since when", async () => {
    open();
    await screen.findByRole("table", { name: "Needs you" });
    fails = true;
    await now();
    expect(await screen.findByText(/^Not up to date since \d{1,2}:\d\d [AP]M\. Trying again\.$/)).toBeVisible();
    expect(names()).toEqual(["Insured 1 LLC", "Insured 2 LLC"]);
  });
});

describe("who has no such view", () => {
  it.each([
    ["somebody who takes no files", () => { me = { ...underwriter, permissions: ["submission:read", "submission:assign"] }; }],
    ["everybody while file status and follow-ups are off", () => { answer = { ...standing(), on: false }; }],
  ])("opens the stage views as before for %s", async (_, arrange) => {
    arrange();
    open();
    const stages = await screen.findByRole("navigation", { name: "Queue tabs" });
    expect(stages.querySelectorAll("svg")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: /^Needs you/ })).not.toBeInTheDocument();
    expect(address()).toBe("");
  });
});

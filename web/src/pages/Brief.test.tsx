import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { userEvent } from "@testing-library/user-event";

import { session, type Brief, type Clock, type FollowUp, type StandingFile } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { BriefPage } from "@/pages/Brief";

const clock: Clock = {
  today: "2026-11-20",
  real_today: "2026-11-19",
  timezone: "America/New_York",
  can_set: false,
};
let brief: Brief;
let openedCalls: string[];
let copiedCalls: string[];
/** What a refused copy gives back: the new text, or null when nothing is left to ask. */
let refused: FollowUp | null | undefined;
let permissions: string[] = ["submission:read"];

const me = {
  id: "u1",
  name: "Priya Raman",
  title: null,
  email: "priya@quillfeather.example",
  roles: [{ key: "underwriter", name: "Underwriter" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Quillfeather Insurance Company" },
  get permissions() {
    return permissions;
  },
};

const followUp: FollowUp = {
  id: "f1",
  contact: "Dana Reyes at Calloway Risk",
  written_for: "Priya Raman",
  body: "Subject: Following up: Northgate Bakery (SUB-2026-00398)\n\nHello Dana,",
  written_at: "2026-11-20T11:00:00Z",
  copied_at: null,
  copied_by: null,
  removed: false,
  step: 1,
  files: [
    { submission_id: "s1", reference: "SUB-2026-00398", insured: "Northgate Bakery", step: 1, step_words: "first", items: [] },
    { submission_id: "s2", reference: "SUB-2026-00412", insured: "Harbor Freight Lines", step: 1, step_words: "first", items: [] },
  ],
};

function file(over: Partial<StandingFile>): StandingFile {
  return {
    submission_id: "s9",
    reference: "SUB-2026-00377",
    insured: "Pine Hollow Camps",
    stage: "in_review",
    stage_label: "In review",
    stage_days: 9,
    wait: null,
    effective_date: "2026-12-21",
    days_to_effective: 31,
    open_asks: 0,
    follow_up: { state: "none", step: null, copied_on: null, follow_up_id: null, text: null },
    attention: 0,
    marks: [],
    group: "moving",
    line: "In review, 9 working days · no wait recorded",
    detail: "effective in 31 days",
    unknown: [],
    ...over,
  };
}

beforeEach(() => {
  openedCalls = [];
  copiedCalls = [];
  refused = undefined;
  permissions = ["submission:read"];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (path === "/api/me") return new Response(JSON.stringify(me));
      if (path === "/api/clock") return new Response(JSON.stringify(clock));
      if (path === "/api/brief") return new Response(JSON.stringify(brief));
      if (path === "/api/follow-ups/f1/copied" && init?.method === "POST") {
        copiedCalls.push(path);
        const again = copiedCalls.length > 1 && refused;
        expect(JSON.parse(String(init.body))).toEqual({ body: (again || followUp).body });
        if (refused !== undefined && !again) return new Response(JSON.stringify({ code: "follow_up_changed", detail: "Changed", follow_up: refused }), { status: 409 });
        return new Response(JSON.stringify({ ...(again || followUp), copied_at: "2026-11-20T12:00:00Z" }));
      }
      if (path === "/api/follow-ups/f1" && (refused !== null || !copiedCalls.length))
        return new Response(JSON.stringify((copiedCalls.length && refused) || followUp));
      if (path.endsWith("/opened") && init?.method === "POST") {
        openedCalls.push(path);
        return new Response(JSON.stringify({ ...brief, opened_at: "2026-11-20T12:00:00Z" }));
      }
      return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderBrief() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/brief"]}>
        <AuthProvider>
          <Routes>
            <Route path="/brief" element={<BriefPage />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}

const base: Brief = {
  for_date: "2026-11-20",
  written: true,
  working_day: true,
  items: [],
  written_at: "2026-11-20T11:00:00Z",
  opened_at: null,
  earlier: [],
  standing: {},
};

describe("the brief", () => {
  it("lists today's items, each naming its submission, and marks the brief opened", async () => {
    brief = {
      ...base,
      items: [
        {
          kind: "stage",
          text: "SUB-2026-00007 was triaged",
          source: "event",
          submission_id: "s7",
          reference: "SUB-2026-00007",
          insured: "Larchmere Kitchen LLC",
          version_id: null,
          at: null,
        },
        {
          kind: "approval",
          text: "Version 4 of the appetite rules waits for your approval",
          source: "approval",
          submission_id: null,
          reference: null,
          insured: null,
          version_id: "v4",
          at: null,
        },
      ],
    };
    renderBrief();
    expect(await screen.findByText("SUB-2026-00007 was triaged")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "SUB-2026-00007" })).toHaveAttribute("href", "/submissions/s7");
    expect(screen.getByText(/Larchmere Kitchen LLC/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Approvals" })).toHaveAttribute("href", "/approvals");
    expect(await screen.findByText(/Today is/)).toHaveTextContent("Quillfeather Insurance Company");
    await waitFor(() => expect(openedCalls).toEqual(["/api/brief/2026-11-20/opened"]));
    // Not a control for this person.
    expect(screen.queryByRole("button", { name: "Move today forward" })).not.toBeInTheDocument();
  });

  it("says so when a written brief has nothing in it", async () => {
    brief = { ...base };
    renderBrief();
    expect(await screen.findByText("Nothing new today.")).toBeInTheDocument();
  });

  it("says so when today's brief has not been written", async () => {
    brief = { ...base, written: false, written_at: null };
    renderBrief();
    expect(await screen.findByText("Today's brief has not been written yet.")).toBeInTheDocument();
  });

  it("says no brief is written on a weekend", async () => {
    brief = { ...base, written: false, written_at: null, working_day: false };
    renderBrief();
    expect(await screen.findByText(/No brief is written on a weekend/)).toBeInTheDocument();
    expect(openedCalls).toEqual([]);
  });

  it("offers to move today forward where the API allows it", async () => {
    brief = { ...base };
    Object.assign(clock, { can_set: true });
    renderBrief();
    expect(await screen.findByRole("button", { name: "Move today forward" })).toBeInTheDocument();
    expect(screen.getByLabelText("New today")).toHaveValue("2026-11-21");
    expect(screen.getByText(/A review-link control/)).toBeInTheDocument();
    Object.assign(clock, { can_set: false });
  });

  it("heads what is new with the day of the last brief", async () => {
    brief = { ...base, earlier: ["2026-11-19"] };
    renderBrief();
    expect(await screen.findByText("New since Thursday, Nov 19, 2026")).toBeInTheDocument();
  });

  it("shows where the files stand in three groups, marks only under Needs you", async () => {
    brief = {
      ...base,
      standing: {
        written_at: "2026-11-20T11:00:00Z",
        files: [
          file({
            group: "needs_you",
            marks: [{ kind: "nothing_moved", text: "nothing has moved for 6 working days" }],
          }),
          file({
            submission_id: "s10",
            reference: "SUB-2026-00366",
            insured: "Marlow Print Works",
            group: "waiting",
            line: "In review, 4 working days · waiting on the broker for loss runs, 5 days",
            detail: "2 things asked · first follow-up not yet due · effective in 40 days",
            marks: [{ kind: "effective_soon", text: "should not show" }],
          }),
          file({ submission_id: "s11", reference: "SUB-2026-00401", group: "moving", detail: "effective date unknown" }),
        ],
        counts: { needs_you: 1, waiting: 1, moving: 1 },
        unknown: { effective_date: 1 },
      },
    };
    renderBrief();
    const needs = await screen.findByRole("group", { name: "Needs you" });
    expect(needs).toHaveTextContent("nothing has moved for 6 working days");
    expect(needs).toHaveTextContent("1");
    const waits = screen.getByRole("group", { name: "Waiting on others" });
    expect(waits).toHaveTextContent("waiting on the broker for loss runs, 5 days");
    expect(waits).toHaveTextContent("first follow-up not yet due");
    expect(waits).not.toHaveTextContent("should not show");
    expect(screen.getByRole("group", { name: "Moving" })).toHaveTextContent("effective date unknown");
    expect(screen.getByText(/3 open files · 1 with the effective date unknown/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open these in the work queue" })).toHaveAttribute("href", "/queue");
    expect(screen.queryByText("Where the team's files stand")).not.toBeInTheDocument();
  });

  it("says not written that day for a brief written before the picture was kept", async () => {
    permissions = ["submission:read", "submission:assign"];
    brief = { ...base, items: [] };
    renderBrief();
    expect(await screen.findByText("Where your files stand")).toBeInTheDocument();
    expect(screen.getByText("Where the team's files stand")).toBeInTheDocument();
    expect(screen.getAllByText("Not written that day.")).toHaveLength(2);
  });

  it("gives a person who assigns the team's files, each opening the queue", async () => {
    permissions = ["submission:read", "submission:assign"];
    brief = {
      ...base,
      standing: {
        written_at: "2026-11-20T11:00:00Z",
        files: [],
        counts: { needs_you: 0, waiting: 0, moving: 0 },
        team: {
          underwriters: [
            { user_id: "u7", name: "R. Okafor", open: 14, needs_them: 5, on_the_broker: 6, nothing_moved: 1,
              past_a_date: 1, effective_soon: 2, to_copy: 1, unanswered: 1 },
          ],
          unassigned: [{ submission_id: "s15", reference: "SUB-2026-00415", insured: null }],
          unassigned_count: 3,
        },
      },
    };
    renderBrief();
    const table = await screen.findByRole("table", { name: "The team's files" });
    expect(table).toHaveTextContent("Nothing moved");
    expect(screen.getByRole("link", { name: "R. Okafor" })).toHaveAttribute("href", "/queue?underwriter=u7");
    expect(screen.getByRole("link", { name: "SUB-2026-00415" })).toBeInTheDocument();
    expect(screen.getByText(/and 2 more/)).toBeInTheDocument();
  });

  it("opens a follow-up in place, with its text and the files it covers, and copies it", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    brief = {
      ...base,
      items: [
        {
          kind: "follow_up_ready",
          text: "A follow-up to Dana Reyes at Calloway Risk is ready to copy: 2 files, 3 things asked",
          source: "follow-ups",
          submission_id: null,
          reference: null,
          insured: null,
          version_id: null,
          at: null,
          follow_up_id: "f1",
          step: 1,
        },
      ],
    };
    renderBrief();
    await userEvent.click(await screen.findByRole("button", { name: "Read and copy" }));
    expect(screen.getByText(/Hello Dana/)).toBeInTheDocument();
    expect(screen.getByText(/covers 2 files/)).toBeInTheDocument();
    expect(screen.getByText(/the workbench sends nothing/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /send/i })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Copy" }));
    await waitFor(() => expect(copiedCalls).toEqual(["/api/follow-ups/f1/copied"]));
    expect(writeText).toHaveBeenCalledWith(followUp.body);
    expect(await screen.findByText(/^Copied /)).toBeInTheDocument();
  });

  it.each(["copied", "refused by the browser"])("has the pages of the files it covers asked again: %s", async (clipboard) => {
    const writeText = vi.fn(async () => { if (clipboard !== "copied") throw new Error("Not allowed"); });
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const item = { kind: "follow_up_ready", text: "A follow-up is ready to copy", source: "follow-ups", follow_up_id: "f1", step: 1 };
    brief = { ...base, items: [{ ...item, submission_id: null, reference: null, insured: null, version_id: null, at: null }] };
    const client = renderBrief();
    const pages = followUp.files.map((file) => ["file-follow-up", file.submission_id]);
    for (const page of pages) client.setQueryData(page, { contact: followUp.contact, follow_up: followUp });
    await userEvent.click(await screen.findByRole("button", { name: "Read and copy" }));
    await userEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect(await screen.findByText(clipboard === "copied" ? /^Copied / : /copy it by hand/)).toBeInTheDocument();
    expect(pages.map((page) => client.getQueryState(page)?.isInvalidated)).toEqual([true, true]);
  });

  it.each(["changed", "copied in another window", "nothing left"])("refuses an old text and says what is so now: %s", async (kind) => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    refused = kind === "nothing left" ? null : { ...followUp, body: "Hello Dana, only the roof report", copied_at: kind === "changed" ? null : "2026-11-20T11:00:00Z" };
    const item = { kind: "follow_up_ready", text: "A follow-up is ready to copy", source: "follow-ups", follow_up_id: "f1", step: 1 };
    brief = { ...base, items: [{ ...item, submission_id: null, reference: null, insured: null, version_id: null, at: null }] };
    renderBrief();
    await userEvent.click(await screen.findByRole("button", { name: "Read and copy" }));
    await userEvent.click(screen.getByRole("button", { name: "Copy" }));
    if (refused) {
      expect(await screen.findByText(/It has been written again: read it and copy it again/)).toBeInTheDocument();
      expect(screen.getByText(refused.body)).toBeInTheDocument();
      expect(writeText).not.toHaveBeenCalled();
      await userEvent.click(screen.getByRole("button", { name: "Copy" }));
      await waitFor(() => expect(writeText).toHaveBeenCalledWith(refused!.body));
    } else {
      expect(await screen.findByText("No longer ready to copy.")).toBeInTheDocument();
      expect(screen.queryByText(/Hello Dana|written again/)).toBeNull();
      expect(screen.queryByRole("button", { name: /Copy|Read and copy/ })).toBeNull();
      expect(writeText).not.toHaveBeenCalled();
    }
  });
});

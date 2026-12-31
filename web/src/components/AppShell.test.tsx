import { QueryClient, QueryClientProvider, useMutation, useQueryClient } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "@/components/AppShell";
import { FILE_CHANGED, openFile, post, session, type Me } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { decidedOn } from "@/lib/knows-way";
import { ThemeProvider } from "@/lib/theme";
import { FollowUpText } from "@/pages/Brief";
import { OutcomeImportsPage } from "@/pages/OutcomeImports";

const followUp = {
  id: "f1", written_at: "2026-11-20T12:00:00Z", contact: "Test broker", body: "Please send the list",
  written_for: null, copied_at: null, copied_by: null, removed: false, step: 1, files: [],
};
let changed: boolean;

const reader: Me = {
  id: "u9",
  name: "Wendy Example",
  title: null,
  email: "wendy@quillfeather.example",
  roles: [{ key: "technical_lead", name: "Lead (from data)" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Quillfeather Insurance Company" },
  permissions: ["suggestion:give", "suggestion:read", "feedback:read"],
};
const underwriter: Me = {
  ...reader,
  roles: [{ key: "underwriter", name: "Underwriter (from data)" }],
  permissions: ["submission:read", "suggestion:give"],
};

let me: Me;
let brief: { written: boolean; opened_at: string | null };
let requested: string[];
let needing: number;
let running: boolean;

beforeEach(() => {
  requested = [];
  changed = false;
  needing = 0;
  running = false;
  brief = { written: true, opened_at: null };
  session.set("test-token");
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
  );
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      requested.push(path);
      if (path === "/api/me") return new Response(JSON.stringify(me));
      if (path === "/api/submissions/needs-you") {
        const files = Array.from({ length: needing + 1 }, (_, n) => ({ id: `s${n}`, group: n < needing ? "needs_you" : "moving", running }));
        return new Response(JSON.stringify({ on: true, files, unassigned: 0, quiet_days: 5, tabs: [] }));
      }
      if (path === "/api/clearance/waiting-count") return new Response("3");
      if (path === "/api/brief") {
        return new Response(
          JSON.stringify({ for_date: "2026-11-20", items: [], written_at: null, earlier: [], ...brief }),
        );
      }
      if (path === "/api/outcome-imports") {
        return Response.json(init?.method === "POST"
          ? { landed: 1, held: 0, replaced: 0, outcome_import: { waiting: 0 } }
          : { imports: [], columns: [] });
      }
      if (path === "/api/follow-ups/f1/copied") {
        return changed
          ? Response.json({ code: "follow_up_changed", detail: "Changed" }, { status: 409 })
          : Response.json({ ...followUp, copied_at: "2026-11-20T13:00:00Z" });
      }
      if (init?.method === "POST") {
        return new Response(
          JSON.stringify({
            detail: "This file has changed since you opened it. It has been reloaded: check it and try again.",
            code: FILE_CHANGED,
            submission_id: "s1",
            version: 3,
          }),
          { status: 409 },
        );
      }
      return new Response(
        JSON.stringify({ items: [], total: 0, page: 1, page_size: 50, needs_review: 0, tabs: [] }),
      );
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderShell(page = <p>Brief page</p>) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/brief"]}>
        <AuthProvider>
          <ThemeProvider>
            <Routes>
              <Route element={<AppShell />}>
                <Route path="/brief" element={page} />
              </Route>
            </Routes>
          </ThemeProvider>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("the shell", () => {
  it("gives a role that reads no submissions only its brief, feedback and suggestions", async () => {
    me = reader;
    renderShell();
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const names = within(nav)
      .getAllByRole("link")
      .map((link) => link.getAttribute("href"));
    expect(names).toEqual(["/brief", "/feedback", "/suggestions"]);
    expect(requested).not.toContain("/api/emails");
    expect(screen.getByText("Lead (from data)")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Suggest" })).toBeInTheDocument();
    // No lines to read, so no key to their colours.
    expect(screen.queryByRole("figure", { name: "Color represents appetite tier" })).not.toBeInTheDocument();
  });

  it("puts the key to a line's colour at the foot of the main menu, outside the navigation", async () => {
    me = underwriter;
    renderShell();
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const legend = screen.getByRole("figure", { name: "Color represents appetite tier" });
    expect(nav).not.toContainElement(legend);
    expect(legend.parentElement).toBe(nav.parentElement);
    expect(nav.compareDocumentPosition(legend) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(legend).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "Preferred",
      "Considered",
      "Undesirable",
      "N/A",
    ]);
  });

  it("switches the next step off and on in the person's menu, and says once when it has gone by itself", async () => {
    me = underwriter;
    renderShell();
    await userEvent.click(await screen.findByRole("button", { name: /^Account settings/ }));
    const control = () => screen.getByRole("switch", { name: "Show the next step on this browser" });
    expect(control()).toBeChecked();
    await userEvent.click(control());
    expect(control()).not.toBeChecked();
    // Switched off by hand it needs no explanation.
    const gone = "You know the way now, so the “Next” labels are off. You can switch them on again in your menu.";
    expect(screen.queryByText(gone)).toBeNull();
    await userEvent.click(control());
    act(() => { for (let n = 0; n < 10; n += 1) decidedOn(underwriter, `file-${n}`); });
    expect(screen.getByRole("status")).toHaveTextContent(gone);
    expect(control()).not.toBeChecked();
    await userEvent.click(document.body);
    expect(screen.queryByText(gone)).toBeNull();
  });

  it("has no such switch for who opens no file", async () => {
    me = reader;
    renderShell();
    await userEvent.click(await screen.findByRole("button", { name: /^Account settings/ }));
    expect(screen.queryByRole("switch", { name: /next step/ })).toBeNull();
  });

  it("asks only for the waiting count to label Clearance", async () => {
    me = underwriter;
    renderShell();
    const link = await screen.findByRole("link", { name: /Clearance/ });
    expect(await within(link).findByLabelText("3 waiting")).toBeInTheDocument();
    expect(requested.filter((path) => path.startsWith("/api/clearance"))).toEqual(["/api/clearance/waiting-count"]);
  });

  it("puts a waiting count on Brief while today's brief is written and unopened", async () => {
    me = underwriter;
    renderShell();
    const link = await screen.findByRole("link", { name: /Brief/ });
    await waitFor(() => expect(within(link).getByLabelText("1 waiting")).toBeInTheDocument());
  });

  it.each([[1, "1 file needs you"], [3, "3 files need you"]])("says beside Work queue how many files need who takes files: %i", async (count, words) => {
    me = { ...underwriter, permissions: [...underwriter.permissions, "submission:claim"] };
    needing = count;
    renderShell();
    expect(await within(await screen.findByRole("link", { name: /^Work queue/ })).findByLabelText(words)).toHaveTextContent(String(count));
  });

  it("asks three times as often while an AI check runs on a file of theirs", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      me = { ...underwriter, permissions: [...underwriter.permissions, "submission:claim"] };
      needing = 1;
      running = true;
      renderShell();
      expect(await screen.findByLabelText("1 file needs you")).toBeVisible();
      needing = 2;
      running = false;
      await act(() => vi.advanceTimersByTimeAsync(10_000));
      expect(await screen.findByLabelText("2 files need you")).toBeVisible();
      needing = 3;
      await act(() => vi.advanceTimersByTimeAsync(10_000));
      expect(screen.getByLabelText("2 files need you")).toBeVisible();
    } finally {
      vi.useRealTimers();
    }
  });

  it("lets the number fade in when it has risen, and not when it is first known or falls", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      me = { ...underwriter, permissions: [...underwriter.permissions, "submission:claim"] };
      needing = 2;
      renderShell();
      const fades = async (words: string) => (await screen.findByLabelText(words)).className.includes("animate-");
      expect(await fades("2 files need you")).toBe(false);
      needing = 3;
      await act(() => vi.advanceTimersByTimeAsync(30_000));
      expect(await fades("3 files need you")).toBe(true);
      needing = 1;
      await act(() => vi.advanceTimersByTimeAsync(30_000));
      expect(await fades("1 file needs you")).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });

  it("asks again by itself, puts no zero there, and asks nothing for who takes no files", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const asked = () => requested.filter((path) => path === "/api/submissions/needs-you").length;
      me = { ...underwriter, permissions: [...underwriter.permissions, "submission:claim"] };
      const { unmount } = renderShell();
      expect(await screen.findByRole("link", { name: "Work queue" })).toBeVisible();
      await waitFor(() => expect(asked()).toBe(1));
      needing = 2;
      await act(() => vi.advanceTimersByTimeAsync(30_000));
      expect(await screen.findByLabelText("2 files need you")).toBeVisible();
      expect(asked()).toBe(2);
      unmount();
      me = underwriter;
      renderShell();
      expect(await screen.findByRole("link", { name: "Work queue" })).toBeVisible();
      await act(() => vi.advanceTimersByTimeAsync(60_000));
      expect(asked()).toBe(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("has no count once the brief is opened", async () => {
    me = underwriter;
    brief = { written: true, opened_at: "2026-11-20T12:00:00Z" };
    renderShell();
    const link = await screen.findByRole("link", { name: /Brief/ });
    await waitFor(() => expect(requested).toContain("/api/brief"));
    expect(within(link).queryByLabelText("1 waiting")).not.toBeInTheDocument();
  });

  it("says once, in the shell, that the file changed and was reloaded", async () => {
    me = underwriter;
    renderShell();
    await screen.findByRole("navigation", { name: "Main" });
    const close = openFile.open("s1");
    openFile.saw("s1", 2);
    await post("/submissions/s1/claim").catch(() => {});
    const notice = await screen.findByRole("status");
    expect(notice).toHaveTextContent(
      "This file has changed since you opened it. It has been reloaded: check it and try again.",
    );
    expect(notice).toHaveAttribute("data-notice", "waiting");
    close();
  });
});

describe("the menu after a change", () => {
  beforeEach(() => {
    me = { ...underwriter, permissions: ["submission:read", "submission:claim", "outcome:import"] };
    needing = 1;
  });

  const asks = () => requested.filter(path => path === "/api/submissions/needs-you").length;

  it.each(["import", "copy", "changed"])("asks again when the request settles (%s)", async kind => {
    const user = userEvent.setup();
    changed = kind === "changed";
    renderShell(kind === "import" ? <OutcomeImportsPage /> : <FollowUpText followUp={followUp} />);
    await screen.findByLabelText("1 file needs you");
    const before = asks();
    needing = 2;
    if (kind === "import") {
      await user.upload(await screen.findByLabelText("Outcome file"), new File(["x"], "new.csv", { type: "text/csv" }));
      await screen.findByText(/1 row imported/);
    } else {
      await user.click(screen.getByRole("button", { name: "Copy" }));
      expect(requested).toContain("/api/follow-ups/f1/copied");
      if (changed) await screen.findByText(/This follow-up has changed/);
    }
    await screen.findByLabelText("2 files need you");
    expect(asks()).toBe(before + 1);
  });

  it("asks once for one click, also where the page itself asks for the lists again", async () => {
    function Page() {
      const client = useQueryClient();
      const save = useMutation({
        mutationFn: () => Promise.resolve(),
        onSuccess: () => void client.invalidateQueries({ queryKey: ["submissions"] }),
      });
      return <button onClick={() => save.mutate()}>Save</button>;
    }
    renderShell(<Page />);
    await screen.findByLabelText("1 file needs you");
    const before = asks();
    needing = 2;
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByLabelText("2 files need you");
    expect(asks()).toBe(before + 1);
  });

  it("waits for a hidden window to come back before asking", async () => {
    const user = userEvent.setup();
    renderShell(<OutcomeImportsPage />);
    await screen.findByLabelText("1 file needs you");
    const before = asks();
    const visibility = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    try {
      window.dispatchEvent(new Event("visibilitychange"));
      needing = 2;
      await user.upload(await screen.findByLabelText("Outcome file"), new File(["x"], "new.csv", { type: "text/csv" }));
      await screen.findByText(/1 row imported/);
      expect(asks()).toBe(before);
    } finally {
      visibility.mockRestore();
      window.dispatchEvent(new Event("visibilitychange"));
    }
    await screen.findByLabelText("2 files need you");
  });
});

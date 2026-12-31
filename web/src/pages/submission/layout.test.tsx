import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation, useParams } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api, session, type NeedsYouFile } from "@/lib/api";
import { topicSearch, UrlScope, useUrlState } from "@/lib/url-state";
import { kinds } from "@/test/marks";

import { FileTabs, useFileTabs } from "./layout";

const needs = vi.hoisted(() => ({ files: [] as Partial<NeedsYouFile>[] }));
vi.mock("@/lib/needs-you", () => ({ useNeedsYou: () => ({ data: needs }) }));
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: null }) }));

const NAMES: Record<string, string> = { a: "Alder Works LLC", b: "Birch Foods Inc.", c: "Cedar Rentals Co." };

function stub(statuses: Record<string, number> = {}) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const id = new URL(String(input), "http://localhost").pathname.split("/").pop()!;
      const status = statuses[id] ?? 200;
      const body = status === 200 ? { id, reference: `SUB-${id}`, insured: { legal_name: NAMES[id] } } : { detail: "Not found" };
      return new Response(JSON.stringify(body), { status });
    }),
  );
}

function File() {
  const { id = "" } = useParams();
  const tabs = useFileTabs(id);
  useQuery({ queryKey: ["submission", id], queryFn: () => api.submission(id) });
  const location = useLocation();
  return (
    <>
      <FileTabs current={id} tabs={tabs} />
      <p data-testid="where">{location.pathname + location.search}</p>
    </>
  );
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/submissions/:id" element={<File />} />
          <Route path="/queue" element={<p>The queue</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const tabNames = () => screen.getAllByRole("link").map((link) => link.textContent);

beforeEach(() => {
  session.set("test-token");
  needs.files = [];
  stub();
});

describe("open files as tabs", () => {
  it("adds the file opened to those remembered, and writes them into the address", async () => {
    sessionStorage.setItem("uw.open-files", JSON.stringify(["a", "b"]));
    renderAt("/submissions/c");
    await waitFor(() => expect(tabNames()).toEqual([NAMES.a, NAMES.b, NAMES.c]));
    expect(screen.getByTestId("where")).toHaveTextContent("files=a%2Cb%2Cc");
  });

  it("switches to a file already open rather than adding it again", async () => {
    sessionStorage.setItem("uw.open-files", JSON.stringify(["a", "b"]));
    renderAt("/submissions/a");
    await waitFor(() => expect(tabNames()).toEqual([NAMES.a, NAMES.b]));
    expect(screen.getByRole("link", { name: NAMES.a })).toHaveAttribute("aria-current", "page");
  });

  it("closing the tab shown moves to the one beside it; closing the last returns to the queue", async () => {
    const user = userEvent.setup();
    renderAt("/submissions/b?files=a,b,c");
    await waitFor(() => expect(tabNames()).toEqual([NAMES.a, NAMES.b, NAMES.c]));
    await user.click(screen.getByRole("button", { name: `Close ${NAMES.b}` }));
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/submissions/c?files=a,c"));
    await user.click(screen.getByRole("button", { name: `Close ${NAMES.c}` }));
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/submissions/a?files=a"));
    await user.click(screen.getByRole("button", { name: `Close ${NAMES.a}` }));
    expect(await screen.findByText("The queue")).toBeInTheDocument();
    expect(sessionStorage.getItem("uw.open-files")).toBeNull();
  });

  it("says of the files behind the one in front what came back, and which AI check runs", async () => {
    const row = (id: string, over: Partial<NeedsYouFile>) => ({ id, title: "In review", new: false, failed: false, running: false, ...over });
    needs.files = [
      row("a", { title: "Broker replied", new: true }), row("b", { title: "AI check failed", new: true, failed: true }), row("c", { running: true }),
    ];
    const { unmount } = renderAt("/submissions/a?files=a,b,c");
    // Nothing on the file in front: the page itself says it.
    await waitFor(() => expect(tabNames()).toEqual([NAMES.a, `${NAMES.b}AI check failed`, `${NAMES.c}AI check running`]));
    expect(kinds(screen.getAllByRole("link")[1])).toEqual(["failed"]);
    unmount();
    // Work that stands without news is the list's to say, not the tab's.
    needs.files[1] = row("b", { title: "AI check failed", failed: true });
    renderAt("/submissions/c?files=a,b,c");
    await waitFor(() => expect(tabNames()).toEqual([`${NAMES.a}Broker replied`, NAMES.b, NAMES.c]));
  });

  it("drops a file the API says is not there, and keeps one that failed for a passing fault", async () => {
    stub({ b: 404, c: 500 });
    renderAt("/submissions/a?files=a,b,c");
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("files=a%2Cc"));
    expect(screen.getAllByRole("link")).toHaveLength(2);
  });
});

function Scoped() {
  const url = useUrlState();
  return (
    <>
      <button type="button" onClick={() => url.update({ sort: "total", topic: "premises" })}>
        sort
      </button>
      <p data-testid="all">{JSON.stringify(url.all())}</p>
    </>
  );
}

function Where() {
  const location = useLocation();
  return <p data-testid="where">{location.search}</p>;
}

describe("a topic's state in the address", () => {
  it("is kept under the topic's key, except the topic itself", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/x?loss_runs.sort=paid&sort=other"]}>
        <UrlScope.Provider value="premises">
          <Scoped />
        </UrlScope.Provider>
        <Where />
      </MemoryRouter>,
    );
    expect(screen.getByTestId("all")).toHaveTextContent("{}");
    await user.click(screen.getByRole("button", { name: "sort" }));
    const search = new URLSearchParams(screen.getByTestId("where").textContent!);
    expect(search.get("premises.sort")).toBe("total");
    expect(search.get("topic")).toBe("premises");
    expect(search.get("loss_runs.sort")).toBe("paid");
    expect(screen.getByTestId("all")).toHaveTextContent('{"sort":"total"}');
  });

  it("is written into a link to the topic", () => {
    expect(topicSearch("loss_runs", { claim: "c1", page: "" })).toBe("?topic=loss_runs&loss_runs.claim=c1");
  });
});

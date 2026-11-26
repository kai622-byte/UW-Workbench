import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { session, type RulePage, type RuleRow, type VersionDetail } from "@/lib/api";

import { RulesTable } from "./table";

const version = {
  id: "v1",
  kind: "appetite_rules",
  number: 3,
  status: "draft",
} as VersionDetail;

/** The API allows at most this many rules a page (`api/app/routers/config.py`). */
const API_PAGE_CAP = 500;

function rule(n: number): RuleRow {
  return {
    id: `r${n}`,
    version_id: "v1",
    ordinal: n,
    name: `Rule ${String(n).padStart(3, "0")}`,
    rule_set: "Roofing",
    applies_to: "line",
    line: "property",
    conditions: [],
    outcome: "consider",
    message: "",
    points: null,
    endorsement_code: null,
    passage_id: null,
    origin: "loaded",
    decision: "confirmed",
    edited: false,
    decided_by: null,
    decided_at: null,
    wording: `Roof older than ${n} years`,
    fired_on: null,
  };
}

// 501 rules match, in the order the API gives them: one more than a page may hold.
const matching = Array.from({ length: 501 }, (_, i) => rule(i + 1));

let requests: URL[];
let downloaded: Blob | null;

beforeEach(() => {
  requests = [];
  downloaded = null;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      requests.push(url);
      if (url.pathname === "/api/views") return new Response("[]", { status: 200 });
      const page = Number(url.searchParams.get("page") ?? 1);
      const size = Number(url.searchParams.get("page_size") ?? 50);
      if (size > API_PAGE_CAP) return new Response(JSON.stringify({ detail: "page_size" }), { status: 422 });
      const body: RulePage = {
        items: matching.slice((page - 1) * size, page * size),
        total: matching.length,
        page,
        page_size: size,
        sets: ["Roofing"],
      };
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
  // jsdom has no object URLs and follows no download: keep the file the button made.
  URL.createObjectURL = vi.fn((blob: Blob) => {
    downloaded = blob;
    return "blob:rules";
  });
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
});

afterEach(() => {
  vi.restoreAllMocks();
});

function readText(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error ?? new Error("could not read the file"));
    reader.readAsText(blob);
  });
}

it("exports every matching rule, past the API's largest page, with the same filters each time", async () => {
  const user = userEvent.setup();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/?q=roof&rule_set=Roofing&outcome=flag&line=property&sort=name&order=asc&page=2"]}>
        <RulesTable version={version} canEdit={false} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await screen.findByText("501 rules");
  const before = requests.length;

  await user.click(screen.getByRole("button", { name: "Export" }));
  await waitFor(() => expect(downloaded).not.toBeNull());

  const lines = (await readText(downloaded!)).split("\r\n");
  // One header, then every match in the API's order: the last rule is there.
  // No rule carries points of its own (depth contract T2), so there is no Points column.
  expect(lines[0]).toBe("Name,Set,Line,In plain words,Result,Decision,Fired on");
  expect(lines[1]).toContain(",Considered,");
  expect(lines.filter((line) => line.startsWith("Name,"))).toHaveLength(1);
  expect(lines).toHaveLength(1 + 501);
  expect(lines.slice(1).map((line) => line.split(",")[0])).toEqual(matching.map((r) => r.name));
  expect(lines.at(-1)).toContain("Rule 501");

  // The export asked for the pages in turn, each with the filters and order on screen.
  const asked = requests.slice(before).filter((url) => url.pathname === "/api/config/versions/v1/rules");
  expect(asked.map((url) => url.searchParams.get("page"))).toEqual(["1", "2"]);
  for (const url of asked) {
    const filters = Object.fromEntries(url.searchParams.entries());
    delete filters.page;
    delete filters.page_size;
    expect(filters).toEqual({
      q: "roof",
      rule_set: "Roofing",
      outcome: "flag",
      line: "property",
      sort: "name",
      order: "asc",
    });
  }
});

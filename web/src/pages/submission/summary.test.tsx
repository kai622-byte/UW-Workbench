import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { session, type AiCheck, type Me, type SubmissionDetail, type SummaryView } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { aiCheck, part } from "@/test/ai-check";

import { SentenceText, SUMMARY_CARD } from "./summary";

const submission = { id: "s1", stage: "in_review", lines: ["general_liability"] } as unknown as SubmissionDetail;

const me: Me = {
  id: "u1",
  name: "Priya Venkataraman",
  title: "Senior Underwriter",
  email: "priya@example.test",
  roles: [{ key: "underwriter", name: "Underwriter" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Test Carrier" },
  permissions: ["submission:read", "feedback:give"],
};

const written: SummaryView = {
  model_configured: true,
  requested_by: null,
  my_feedback: null,
  earlier: 0,
  summary: {
    id: "sum1",
    model: "claude-opus-5-5",
    prompt_version: "summary-1",
    written_at: "2026-11-17T09:14:00Z",
    stale_since: "2026-11-17T10:00:00Z",
    sections: {
      opening: [{ text: "A golf club asking for general liability.", cites: ["F1"] }],
      lines: [
        {
          line: "general_liability",
          exposure: [],
          financials: [],
          claims: [{ text: "2 claims in 5 years.", cites: ["L6"] }],
          flags: [],
        },
      ],
      missing: [{ text: "The application has not arrived.", cites: ["M1"] }],
      sources: {
        F1: { kind: "fact", label: "Lines requested", text: "General liability", ref: {} },
        L6: { kind: "grid", label: "General liability, the 5 policy years", text: "2 claims", ref: {} },
        M1: { kind: "missing", label: "Document not received", text: "Application", ref: {} },
      },
      dropped: 1,
      dropped_reasons: ["cites X1, which is not a source"],
      limited: true,
    },
  },
};

let answer: SummaryView = written;
let check: AiCheck;

beforeEach(() => {
  check = aiCheck();
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/me")) return new Response(JSON.stringify(me), { status: 200 });
      if (url.endsWith("/ai-check")) return Response.json(check);
      return new Response(JSON.stringify(answer), { status: 200 });
    }),
  );
});

function renderCard(allowed: string[], stage = "in_review") {
  const Card = SUMMARY_CARD.card;
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <AuthProvider>
          <Card submission={{ ...submission, stage } as SubmissionDetail} can={(name) => allowed.includes(name)} onChanged={vi.fn()} />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("the summary card", () => {
  it("labels the text as written by AI, opens each sentence's sources, and says when it is stale", async () => {
    answer = written;
    const user = userEvent.setup();
    renderCard(["run_agent"]);
    expect(await screen.findByText("A golf club asking for general liability.")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Written by AI" })).toHaveTextContent(
      /Written by AI · claude-opus-5-5/,
    );
    expect(screen.getByText(/A value it cites has changed since it was written/)).toBeInTheDocument();
    expect(screen.getByText(/1 sentence was dropped/)).toBeInTheDocument();
    expect(screen.getByText("2 claims in 5 years.")).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "1 source" })[0]!);
    expect(screen.getByRole("link", { name: "Lines requested" })).toHaveAttribute("href", "/submissions/s1/review");
    expect(screen.queryByRole("button", { name: /Write/ })).toBeNull();
    await user.click(screen.getByText(/About this summary/));
    expect(screen.getByText(/Each section has a length limit/)).toBeVisible();
  });

  it("does not say a summary kept before the limits was kept within them (K12)", async () => {
    answer = { ...written, summary: { ...written.summary!, sections: { ...written.summary!.sections, limited: false } } };
    renderCard([]);
    await userEvent.click(await screen.findByText(/1 sentence was dropped/));
    expect(screen.getByText(/figures match the source/)).toBeVisible();
    expect(screen.queryByText(/Each section has a length limit/)).not.toBeInTheDocument();
  });

  it("with no model configured says so and shows nothing else", async () => {
    answer = { model_configured: false, summary: null, requested_by: null, my_feedback: null, earlier: 0 };
    renderCard(["run_agent"]);
    expect(await screen.findByText("AI summary unavailable here. See Key figures and Findings.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Write/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Written by AI" })).not.toBeInTheDocument();
  });
});

describe("the summary as a part of the AI check", () => {
  const nothing: SummaryView = { model_configured: true, summary: null, requested_by: null, my_feedback: null, earlier: 0 };

  it("before it says what writes it, and leaves the way there to the row beside it", async () => {
    answer = nothing;
    renderCard(["run_agent"]);
    expect(await screen.findByText("Not written yet. It is part of the AI check.")).toBeVisible();
    expect(screen.queryByRole("link")).toBeNull();
  });

  const AGAIN = /It can be written again on the page “AI check”, which costs money\.$/;
  it.each([
    ["whoever may start it", ["run_agent"], "in_review", {}, true, true],
    ["nobody else", [], "in_review", {}, true, false],
    ["after the review", ["run_agent"], "ready_for_rating", {}, true, false],
    ["while a check runs", ["run_agent"], "in_review", { running: true }, true, false],
    ["where no summary can be written", ["run_agent"], "in_review", {}, false, false],
  ] as const)("says of one that has fallen behind where it is written again: %s", async (_who, allowed, stage, over, model_configured, said) => {
    answer = { ...written, model_configured };
    check = aiCheck({ id: "c1", ...over, parts: [part("summary", "done")] });
    renderCard([...allowed], stage);
    const notice = await screen.findByText(/^A value it cites has changed since it was written \(/);
    if (said) {
      await waitFor(() => expect(notice).toHaveTextContent(AGAIN));
      return;
    }
    // The state of the check has been read and drawn, and still nothing is said.
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).endsWith("/ai-check"))).toBe(true));
    await act(() => new Promise((later) => setTimeout(later, 20)));
    expect(notice).not.toHaveTextContent(/written again/);
  });

  it("says that it is being written while its check runs, and not that there is none", async () => {
    answer = nothing;
    check = aiCheck({ id: "c1", running: true, parts: [part("casualty", "working"), part("playbook", "waiting"), part("summary", "waiting")] });
    renderCard([]);
    expect(await screen.findByText("The summary is being written.")).toBeVisible();
    expect(screen.queryByText(/^Not written yet/)).toBeNull();
    cleanup();
    check = aiCheck({ id: "c1", running: true, parts: [part("casualty", "done"), part("playbook", "done"), part("summary", "working")] });
    renderCard([]);
    expect(await screen.findByText("The summary is being written.")).toBeVisible();
    cleanup();
    // The playbook alone runs again: this summary is not touched.
    check = aiCheck({ id: "c1", running: true, parts: [part("casualty", "done"), part("playbook", "working"), part("summary", "done")] });
    answer = written;
    renderCard([]);
    await userEvent.click(await screen.findByText(/About this summary/));
    expect(screen.queryByText("The summary is being written.")).toBeNull();
    expect(screen.getByText(/^Written when review began\./)).toBeVisible();
  });

  it("names who started the check that wrote it", async () => {
    answer = { ...written, requested_by: "Halima Osei" };
    renderCard([]);
    await userEvent.click(await screen.findByText(/About this summary/));
    expect(screen.getByText(/^Written by the AI check that Halima Osei started\./)).toBeVisible();
  });

  it("says when a finished summary went with an email", async () => {
    answer = nothing;
    check = aiCheck({ id: "c1", parts: [part("summary", "deleted")] });
    renderCard([], "ready_for_rating");
    expect(await screen.findByText("The summary was removed when an email was deleted.")).toBeVisible();
    expect(screen.queryByText("No summary was written.")).toBeNull();
  });

  it("says after the review that none was written", async () => {
    answer = nothing;
    renderCard([], "ready_for_rating");
    expect(await screen.findByText("No summary was written.")).toBeVisible();
  });
});

describe("a sentence's numbers (depth contract 19, K10 and K11)", () => {
  /** Positions of `parts` in `text`, as the API gives them. */
  function at(text: string, ...parts: string[]) {
    let from = 0;
    return parts.map((part) => {
      const start = text.indexOf(part, from);
      from = start + part.length;
      return { start, end: from };
    });
  }
  const marked = () => [...document.querySelectorAll(".type-figure")].map((n) => n.textContent);

  it("sets apart exactly the numbers the API marked, and leaves dates and names plain", () => {
    const text = "Location 1, building 1 was built in 1962, has 4 stories and $1,250,000 in value since 3 March 2024.";
    render(<SentenceText sentence={{ text, cites: ["F1"], numbers: at(text, "1962", "4", "$1,250,000") }} />);
    expect(marked()).toEqual(["1962", "4", "$1,250,000"]);
    // The whole sentence reads as written, with nothing added or lost.
    expect(document.body).toHaveTextContent(text);
  });

  it("draws no position out of order or outside the text, and a sentence kept before plain", () => {
    const text = "Paid $12,500 on 2 claims.";
    const [paid, claims] = at(text, "$12,500", "2");
    render(
      <SentenceText
        sentence={{ text, cites: [], numbers: [claims!, paid!, { start: 3, end: 99 }] }}
      />,
    );
    expect(marked()).toEqual(["2"]);
    expect(document.body).toHaveTextContent(text);
  });

  it("counts positions in characters, so a character outside the basic plane does not shift them", () => {
    const text = "\u{1F3E2} Sales were 4,600,000.";
    // In characters (code points), as the API counts: the emoji is one.
    const start = Array.from(text).indexOf("4");
    render(<SentenceText sentence={{ text, cites: [], numbers: [{ start, end: start + 9 }] }} />);
    expect(marked()).toEqual(["4,600,000"]);
  });

  it("a sentence with no positions held is drawn as it is", () => {
    const sentence = { text: "Paid $12,500.", cites: [] } as unknown as Parameters<typeof SentenceText>[0]["sentence"];
    render(<SentenceText sentence={sentence} />);
    expect(marked()).toEqual([]);
    expect(document.body).toHaveTextContent("Paid $12,500.");
  });
});

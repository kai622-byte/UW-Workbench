import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ChangedSubmission, DocumentInfo, EmailDetail, Me } from "@/lib/api";
import { session } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { EmailPage } from "@/pages/Email";

vi.mock("@/components/review/PdfViewer", () => ({
  PdfViewer: ({ data }: { data: ArrayBuffer }) => (
    <p>PDF of {data.byteLength} bytes</p>
  ),
}));

const IntakeList = () => <><p>Intake list</p><p>{JSON.stringify(useLocation().state)}</p></>;

function document(overrides: Partial<DocumentInfo>): DocumentInfo {
  return {
    id: "d1",
    filename: "acme_application.pdf",
    content_type: "application/pdf",
    type: "application",
    format: "pdf",
    size_bytes: 20_480,
    page_count: 1,
    classification: null,
    classified_as: null,
    type_set_by_user_id: null,
    already_read: false,
    submission_id: "s1",
    inbound_email_id: "e1",
    latest_run: null,
    ...overrides,
  };
}

const base: EmailDetail = {
  id: "e1",
  source: "upload",
  sender: "tamsin@hollowell-brokers.example",
  sender_name: "Tamsin Abernathy",
  forwarded_by: null,
  subject: "New submission: Acme Print LLC",
  received_at: "2026-11-10T09:00:00Z",
  status: "processed",
  kind: "new_submission",
  attention: [],
  can_retry: false,
  attachment_count: 3,
  submissions: [
    {
      id: "s1",
      reference: "SUB-2026-00051",
      insured_name: "Acme Print LLC",
      role: "origin",
      stage: "extracted",
      stage_label: "Extracted",
    },
  ],
  body: "Please find attached a new submission.",
  uploaded_by: "Dexter Lindgren",
  reading: null,
  duplicate: false,
  sender_broker: { id: "b1", name: "Hollowell Insurance Agency" },
  sender_internal: false,
  attached_emails: [],
  suggested_broker: null,
  deletion: {
    allowed: true,
    reason: null,
    submissions_deleted: [
      { id: "s1", reference: "SUB-2026-00051", insured_name: "Acme Print LLC" },
    ],
    submissions_changed: [],
    documents: 3,
    other_emails: 0,
  },
  documents: [
    document({
      latest_run: {
        id: "r1",
        slot: "submission_documents",
        provider: "builtin",
        provider_version: "1.0.0+claude-opus-5-5",
        status: "succeeded",
        started_at: "2026-11-10T09:01:00Z",
        finished_at: "2026-11-10T09:02:30Z",
        error: null,
        findings: [
          {
            code: "totals_disagree",
            severity: "error",
            message: "Totals disagree",
            fields: [],
          },
        ],
        value_count: 33,
        confidence: "0.914",
        low_confidence_count: 2,
      },
    }),
    document({ id: "d2", filename: "acme_loss_runs.pdf", type: "loss_run" }),
    document({
      id: "d3",
      filename: "photo.jpg",
      type: "unknown",
      submission_id: null,
    }),
  ],
};

const me: Me = {
  id: "u1",
  name: "Dexter Lindgren",
  title: "Underwriting Assistant",
  email: "dexter@example.test",
  roles: [{ key: "underwriting_assistant", name: "Underwriting assistant" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Test Carrier" },
  permissions: ["submission:read", "intake:manage"],
};

let detail: EmailDetail;
let permissions: string[];
let posts: { path: string; body: unknown }[];

beforeEach(() => {
  detail = base;
  permissions = me.permissions;
  posts = [];
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (path.endsWith("/content"))
        return new Response(new Uint8Array([37, 80, 68, 70]));
      if (init?.method === "POST") {
        posts.push({ path, body: JSON.parse(String(init.body)) });
        const done = { submissions_deleted: detail.deletion.submissions_deleted.map(s => s.reference), submissions_changed: detail.deletion.submissions_changed.map(s => s.reference), documents_deleted: detail.deletion.documents };
        return new Response(JSON.stringify(done), { status: 200 });
      } // prettier-ignore
      const body = path === "/api/me" ? { ...me, permissions } : path === "/api/intake/brokers"
        ? [{ id: "b1", name: "Hollowell Insurance Agency", kind: "retailer", appointed: true, email_domain: null, offices: [] }]
        : detail; // prettier-ignore
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function renderEmail() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/intake/emails/e1"]}>
        <AuthProvider>
          <Routes>
            <Route path="/intake/emails/:id" element={<EmailPage />} />
            <Route path="/intake" element={<IntakeList />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}

describe("EmailPage", () => {
  it("shows each attachment, how far it has got, and the submission to review", async () => {
    renderEmail();
    expect(
      await screen.findByRole("heading", {
        name: "New submission: Acme Print LLC",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Acme Print LLC: review documents/ }),
    ).toHaveAttribute("href", "/submissions/s1/review");
    expect(
      screen.getByText(
        /33 values read by builtin 1.0.0\+claude-opus-5-5, 1m.* · 91% confidence, 2 values under 70%/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Totals disagree")).toBeInTheDocument();
    expect(screen.getByText("Waiting to be read")).toBeInTheDocument();
    expect(screen.getByText("Not classified yet")).toBeInTheDocument();
    expect(
      screen.getByText("Please find attached a new submission."),
    ).toBeInTheDocument();
  });

  it.each([
    ["unavailable", "Reader unavailable (builtin)", null],
    ["failed", "Reading failed (builtin): The file could not be opened", "The file could not be opened"],
  ] as const)("describes a %s attachment reading", async (status, words, error) => {
    const attachment = base.documents[0]!;
    detail = {
      ...base,
      documents: [{ ...attachment, latest_run: { ...attachment.latest_run!, status, error } }],
    };
    renderEmail();
    expect(await screen.findByText(words)).toBeInTheDocument();
  });

  it("says when the email is still being worked, and why", async () => {
    detail = { ...base, status: "received", submissions: [], kind: "unknown" };
    renderEmail();
    expect(await screen.findByRole("status")).toHaveTextContent(
      "one at a time",
    );
    expect(
      screen.getByText(/a submission is opened once the email has been read/),
    ).toBeInTheDocument();
  });

  it("asks for the lists of files again once the email has been read", async () => {
    detail = { ...base, status: "received", submissions: [], kind: "unknown" };
    const client = renderEmail();
    const again = vi.spyOn(client, "invalidateQueries");
    await screen.findByText(/a submission is opened once the email has been read/);
    expect(again).not.toHaveBeenCalled();
    detail = base;
    await act(() => client.refetchQueries({ queryKey: ["email", "e1"] }));
    await waitFor(() => expect(again).toHaveBeenCalledExactlyOnceWith({ queryKey: ["submissions"] }));
  });

  it("lists the reasons an email needs review", async () => {
    detail = {
      ...base,
      status: "needs_review",
      submissions: [],
      attention: [{ code: "unknown_sender", severity: "error", message: "x@y.example is not a known broker contact", fields: [] }],
    }; // prettier-ignore
    renderEmail();
    expect(
      within(await screen.findByLabelText("Why this email needs review")).getByText(
        "x@y.example is not a known broker contact",
      ),
    ).toBeInTheDocument();
  });

  it("shows the model's reason for reading an email as unrelated, and lets a person overrule it", async () => {
    detail = {
      ...base,
      status: "unrelated",
      kind: "unrelated",
      submissions: [],
      reading: {
        by: "model",
        confidence: 0.9,
        reason: "An internal note, not a broker submission",
      },
    };
    renderEmail();
    expect(
      await screen.findByText(
        "The model's reading (90% sure): An internal note, not a broker submission",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Treat this email as a submission" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Read as not a submission. If it is one, for example a colleague's referral with the broker's email attached, say so here and it is worked as a submission.",
      ),
    ).toBeInTheDocument();
    const form = within(screen.getByRole("form", { name: "Resolve email" }));
    expect(
      await form.findByRole("option", {
        name: "Matched from the sender: Hollowell Insurance Agency",
      }),
    ).toBeInTheDocument();
  });

  it("asks a person to decide what an email waiting for one is", async () => {
    detail = {
      ...base,
      status: "needs_review",
      kind: "unknown",
      submissions: [],
      sender_broker: null,
    };
    renderEmail();
    expect(
      await screen.findByRole("heading", { name: "Decide what this email is" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/Read as not a submission/),
    ).not.toBeInTheDocument();
    expect(
      await screen.findByText(
        "tamsin@hollowell-brokers.example is not a known broker contact. Choose the broker, or add it to the list.",
      ),
    ).toBeInTheDocument();
  });

  it("offers no correction without the permission", async () => {
    detail = {
      ...base,
      status: "unrelated",
      kind: "unrelated",
      submissions: [],
    };
    permissions = ["submission:read"];
    renderEmail();
    expect(
      await screen.findByRole("heading", { level: 1 }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("form", { name: "Resolve email" }),
    ).not.toBeInTheDocument();
  });

  it("deletes the email, after saying what goes and asking why", async () => {
    const user = userEvent.setup();
    renderEmail();
    await user.click(
      await screen.findByRole("button", { name: "Delete this email" }),
    );
    const form = within(screen.getByRole("form", { name: "Delete email" }));
    expect(
      form.getByText(/the email and its 3 stored documents/),
    ).toBeInTheDocument();
    expect(
      form.getByText(
        "submission SUB-2026-00051 (Acme Print LLC), with every value read for it;",
      ),
    ).toBeInTheDocument();
    const confirm = form.getByRole("button", { name: "Delete for good" });
    expect(confirm).toBeDisabled();
    await user.type(
      form.getByLabelText("Reason for deleting"),
      "Real data, uploaded by mistake",
    );
    await user.click(confirm);
    await waitFor(() =>
      expect(screen.getByText("Intake list")).toBeInTheDocument(),
    );
    expect(posts).toEqual([
      {
        path: "/api/intake/emails/e1/delete",
        body: { reason: "Real data, uploaded by mistake" },
      },
    ]);
  });

  const everything = ["summary", "all drafts", "AI check", "agent findings"];
  const stays = (over: Partial<ChangedSubmission> = {}): ChangedSubmission => ({
    id: "s1", reference: "SUB-2026-00051", insured_name: "Acme Print LLC",
    name_after: null, reviewed: 0, written: [], score: null, ...over,
  });

  async function card(submissions_changed: ChangedSubmission[]) {
    detail = { ...base, deletion: { ...base.deletion, submissions_deleted: [], submissions_changed, documents: 2 } };
    renderEmail();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Delete this email" }));
    const form = within(screen.getByRole("form", { name: "Delete email" }));
    return {
      user,
      form,
      lines: form.getAllByRole("listitem").map((item) => item.textContent).slice(1, -1),
      after: form.queryByText(/What a person typed/)?.textContent?.trim(),
    };
  }

  it("says before the click what goes with the email and what the submission is called then", async () => {
    const { lines, after } = await card([
      stays({ name_after: "Brackenridge Lamp Works, Inc.", reviewed: 5, written: everything, score: "again" }),
    ]);
    expect(lines).toEqual([
      "from submission SUB-2026-00051 (Acme Print LLC): the documents this email added and every value read from them, also 5 that a person confirmed or corrected;",
      "that submission's summary, all drafts, AI check and agent findings, because they may quote the documents. A new AI check costs money;",
    ]);
    expect(after).toBe(
      "SUB-2026-00051 is then called Brackenridge Lamp Works, Inc. What a person typed stays, except on a building, a vehicle or another entry that only this email listed. The other documents and emails fill in the rest; what none of them says is unknown. The score is worked out again.",
    );
  });

  it("does not promise that every line of the history about them goes where a submission stays", async () => {
    const { form } = await card([stays()]);
    expect(form.getAllByRole("listitem").at(-1)).toHaveTextContent(
      "most of what the activity history says about them. What stays: who did what and when, some lines about flags and insureds, and this deletion with your reason.",
    );
  });

  it("names only what is there", async () => {
    const { lines, after } = await card([stays()]);
    expect(lines).toEqual([
      "from submission SUB-2026-00051 (Acme Print LLC): the documents this email added and every value read from them;",
    ]);
    expect(after).toBe(
      "What a person typed stays, except on a building, a vehicle or another entry that only this email listed. The other documents and emails fill in the rest; what none of them says is unknown.",
    );
  });

  it.each([
    [["summary"], "that submission's summary, because it may quote the documents;"],
    [["AI check"], "that submission's AI check, because it may quote the documents. A new AI check costs money;"],
    [["summary", "all drafts"], "that submission's summary and all drafts, because they may quote the documents;"],
    [["agent findings"], "that submission's agent findings, because they may quote the documents;"],
  ])("names of what was written only %j", async (written, line) => {
    expect((await card([stays({ written })])).lines[1]).toBe(line);
  });

  it("says that nothing else names the insured", async () => {
    const { after } = await card([stays({ name_after: "Unknown insured", score: "again" })]);
    expect(after).toMatch(/^SUB-2026-00051 is then called "Unknown insured", because nothing else names it\. What a person typed/);
  });

  it.each([
    [["stays"], "The stage and the score stay as they were decided."],
    [["again", "stays"], "The score is worked out again, except on a submission that is already decided."],
  ] as const)("says what happens to the score: %j", async (scores, last) => {
    const { after } = await card(scores.map((score, i) => stays({ id: `s${i}`, score })));
    expect(after!.endsWith(`is unknown. ${last}`)).toBe(true);
  });

  it.each(["follow_up", "origin", "unlinked"])("names only the email when there are no documents (%s)", async kind => {
    detail = { ...base, documents: [],
      submissions: kind === "unlinked" ? [] : [{ ...base.submissions[0]!, role: kind === "origin" ? "origin" : "follow_up" }],
      deletion: { ...base.deletion, documents: 0, submissions_deleted: kind === "origin" ? base.deletion.submissions_deleted : [] } };
    renderEmail();
    await userEvent.click(await screen.findByRole("button", { name: "Delete this email" }));
    const form = within(screen.getByRole("form", { name: "Delete email" }));
    const items = form.getAllByRole("listitem");
    expect(items[0]?.textContent).toBe("the email;");
    expect(items).toHaveLength(kind === "origin" ? 3 : 2);
    if (kind !== "origin") expect(items.at(-1)?.textContent).toBe(
      "what the activity history says about it. The history keeps who did what and when, and records this deletion with your reason.",
    );
    expect(!!form.queryByText("SUB-2026-00051 (Acme Print LLC) stays as it is.")).toBe(kind === "follow_up");
    expect(form.queryByText(/may quote|worked out again/)).toBeNull();
  });

  it("refreshes a recently opened file as soon as the person returns from Intake", async () => {
    detail = { ...base, deletion: { ...base.deletion, submissions_deleted: [stays({ id: "gone", reference: "SUB-2026-00054" })], submissions_changed: [stays()] } };
    const client = renderEmail();
    const topics = ["triage", "flags", "summary", "key-figures", "documents", "activity", "ai-check"];
    const lists = ["emails", "submissions", "clearance", "brief", "follow-ups"];
    for (const id of ["s1", "gone", "other"]) {
      for (const key of [...topics, "submission"]) client.setQueryData([key, id], "old");
    }
    for (const key of lists) client.setQueryData([key, "list"], "old");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Delete this email" }));
    await user.type(screen.getByLabelText("Reason for deleting"), "Another file");
    await user.click(screen.getByRole("button", { name: "Delete for good" }));
    await screen.findByText("Intake list");
    expect(client.getQueryData(["submission", "s1"])).toBeUndefined();
    for (const key of [...topics, "submission"]) {
      expect(client.getQueryData([key, "gone"])).toBeUndefined();
      expect(client.getQueryState([key, "other"])?.isInvalidated).toBe(false);
    }
    for (const key of [...topics, ...lists]) {
      const queryKey = [key, lists.includes(key) ? "list" : "s1"];
      expect(await client.fetchQuery({ queryKey, staleTime: 15_000, queryFn: () => "new" }), key).toBe("new");
    }
  });

  it("takes the submissions that stay along to Intake, by number alone", async () => {
    const { user, form } = await card([stays({ score: "again" })]);
    await user.type(form.getByLabelText("Reason for deleting"), "Another client");
    await user.click(form.getByRole("button", { name: "Delete for good" }));
    expect(await screen.findByText('{"deleted":true,"documents":true,"changed":[{"id":"s1","reference":"SUB-2026-00051"}]}')).toBeInTheDocument();
  });

  it("says nothing of what stays where the submission goes with its email", async () => {
    const user = userEvent.setup();
    renderEmail();
    await user.click(await screen.findByRole("button", { name: "Delete this email" }));
    const form = within(screen.getByRole("form", { name: "Delete email" }));
    expect(form.queryByText(/a person (confirmed|typed)/)).not.toBeInTheDocument();
    expect(form.getAllByRole("listitem").at(-1)).toHaveTextContent(
      "what the activity history says about them. The history keeps who did what and when, and records this deletion with your reason.",
    );
  });

  it("says who may delete, when someone else presses delete", async () => {
    const user = userEvent.setup();
    detail = {
      ...base,
      uploaded_by: "Tamsin Ure",
      deletion: {
        ...base.deletion,
        allowed: false,
        reason:
          "Only Tamsin Ure, who uploaded this email, or an underwriting manager can delete it",
      },
    };
    renderEmail();
    expect(
      await screen.findByText(/uploaded by Tamsin Ure/),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Delete this email" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "You can't delete this email. Only Tamsin Ure, who uploaded this email, or an underwriting manager can delete it.",
    );
    expect(
      screen.queryByLabelText("Reason for deleting"),
    ).not.toBeInTheDocument();
    expect(posts).toEqual([]);
  });

  it("previews an attachment on the page, and downloads the original", async () => {
    const user = userEvent.setup();
    renderEmail();
    await screen.findByText("acme_application.pdf");
    const preview = screen.getAllByRole("button", { name: "Preview" })[0]!;
    await user.click(preview);
    const region = await screen.findByRole("region", {
      name: "Preview of acme_application.pdf",
    });
    expect(
      await within(region).findByText("PDF of 4 bytes"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Hide preview" }));
    expect(screen.queryByRole("region")).not.toBeInTheDocument();

    const made = vi.fn(() => "blob:file");
    vi.stubGlobal(
      "URL",
      Object.assign(URL, { createObjectURL: made, revokeObjectURL: vi.fn() }),
    );
    const clicked: string[] = [];
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(function (this: HTMLAnchorElement) {
        clicked.push(this.download);
      });
    await user.click(
      screen.getByRole("button", { name: "Download acme_loss_runs.pdf" }),
    );
    await waitFor(() => expect(clicked).toEqual(["acme_loss_runs.pdf"]));
    expect(made).toHaveBeenCalledOnce();
    click.mockRestore();
  });
});

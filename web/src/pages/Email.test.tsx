import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { DocumentInfo, EmailDetail, Me } from "@/lib/api";
import { session } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { EmailPage } from "@/pages/Email";

vi.mock("@/components/review/PdfViewer", () => ({
  PdfViewer: ({ data }: { data: ArrayBuffer }) => (
    <p>PDF of {data.byteLength} bytes</p>
  ),
}));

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
        const done = { submissions_deleted: ["SUB-2026-00051"], submissions_changed: [], documents_deleted: 3 };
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
            <Route path="/intake" element={<p>Intake list</p>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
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

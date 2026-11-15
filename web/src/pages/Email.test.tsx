import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { DocumentInfo, EmailDetail, Me } from "@/lib/api";
import { session } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { EmailPage } from "@/pages/Email";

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
  subject: "New submission: Acme Print LLC",
  received_at: "2026-11-10T09:00:00Z",
  status: "processed",
  kind: "new_submission",
  attention: [],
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
  reading: null,
  duplicate: false,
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
          { code: "totals_disagree", severity: "error", message: "Totals disagree", fields: [] },
        ],
        value_count: 33,
      },
    }),
    document({ id: "d2", filename: "acme_loss_runs.pdf", type: "loss_run" }),
    document({ id: "d3", filename: "photo.jpg", type: "unknown", submission_id: null }),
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

beforeEach(() => {
  detail = base;
  permissions = me.permissions;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const path = new URL(String(input), "http://localhost").pathname;
      const body = path === "/api/me" ? { ...me, permissions } : path === "/api/submissions/filters"
        ? { stages: [], lines: [], brokers: [], underwriters: [] }
        : detail; // prettier-ignore
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
});

function renderEmail() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/intake/emails/e1"]}>
        <AuthProvider>
          <Routes>
            <Route path="/intake/emails/:id" element={<EmailPage />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("EmailPage", () => {
  it("shows each attachment, how far it has got, and the submission to review", async () => {
    renderEmail();
    expect(await screen.findByRole("heading", { name: "New submission: Acme Print LLC" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Acme Print LLC: review documents/ })).toHaveAttribute(
      "href",
      "/submissions/s1/review",
    );
    expect(screen.getByText(/33 values read by builtin 1.0.0\+claude-opus-5-5, 1m/)).toBeInTheDocument();
    expect(screen.getByText("Totals disagree")).toBeInTheDocument();
    expect(screen.getByText("Waiting to be read")).toBeInTheDocument();
    expect(screen.getByText("Not classified yet")).toBeInTheDocument();
    expect(screen.getByText("Please find attached a new submission.")).toBeInTheDocument();
  });

  it("says when the email is still being worked, and why one waits for a person", async () => {
    detail = { ...base, status: "received", submissions: [], kind: "unknown" };
    renderEmail();
    expect(await screen.findByRole("status")).toHaveTextContent("one at a time");
    expect(screen.getByText(/a submission is opened once the email has been read/)).toBeInTheDocument();
  });

  it("lists the reasons an email is waiting for a person", async () => {
    detail = {
      ...base,
      status: "needs_review",
      submissions: [],
      attention: [{ code: "unknown_sender", severity: "error", message: "x@y.example is not a known broker contact", fields: [] }],
    }; // prettier-ignore
    renderEmail();
    expect(
      within(await screen.findByLabelText("Why it needs a person")).getByText(
        "x@y.example is not a known broker contact",
      ),
    ).toBeInTheDocument();
  });

  it("shows Claude's reason for reading an email as unrelated, and lets a person overrule it", async () => {
    detail = {
      ...base,
      status: "unrelated",
      kind: "unrelated",
      submissions: [],
      reading: { by: "model", confidence: 0.9, reason: "An internal note, not a broker submission" },
    };
    renderEmail();
    expect(
      await screen.findByText("Claude's reading (90% sure): An internal note, not a broker submission"),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Is this a submission after all?" })).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Resolve email" })).toBeInTheDocument();
  });

  it("offers no correction without the permission", async () => {
    detail = { ...base, status: "unrelated", kind: "unrelated", submissions: [] };
    permissions = ["submission:read"];
    renderEmail();
    expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Resolve email" })).not.toBeInTheDocument();
  });
});

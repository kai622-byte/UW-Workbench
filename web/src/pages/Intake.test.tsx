import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { EmailListItem, EmailPage, IntakeConfig, Me } from "@/lib/api";
import { session } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { IntakePage } from "@/pages/Intake";

const me: Me = {
  id: "u1",
  name: "Dexter Lindgren",
  title: "Underwriting Assistant",
  email: "dexter@example.test",
  roles: [{ key: "underwriting_assistant", name: "Underwriting assistant" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Test Carrier" },
  permissions: ["submission:read", "intake:manage", "fact:review"],
};

function email(n: number, overrides: Partial<EmailListItem> = {}): EmailListItem {
  return {
    id: `e${n}`,
    source: "upload",
    sender: "tamsin@hollowell-brokers.example",
    sender_name: "Tamsin Abernathy",
    forwarded_by: null,
    subject: `New submission: Insured ${n} LLC`,
    received_at: "2026-11-10T09:00:00Z",
    status: "processed",
    kind: "new_submission",
    attention: [],
    can_retry: false,
    attachment_count: 3,
    submissions: [
      {
        id: `s${n}`,
        reference: `SUB-2026-0005${n}`,
        insured_name: `Insured ${n} LLC`,
        role: "origin",
        stage: "extracted",
        stage_label: "Extracted",
      },
    ],
    ...overrides,
  };
}

const waiting = email(2, {
  can_retry: true,
  status: "needs_review",
  kind: "unknown",
  submissions: [],
  attention: [
    { code: "unknown_sender", severity: "error", message: "x@y.example is not a known broker contact", fields: [] },
  ],
}); // prettier-ignore

let config: IntakeConfig;
let listed: EmailListItem[];
let permissions: string[];
let requests: { method: string; path: string; search: string; body: unknown }[];
let holdFirstList: Promise<void> | null;

beforeEach(() => {
  config = {
    slots: [
      { slot: "submission_documents", provider: "builtin", available: ["builtin", "in-house"] },
      { slot: "loss_runs", provider: "in-house", available: ["builtin", "in-house"] },
    ],
    model: "configured",
    model_name: "claude-opus-5-5",
    model_route: "anthropic",
    mailbox: null,
  };
  permissions = me.permissions;
  listed = [email(1), waiting];
  requests = [];
  holdFirstList = null;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      const path = url.pathname.replace("/api", "");
      const method = init?.method ?? "GET";
      const body: unknown =
        init?.body instanceof FormData
          ? (init.body.get("file") as File).name
          : init?.body
            ? JSON.parse(String(init.body))
            : null;
      requests.push({ method, path, search: url.search, body });
      const json = (value: unknown, status = 200) =>
        new Response(JSON.stringify(value), { status });
      if (path === "/me") return json({ ...me, permissions });
      if (path === "/intake/config") return json(config);
      if (path === "/intake/brokers") {
        return json([{ id: "b1", name: "Hollowell Insurance Agency", kind: "retailer", appointed: true, email_domain: null, offices: [] }]);
      } // prettier-ignore
      if (path === "/intake/emails" && method === "POST") {
        listed = [...listed, email(3)];
        return json({ ...email(3), body: "", reading: null, documents: [], duplicate: false }, 201);
      }
      if (path === "/intake/emails") {
        const only = url.searchParams.getAll("status");
        const asked = listed;
        if (holdFirstList) {
          const hold = holdFirstList;
          holdFirstList = null;
          await hold;
        }
        const items = asked.filter((e) => only.length === 0 || only.includes(e.status));
        return json({ items, total: items.length, page: 1, page_size: 50, needs_review: 1 } satisfies EmailPage);
      } // prettier-ignore
      if (path === "/intake/emails/e2") {
        return json({
          ...waiting,
          body: "",
          documents: [],
          duplicate: false,
          reading: { reason: "A new account", submissions: [{ insured_name: "Insured 2 LLC" }] },
          sender_broker: null,
          sender_internal: false,
          attached_emails: [],
          suggested_broker: null,
        });
      }
      return json({ ...waiting, body: "", reading: null, documents: [], duplicate: false, sender_broker: null, sender_internal: false, attached_emails: [], suggested_broker: null }); // prettier-ignore
    }),
  );
});

function renderIntake(state?: unknown) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[{ pathname: "/intake", state }]}>
        <AuthProvider>
          <IntakePage />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}

describe("IntakePage", () => {
  it("asks for the lists of files again once the last email of the list has been read", async () => {
    listed = [{ ...email(3), status: "received" }];
    const client = renderIntake();
    const again = vi.spyOn(client, "invalidateQueries");
    await waitFor(() => expect(client.getQueryData(["emails", false])).toMatchObject({ items: [{ status: "received" }] }));
    expect(again).not.toHaveBeenCalled();
    listed = [{ ...email(3), status: "processed" }];
    await act(() => client.refetchQueries({ queryKey: ["emails"] }));
    await waitFor(() => expect(again.mock.calls).toEqual([[{ queryKey: ["submissions"] }]]));
  });

  it("offers to try again only where the API says that can change something", async () => {
    const note = "winmail.dat may hold files that cannot be opened here";
    listed = [
      waiting,
      email(5, {
        status: "needs_review",
        attention: [{ code: "sealed_file", severity: "warning", message: note, fields: [] }],
      }),
    ];
    renderIntake();
    expect(await screen.findByText(note)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /Try again/ })).toHaveLength(1);
  });


  it("names the cost of reading each new email before an upload", async () => {
    renderIntake();
    expect(await screen.findByText(/is held for review\. AI reads each new email, which costs a little each time\.$/)).toBeVisible();
  });

  it("says after a deletion which submissions have changed, each with a link", async () => {
    const files = [{ id: "s1", reference: "SUB-2026-00063" }, { id: "s2", reference: "SUB-2026-00064" }];
    renderIntake({ deleted: true, documents: true, changed: files });
    const link = await screen.findByRole("link", { name: "SUB-2026-00063" });
    expect(link).toHaveAttribute("href", "/submissions/s1");
    expect(screen.getByRole("link", { name: "SUB-2026-00064" })).toHaveAttribute("href", "/submissions/s2");
    expect(link.parentElement).toHaveTextContent(
      "The email was deleted, with its documents and every value read from it. SUB-2026-00063 has changed: its other documents and emails count now. SUB-2026-00064 has changed: its other documents and emails count now.",
    );
  });

  it("names no submission where the deletion changed none", async () => {
    renderIntake({ deleted: true, documents: false, changed: [] });
    expect(await screen.findByText("The email was deleted, with every value read from it.")).toBeInTheDocument();
    expect(screen.queryByText(/has changed/)).not.toBeInTheDocument();
  });

  it("lists emails with what they became and why any is waiting", async () => {
    renderIntake();
    expect(await screen.findByText("New submission: Insured 1 LLC")).toBeInTheDocument();
    expect(screen.getByText("2 emails")).toBeInTheDocument();
    // The subject opens the email; the submission it became opens its review screen.
    expect(screen.getByRole("link", { name: "New submission: Insured 1 LLC" })).toHaveAttribute(
      "href",
      "/intake/emails/e1",
    );
    expect(screen.getByRole("link", { name: /^Insured 1 LLC/ })).toHaveAttribute(
      "href",
      "/submissions/s1/review",
    );
    expect(screen.getByText("Review needed")).toBeInTheDocument();
    expect(screen.getByText("x@y.example is not a known broker contact")).toBeInTheDocument();
    // Which provider reads each kind of document is stated, slot by slot.
    expect(screen.getByText("Submission documents read by")).toBeInTheDocument();
    expect(screen.getByText("the in-house reader")).toBeInTheDocument();
  });

  it("names the model and the route it is reached by", async () => {
    config = { ...config, model_name: "gpt-5-mini", model_route: "foundry-gpt" };
    renderIntake();
    expect(await screen.findByText("Model gpt-5-mini, route foundry-gpt")).toBeInTheDocument();
  });

  it("says plainly when no language model is configured", async () => {
    config = { ...config, model: "not_configured" };
    renderIntake();
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Automatic reading is unavailable",
    );
  });

  it("shows the mailbox it watches, when it was last checked, and who forwarded an email", async () => {
    vi.useFakeTimers({ now: new Date("2026-11-15T12:00:00Z"), shouldAdvanceTime: true });
    config = {
      ...config,
      mailbox: {
        address: "submissions@quillfeather.example",
        checked_at: "2026-11-15T11:58:00Z",
        taken: 0,
        last_taken_at: "2026-11-15T09:00:00Z",
        error: null,
      },
    };
    listed = [email(1, { source: "mailbox", forwarded_by: "odile@quillfeather.example" })];
    renderIntake();
    expect(await screen.findByLabelText("Mailbox")).toHaveTextContent(
      "Watching submissions@quillfeather.example · checked 2m ago · last email taken in 3h ago",
    );
    expect(screen.getByText("forwarded by odile@quillfeather.example")).toBeInTheDocument();
    vi.useRealTimers();
  });

  it("says when checking the mailbox failed, and why", async () => {
    config = {
      ...config,
      mailbox: {
        address: "submissions@quillfeather.example",
        checked_at: new Date().toISOString(),
        taken: 0,
        last_taken_at: null,
        error: "MailboxError: Microsoft Graph answered 401",
      },
    };
    renderIntake();
    expect(await screen.findByLabelText("Mailbox")).toHaveTextContent(
      "Checking submissions@quillfeather.example failed 0m ago: MailboxError: Microsoft Graph answered 401",
    );
  });

  it("uploads an .eml file", async () => {
    const user = userEvent.setup();
    renderIntake();
    await screen.findByText("New submission: Insured 1 LLC");
    const file = new File(["From: a@b.example\n\nhello"], "broker.eml", { type: "message/rfc822" });
    await user.upload(screen.getByLabelText("Email files to upload"), file);
    await waitFor(() =>
      expect(requests).toContainEqual({
        method: "POST",
        path: "/intake/emails",
        search: "",
        body: "broker.eml",
      }),
    );
  });

  it("lists an upload that lands while the list is still being read for the first time", async () => {
    let answerFirstList = () => {};
    holdFirstList = new Promise((resolve) => {
      answerFirstList = resolve;
    });
    const user = userEvent.setup();
    renderIntake();
    const file = new File(["From: a@b.example\n\nhello"], "broker.eml", { type: "message/rfc822" });
    await user.upload(await screen.findByLabelText("Email files to upload"), file);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /Upload email/ })).toHaveTextContent("Upload email (.eml)"),
    );
    expect(requests.filter((r) => r.method === "POST")).toHaveLength(1);
    answerFirstList();
    expect(await screen.findByText("New submission: Insured 3 LLC")).toBeInTheDocument();
    expect(screen.getByText("3 emails")).toBeInTheDocument();
  });

  it("filters to the queue and resolves an email", async () => {
    const user = userEvent.setup();
    renderIntake();
    await screen.findByText("New submission: Insured 1 LLC");
    await user.click(screen.getByLabelText(/Only show emails needing review/));
    await waitFor(() =>
      expect(requests.at(-1)?.search).toBe("?status=needs_review&status=failed"),
    );
    await waitFor(() =>
      expect(screen.queryByText("New submission: Insured 1 LLC")).not.toBeInTheDocument(),
    );

    await user.click(screen.getByRole("button", { name: "Resolve" }));
    const form = within(await screen.findByRole("form", { name: "Resolve email" }));
    expect(await form.findByText("The reading suggested: A new account")).toBeInTheDocument();
    expect(form.getByRole("button", { name: "Save decision" })).toBeDisabled();
    await user.selectOptions(form.getByLabelText("Broker"), "Hollowell Insurance Agency");
    await user.click(form.getByRole("button", { name: "Save decision" }));
    await waitFor(() =>
      expect(requests).toContainEqual({
        method: "POST",
        path: "/intake/emails/e2/resolve",
        search: "",
        body: { kind: "new_submission", broker_id: "b1" },
      }),
    );
  });

  it("offers to treat an email read as not a submission as one", async () => {
    listed = [
      email(1),
      email(4, { status: "unrelated", kind: "unrelated", submissions: [], subject: "Fwd: referral" }),
    ];
    renderIntake();
    await screen.findByText("Fwd: referral");
    expect(screen.getByRole("button", { name: "Treat as a submission" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Resolve" })).not.toBeInTheDocument();
  });

  it("offers no upload or resolve without the permission", async () => {
    permissions = ["submission:read"];
    listed = [
      email(1),
      waiting,
      email(4, { status: "unrelated", kind: "unrelated", submissions: [], subject: "Fwd: referral" }),
    ];
    renderIntake();
    await screen.findByText("New submission: Insured 1 LLC");
    expect(screen.getByText("Fwd: referral")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Upload email/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Resolve" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Treat as a submission" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Try again/ })).not.toBeInTheDocument();
  });
});

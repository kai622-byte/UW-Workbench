import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ResolveForm } from "@/components/ResolveEmailForm";
import { session, type EmailDetail, type IntakeBroker } from "@/lib/api";

const base: EmailDetail = {
  id: "e1",
  source: "upload",
  sender: "rowan@birch-agency.example",
  sender_name: "Rowan Pell",
  forwarded_by: null,
  subject: "New submission: Birch Foods",
  received_at: "2026-11-10T09:00:00Z",
  status: "needs_review",
  kind: "new_submission",
  attention: [],
  attachment_count: 0,
  submissions: [],
  uploaded_by: "Dexter Lindgren",
  body: "",
  reading: null,
  documents: [],
  deletion: {
    allowed: true,
    reason: null,
    submissions_deleted: [],
    submissions_changed: [],
    documents: 0,
    other_emails: 0,
  },
  duplicate: false,
  sender_broker: null,
  sender_internal: false,
};

function broker(id: string, name: string): IntakeBroker {
  return { id, name, kind: "retailer", appointed: false, email_domain: null, offices: [] };
}

let detail: EmailDetail;
let brokers: IntakeBroker[];
let posted: { path: string; body: unknown }[];
let fetched: string[];
let failing: Record<string, string>;

beforeEach(() => {
  detail = base;
  brokers = [broker("b1", "Hollowell Insurance Agency"), broker("b2", "Lodestar Row Insurance Brokers")];
  posted = [];
  fetched = [];
  failing = {};
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname.replace("/api", "");
      const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });
      if (init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        posted.push({ path, body });
        if (path === "/intake/brokers") {
          const made = broker("b9", String(body.name));
          brokers = [...brokers, made];
          return json(made, 201);
        }
        return json(detail);
      }
      fetched.push(path);
      if (failing[path]) return json({ detail: failing[path] }, 500);
      if (path === "/intake/brokers") return json(brokers);
      if (path === "/submissions/filters") {
        return json({ stages: [], lines: [], underwriters: [], brokers: [{ id: "q1", name: "Only in the queue" }] });
      } // prettier-ignore
      return json(detail);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderForm() {
  const done = vi.fn();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ResolveForm emailId="e1" onDone={done} />
    </QueryClientProvider>,
  );
  return { done, form: within(screen.getByRole("form", { name: "Resolve email" })) };
}

describe("ResolveForm", () => {
  it("lists every broker of the organisation, not only those in the queue", async () => {
    const { form } = renderForm();
    expect(await form.findByRole("option", { name: "Lodestar Row Insurance Brokers" })).toBeInTheDocument();
    expect(form.getByRole("option", { name: "Hollowell Insurance Agency" })).toBeInTheDocument();
    expect(form.queryByRole("option", { name: "Only in the queue" })).not.toBeInTheDocument();
    expect(fetched).toContain("/intake/brokers");
    expect(fetched).not.toContain("/submissions/filters");
  });

  it("names the broker the sender is matched to, and saves without choosing one", async () => {
    detail = { ...base, sender_broker: { id: "b1", name: "Hollowell Insurance Agency" } };
    const { form, done } = renderForm();
    expect(
      await form.findByRole("option", { name: "Matched from the sender: Hollowell Insurance Agency" }),
    ).toBeInTheDocument();
    expect(form.queryByText(/is not a known broker contact/)).not.toBeInTheDocument();
    const save = form.getByRole("button", { name: "Save decision" });
    expect(save).toBeEnabled();
    await userEvent.setup().click(save);
    await waitFor(() => expect(done).toHaveBeenCalled());
    expect(posted).toEqual([{ path: "/intake/emails/e1/resolve", body: { kind: "new_submission" } }]);
  });

  it("asks for the broker when the sender is not a known contact, and saves only once one is chosen", async () => {
    const user = userEvent.setup();
    const { form } = renderForm();
    expect(await form.findByRole("option", { name: "Choose the broker" })).toBeInTheDocument();
    expect(
      await form.findByText(
        "rowan@birch-agency.example is not a known broker contact. Choose the broker, or add it to the list.",
      ),
    ).toBeInTheDocument();
    const save = form.getByRole("button", { name: "Save decision" });
    expect(save).toBeDisabled();

    await user.selectOptions(form.getByLabelText("This email is"), "Not a submission");
    expect(save).toBeEnabled();
    await user.selectOptions(form.getByLabelText("This email is"), "A new submission");
    expect(save).toBeDisabled();

    await user.selectOptions(await form.findByLabelText("Broker"), "Lodestar Row Insurance Brokers");
    expect(save).toBeEnabled();
    await user.type(form.getByLabelText("Insured"), "Birch Foods LLC");
    await user.click(save);
    await waitFor(() =>
      expect(posted).toContainEqual({
        path: "/intake/emails/e1/resolve",
        body: { kind: "new_submission", broker_id: "b2", insured_name: "Birch Foods LLC" },
      }),
    );
  });

  it("adds a broker on the spot, chooses it and says so", async () => {
    const user = userEvent.setup();
    const { form } = renderForm();
    await form.findByText(/is not a known broker contact/);
    await user.click(form.getByRole("button", { name: "Add a broker" }));
    const add = within(screen.getByRole("form", { name: "Add a broker" }));
    expect(add.getByLabelText("Contact email (optional)")).toHaveValue("rowan@birch-agency.example");
    await user.type(add.getByLabelText("Broker name"), "Birch Agency");
    await user.type(add.getByLabelText("Office name"), "Head office");
    await user.type(add.getByLabelText("City"), "Toledo");
    await user.type(add.getByLabelText("State"), "OH");
    await user.click(add.getByRole("button", { name: "Add to the list of brokers" }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Birch Agency was added to the list of brokers.",
    );
    expect(screen.queryByRole("form", { name: "Add a broker" })).not.toBeInTheDocument();
    expect(form.getByRole("button", { name: "Add a broker" })).toHaveFocus();
    expect(form.getByLabelText("Broker")).toHaveValue("b9");
    expect(form.getByRole("option", { name: "Birch Agency", selected: true })).toBeInTheDocument();
    expect(form.getByRole("button", { name: "Save decision" })).toBeEnabled();
  });

  it("does not offer a person's own earlier decision as what the reading suggested", async () => {
    detail = {
      ...base,
      status: "unrelated",
      kind: "unrelated",
      reading: { by: "user", reason: "Decided by Dexter Lindgren" },
    };
    const { form } = renderForm();
    await form.findByText(/is not a known broker contact/);
    expect(form.queryByText(/The reading suggested/)).not.toBeInTheDocument();
  });

  it("closes the add form on cancel and sends nothing", async () => {
    const user = userEvent.setup();
    const { form } = renderForm();
    await form.findByText(/is not a known broker contact/);
    await user.click(form.getByRole("button", { name: "Add a broker" }));
    const add = within(screen.getByRole("form", { name: "Add a broker" }));
    expect(add.getByLabelText("Broker name")).toHaveFocus();
    await user.click(add.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("form", { name: "Add a broker" })).not.toBeInTheDocument();
    expect(form.getByRole("button", { name: "Add a broker" })).toHaveFocus();
    expect(posted).toEqual([]);
  });

  it("says why it cannot go on when the email cannot be read", async () => {
    failing["/intake/emails/e1"] = "The email could not be read";
    const { form } = renderForm();
    expect(await form.findByRole("alert")).toHaveTextContent("The email could not be read");
    expect(form.getByRole("button", { name: "Save decision" })).toBeDisabled();
    expect(form.getByRole("button", { name: "Add a broker" })).toBeDisabled();
  });

  it("says why the list of brokers is empty when it cannot be read", async () => {
    failing["/intake/brokers"] = "The list of brokers could not be read";
    const { form } = renderForm();
    expect(await form.findByRole("alert")).toHaveTextContent("The list of brokers could not be read");
    expect(form.queryByRole("option", { name: "Lodestar Row Insurance Brokers" })).not.toBeInTheDocument();
  });
});

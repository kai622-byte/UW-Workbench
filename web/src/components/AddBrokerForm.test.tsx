import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AddBrokerForm } from "@/components/AddBrokerForm";
import { session, type EmailDetail, type IntakeBroker } from "@/lib/api";

const email: EmailDetail = {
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
  attached_emails: [],
  suggested_broker: null,
};

const created: IntakeBroker = {
  id: "b9",
  name: "Birch Agency",
  kind: "wholesaler",
  appointed: true,
  email_domain: null,
  offices: [{ id: "o9", name: "Head office", city: "Toledo", state: "OH" }],
};

let posted: { path: string; body: unknown }[];
let refusal: string | null;

beforeEach(() => {
  posted = [];
  refusal = null;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "POST") posted.push({ path, body: JSON.parse(String(init.body)) });
      if (path === "/api/intake/brokers" && init?.method === "POST") {
        return refusal
          ? new Response(JSON.stringify({ detail: refusal }), { status: 409 })
          : new Response(JSON.stringify(created), { status: 201 });
      }
      return new Response(JSON.stringify([]));
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderForm(detail: EmailDetail = email) {
  const added = vi.fn();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <AddBrokerForm email={detail} onAdded={added} onCancel={() => {}} />
    </QueryClientProvider>,
  );
  return { added, form: within(screen.getByRole("form", { name: "Add a broker" })) };
}

async function fillRequired(form: ReturnType<typeof within>) {
  const user = userEvent.setup();
  await user.type(form.getByLabelText("Broker name"), "Birch Agency");
  await user.type(form.getByLabelText("Office name"), "Head office");
  await user.type(form.getByLabelText("City"), "Toledo");
  await user.type(form.getByLabelText("State"), "oh");
  return user;
}

describe("AddBrokerForm", () => {
  it("fills in the contact from a sender outside the organisation, and leaves the domain empty", () => {
    const { form } = renderForm();
    expect(form.getByLabelText("Contact name (optional)")).toHaveValue("Rowan Pell");
    expect(form.getByLabelText("Contact email (optional)")).toHaveValue("rowan@birch-agency.example");
    expect(form.getByLabelText("Email domain (optional)")).toHaveValue("");
    expect(form.getByLabelText("Email domain (optional)")).toHaveAccessibleDescription(
      "Every email from this domain is then matched to this broker. Leave it empty for a public mail service.",
    );
    expect(form.getByLabelText("Kind")).toHaveValue("retailer");
    expect(form.getByLabelText("Appointed")).not.toBeChecked();
  });

  it("opens on the broker's name, and says which fields may be left out", () => {
    const { form } = renderForm();
    expect(form.getByLabelText("Broker name")).toHaveFocus();
    for (const label of ["Contact name (optional)", "Contact email (optional)", "Email domain (optional)"]) {
      expect(form.getByLabelText(label)).not.toBeRequired();
    }
    for (const label of ["Broker name", "Office name", "City", "State"]) {
      expect(form.getByLabelText(label)).toBeRequired();
    }
  });

  it("holds no value longer than the API keeps", () => {
    const { form } = renderForm();
    const lengths: [string, string][] = [
      ["Broker name", "200"],
      ["Office name", "200"],
      ["City", "100"],
      ["State", "2"],
      ["Contact name (optional)", "200"],
      ["Contact email (optional)", "320"],
      ["Email domain (optional)", "255"],
    ];
    for (const [label, length] of lengths) {
      expect(form.getByLabelText(label)).toHaveAttribute("maxlength", length);
    }
  });

  it("never fills in the contact from one of the organisation's own people", () => {
    const { form } = renderForm({
      ...email,
      sender: "priya.venkataraman@quillfeather.example",
      sender_name: "Priya Venkataraman",
      sender_internal: true,
    });
    expect(form.getByLabelText("Contact name (optional)")).toHaveValue("");
    expect(form.getByLabelText("Contact email (optional)")).toHaveValue("");
  });

  describe("a referral from one of the organisation's own people", () => {
    const referral: EmailDetail = {
      ...email,
      sender: "priya.venkataraman@quillfeather.example",
      sender_name: "Priya Venkataraman",
      sender_internal: true,
    };
    function attached(
      sender: string | null,
      changes: Partial<EmailDetail["attached_emails"][number]> = {},
    ): EmailDetail["attached_emails"][number] {
      return {
        document_id: `d-${sender}`,
        filename: "broker-email.eml",
        sender,
        sender_name: "Rowan Pell",
        internal: false,
        broker: null,
        ...changes,
      };
    }
    function contact(detail: EmailDetail) {
      const { form } = renderForm(detail);
      return [
        form.getByLabelText("Contact name (optional)"),
        form.getByLabelText("Contact email (optional)"),
      ].map((field) => (field as HTMLInputElement).value);
    }

    it("fills in the contact from the one attached email no broker has", () => {
      expect(
        contact({ ...referral, attached_emails: [attached("rowan@birch-agency.example")] }),
      ).toEqual(["Rowan Pell", "rowan@birch-agency.example"]);
    });

    it("never fills in the contact from an attached email of the organisation's own", () => {
      const own = attached("oren.pike@quillfeather.example", {
        sender_name: "Oren Pike",
        internal: true,
      });
      expect(contact({ ...referral, attached_emails: [own] })).toEqual(["", ""]);
    });

    it("leaves the contact empty when it cannot tell which attached email to take", () => {
      for (const attached_emails of [
        [attached("rowan@birch-agency.example"), attached("ivo@marsh-agency.example")],
        [attached("rowan@birch-agency.example", { broker: { id: "b1", name: "Birch" } })],
        [attached(null)],
      ]) {
        expect(contact({ ...referral, attached_emails })).toEqual(["", ""]);
        cleanup();
      }
    });

    it("takes an outside sender's own address before an attached email's", () => {
      expect(
        contact({ ...email, attached_emails: [attached("ivo@marsh-agency.example")] }),
      ).toEqual(["Rowan Pell", "rowan@birch-agency.example"]);
    });
  });

  it("does not fill in the contact when the sender is already matched to a broker", () => {
    const { form } = renderForm({ ...email, sender_broker: { id: "b1", name: "Hollowell" } });
    expect(form.getByLabelText("Contact name (optional)")).toHaveValue("");
    expect(form.getByLabelText("Contact email (optional)")).toHaveValue("");
  });

  it("cannot be sent until the name, the office, its city and its state are given", async () => {
    const { form } = renderForm();
    const send = form.getByRole("button", { name: "Add to the list of brokers" });
    expect(send).toBeDisabled();
    const user = userEvent.setup();
    await user.type(form.getByLabelText("Broker name"), "Birch Agency");
    await user.type(form.getByLabelText("Office name"), "Head office");
    await user.type(form.getByLabelText("City"), "Toledo");
    expect(send).toBeDisabled();
    await user.type(form.getByLabelText("State"), "o");
    expect(send).toBeDisabled();
    await user.type(form.getByLabelText("State"), "h");
    expect(form.getByLabelText("State")).toHaveValue("OH");
    expect(send).toBeEnabled();

    await user.clear(form.getByLabelText("Contact email (optional)"));
    expect(send).toBeDisabled();
    expect(form.getByText("Give both the contact's name and email, or neither.")).toBeInTheDocument();
    await user.clear(form.getByLabelText("Contact name (optional)"));
    expect(send).toBeEnabled();
  });

  it("sends what was given and hands back the broker the API made", async () => {
    const { form, added } = renderForm();
    const user = await fillRequired(form);
    await user.selectOptions(form.getByLabelText("Kind"), "Wholesaler");
    await user.click(form.getByLabelText("Appointed"));
    await user.click(form.getByRole("button", { name: "Add to the list of brokers" }));
    await waitFor(() => expect(added).toHaveBeenCalledWith(created));
    expect(posted).toEqual([
      {
        path: "/api/intake/brokers",
        body: {
          name: "Birch Agency",
          kind: "wholesaler",
          appointed: true,
          email_domain: null,
          office: { name: "Head office", city: "Toledo", state: "OH" },
          contact: { name: "Rowan Pell", email: "rowan@birch-agency.example" },
        },
      },
    ]);
  });

  it("shows a refusal in the API's words", async () => {
    refusal = "Birch Agency is already in the list of brokers.";
    const { form, added } = renderForm();
    const user = await fillRequired(form);
    await user.click(form.getByRole("button", { name: "Add to the list of brokers" }));
    expect(await form.findByRole("alert")).toHaveTextContent(
      "Birch Agency is already in the list of brokers.",
    );
    expect(added).not.toHaveBeenCalled();
  });
});

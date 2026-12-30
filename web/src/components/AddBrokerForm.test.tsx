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
  can_retry: true,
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
let answerHeld: Promise<void> | null;

beforeEach(() => {
  posted = [];
  refusal = null;
  answerHeld = null;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "POST") posted.push({ path, body: JSON.parse(String(init.body)) });
      if (path === "/api/intake/brokers" && init?.method === "POST") {
        if (answerHeld) await answerHeld;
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
    expect(form.getByLabelText("Contact name")).toHaveValue("Rowan Pell");
    expect(form.getByLabelText("Contact email")).toHaveValue("rowan@birch-agency.example");
    expect(form.getByLabelText("Email domain (optional)")).toHaveValue("");
    expect(form.getByLabelText("Email domain (optional)")).toHaveAccessibleDescription(
      'The part after the "@" in the broker\'s addresses, such as agency.example. Every email from it is then matched to this broker. Leave it empty for a public mail service.',
    );
    expect(form.getByLabelText("Email domain (optional)")).toHaveAttribute(
      "placeholder",
      "agency.example",
    );
    expect(form.getByLabelText("Kind")).toHaveValue("retailer");
    expect(form.getByLabelText("Appointed")).not.toBeChecked();
  });

  it("opens on the broker's name, and says which fields may be left out", () => {
    const { form } = renderForm();
    expect(form.getByLabelText("Broker name")).toHaveFocus();
    for (const label of ["Contact name", "Contact email", "Email domain (optional)"]) {
      expect(form.getByLabelText(label)).not.toBeRequired();
    }
    for (const label of ["Broker name", "Office name", "City", "State"]) {
      expect(form.getByLabelText(label)).toBeRequired();
    }
  });

  it("presents the contact as one optional thing made of a name and an email", () => {
    const { form } = renderForm();
    const contact = form.getByRole("group", {
      name: "Contact (optional). Give a name and an email, or leave both empty.",
    });
    expect(within(contact).getByLabelText("Contact name")).toBe(form.getByLabelText("Contact name"));
    expect(within(contact).getByLabelText("Contact email")).toBe(form.getByLabelText("Contact email"));
    expect(form.getByText(/\(optional\)/, { selector: "span" })).toHaveTextContent(
      "Email domain (optional)",
    );
    expect(form.queryByText("Give both the contact's name and email, or neither.")).not.toBeInTheDocument();
  });

  it("holds no value longer than the API keeps", () => {
    const { form } = renderForm();
    const lengths: [string, string][] = [
      ["Broker name", "200"],
      ["Office name", "200"],
      ["City", "100"],
      ["State", "2"],
      ["Contact name", "200"],
      ["Contact email", "320"],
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
    expect(form.getByLabelText("Contact name")).toHaveValue("");
    expect(form.getByLabelText("Contact email")).toHaveValue("");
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
        form.getByLabelText("Contact name"),
        form.getByLabelText("Contact email"),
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
    expect(form.getByLabelText("Contact name")).toHaveValue("");
    expect(form.getByLabelText("Contact email")).toHaveValue("");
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
    expect(send).toHaveAccessibleDescription("Still needed: the state, as two letters.");
    await user.type(form.getByLabelText("State"), "h");
    expect(form.getByLabelText("State")).toHaveValue("OH");
    expect(send).toBeEnabled();

    await user.clear(form.getByLabelText("Contact email"));
    expect(send).toBeDisabled();
    expect(send).toHaveAccessibleDescription(
      "Still needed: the contact's email (or clear the contact's name).",
    );
    await user.clear(form.getByLabelText("Contact name"));
    expect(send).toBeEnabled();
  });

  describe("says what is still needed, beside the button", () => {
    function stillNeeded(form: ReturnType<typeof within>) {
      return form.queryByText(/^Still needed: /);
    }

    async function expectNeeded(form: ReturnType<typeof within>, words: string) {
      const send = form.getByRole("button", { name: "Add to the list of brokers" });
      expect(stillNeeded(form)).toHaveTextContent(new RegExp(`^${words.replace(/[.()]/g, "\\$&")}$`));
      expect(send).toBeDisabled();
      expect(send).toHaveAccessibleDescription(words);
    }

    it("names each missing thing on its own", async () => {
      const cases: [string, string][] = [
        ["Broker name", "Still needed: the broker's name."],
        ["Office name", "Still needed: the office's name."],
        ["City", "Still needed: the office's city."],
        ["State", "Still needed: the state, as two letters."],
      ];
      for (const [label, words] of cases) {
        const { form } = renderForm();
        const user = await fillRequired(form);
        await user.clear(form.getByLabelText(label));
        await expectNeeded(form, words);
        cleanup();
      }
    });

    it("asks for the state as two letters while only one is given", async () => {
      const { form } = renderForm();
      const user = await fillRequired(form);
      await user.type(form.getByLabelText("State"), "{Backspace}");
      expect(form.getByLabelText("State")).toHaveValue("O");
      await expectNeeded(form, "Still needed: the state, as two letters.");
    });

    it("asks for the email of a contact given only a name", async () => {
      const { form } = renderForm();
      const user = await fillRequired(form);
      await user.clear(form.getByLabelText("Contact email"));
      expect(form.getByLabelText("Contact name")).toHaveValue("Rowan Pell");
      await expectNeeded(form, "Still needed: the contact's email (or clear the contact's name).");
    });

    it("asks for the name of a contact given only an email", async () => {
      const { form } = renderForm();
      const user = await fillRequired(form);
      await user.clear(form.getByLabelText("Contact name"));
      expect(form.getByLabelText("Contact email")).toHaveValue("rowan@birch-agency.example");
      await expectNeeded(form, "Still needed: the contact's name (or clear the contact's email).");
    });

    it("joins two things with and", async () => {
      const { form } = renderForm();
      const user = await fillRequired(form);
      await user.clear(form.getByLabelText("Broker name"));
      await user.clear(form.getByLabelText("Contact email"));
      await expectNeeded(
        form,
        "Still needed: the broker's name and the contact's email (or clear the contact's name).",
      );
    });

    it("joins three things or more in the order of the form", async () => {
      const { form } = renderForm();
      const user = userEvent.setup();
      await user.type(form.getByLabelText("Office name"), "Head office");
      await expectNeeded(
        form,
        "Still needed: the broker's name, the office's city and the state, as two letters.",
      );
      await user.clear(form.getByLabelText("Office name"));
      await expectNeeded(
        form,
        "Still needed: the broker's name, the office's name, the office's city and the state, as two letters.",
      );
    });

    it("shows nothing once the form is complete, with or without a contact", async () => {
      const { form } = renderForm();
      const user = await fillRequired(form);
      const send = form.getByRole("button", { name: "Add to the list of brokers" });
      expect(stillNeeded(form)).not.toBeInTheDocument();
      expect(send).toBeEnabled();
      expect(send).not.toHaveAttribute("aria-describedby");
      await user.clear(form.getByLabelText("Contact name"));
      await user.clear(form.getByLabelText("Contact email"));
      expect(stillNeeded(form)).not.toBeInTheDocument();
      expect(send).toBeEnabled();
    });

    it("shows nothing while the broker is being added", async () => {
      let answer!: () => void;
      answerHeld = new Promise((resolve) => (answer = resolve));
      const { form, added } = renderForm();
      const user = await fillRequired(form);
      const send = form.getByRole("button", { name: "Add to the list of brokers" });
      await user.click(send);
      await waitFor(() => expect(send).toBeDisabled());
      expect(stillNeeded(form)).not.toBeInTheDocument();
      await user.clear(form.getByLabelText("Broker name"));
      expect(stillNeeded(form)).not.toBeInTheDocument();
      expect(send).not.toHaveAttribute("aria-describedby");

      answer();
      await waitFor(() => expect(added).toHaveBeenCalledWith(created));
      await expectNeeded(form, "Still needed: the broker's name.");
    });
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

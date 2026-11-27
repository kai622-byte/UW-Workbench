import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { session, type ListedBroker } from "@/lib/api";

import { BrokersPanel } from "./brokers";

const harrowgate: ListedBroker = {
  id: "b1",
  name: "Harrowgate Risk Partners",
  kind: "wholesaler",
  appointed: true,
  email_domain: null,
  offices: [{ id: "o1", name: "Head office", city: "Toledo", state: "OH" }],
  contacts: [
    { id: "p1", name: "Imogen Vale", email: "imogen.vale@harrowgate.example" },
    { id: "p2", name: "Otto Brand", email: "otto.brand@harrowgate.example" },
  ],
  added_at: "2026-11-27T09:00:00Z",
  removable: true,
  refusal: null,
};

const aldergate: ListedBroker = {
  id: "b2",
  name: "Aldergate Insurance Agency",
  kind: "retailer",
  appointed: false,
  email_domain: "aldergate.example",
  offices: [{ id: "o2", name: "Akron", city: null, state: "OH" }],
  contacts: [],
  added_at: "2026-10-01T09:00:00Z",
  removable: false,
  refusal: "Aldergate Insurance Agency has 12 submissions and 1 broker of record letter; it cannot be removed",
};

let listed: ListedBroker[];
let sent: { method: string; path: string; body: unknown }[];
let refusal: string | null;

beforeEach(() => {
  listed = [aldergate, harrowgate];
  sent = [];
  refusal = null;
  session.set("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      const method = init?.method ?? "GET";
      sent.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : null });
      const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
      if (method === "GET" && path === "/api/brokers") return json(listed);
      if (method === "POST" && path === "/api/brokers/b1/remove") {
        if (refusal) return json({ detail: refusal }, 409);
        listed = listed.filter((b) => b.id !== "b1");
        return json({ id: "b1", name: harrowgate.name, offices_removed: 1, contacts_removed: 2 });
      }
      return json({ detail: "Not found" }, 404);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <BrokersPanel />
    </QueryClientProvider>,
  );
}

async function item(name: string) {
  return within(await screen.findByRole("listitem", { name }));
}

describe("BrokersPanel", () => {
  it("lists each broker, with Remove for one nothing refers to and the reason for one it cannot", async () => {
    renderPanel();
    const removable = await item("Harrowgate Risk Partners");
    expect(removable.getByText("Wholesaler, appointed")).toBeInTheDocument();
    expect(removable.getByText("Head office (Toledo, OH)")).toBeInTheDocument();
    expect(
      removable.getByText("Imogen Vale <imogen.vale@harrowgate.example>; Otto Brand <otto.brand@harrowgate.example>"),
    ).toBeInTheDocument();
    expect(removable.getByText("unknown")).toBeInTheDocument();
    expect(removable.getByRole("button", { name: "Remove" })).toBeInTheDocument();

    const kept = await item("Aldergate Insurance Agency");
    expect(kept.getByText("Retailer, not appointed")).toBeInTheDocument();
    expect(kept.getByText("aldergate.example")).toBeInTheDocument();
    expect(kept.getByText("No contacts")).toBeInTheDocument();
    expect(kept.getByText(aldergate.refusal!)).toBeInTheDocument();
    expect(kept.queryByRole("button", { name: "Remove" })).not.toBeInTheDocument();
    expect(screen.getByText("2 brokers")).toBeInTheDocument();
  });

  it("asks for the reason, says what goes, and gives focus back to Remove on Cancel", async () => {
    const user = userEvent.setup();
    renderPanel();
    const row = await item("Harrowgate Risk Partners");
    const remove = row.getByRole("button", { name: "Remove" });
    await user.click(remove);

    const form = within(screen.getByRole("form", { name: "Remove Harrowgate Risk Partners" }));
    expect(
      form.getByText(
        /^This removes Harrowgate Risk Partners, its 1 office and its 2 contacts from the list of brokers, for good\./,
      ),
    ).toBeInTheDocument();
    const reason = form.getByLabelText("Reason for removing");
    expect(reason).toHaveFocus();
    const confirm = form.getByRole("button", { name: "Remove for good" });
    expect(confirm).toBeDisabled();
    await user.type(reason, " ab ");
    expect(confirm).toBeDisabled();

    await user.click(form.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("form", { name: "Remove Harrowgate Risk Partners" })).not.toBeInTheDocument();
    expect(remove).toHaveFocus();
    expect(sent.filter((r) => r.method === "POST")).toHaveLength(0);
  });

  it("removes the broker with the reason, reads the list again and says it was removed", async () => {
    const user = userEvent.setup();
    renderPanel();
    await user.click((await item("Harrowgate Risk Partners")).getByRole("button", { name: "Remove" }));
    await user.type(screen.getByLabelText("Reason for removing"), "  Added by mistake ");
    await user.click(screen.getByRole("button", { name: "Remove for good" }));

    const done = await screen.findByText("Harrowgate Risk Partners was removed from the list of brokers.");
    expect(done.closest("[data-notice]")).toHaveAttribute("data-notice", "done");
    await waitFor(() =>
      expect(screen.queryByRole("listitem", { name: "Harrowgate Risk Partners" })).not.toBeInTheDocument(),
    );
    expect(sent.find((r) => r.method === "POST")).toEqual({
      method: "POST",
      path: "/api/brokers/b1/remove",
      body: { reason: "Added by mistake" },
    });
    expect(sent.filter((r) => r.method === "GET" && r.path === "/api/brokers")).toHaveLength(2);
    expect(screen.getByText("1 broker")).toBeInTheDocument();
  });

  it("shows a refusal from the API in its words and keeps the broker", async () => {
    refusal = "Harrowgate Risk Partners has 1 submission; it cannot be removed";
    const user = userEvent.setup();
    renderPanel();
    await user.click((await item("Harrowgate Risk Partners")).getByRole("button", { name: "Remove" }));
    await user.type(screen.getByLabelText("Reason for removing"), "Added by mistake");
    await user.click(screen.getByRole("button", { name: "Remove for good" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(refusal);
    expect(alert).toHaveAttribute("data-notice", "failed");
    expect(screen.getByRole("listitem", { name: "Harrowgate Risk Partners" })).toBeInTheDocument();
    expect(screen.queryByText(/was removed from the list of brokers/)).not.toBeInTheDocument();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, expect, it, vi } from "vitest";

import { session, type GuideVersion, type Me } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";

import { GuidePanel } from "./guide";

const uploaded: GuideVersion = {
  version_id: "v2",
  kind: "appetite_rules",
  number: 2,
  status: "draft",
  filename: "appetite-guide.pdf",
  document_id: "d2",
  uploaded_at: "2026-11-24T12:00:00Z",
};

const sent: { method: string; url: string }[] = [];
let firstList: (answer: GuideVersion[]) => void;

beforeEach(() => {
  sent.length = 0;
  session.set("test-token");
  let lists = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      sent.push({ method, url });
      const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
      if (method === "POST" && url.includes("/guide/upload")) return json(uploaded, 201);
      if (method === "GET" && /\/api\/guide(\?|$)/.test(url)) {
        lists += 1;
        // The first read of the list is slow and answers from before the upload.
        if (lists === 1) return new Promise<Response>((resolve) => (firstList = (a) => resolve(json(a))));
        return json([uploaded]);
      }
      return json({ detail: "Not found" }, 404);
    }),
  );
});

it("lists an upload made while the list's first read is still on its way", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["me"], { permissions: ["config:edit"] } as unknown as Me);
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AuthProvider>
          <GuidePanel />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(sent.some((r) => /\/api\/guide$/.test(r.url))).toBe(true));

  const file = new File(["%PDF-1.7"], "appetite-guide.pdf", { type: "application/pdf" });
  await userEvent.upload(screen.getByLabelText("Appetite guide file"), file);
  await waitFor(() => expect(sent.some((r) => r.method === "POST")).toBe(true));
  firstList([]);

  // The list is read again after the upload, and the uploaded version is opened.
  await waitFor(() => expect(sent.some((r) => r.url.includes("/guide/versions/v2"))).toBe(true));
  expect(sent.filter((r) => r.method === "GET" && /\/api\/guide$/.test(r.url))).toHaveLength(2);
});

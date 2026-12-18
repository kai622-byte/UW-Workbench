import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";

import { session } from "@/lib/api";
import { AuthProvider, useAuth } from "@/lib/auth";

vi.mock("@/lib/api", async (original) => ({
  ...await original<typeof import("@/lib/api")>(),
  installed: "gateway",
}));

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("ignores an old verification failure but signs out on the current one", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("BroadcastChannel", class {
    postMessage() {}
    close() {}
  });
  let respond!: (response: Response) => void;
  let rejectCurrent!: (reason: Error) => void;
  const old = new Promise<Response>((resolve) => { respond = resolve; });
  const current = new Promise<Response>((_, reject) => { rejectCurrent = reject; });
  const logout: string[] = [];
  session.set("previous");
  vi.stubGlobal("fetch", vi.fn((url: string, init: RequestInit) => {
    const token = new Headers(init.headers).get("X-Workbench-Session");
    if (url === "/api/me") return token === "previous" ? old : current;
    if (url === "/api/auth/logout") {
      logout.push(token ?? "");
      return Promise.resolve(new Response(null, { status: 204 }));
    }
    return Promise.resolve(Response.json({ user: { id: "second" }, access_token: "next" }));
  }));
  const client = new QueryClient();
  client.setQueryData(["me"], { id: "first" });
  const { result } = renderHook(useAuth, {
    wrapper: ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}><AuthProvider>{children}</AuthProvider></QueryClientProvider>
    ),
  });
  await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
  await act(async () => {
    await result.current.signIn("proof");
    await vi.advanceTimersByTimeAsync(1);
  });
  await act(async () => {
    respond(new Response(null, { status: 401 }));
    await vi.advanceTimersByTimeAsync(1);
  });
  expect(session.token).toBe("next");
  expect(result.current.user?.id).toBe("second");
  expect(logout).toEqual([]);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(60_000);
    rejectCurrent(new Error("Session unavailable"));
    await vi.advanceTimersByTimeAsync(1);
  });
  expect(session.token).toBeNull();
  expect(result.current.user).toBeNull();
  expect(logout).toEqual(["next"]);
});

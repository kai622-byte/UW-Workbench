import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";

import { installed, request, session } from "@/lib/api";
import { AuthProvider, useAuth } from "@/lib/auth";

vi.hoisted(() => { document.documentElement.dataset.workbench = "gateway"; });

afterEach(() => {
  session.clear();
  delete document.documentElement.dataset.workbench;
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it.each(["idle", "hide", "broadcast", "unauthorised"])("keeps installed sessions in memory until %s", async (end) => {
  vi.useFakeTimers();
  let broadcast!: () => void;
  vi.stubGlobal("BroadcastChannel", class {
    set onmessage(fn: () => void) { broadcast = fn; }
    postMessage() {}
    close() {}
  });
  const tokens: (string | null)[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    tokens.push(new Headers(init.headers).get("X-Workbench-Session"));
    if (url === "/api/auth/session") return Response.json({ user: { id: "a" }, access_token: "memory" });
    if (url === "/api/private") return new Response(null, { status: 401 });
    return Response.json({});
  }));
  const client = new QueryClient();
  client.setQueryData(["me"], null);
  const { result } = renderHook(useAuth, {
    wrapper: ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}><AuthProvider>{children}</AuthProvider></QueryClientProvider>
    ),
  });
  expect(installed).toBe("gateway");
  await act(async () => {
    await result.current.signIn("proof");
    await vi.advanceTimersByTimeAsync(1);
  });
  expect(localStorage.getItem("uw.session.token")).toBeNull();
  localStorage.setItem("uw.session.token", "demo");
  await request("/me");
  expect(tokens.at(-1)).toBe("memory");
  await act(async () => {
    if (end === "idle") {
      await vi.advanceTimersByTimeAsync(14 * 60_000);
      window.dispatchEvent(new Event("keydown"));
      await vi.advanceTimersByTimeAsync(60_000);
      expect(session.token).toBe("memory");
      await vi.advanceTimersByTimeAsync(14 * 60_000);
    } else if (end === "hide") window.dispatchEvent(new Event("pagehide"));
    else if (end === "broadcast") broadcast();
    else await expect(request("/private")).rejects.toMatchObject({ status: 401 });
    await vi.advanceTimersByTimeAsync(1);
  });
  expect(result.current.user).toBeNull();
  expect(session.token).toBeNull();
  expect(localStorage.getItem("uw.session.token")).toBe("demo");
});


it("attempts logout with the current installed token before leaving on access loss", async () => {
  const attempts: (string | null)[] = [];
  let respond!: (response: Response) => void;
  const old = new Promise<Response>((resolve) => { respond = resolve; });
  const unsubscribe = session.onChanged(() => session.forgetFiles());
  const original = window.location.pathname;
  try {
    window.history.replaceState(null, "", "/approvals");
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      const token = new Headers(init.headers).get("X-Workbench-Session");
      if (url === "/api/auth/logout") {
        if (init.keepalive && init.method === "POST") attempts.push(token);
        return new Response(null, { status: 204 });
      }
      return token === "old" ? old : new Response(null, { status: 403 });
    }));
    session.set("old");
    const delayed = request("/config/approvals");
    session.set("current");
    respond(new Response(null, { status: 403 }));
    await expect(delayed).rejects.toThrow("Session ended");
    expect(attempts).toEqual([]);
    expect(session.token).toBe("current");
    await expect(request("/config/approvals")).rejects.toThrow("Session ended");
    expect(session.token).toBeNull();
    expect(attempts).toEqual(["current"]);
    expect(session.current()).toBe(false);
  } finally {
    unsubscribe();
    window.history.replaceState(null, "", original);
  }
});

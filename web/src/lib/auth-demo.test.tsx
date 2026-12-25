import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { openFile, request, session } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";

afterEach(() => {
  vi.unstubAllGlobals();
  session.clear();
});

it.each(["storage", "pageshow", "mount"])("shields the old account and clears files and cache on %s", async (event) => {
  const client = new QueryClient();
  session.set("first");
  openFile.open("private");
  sessionStorage.setItem("uw.open-files", '["private"]');
  client.setQueryData(["me"], { id: "first" });
  client.setQueryData(["private"], "draft");
  const root = document.createElement("div");
  root.id = "root";
  document.body.appendChild(root);
  const landing = vi.fn();
  const location = { replace: landing };
  vi.stubGlobal("location", location);
  if (event === "mount") {
    vi.stubGlobal("fetch", vi.fn());
    localStorage.setItem("uw.session.token", "second");
    await expect(request("/config/approvals")).rejects.toThrow("Session ended");
    expect(fetch).not.toHaveBeenCalled();
  }
  render(<QueryClientProvider client={client}><AuthProvider>Old file</AuthProvider></QueryClientProvider>,
    { container: root });
  if (event === "pageshow") {
    window.dispatchEvent(new Event("pagehide"));
    expect(root.hidden).toBe(true);
    window.dispatchEvent(new Event("pageshow"));
    expect(root.hidden).toBe(false);
    window.dispatchEvent(new Event("pagehide"));
  }
  if (event === "mount") {
    // The observer can recreate an empty me query during mount.
    expect(client.getQueryCache().getAll().every(query => query.state.data === undefined)).toBe(true);
    expect(fetch).not.toHaveBeenCalled();
  } else {
    localStorage.setItem("uw.session.token", "second");
    act(() => { window.dispatchEvent(new Event(event)); });
    expect(client.getQueryCache().getAll()).toHaveLength(0);
  }
  expect(root.hidden).toBe(true);
  expect(sessionStorage.getItem("uw.open-files")).toBeNull();
  expect(openFile.current).toBeNull();
  expect(localStorage.getItem("uw.session.token")).toBe("second");
  expect(landing).toHaveBeenCalledWith("/");
});

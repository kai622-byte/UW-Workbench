import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, FILE_CHANGED, openFile, post, request, session, VERSION_HEADER } from "@/lib/api";

let sent: { path: string; method: string; version: string | null }[];
let answer: (path: string) => Response;

beforeEach(() => {
  sent = [];
  session.set("test-token");
  answer = () => new Response(JSON.stringify({}), { status: 200 });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input).replace(/^\/api/, "");
      sent.push({
        path,
        method: init?.method ?? "GET",
        version: new Headers(init?.headers).get(VERSION_HEADER),
      });
      return answer(path);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

it("blocks a write before the other tab's storage event arrives", async () => {
  localStorage.setItem("uw.session.token", "different-session");
  await expect(post("/submissions/s1/notes", { text: "Hello" })).rejects.toThrow(/session changed/);
  expect(sent).toHaveLength(0);
});

it("a late rejection cannot sign a new account out", async () => {
  answer = () => {
    session.set("different-session");
    return new Response("{}", { status: 401 });
  };
  await expect(request("/me")).rejects.toThrow(ApiError);
  expect(session.token).toBe("different-session");
});

describe("the version guard", () => {
  it("sends the open file's version with a changing request, and not with a read", async () => {
    const close = openFile.open("s1");
    openFile.saw("s1", 4);
    await request("/submissions/s1");
    await post("/submissions/s1/notes", { text: "Hello" });
    close();
    await post("/suggestions", { said: "x" });
    expect(sent.map((s) => [s.method, s.version])).toEqual([
      ["GET", null],
      ["POST", "4"],
      ["POST", null],
    ]);
  });

  it("uses the queue row's explicit version and never borrows one from another file", async () => {
    const close = openFile.open("s1");
    openFile.saw("s1", 4);
    try {
      await post("/submissions/s1/assign", {}, 3);
      await post("/submissions/s2/assign", {}, 8);
      await post("/submissions/s2/notes", {});
      expect(sent.map((s) => s.version)).toEqual(["3", "8", null]);
    } finally {
      close();
    }
  });

  it("takes the new version from an answer that is the open file", async () => {
    const close = openFile.open("s1");
    openFile.saw("s1", 4);
    answer = () => new Response(JSON.stringify({ id: "s1", version: 5 }), { status: 200 });
    await post("/submissions/s1/assign", {});
    await post("/submissions/s1/notes", {});
    expect(sent.map((s) => s.version)).toEqual(["4", "5"]);
    close();
  });

  it("keeps sending the displayed version until the refreshed file arrives", async () => {
    const close = openFile.open("s1");
    openFile.saw("s1", 4);
    const touched = vi.fn();
    const stop = openFile.onTouched(touched);
    await post("/facts/f1/confirm", {});
    expect(touched).toHaveBeenCalledWith("s1");
    await post("/facts/f2/confirm", {});
    expect(sent.map((s) => s.version)).toEqual(["4", "4"]);
    stop();
    close();
  });

  it("on file_changed, tells the shell and throws an error the callers handle", async () => {
    const close = openFile.open("s1");
    openFile.saw("s1", 4);
    const changed = vi.fn();
    const stop = openFile.onChanged(changed);
    answer = () =>
      new Response(
        JSON.stringify({
          detail: "This file has changed since you opened it. It has been reloaded: check it and try again.",
          code: FILE_CHANGED,
          version: 7,
          submission_id: "s1",
        }),
        { status: 409 },
      );
    const error = await post("/submissions/s1/assign", {}).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(409);
    expect((error as ApiError).code).toBe(FILE_CHANGED);
    expect(changed).toHaveBeenCalledWith("s1");
    // The screen still displays version 4 until it reloads.
    expect(openFile.current).toEqual({ id: "s1", version: 4 });
    stop();
    close();
  });

  it("keeps the file open when StrictMode closes an earlier mount after a later one opened", () => {
    const first = openFile.open("s1");
    first();
    const second = openFile.open("s1");
    first();
    expect(openFile.current?.id).toBe("s1");
    second();
    expect(openFile.current).toBeNull();
  });
});

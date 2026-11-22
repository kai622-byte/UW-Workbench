import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api";

import { followRegrade } from "./common";

describe("followRegrade", () => {
  it("shows the new grades and refreshes the score once the background fetch lands", async () => {
    const client = new QueryClient();
    client.setQueryData(["property", "s1", "grades"], { fetched_at: "2026-11-21T10:00:00Z" });
    const invalidate = vi.spyOn(client, "invalidateQueries");
    const grades = vi
      .spyOn(api, "grades")
      .mockResolvedValueOnce({ fetched_at: "2026-11-21T10:00:00Z" } as never)
      .mockResolvedValueOnce({ fetched_at: "2026-11-21T10:05:00Z" } as never);
    await followRegrade(client, "s1", 4, 0);
    expect(grades).toHaveBeenCalledTimes(2);
    expect(client.getQueryData(["property", "s1", "grades"])).toEqual({ fetched_at: "2026-11-21T10:05:00Z" });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["triage", "s1"] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["summary", "s1"] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["submission", "s1"] });
  });

  it("reads the grades first when none are cached, then follows the fetch", async () => {
    const client = new QueryClient();
    const grades = vi
      .spyOn(api, "grades")
      .mockResolvedValueOnce({ fetched_at: "2026-11-21T10:00:00Z" } as never)
      .mockResolvedValueOnce({ fetched_at: "2026-11-21T10:05:00Z" } as never);
    await followRegrade(client, "s2", 4, 0);
    expect(grades).toHaveBeenCalledTimes(2);
    expect(client.getQueryData(["property", "s2", "grades"])).toEqual({ fetched_at: "2026-11-21T10:05:00Z" });
  });

  it("fetches no grades when none were fetched, but refreshes the score once", async () => {
    const client = new QueryClient();
    client.setQueryData(["property", "s1", "grades"], { fetched_at: null });
    const invalidate = vi.spyOn(client, "invalidateQueries");
    const grades = vi.spyOn(api, "grades");
    grades.mockClear();
    await followRegrade(client, "s1", 4, 0);
    expect(grades).not.toHaveBeenCalled();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["triage", "s1"] });
  });
});

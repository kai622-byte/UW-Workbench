import { describe, expect, it, vi } from "vitest";

import { matchingRows, type ExportPage } from "@/components/table-export";

/** A list of `count` numbered rows, served a page at a time as the API would. */
function listOf(count: number) {
  const all = Array.from({ length: count }, (_, i) => i + 1);
  return vi.fn(async (page: number, pageSize: number): Promise<ExportPage<number>> => ({
    rows: all.slice((page - 1) * pageSize, page * pageSize),
    matching: all.length,
  }));
}

const spec = { header: ["Number"], cells: (n: number) => [String(n)] };

describe("matchingRows", () => {
  it("reads page after page until every match is in, under one header", async () => {
    const page = listOf(501);
    const rows = await matchingRows({ ...spec, pageSize: 200, page });
    expect(page.mock.calls).toEqual([[1, 200], [2, 200], [3, 200]]); // prettier-ignore
    expect(rows).toHaveLength(1 + 501);
    expect(rows[0]).toEqual(["Number"]);
    expect(rows.slice(1).map(([cell]) => cell)).toEqual(Array.from({ length: 501 }, (_, i) => String(i + 1)));
  });

  it("asks once when the first page holds every match, and once for a list with none", async () => {
    const few = listOf(3);
    expect(await matchingRows({ ...spec, pageSize: 200, page: few })).toHaveLength(1 + 3);
    expect(few).toHaveBeenCalledTimes(1);

    const none = listOf(0);
    expect(await matchingRows({ ...spec, pageSize: 200, page: none })).toEqual([["Number"]]);
    expect(none).toHaveBeenCalledTimes(1);
  });

  it("does not ask for a page past a list that is a whole number of pages", async () => {
    const page = listOf(400);
    expect(await matchingRows({ ...spec, pageSize: 200, page })).toHaveLength(1 + 400);
    expect(page).toHaveBeenCalledTimes(2);
  });

  it("stops at an empty page when the list shrinks under the export", async () => {
    // The count says 5, but a row went between the two requests: the second page is empty.
    const page = vi.fn(async (n: number): Promise<ExportPage<number>> => ({
      rows: n === 1 ? [1, 2, 3, 4] : [],
      matching: 5,
    }));
    const rows = await matchingRows({ ...spec, pageSize: 4, page });
    expect(page).toHaveBeenCalledTimes(2);
    expect(rows).toHaveLength(1 + 4);
  });

  it("goes by the count the latest page reports", async () => {
    // A row was added while the export ran: the second page says 5, and there is a third.
    const page = vi.fn(async (n: number): Promise<ExportPage<number>> => ({
      rows: n === 1 ? [1, 2] : n === 2 ? [3, 4] : [5],
      matching: n === 1 ? 4 : 5,
    }));
    const rows = await matchingRows({ ...spec, pageSize: 2, page });
    expect(page).toHaveBeenCalledTimes(3);
    expect(rows.at(-1)).toEqual(["5"]);
  });

  it("fails the export when a page cannot be read, with nothing half-written", async () => {
    const page = vi.fn(async (n: number): Promise<ExportPage<number>> => {
      if (n === 2) throw new Error("The list is down");
      return { rows: [1, 2], matching: 4 };
    });
    await expect(matchingRows({ ...spec, pageSize: 2, page })).rejects.toThrow("The list is down");
  });
});

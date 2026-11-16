import { describe, expect, it } from "vitest";

import { columnLetter, locate, parseCell, type TextRun } from "@/lib/locate";

const run = (text: string, left: number, top: number, width = text.length * 5): TextRun => ({
  text,
  left,
  top,
  width,
  height: 10,
});

// Two claims on one page: the status and reserve read the same on both rows.
const page: TextRun[] = [
  run("Claim number", 0, 0),
  run("Status", 100, 0),
  run("LAR-23-39389", 0, 20),
  run("Closed", 100, 20),
  run("4,600.00", 200, 20),
  run("0.00", 300, 20),
  run("LAR-24-11111", 0, 40),
  run("Closed", 100, 40),
  run("12,000.00", 200, 40),
  run("0.00", 300, 40),
];

describe("locate", () => {
  it("finds a quote and returns its box", () => {
    expect(locate(page, "LAR-24-11111")).toEqual([{ left: 0, top: 40, width: 60, height: 10 }]);
  });

  it("ignores spacing and case, as the API's evidence check does", () => {
    expect(locate(page, "  lar-23 - 39389 ")).toHaveLength(1);
    // A quote that starts part-way through one run and ends in the next: the first box
    // covers "insured", 7 of the run's 12 characters, and the second the whole of "value".
    const boxes = locate([run("Total insured", 0, 0), run("value", 70, 0)], "insured value");
    expect(boxes).toHaveLength(2);
    expect(boxes[0]!.left).toBeCloseTo((65 * 5) / 12);
    expect(boxes[0]!.width).toBeCloseTo((65 * 7) / 12);
    expect(boxes[1]).toEqual({ left: 70, top: 0, width: 25, height: 10 });
  });

  it("uses the record's other values to pick among repeated quotes", () => {
    expect(locate(page, "Closed")[0]!.top).toBe(20); // no anchor: the first one
    expect(locate(page, "Closed", ["LAR-24-11111", "12,000.00"])[0]!.top).toBe(40);
    expect(locate(page, "0.00", ["LAR-24-11111"])).toEqual([
      { left: 300, top: 40, width: 20, height: 10 },
    ]);
    // "0.00" is also the tail of "12,000.00"; a whole run of text is preferred to that.
    expect(locate(page, "0.00")).toEqual([{ left: 300, top: 20, width: 20, height: 10 }]);
    // An anchor that is itself repeated cannot place anything and is ignored.
    expect(locate(page, "0.00", ["Closed"])[0]!.top).toBe(20);
  });

  it("returns nothing when the quote is not on the page", () => {
    expect(locate(page, "LAR-99-00000")).toEqual([]);
    expect(locate(page, "")).toEqual([]);
  });
});

describe("cells", () => {
  it("reads a sheet and cell reference", () => {
    expect(parseCell("Loss Detail!C7")).toEqual({ sheet: "Loss Detail", column: 2, row: 6 });
    expect(parseCell("Odd!Name!AA10")).toEqual({ sheet: "Odd!Name", column: 26, row: 9 });
    expect(parseCell("C7")).toBeNull();
  });

  it("names columns the way a spreadsheet does", () => {
    expect([0, 25, 26, 27, 701, 702].map(columnLetter)).toEqual([
      "A", "Z", "AA", "AB", "ZZ", "AAA",
    ]); // prettier-ignore
  });
});

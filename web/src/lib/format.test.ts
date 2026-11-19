import { describe, expect, it } from "vitest";

import { formatDate, formatDuration, formatMoney, label, plural } from "@/lib/format";

describe("formatDuration", () => {
  const now = new Date("2026-11-16T12:00:00Z");
  it.each([
    ["2026-11-16T11:52:00Z", "8m"],
    ["2026-11-16T07:00:00Z", "5h"],
    ["2026-11-16T06:48:00Z", "5h 12m"],
    ["2026-11-13T08:00:00Z", "3d 4h"],
    ["2026-11-09T12:00:00Z", "7d"],
    ["2026-11-17T12:00:00Z", "0m"], // a clock slightly ahead never shows a negative time
  ])("%s -> %s", (since, expected) => {
    expect(formatDuration(since, now)).toBe(expected);
  });
});

describe("formatDate", () => {
  it("keeps the calendar date whatever the viewer's time zone", () => {
    expect(formatDate("2026-12-01")).toBe("Dec 1, 2026");
  });
  it("shows a dash for a missing date", () => {
    expect(formatDate(null)).toBe("-");
  });
});

describe("formatMoney and label", () => {
  it("formats whole dollars", () => {
    expect(formatMoney("1250000.00")).toBe("$1,250,000");
    expect(formatMoney(null)).toBe("-");
  });
  it("labels known and unknown values", () => {
    expect(label("general_liability")).toBe("General liability");
    expect(label("something_new")).toBe("something new");
  });
});

describe("plural", () => {
  it("names one, many and a noun that does not change", () => {
    expect(plural(1, "building")).toBe("1 building");
    expect(plural(0, "building")).toBe("0 buildings");
    expect(plural(3, "premises", "premises")).toBe("3 premises");
  });
});

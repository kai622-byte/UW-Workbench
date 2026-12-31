import { describe, expect, it } from "vitest";

import { ago, formatAsReported, formatDate, formatDuration, formatMoney, formatValue, label, lineCode, plural } from "@/lib/format";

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
  it("formats whole dollars under a million", () => {
    expect(formatMoney("950000.00")).toBe("$950,000");
    expect(formatMoney("999999")).toBe("$999,999");
    expect(formatMoney(null)).toBe("-");
  });
  it("writes a million or more in millions, not with all the zeros", () => {
    expect(formatMoney("1000000.00")).toBe("$1M");
    expect(formatMoney("1250000.00")).toBe("$1.25M");
    expect(formatMoney("14375000")).toBe("$14.375M");
    expect(formatMoney("1234567")).toBe("$1.235M");
    expect(formatMoney("-2000000")).toBe("-$2M");
    expect(formatMoney("2500000000")).toBe("$2.5B");
    expect(formatMoney("999999999")).toBe("$1B");
  });
  it("shows a fact's money in full, for a person to check against its document", () => {
    expect(formatValue("1234567", "money")).toBe("$1,234,567");
  });
  it("labels known and unknown values", () => {
    expect(label("general_liability")).toBe("General liability");
    expect(label("something_new")).toBe("something new");
    expect(lineCode("general_liability")).toBe("GL");
    expect(lineCode("commercial_auto")).toBe("CA");
    expect(lineCode("excess")).toBe("XS");
    expect(lineCode("property")).toBe("Prop");
    expect(lineCode("workers_compensation")).toBe("WC");
    expect(lineCode("employers_liability")).toBe("employers liability");
  });
});

describe("ago", () => {
  // Local times: "yesterday" is the reader's own.
  const now = new Date(2026, 11, 29, 10, 0).getTime();
  it.each([
    [new Date(2026, 11, 29, 9, 59, 30), "just now"],
    [new Date(2026, 11, 29, 10, 0, 20), "just now"],
    [new Date(2026, 11, 29, 9, 59), "1 minute ago"],
    [new Date(2026, 11, 29, 9, 1), "59 minutes ago"],
    [new Date(2026, 11, 28, 22, 0), "12 hours ago"],
    [new Date(2026, 11, 28, 9, 0), "yesterday"],
    [new Date(2026, 11, 27, 23, 0), "Dec 27"],
  ])("%s: %s", (at, words) => expect(ago(at.toISOString(), now)).toBe(words));
});

describe("formatAsReported", () => {
  it("keeps the digits as entered, grouped in thousands, never rounded", () => {
    expect(formatAsReported("12345.67")).toBe("$12,345.67");
    expect(formatAsReported("12000.00")).toBe("$12,000.00");
    expect(formatAsReported("950")).toBe("$950");
    expect(formatAsReported("1234567.5")).toBe("$1,234,567.5");
  });
});

describe("plural", () => {
  it("names one, many and a noun that does not change", () => {
    expect(plural(1, "building")).toBe("1 building");
    expect(plural(0, "building")).toBe("0 buildings");
    expect(plural(3, "premises", "premises")).toBe("3 premises");
  });
});

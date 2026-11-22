import { describe, expect, it } from "vitest";

import { periodRange, queueLink } from "./filters";

describe("queueLink", () => {
  it("opens a count on everyone's work unless it names whose", () => {
    // An underwriter's queue opens on their own work; a portfolio count is the whole book.
    const everyone = new URL(queueLink({}, { stage: "triaged" }), "http://x").searchParams;
    expect(everyone.get("underwriter")).toBe("anyone");
    expect(everyone.get("tab")).toBe("all");
    expect(everyone.get("stage")).toBe("triaged");

    const one = new URL(queueLink({}, { underwriter_id: "u1" }), "http://x").searchParams;
    expect(one.get("underwriter")).toBe("u1");
    const unassigned = new URL(queueLink({ unassigned: true }), "http://x").searchParams;
    expect(unassigned.get("underwriter")).toBe("unassigned");
  });

  it("opens the office's queue under the queue's own name for it", () => {
    const office = new URL(queueLink({ office_id: "o1" }, { cut: "x:a" }), "http://x").searchParams;
    expect(office.get("office")).toBe("o1");
    expect(office.get("cut")).toBe("x:a");
  });
});

describe("periodRange", () => {
  const day = (text: string) => new Date(`${text}T12:00:00Z`);

  it("takes last quarter across a year's end", () => {
    expect(periodRange("last_quarter", "", "", day("2027-01-10"))).toEqual({
      effective_from: "2026-10-01",
      effective_to: "2026-12-31",
    });
    expect(periodRange("last_quarter", "", "", day("2026-11-18"))).toEqual({
      effective_from: "2026-07-01",
      effective_to: "2026-09-30",
    });
  });

  it("takes last month, the whole of it, across a year's end", () => {
    expect(periodRange("last_month", "", "", day("2027-01-10"))).toEqual({
      effective_from: "2026-12-01",
      effective_to: "2026-12-31",
    });
    expect(periodRange("last_month", "", "", day("2028-03-01"))).toEqual({
      effective_from: "2028-02-01",
      effective_to: "2028-02-29",
    });
  });

});

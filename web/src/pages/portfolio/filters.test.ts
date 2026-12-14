import { describe, expect, it } from "vitest";

import { periodRange, placedByInsuredWords, queueLink } from "./filters";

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

  it("keeps the selected tier or stage when a count covers a wider group", () => {
    const tier = new URL(queueLink({ tier: "preferred" }, { triaged: "true" }), "http://x").searchParams;
    expect(tier.get("tier")).toBe("preferred");
    expect(tier.get("triaged")).toBe("true");
    const open = new URL(queueLink({ stage: "triaged" }, { open: "true" }), "http://x").searchParams;
    expect(open.get("stage")).toBe("triaged");
    expect(open.get("open")).toBe("true");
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

describe("placedByInsuredWords", () => {
  it("says how many rows the insured's address placed, of how many", () => {
    expect(placedByInsuredWords(0, 67)).toBeUndefined();
    expect(placedByInsuredWords(1, 4)).toBe("1 of 4 rows names no state of its own and is placed by the insured's address.");
    expect(placedByInsuredWords(67, 67)).toBe("67 of 67 rows name no state of their own and are placed by the insured's address.");
  });
});

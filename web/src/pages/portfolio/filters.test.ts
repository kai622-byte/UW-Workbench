import { describe, expect, it } from "vitest";

import { queueLink } from "./filters";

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
});

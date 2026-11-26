import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { label } from "@/lib/format";
import { TIER_MARK } from "@/lib/status";
import { OUTCOME_WORDS } from "@/pages/cuo/rules/words";
import { TIER_WORDS } from "@/pages/submission/triage";

const ENUMS = readFileSync(join(__dirname, "..", "..", "..", "api", "app", "enums.py"), "utf8");

function members(name: string): string[] {
  const body = ENUMS.split(`\nclass ${name}(StrEnum):\n`)[1]?.split("\nclass ")[0] ?? "";
  return [...body.matchAll(/^ {4}[A-Z_]+ = "([a-z_]+)"/gm)].map((m) => m[1] ?? "");
}

const TIERS = members("Tier");
const OUTCOMES = members("RuleOutcome");

describe("every word the database accepts has its words on screen", () => {
  it("reads both vocabularies from the API", () => {
    expect(TIERS).toEqual(expect.arrayContaining(["preferred", "considered", "undesirable", "na", "none"]));
    expect(OUTCOMES).toEqual(expect.arrayContaining(["consider", "na", "recommend"]));
  });

  it.each(TIERS)("the tier %s", (tier) => {
    expect(TIER_WORDS).toHaveProperty(tier);
    expect(TIER_MARK).toHaveProperty(tier);
    if (tier !== "none") expect(label(tier)).toBe(TIER_WORDS[tier as keyof typeof TIER_WORDS]);
  });

  it("the appetite guide's tiers in its own words", () => {
    expect([TIER_WORDS.preferred, TIER_WORDS.considered, TIER_WORDS.undesirable, TIER_WORDS.na]).toEqual([
      "Preferred",
      "Considered",
      "Undesirable",
      "N/A",
    ]);
  });

  it.each(OUTCOMES)("the outcome %s", (outcome) => {
    expect(OUTCOME_WORDS).toHaveProperty(outcome);
  });

  it("Considered and N/A as the guide says them", () => {
    expect([OUTCOME_WORDS.consider, OUTCOME_WORDS.na]).toEqual(["Considered", "N/A"]);
  });
});

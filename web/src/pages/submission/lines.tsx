import { type FilledTier, isFilledTier, LineTierMark, Tag } from "@/components/ui/marks";
import type { SubmissionListItem } from "@/lib/api";
import { label, lineCode } from "@/lib/format";
import { TIER_MARK } from "@/lib/status";
import { cn } from "@/lib/utils";

import { TIER_WORDS } from "./triage";

type LineTiers = NonNullable<SubmissionListItem["line_tiers"]>;

type LineTier = LineTiers[number]["tier"];

const tierOf = (line: string, tiers: LineTiers) => tiers.find((t) => t.line === line)?.tier;

const isBareText = (tier: LineTier | undefined): tier is FilledTier | "none" =>
  tier !== undefined && (isFilledTier(tier) || tier === "none");

function said(line: string, tier: LineTier | undefined): string {
  if (!tier) return label(line);
  return `${label(line)}: ${tier === "none" ? "tier unknown" : TIER_WORDS[tier]}`;
}

/**
 * The requested lines as the work queue's Lines column and the submission file's header
 * draw them: each line by `LineMark`, all on one line, every line in full on hover. With
 * the Line column of the Triage topic's tier table, where the Tier column beside it writes
 * the word, and the heading of each line's table in the Loss runs topic, these are the only
 * places a line's tier is drawn without its word.
 */
export function RequestedLines({ lines, tiers }: { lines: SubmissionListItem["lines"]; tiers: LineTiers }) {
  const drawn = lines.map((line) => tierOf(line, tiers));
  const words = lines.map((line, index) => said(line, drawn[index]));
  return (
    <ul
      aria-label="Lines"
      className={cn("flex whitespace-nowrap", drawn.some(isBareText) ? "gap-2.5" : "gap-1")}
      title={words.join(", ")}
    >
      {lines.map((line) => (
        <li key={line}>
          <LineMark line={line} tiers={tiers} />
        </li>
      ))}
    </ul>
  );
}

/**
 * One requested line, the one place its mark is drawn from the submission's line tiers: its
 * short code in its tier's colour once triage has given it one, the tier's word on hover and
 * for a screen reader; a tier of the earlier structure with its word; a line with no tier a
 * plain tag of its code.
 */
export function LineMark({ line, tiers }: { line: string; tiers: LineTiers }) {
  const tier = tierOf(line, tiers);
  if (isBareText(tier)) {
    return <LineTierMark tier={tier} code={lineCode(line)} name={label(line)} />;
  }
  const words = said(line, tier);
  return (
    <span role="img" aria-label={words} title={words}>
      {tier ? (
        <Tag kind={TIER_MARK[tier]}>
          {lineCode(line)} {TIER_WORDS[tier]}
        </Tag>
      ) : (
        <Tag>{lineCode(line)}</Tag>
      )}
    </span>
  );
}

import { isFilledTier, LineTierMark, Tag } from "@/components/ui/marks";
import type { SubmissionListItem } from "@/lib/api";
import { label, lineCode } from "@/lib/format";

import { TIER_WORDS, TierWords } from "./triage";

/**
 * The requested lines as the work queue's Lines column and the submission file's header
 * draw them: every line as its short code, on one line, on its tier's colour once triage
 * has given it one, the tier's word on hover and for a screen reader; every line in full on
 * hover. With the Line column of the Triage topic's tier table, where the Tier column beside
 * it writes the word, these are the only places a line's tier is drawn without its word.
 */
export function RequestedLines({
  lines,
  tiers,
}: {
  lines: SubmissionListItem["lines"];
  tiers: NonNullable<SubmissionListItem["line_tiers"]>;
}) {
  const tierOf = (line: string) => tiers.find((t) => t.line === line);
  const words = lines.map((line) => {
    const found = tierOf(line);
    if (!found) return label(line);
    return `${label(line)}: ${found.tier === "none" ? "tier unknown" : TIER_WORDS[found.tier]}`;
  });
  return (
    <ul aria-label="Lines" className="flex gap-1 whitespace-nowrap" title={words.join(", ")}>
      {lines.map((line, index) => {
        const tier = tierOf(line)?.tier;
        if (tier && (isFilledTier(tier) || tier === "none")) {
          return (
            <li key={line}>
              <LineTierMark tier={tier} code={lineCode(line)} name={label(line)} />
            </li>
          );
        }
        return (
          <li key={line} aria-label={words[index]}>
            {tier ? <TierWords tier={tier} label={lineCode(line)} /> : <Tag>{lineCode(line)}</Tag>}
          </li>
        );
      })}
    </ul>
  );
}

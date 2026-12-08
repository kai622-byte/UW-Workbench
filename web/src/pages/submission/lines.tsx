import { isFilledTier, LineTierMark, Tag } from "@/components/ui/marks";
import type { SubmissionListItem } from "@/lib/api";
import { label, lineCode } from "@/lib/format";

import { TIER_WORDS, TierWords } from "./triage";

type LineTiers = NonNullable<SubmissionListItem["line_tiers"]>;

function said(line: string, tier: LineTiers[number]["tier"] | undefined): string {
  if (!tier) return label(line);
  return `${label(line)}: ${tier === "none" ? "tier unknown" : TIER_WORDS[tier]}`;
}

/**
 * The requested lines as the work queue's Lines column and the submission file's header
 * draw them: every line as its short code, on one line, on its tier's colour once triage
 * has given it one, the tier's word on hover and for a screen reader; every line in full on
 * hover. With the Line column of the Triage topic's tier table, where the Tier column beside
 * it writes the word, and the heading of each line's table in the Loss runs topic
 * (`LineMark`), these are the only places a line's tier is drawn without its word.
 */
export function RequestedLines({ lines, tiers }: { lines: SubmissionListItem["lines"]; tiers: LineTiers }) {
  const tierOf = (line: string) => tiers.find((t) => t.line === line)?.tier;
  const words = lines.map((line) => said(line, tierOf(line)));
  return (
    <ul aria-label="Lines" className="flex gap-1 whitespace-nowrap" title={words.join(", ")}>
      {lines.map((line, index) => {
        const tier = tierOf(line);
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

/** One requested line on its own, drawn as `RequestedLines` draws it, its words its name. */
export function LineMark({ line, tiers }: { line: string; tiers: LineTiers }) {
  const tier = tiers.find((t) => t.line === line)?.tier;
  if (tier && (isFilledTier(tier) || tier === "none")) {
    return <LineTierMark tier={tier} code={lineCode(line)} name={label(line)} />;
  }
  const words = said(line, tier);
  return (
    <span role="img" aria-label={words} title={words}>
      {tier ? <TierWords tier={tier} label={lineCode(line)} /> : <Tag>{lineCode(line)}</Tag>}
    </span>
  );
}

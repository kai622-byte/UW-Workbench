import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/utils";

/*
 * The only place the exception signals are drawn (src/design-rules.test.ts checks it):
 * the chip colours, the row tints and the out-of-guideline ink; and the only place the
 * appetite tier's four colours are drawn (`TierMark`, `LineTierMark`, `LineTierWord` and
 * the key to them, `TierLegend`), which are not signals. Each kind has its own
 * stroked icon shape and always words beside it, so colour is
 * never the only signal:
 *
 *   done      pass       check
 *   waiting   refer      triangle with !        waits on the reader
 *   failed    fail       octagon with x
 *   held      fail       octagon with x         the words say what is held
 *   progress  no signal  ring in the link ink  (activity, not a status)
 *
 * One signal mode: pass is the green chip, refer an
 * outlined amber tint, fail a solid block. Exception tints, behind a row or a notice,
 * are warm: cream for refer, pale pink for held and failed; a notice's rule and icon
 * carry its signal's ink. Its words stay in the text inks.
 */
export type MarkKind = "waiting" | "progress" | "held" | "failed" | "done";

const CHECK = "M3 8.5l3 3 7-7";
const TRIANGLE = "M8 2.5L14 13H2z M8 6.5v3 M8 11.2v.3";
const OCTAGON = "M5.5 1.5h5l4 4v5l-4 4h-5l-4-4v-5z M5.5 5.5l5 5 M10.5 5.5l-5 5";

/** The ink of a mark standing on its own (not inside a chip). */
const INK: Record<MarkKind, string> = {
  done: "text-chip-pass-fg",
  waiting: "text-chip-refer-fg",
  // The fail ink (the out-of-guideline ink), readable on the panel and the tint.
  failed: "text-hot",
  held: "text-hot",
  progress: "text-link",
};

function Shape({ kind }: { kind: MarkKind }) {
  if (kind === "progress") return <circle cx="8" cy="8" r="5.5" />;
  return <path d={kind === "done" ? CHECK : kind === "waiting" ? TRIANGLE : OCTAGON} />;
}

export function MarkIcon({
  kind,
  className,
  inherit = false,
}: {
  kind: MarkKind;
  className?: string;
  /** Take the colour of the text around it (inside a chip). */
  inherit?: boolean;
}) {
  return (
    <svg
      aria-hidden
      data-mark={kind}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn("inline-block size-3.5 shrink-0", !inherit && INK[kind], className)}
    >
      <Shape kind={kind} />
    </svg>
  );
}

const SPARKLE = "M8 1.5l1.6 4.9 4.9 1.6-4.9 1.6L8 14.5 6.4 9.6 1.5 8l4.9-1.6z";

/**
 * The AI mark: a value the workbench's reader or a model
 * gave, that no person has confirmed. It stands as the default, with this small symbol
 * in the refer ink beside it in place of a chip; hovering or a screen reader says what
 * it means. A value a person confirmed or corrected has none.
 */
export function AiMark({ className, title = "From AI, not yet confirmed by a person" }: {
  className?: string;
  title?: string;
}) {
  return (
    <span className={cn("inline-flex shrink-0 align-baseline", className)} title={title}>
      <svg
        aria-hidden
        data-mark="ai"
        viewBox="0 0 16 16"
        fill="currentColor"
        className={cn("inline-block size-3", INK.waiting)}
      >
        <path d={SPARKLE} />
      </svg>
      <span className="sr-only">{title}</span>
    </span>
  );
}

/** Words with a mark in front. With no kind, just the words. */
export function Marked({
  kind,
  children,
  className,
  ...props
}: { kind?: MarkKind | null; children: ReactNode } & ComponentProps<"span">) {
  return (
    <span className={cn("inline-flex items-start gap-1.5", className)} {...props}>
      {kind && <MarkIcon kind={kind} className="mt-[0.2em]" />}
      <span className="min-w-0">{children}</span>
    </span>
  );
}

/** The chip of each kind: its fill, ink and edge. */
const CHIP: Record<MarkKind, string> = {
  done: "border-transparent bg-chip-pass-bg text-chip-pass-fg font-chip-pass",
  waiting: "border-chip-refer-border bg-chip-refer-bg text-chip-refer-fg font-semibold",
  failed: "border-transparent bg-chip-fail-bg text-chip-fail-fg font-semibold",
  held: "border-transparent bg-chip-fail-bg text-chip-fail-fg font-semibold",
  progress: "border-border bg-card text-muted-foreground font-semibold",
};

/**
 * A short label. With a kind, a status chip: the signal's fill, its icon and the word.
 * Without one, a neutral outlined label: a stage, a line, a document type.
 */
export function Tag({
  kind,
  children,
  className,
  ...props
}: { kind?: MarkKind | null; children: ReactNode } & ComponentProps<"span">) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 border text-xs whitespace-nowrap",
        kind
          ? cn("rounded-chip py-px pr-2 pl-1.5", CHIP[kind])
          : "rounded-chip px-1.5 py-px font-medium text-muted-foreground",
        className,
      )}
      {...props}
    >
      {kind && <MarkIcon kind={kind} inherit={kind !== "progress"} className="size-3" />}
      {children}
    </span>
  );
}

/** The tint behind a table row that is itself the exception; none for other kinds. */
const ROW: Record<MarkKind, string> = {
  waiting: "bg-row-refer hover:bg-row-refer",
  failed: "bg-row-fail hover:bg-row-fail",
  held: "bg-row-fail hover:bg-row-fail",
  progress: "",
  done: "",
};

/** The row tint for a kind, for a table row that is itself the exception. */
export function rowTint(kind: MarkKind | null | undefined): string {
  return kind ? ROW[kind] : "";
}

/** The tint and left rule behind a notice, by kind; in progress and done have none. */
const WASH: Record<MarkKind, string> = {
  waiting: "border-l-2 border-chip-refer-fg bg-row-refer",
  held: "border-l-2 border-hot bg-row-fail",
  failed: "border-l-2 border-hot bg-row-fail",
  progress: "",
  done: "",
};

/** The tint for a kind, with its padding, for anything that should read as a notice. */
function washFor(kind: MarkKind): string {
  return WASH[kind] ? cn(WASH[kind], "rounded-r-md px-3 py-2 text-body") : "";
}

/**
 * A line of text that needs noticing: an error, a hold, something waiting. `plain`
 * leaves out the tint, for a notice inside a row or a field that is itself the notice.
 */
export function Notice({
  kind,
  plain = false,
  children,
  className,
  ...props
}: { kind: MarkKind; plain?: boolean; children: ReactNode } & ComponentProps<"p">) {
  return (
    <p
      data-notice={kind}
      className={cn("flex items-start gap-2 animate-enter", !plain && washFor(kind), className)}
      {...props}
    >
      <MarkIcon kind={kind} className="mt-[0.2em]" />
      <span className="min-w-0">{children}</span>
    </p>
  );
}

/** A list of things that need noticing, each with its own mark. */
export function NoticeList({
  items,
  plain = false,
  className,
  ...props
}: { items: { kind: MarkKind; text: ReactNode }[]; plain?: boolean } & ComponentProps<"ul">) {
  return (
    <ul className={cn("space-y-1", className)} {...props}>
      {items.map((item, index) => (
        <li key={index} data-notice={item.kind} className={cn("flex items-start gap-2", !plain && washFor(item.kind))}>
          <MarkIcon kind={item.kind} className="mt-[0.2em]" />
          <span className="min-w-0">{item.text}</span>
        </li>
      ))}
    </ul>
  );
}

/**
 * A count of things that wait on the reader (a menu item, a queue tab): the refer ink,
 * 12px/600, with the small triangle. Nothing is drawn for zero.
 */
export function WaitingCount({ count, className, ...props }: { count: number } & ComponentProps<"span">) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-xs font-semibold whitespace-nowrap text-chip-refer-fg tabular-nums",
        className,
      )}
      {...props}
    >
      <MarkIcon kind="waiting" inherit className="size-[11px]" />
      {count}
    </span>
  );
}

/**
 * A figure that a fired rule or a finding points at, as the API reports it: the triangle
 * and the figure in the out-of-guideline ink, bold and tabular. The web app adds no
 * judgement of its own: a caller passes `hot` only from what the API said.
 *
 * @public
 */
export function HotNumber({
  hot = true,
  children,
  className,
  ...props
}: { hot?: boolean; children: ReactNode } & ComponentProps<"span">) {
  if (!hot) return <span className={cn("tabular-nums", className)} {...props}>{children}</span>;
  return (
    <span
      data-hot
      className={cn("inline-flex items-center gap-1 font-bold whitespace-nowrap text-hot tabular-nums", className)}
      {...props}
    >
      <MarkIcon kind="waiting" inherit className="size-3" />
      {children}
    </span>
  );
}

/** The appetite guide's four tiers, which have colours of their own (not signals). */
export type FilledTier = "preferred" | "considered" | "undesirable" | "na";

const TIER_FILL: Record<FilledTier, string> = {
  preferred: "bg-tier-preferred",
  considered: "bg-tier-considered",
  undesirable: "bg-tier-undesirable",
  na: "bg-tier-na",
};

const TIER_COLOUR: Record<FilledTier, string> = {
  preferred: "text-tier-preferred",
  considered: "text-tier-considered",
  undesirable: "text-tier-undesirable",
  na: "text-tier-na",
};

/** A tier in the appetite guide's own words; "none" is an unknown tier. */
const TIER_MARK_WORDS: Record<FilledTier | "none", string> = {
  preferred: "Preferred",
  considered: "Considered",
  undesirable: "Undesirable",
  na: "N/A",
  none: "Unknown",
};

export const isFilledTier = (tier: string | null | undefined): tier is FilledTier =>
  typeof tier === "string" && Object.hasOwn(TIER_FILL, tier);

const TIER_CHIP =
  "inline-flex items-center gap-1 rounded-chip border border-transparent px-1.5 py-px text-xs font-semibold whitespace-nowrap text-tier-ink";
// Inline, so in running text it sits on the line's baseline and keeps the line's height.
const TIER_IN_COLOUR = "text-xs font-semibold whitespace-nowrap";
const TIER_PLAIN = "text-xs whitespace-nowrap text-muted-foreground";
// The chip is 20px with its border, as tall as a line of body text, and set on the text's
// baseline it would make its line taller; 1px less margin above and below keeps the 20px.
const TIER_IN_TEXT = "-my-px";

/**
 * The submission's appetite tier: the tier's fill with its word in the first text ink, in
 * both themes. An unknown tier is drawn plainly. `inText` sets it in a line of running
 * text, which keeps its height with the mark in it.
 */
export function TierMark({
  tier,
  inText = false,
  className,
  ...props
}: { tier: FilledTier | "none"; inText?: boolean } & Omit<ComponentProps<"span">, "children">) {
  const word = TIER_MARK_WORDS[tier];
  if (!isFilledTier(tier)) {
    return (
      <span data-tier="none" className={cn(TIER_PLAIN, className)} {...props}>
        {word}
      </span>
    );
  }
  return (
    <span data-tier={tier} className={cn(TIER_CHIP, TIER_FILL[tier], inText && TIER_IN_TEXT, className)} {...props}>
      {word}
    </span>
  );
}

/**
 * A line's appetite tier, or the tier a rule gives, with its word: the word in the tier's
 * own colour with no fill, so it is never taken for the submission's tier (`TierMark`).
 * `label` goes before the word (a line's code). An unknown tier is drawn plainly.
 *
 * The four colours read below 4.5:1 as text on the light theme's panel; the owner named
 * that exception (src/design-rules.test.ts holds the figures).
 */
export function LineTierWord({
  tier,
  label,
  className,
  ...props
}: { tier: FilledTier | "none"; label?: string } & Omit<ComponentProps<"span">, "children">) {
  return (
    <span
      data-tier={tier}
      className={cn(isFilledTier(tier) ? [TIER_IN_COLOUR, TIER_COLOUR[tier]] : TIER_PLAIN, className)}
      {...props}
    >
      {label && (
        <>
          <span className="font-medium">{label}</span>{" "}
        </>
      )}
      {TIER_MARK_WORDS[tier]}
    </span>
  );
}

/**
 * A requested line, in the queue's Lines column, the submission file's header, the Line
 * column of the Triage topic's tier table and the heading of its table in the Loss runs
 * topic: its short code alone in its tier's colour, with no fill. The tier's word is not
 * written; it is the hover text and the name a screen reader gives, so the tier is never
 * told by colour alone, and `TierLegend` says what each colour means. An unknown tier is
 * the code in plain words.
 */
export function LineTierMark({
  tier,
  code,
  name,
  className,
  ...props
}: { tier: FilledTier | "none"; code: string; name: string } & Omit<ComponentProps<"span">, "children">) {
  const filled = isFilledTier(tier);
  const said = `${name}: ${filled ? TIER_MARK_WORDS[tier] : "tier unknown"}`;
  return (
    <span
      role="img"
      aria-label={said}
      title={said}
      data-tier={tier}
      className={cn(filled ? [TIER_IN_COLOUR, TIER_COLOUR[tier]] : TIER_PLAIN, className)}
      {...props}
    >
      {code}
    </span>
  );
}

const TIER_LEGEND_CAPTION = "Color represents appetite tier";
const TIER_LEGEND_ORDER: FilledTier[] = ["preferred", "considered", "undesirable", "na"];

/**
 * The key to a line's colour, at the foot of the main menu: each tier's fill as a small
 * swatch with the tier's word beside it in the text ink. The word is never on the fill, so
 * the key reads as what the colours mean rather than as a list of tiers. Stacked beside the
 * menu on a wide screen, a row under it on a phone.
 */
export function TierLegend({ className, ...props }: Omit<ComponentProps<"figure">, "children">) {
  return (
    <figure aria-label={TIER_LEGEND_CAPTION} className={cn("space-y-1.5", className)} {...props}>
      <figcaption className="type-label">{TIER_LEGEND_CAPTION}</figcaption>
      <ul className="flex flex-wrap gap-x-3 gap-y-1 md:flex-col">
        {TIER_LEGEND_ORDER.map((tier) => (
          <li key={tier} className="flex items-center gap-2 type-body">
            <span
              aria-hidden
              data-tier-swatch={tier}
              className={cn("size-3 shrink-0 rounded-[2px] border border-border", TIER_FILL[tier])}
            />
            {TIER_MARK_WORDS[tier]}
          </li>
        ))}
      </ul>
    </figure>
  );
}

/** What a rule gave, as the API says it: its outcome, its tier, whether it is on the submission itself. */
export interface RuleGave {
  outcome: string;
  tier: string | null;
  on_submission: boolean;
  word: string;
}

/**
 * The signal a rule's result carries, if any: a decline on the submission itself
 * ("Decline suggested") is held, a red flag waits; a tier or anything else carries none.
 */
export function ruleMarkKind(rule: Pick<RuleGave, "outcome" | "on_submission">): MarkKind | null {
  if (rule.outcome === "decline" && rule.on_submission) return "held";
  if (rule.outcome === "flag") return "waiting";
  return null;
}

/**
 * A rule's result wherever rules are listed: "Decline suggested" held, a red flag waiting,
 * an appetite tier in its colour as a line's tier is drawn, and anything else (a green
 * flag, a Note) in words alone. `chip` draws the signals as chips rather than an icon
 * beside the words.
 */
export function RuleMark({ rule, chip = false, className }: { rule: RuleGave; chip?: boolean; className?: string }) {
  const kind = ruleMarkKind(rule);
  if (kind) {
    return chip ? (
      <Tag kind={kind} className={className}>{rule.word}</Tag>
    ) : (
      <Marked kind={kind} className={cn("whitespace-nowrap", className)}>{rule.word}</Marked>
    );
  }
  if (isFilledTier(rule.tier)) return <LineTierWord tier={rule.tier} className={className} />;
  return <span className={cn("whitespace-nowrap", className)}>{rule.word}</span>;
}

/** Work in progress: three dots in the link ink rising in turn, beside the words. */
export function Working({ children, className }: { children?: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <span aria-hidden className="inline-flex items-center gap-[3px]">
        {[0, 150, 300].map((delay) => (
          <span
            key={delay}
            data-mark="progress"
            data-working-dot=""
            className="size-1 rounded-full bg-link animate-rise"
            style={{ animationDelay: `${delay}ms` }}
          />
        ))}
      </span>
      {children}
    </span>
  );
}

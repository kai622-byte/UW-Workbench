/*
 * The design rules, checked on every build (make check, CI). See AGENTS.md, "Web" (the
 * owner's navy theme, 20 November 2026, and its one signal mode, 21 November). It fails when a screen uses:
 *   - a colour, shadow or gradient outside the theme in src/index.css;
 *   - a signal colour (--signal-*) anywhere but index.css, or a chip, row-tint or
 *     out-of-guideline colour outside the shared marks (src/components/ui/marks.tsx);
 *   - a chart colour outside the shared chart (src/components/ui/chart.tsx);
 *   - an appetite tier's colour (--tier-*) outside the shared marks, which draw it with its word;
 *   - a line's tier without its word anywhere but the requested lines, which only the work
 *     queue's Lines column and the submission file's header draw, and the Line column of the
 *     Triage topic's tier table, where the Tier column beside it writes the word;
 *   - the key to a line's colour (the tier legend) anywhere but the app shell;
 *   - a reason's tiers drawn as tier marks anywhere but the overview's Score card;
 *   - the label "Next" drawn anywhere but in components/next.tsx, which keeps it to one;
 *   - weight above 600, except the out-of-guideline number in the marks; <b> or <strong>;
 *   - text, chips, fields or charts below WCAG AA contrast, in the light or the dark theme
 *     (a line's tier as text in its colour on the light panel is the owner's named
 *     exception, held at its measured figures);
 *   - the disabled colours on anything but a control that cannot be used.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";

const SRC = join(__dirname);
const CSS = readFileSync(join(SRC, "index.css"), "utf8");
const MARKS_FILE = "components/ui/marks.tsx";
const CHART_FILE = "components/ui/chart.tsx";
const LINES_FILE = "pages/submission/lines.tsx";
const LINES_SHOWN_IN = ["pages/WorkQueue.tsx", "pages/submission/index.tsx"];
const TRIAGE_FILE = "pages/submission/triage.tsx";
const LOSS_HISTORY_FILE = "pages/submission/risk/loss-history.tsx";
const SHELL_FILE = "components/AppShell.tsx";
const NEXT_FILE = "components/next.tsx";

function sourceFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return sourceFiles(path);
    if (!/\.(ts|tsx)$/.test(entry.name) || /\.test\.tsx?$/.test(entry.name)) return [];
    return [path];
  });
}
const FILES = sourceFiles(SRC).map((path) => ({
  name: relative(SRC, path),
  text: readFileSync(path, "utf8"),
}));

// -- the rules, as detectors over source text ---------------------------------------

const PALETTE_NAMES =
  "slate|gray|grey|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|white|black";
const UTILITIES = "bg|text|border|ring|outline|fill|stroke|divide|decoration|placeholder|caret|accent|from|via|to";

const RULES: { name: string; pattern: RegExp; allowedIn?: string[] }[] = [
  { name: "a colour written out (use a theme token)", pattern: /#[0-9a-fA-F]{3,8}\b|\b(rgba?|hsla?|oklch|oklab|lab|lch|color-mix)\(/ },
  { name: "a Tailwind palette colour (use a theme token)", pattern: new RegExp(`\\b(${UTILITIES})-(${PALETTE_NAMES})(-\\d+)?\\b`) },
  { name: "an arbitrary colour value", pattern: /-\[(#|rgb|hsl|oklch|color:|var\()/ },
  { name: "a colour in an inline style", pattern: /style=\{\{[^}]*\b(color|background\w*|fill|stroke|borderColor)\s*:/ },
  { name: "a retired colour token", pattern: /\b(text|bg|border|ring|fill|stroke)-(destructive|warning|success|sidebar[\w-]*)\b/ },
  { name: "a shadow", pattern: /(^|[\s"'`:])(drop-)?shadow(-[\w-]+)?(?=[\s"'`]|$)|boxShadow|box-shadow/m },
  { name: "a gradient", pattern: /\bbg-(linear|radial|conic|gradient)|gradient\(/ },
  // Rank comes from ink and weight: 400, 500 and 600. Heavier only for the
  // out-of-guideline number, drawn by the marks.
  { name: "heavier than 600", pattern: /\bfont-(extrabold|black)\b|<(b|strong)[\s>]|fontWeight/ },
  { name: "bold outside the marks", pattern: /\bfont-bold\b/, allowedIn: [MARKS_FILE] },
  { name: "a signal colour read directly (use the marks)", pattern: /--signal-|\bsignal-(pass|refer|fail|hot)/ },
  {
    name: "a signal colour outside the shared marks",
    pattern: /\b(bg|text|border|fill|stroke|ring|outline|decoration)-(chip-[\w-]+|row-(fail|refer)|hot)\b|\b(rounded-chip|font-chip-pass)\b/,
    allowedIn: [MARKS_FILE],
  },
  {
    // The disabled colours are below text contrast (WCAG exempts inactive controls), so
    // they are only ever applied through a disabled state, never to a value.
    name: "the disabled colours outside a disabled state",
    pattern: /(?:^|[\s"'`{(])(?!(?:[\w-]+:)*(?:aria-|peer-|group-)?disabled:)(?:[\w-]+:)*(text|bg|border|fill|stroke)-(disabled|surface-disabled|border-disabled)\b/,
  },
  {
    // Depth contract T22: the tier's four colours are not signals, and only the marks draw
    // them: the submission's tier as a fill, a line's tier as text in the colour.
    name: "a tier colour outside the shared marks",
    pattern: /--tier-|\b(bg|text|border|fill|stroke|ring|outline|decoration)-tier-[\w-]+\b/,
    allowedIn: [MARKS_FILE],
  },
  {
    name: "a chart colour outside the shared chart",
    pattern: /\bchart-(series-[1-9]|other|seq-[1-9]|grid|axis|label|threshold)\b/,
    allowedIn: [CHART_FILE],
  },
  {
    // Depth contract T22: a line's tier without its word, in the four places the owner named.
    name: "a line's tier without its word outside the requested lines, the Triage topic's tier table and the loss tables",
    pattern: /<(LineTierMark|LineMark)\b/,
    allowedIn: [LINES_FILE, TRIAGE_FILE, LOSS_HISTORY_FILE],
  },
  {
    name: "the requested lines outside the queue and the file's header",
    pattern: /<RequestedLines\b/,
    allowedIn: LINES_SHOWN_IN,
  },
  {
    // Depth contract T22: one key to the colours, at the foot of the main menu.
    name: "the tier legend outside its one place",
    pattern: /<TierLegend\b/,
    allowedIn: [SHELL_FILE],
  },
  {
    // Plan section 14, point 72: a reason's tiers as tier marks in the overview's Score
    // card alone; elsewhere a reason is its plain sentence.
    name: "a reason's tier marks outside the overview's Score card",
    pattern: /<ReasonLists\b[^>]*\bmarked\b/,
    allowedIn: [TRIAGE_FILE],
  },
  {
    name: 'the label "Next" outside its component',
    pattern: /<NextTag\b|(?<!data-)\bnext-tag\b/,
    allowedIn: [NEXT_FILE],
  },
];

function breaches(text: string, name = "sample"): string[] {
  return RULES.filter((rule) => !rule.allowedIn?.includes(name) && rule.pattern.test(text)).map(
    (rule) => rule.name,
  );
}

describe("design rules in the source", () => {
  it("catch what they are meant to catch", () => {
    // So a broken pattern cannot let everything through.
    expect(breaches('className="text-[#ff0000]"')).toContain("a colour written out (use a theme token)");
    expect(breaches('className="bg-amber-50 text-amber-900"')).toContain("a Tailwind palette colour (use a theme token)");
    expect(breaches('className="text-white"')).toContain("a Tailwind palette colour (use a theme token)");
    expect(breaches('style={{ color: "red" }}')).toContain("a colour in an inline style");
    expect(breaches('className="text-destructive"')).toContain("a retired colour token");
    expect(breaches('className="rounded-lg shadow-xs"')).toContain("a shadow");
    expect(breaches('className="shadow"')).toContain("a shadow");
    expect(breaches('className="bg-linear-to-r"')).toContain("a gradient");
    expect(breaches('className="font-extrabold"')).toContain("heavier than 600");
    expect(breaches("<strong>x</strong>")).toContain("heavier than 600");
    expect(breaches('className="font-bold"')).toContain("bold outside the marks");
    expect(breaches('className="font-bold"', MARKS_FILE)).toEqual([]);
    expect(breaches('className="font-medium font-semibold"')).toEqual([]);
    expect(breaches('style={{ color: "var(--signal-fail)" }}')).toContain("a signal colour read directly (use the marks)");
    expect(breaches('className="text-signal-refer"')).toContain("a signal colour read directly (use the marks)");
    expect(breaches('className="bg-chip-fail-bg"')).toContain("a signal colour outside the shared marks");
    expect(breaches('className="bg-row-refer"')).toContain("a signal colour outside the shared marks");
    expect(breaches('className="text-hot"')).toContain("a signal colour outside the shared marks");
    expect(breaches('className="rounded-chip"')).toContain("a signal colour outside the shared marks");
    expect(breaches('className="bg-row-fail text-hot"', MARKS_FILE)).toEqual([]);
    expect(breaches('className="bg-tier-preferred text-tier-ink"')).toContain("a tier colour outside the shared marks");
    expect(breaches('style={{ background: "var(--tier-na)" }}')).toContain("a tier colour outside the shared marks");
    expect(breaches('className="bg-tier-undesirable text-tier-ink"', MARKS_FILE)).toEqual([]);
    expect(breaches('className="bg-chart-series-2"')).toContain("a chart colour outside the shared chart");
    expect(breaches('className="bg-chart-other"', CHART_FILE)).toEqual([]);
    expect(breaches('<LineTierMark tier="preferred" code="GL" name="General liability" />')).toContain(
      "a line's tier without its word outside the requested lines, the Triage topic's tier table and the loss tables",
    );
    expect(breaches("<LineMark line={line} tiers={tiers} />")).toContain(
      "a line's tier without its word outside the requested lines, the Triage topic's tier table and the loss tables",
    );
    expect(breaches('<LineTierMark tier="na" code="XS" name="Excess" />', LINES_FILE)).toEqual([]);
    expect(breaches('<LineTierMark tier="undesirable" code="XS" name="Excess" />', TRIAGE_FILE)).toEqual([]);
    expect(breaches("<LineMark line={line.line} tiers={tiers} />", LOSS_HISTORY_FILE)).toEqual([]);
    expect(breaches('<TierLegend className="px-3" />')).toContain("the tier legend outside its one place");
    expect(breaches('<TierLegend className="px-3" />', TRIAGE_FILE)).toContain("the tier legend outside its one place");
    expect(breaches('{readsSubmissions && <TierLegend className="px-3" />}', SHELL_FILE)).toEqual([]);
    expect(breaches("<RequestedLines lines={lines} tiers={[]} />")).toContain(
      "the requested lines outside the queue and the file's header",
    );
    expect(breaches("<RequestedLines lines={lines} tiers={[]} />", LINES_SHOWN_IN[1])).toEqual([]);
    expect(breaches("<ReasonLists reasons={row.reasons} marked />", LINES_SHOWN_IN[0])).toContain(
      "a reason's tier marks outside the overview's Score card",
    );
    expect(breaches("<ReasonLists reasons={reasons} marked={true} />")).toContain(
      "a reason's tier marks outside the overview's Score card",
    );
    expect(breaches("<ReasonLists reasons={row.reasons} />", LINES_SHOWN_IN[0])).toEqual([]);
    expect(breaches("<ReasonLists reasons={t.score.reasons} submissionId={s.id} marked />", TRIAGE_FILE)).toEqual([]);
    expect(breaches("<NextTag />")).toContain('the label "Next" outside its component');
    expect(breaches('className="next-tag"')).toContain('the label "Next" outside its component');
    expect(breaches('<NextTag points="left" />', NEXT_FILE)).toEqual([]);
    expect(breaches('className="text-disabled"')).toContain("the disabled colours outside a disabled state");
    expect(breaches('className="bg-surface-disabled"')).toContain("the disabled colours outside a disabled state");
    expect(breaches('className="hover:border-border-disabled"')).toContain("the disabled colours outside a disabled state");
    expect(
      breaches('className="disabled:text-disabled aria-disabled:text-disabled disabled:bg-surface-disabled peer-disabled:text-disabled"'),
    ).toEqual([]);
    // Ordinary utilities pass.
    expect(breaches('className="text-xs text-muted-foreground border-b border-subtle bg-accent text-link type-label"')).toEqual([]);
  });

  it.each(FILES.map((file) => [file.name, file.text]))("%s follows them", (name, text) => {
    const found = text
      .split("\n")
      .flatMap((line, index) =>
        breaches(line, name).map((rule) => `line ${index + 1}: ${rule}: ${line.trim()}`),
      );
    expect(found).toEqual([]);
  });

  it("draw the primary button and the coin on a submission's pages only for what costs money", () => {
    // An opening tag ends at the first ">" outside its braces.
    const tags = (text: string) => text.split("<Button").slice(1).map((rest) => {
      let depth = 0;
      return rest.slice(0, [...rest].findIndex((c) => (depth += c === "{" ? 1 : c === "}" ? -1 : 0) === 0 && c === ">"));
    });
    const pages = FILES.filter(({ name }) => /^pages\/(submission\/|Review\.)/.test(name));
    const paid = ["pages/submission/ai-check.tsx"];
    expect(pages.filter(({ text }) => tags(text).some((tag) => !/\bvariant=/.test(tag))).map((f) => f.name)).toEqual(paid);
    expect(FILES.filter(({ text }) => text.includes("CircleDollarSign")).map((f) => f.name)).toEqual(paid);
  });

  it("say that an action was refused aloud and in the answer's own words, by which “Next” knows to rest beside it", () => {
    const pages = FILES.filter(({ name }) => /^(pages\/(submission\/|Review\.|WorkQueue\.)|components\/[^/]+$)/.test(name));
    const messages = pages.flatMap(({ name, text }) => {
      const read = new Set([...text.matchAll(/const (\w+) = useQuery\b/g)].map(([, query]) => query));
      return [...text.matchAll(/<Notice kind="failed"([^>]*)>(.*?)<\/Notice>/gs)].flatMap(([, how = "", words = ""]) => {
        const action = /\b(\w+)\.error\b/.exec(words)?.[1];
        return action && !read.has(action) ? [{ at: `${name}: ${action}`, kept: how.includes('role="alert"') && /\.message\b/.test(words) }] : [];
      });
    });
    expect(messages.length).toBeGreaterThan(25);
    expect(messages.filter(({ kept }) => !kept).map(({ at }) => at)).toEqual([]);
  });

  it("keep shadows, gradients and weights above 600 out of the stylesheet", () => {
    expect(CSS).not.toMatch(/box-shadow|gradient\(/);
    expect(CSS).not.toMatch(/font-weight:\s*(bold|bolder|[7-9]00)/);
  });

  it("keep the palettes that were retired out of the stylesheet", () => {
    expect(CSS).not.toMatch(/data-palette|--rail|--mark-|--chart-[1-9]\b/);
  });
});

// -- the type roles ------------------------------------------------------------------

/** The declarations of a type role's utility in index.css. */
function role(name: string): Record<string, string> {
  const body = atRuleBody(CSS, `@utility ${name} {`);
  return Object.fromEntries([...body.matchAll(/([\w-]+):\s*([^;]+);/g)].map(([, k = "", v = ""]) => [k, v.trim()]));
}

describe("the type roles (AGENTS.md, Web)", () => {
  // Depth contract 19, K10: a number set apart in running text stands out by ink and
  // weight alone, so it keeps the body's size and line height and never moves the line.
  it("type-figure is the body's size and line height, in the first ink at 600, tabular", () => {
    const figure = role("type-figure");
    const body = role("type-body");
    expect(figure["font-size"]).toBe(body["font-size"]);
    expect(figure["line-height"]).toBe(body["line-height"]);
    expect(figure["font-weight"]).toBe("600");
    expect(figure["font-variant-numeric"]).toBe("tabular-nums");
    expect(figure["color"]).toBe("var(--text-primary)");
    expect(body["color"]).not.toBe(figure["color"]);
  });
});

// -- reduced motion -------------------------------------------------------------------

/** The body of the at-rule that starts with `head`, braces balanced. */
function atRuleBody(css: string, head: string): string {
  const start = css.indexOf(head);
  if (start < 0) return "";
  const open = css.indexOf("{", start);
  let depth = 0;
  for (let i = open; i < css.length; i++) {
    if (css[i] === "{") depth++;
    if (css[i] === "}" && --depth === 0) return css.slice(open + 1, i);
  }
  return "";
}

describe("with reduce motion set (AGENTS.md, Web, Motion)", () => {
  const reduced = atRuleBody(CSS, "@media (prefers-reduced-motion: reduce)");

  it("nothing else animates or transitions", () => {
    expect(reduced).toMatch(/\*,\s*\*::before,\s*\*::after\s*\{\s*transition:\s*none !important;/);
    expect(reduced).toMatch(/\*:not\(\[data-working-dot\]\),\s*\*::before,\s*\*::after\s*\{\s*animation:\s*none !important;/);
  });

  it("exempts the Working dots alone, not every progress mark (the ring stays still)", () => {
    expect(reduced).not.toMatch(/data-mark="progress"/);
  });

  // the Working dots stay in place and fade in turn.
  it("the progress dots keep an animation that only fades", () => {
    const dots = /\[data-working-dot\]\s*\{([^}]*)\}/.exec(reduced)?.[1] ?? "";
    const name = /animation-name:\s*([\w-]+)/.exec(dots)?.[1];
    expect(name).toBeTruthy();
    // No delay here, so each dot's own delay (the turn) still applies.
    expect(dots).not.toMatch(/animation-delay|animation:/);
    const frames = atRuleBody(CSS, `@keyframes ${name}`);
    expect(frames).toMatch(/opacity/);
    expect(frames).not.toMatch(/transform|translate|scale|rotate|top|left|margin/);
  });
});

// -- the theme and its contrast ------------------------------------------------------

type Tokens = { [token: string]: string };
type Mode = { theme: "light" | "dark" };

/** Every rule in index.css with the custom properties it sets, in source order. */
const BLOCKS = [...CSS.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector = "", body = ""]) => ({
  selector: selector.replace(/\/\*[\s\S]*?\*\//g, "").trim(),
  tokens: Object.fromEntries([...body.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/--([\w-]+):\s*([^;]+);/g)].map(([, n = "", v = ""]) => [n, v.trim()])),
}));

/** The attribute conditions of the selector part that matches `mode`, or null. */
function specificity(selector: string, mode: Mode): number | null {
  let best: number | null = null;
  for (const part of selector.split(",").map((p) => p.trim())) {
    if (!/^(:root)?(\[data-theme="[\w-]+"\])*$/.test(part)) continue;
    const conditions = [...part.matchAll(/\[data-(theme)="([\w-]+)"\]/g)];
    if (!conditions.every(([, name, value]) => mode[name as keyof Mode] === value)) continue;
    const weight = conditions.length || 1;
    best = Math.max(best ?? 0, weight);
  }
  return best;
}

/** The custom properties on <html> in one mode: the cascade, then var() resolved. */
function tokensFor(mode: Mode): Tokens {
  const applied = BLOCKS.map((block, order) => ({ ...block, order, weight: specificity(block.selector, mode) }))
    .filter((block) => block.weight !== null)
    .sort((a, b) => (a.weight! - b.weight!) || a.order - b.order);
  const raw: Tokens = {};
  for (const block of applied) Object.assign(raw, block.tokens);
  const resolve = (value: string, depth = 0): string => {
    const reference = /^var\(--([\w-]+)\)$/.exec(value);
    if (!reference || depth > 8) return value;
    return resolve(raw[reference[1] ?? ""] ?? value, depth + 1);
  };
  return Object.fromEntries(Object.entries(raw).map(([name, value]) => [name, resolve(value)]));
}

const MODES: [string, Mode][] = [
  ["light", { theme: "light" }],
  ["dark", { theme: "dark" }],
];

type Rgb = [number, number, number];

function rgb(hex: string | undefined): Rgb {
  const match = /^#([0-9a-f]{6})$/i.exec(hex ?? "");
  if (!match) throw new Error(`not a six-digit colour: ${hex}`);
  const n = parseInt(match[1] ?? "", 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function luminance([r, g, b]: Rgb): number {
  const channel = (value: number) => {
    const c = value / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

function contrast(a: Rgb, b: Rgb): number {
  const [x, y] = [luminance(a), luminance(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

function blend(top: string | undefined, alpha: number, under: string | undefined): Rgb {
  const [t, u] = [rgb(top), rgb(under)];
  const mix = (a: number, b: number) => Math.round(a * alpha + b * (1 - alpha));
  return [mix(t[0], u[0]), mix(t[1], u[1]), mix(t[2], u[2])];
}

const TEXT = ["text-primary", "text-secondary", "text-tertiary", "text-quaternary"];
const SURFACES = ["surface-ground", "surface-panel", "surface-table-header", "surface-selected"];
// The topic being read in the submission file. The fourth ink is not used directly on it.
const READING = "surface-reading";
const ROWS = ["row-fail-bg", "row-refer-bg"];
const CHIPS = ["pass", "refer", "fail"];
const SERIES = ["chart-series-1", "chart-series-2", "chart-series-3", "chart-series-4", "chart-other"];
// Depth contract T23: the word on each tier's fill, in the first text ink of the light theme.
const TIER_FILLS: [string, number][] = [
  ["tier-preferred", 6.17],
  ["tier-considered", 7.99],
  ["tier-undesirable", 5.21],
  ["tier-na", 10.03],
];
// Plan section 14, point 73: a line's tier is text in the tier's own colour, with no fill.
// The owner kept the four colours knowing they read below 4.5:1 on the light theme's panel.
// On its ground, where the file's header draws the requested lines, they read lower still.
const TIER_TEXT_IN_LIGHT: [string, string, number][] = [
  ["tier-preferred", "surface-panel", 2.83],
  ["tier-considered", "surface-panel", 2.19],
  ["tier-undesirable", "surface-panel", 3.35],
  ["tier-na", "surface-panel", 1.74],
  ["tier-preferred", "surface-ground", 2.62],
  ["tier-considered", "surface-ground", 2.02],
  ["tier-undesirable", "surface-ground", 3.1],
  ["tier-na", "surface-ground", 1.61],
];
const COLOUR_TOKENS = [
  ...SURFACES, READING, "border-strong", "border-subtle", ...TEXT, "text-link",
  "chrome-bar", "chrome-bar-text", "chrome-bar-text-muted", "button-primary-bg", "button-primary-text",
  "surface-field", "border-field", "border-field-hover", "border-field-invalid", "focus-ring",
  "text-disabled", "surface-disabled", "border-disabled", "paper", "highlight",
  "chip-pass-bg", "chip-pass-fg", "chip-refer-bg", "chip-refer-border", "chip-refer-fg", "chip-fail-bg", "chip-fail-fg", ...ROWS, "signal-hot-text",
  ...TIER_FILLS.map(([fill]) => fill), "tier-ink",
  ...SERIES, "chart-seq-1", "chart-seq-2", "chart-seq-3", "chart-seq-4", "chart-seq-5",
  "chart-grid", "chart-axis", "chart-label", "chart-threshold",
]; // prettier-ignore

describe.each(MODES)("the theme in %s", (_, mode) => {
  const theme = tokensFor(mode);
  const ratio = (a: string, b: string) => contrast(rgb(theme[a]), rgb(theme[b]));
  // A chip with a transparent fill sits on the panel.
  const chipBg = (chip: string) => {
    const bg = theme[`chip-${chip}-bg`];
    return bg === "transparent" ? "surface-panel" : `chip-${chip}-bg`;
  };

  it("defines every colour token as a plain colour", () => {
    for (const token of COLOUR_TOKENS) expect(theme[token], token).toMatch(/^#[0-9a-f]{6}$/i);
  });

  it.each(TEXT.flatMap((text) => [...SURFACES, ...ROWS].map((surface) => [text, surface])))(
    "%s reads on %s (4.5:1)",
    (text, surface) => expect(ratio(text, surface)).toBeGreaterThanOrEqual(4.5),
  );

  it.each(["text-primary", "text-secondary", "text-tertiary", "text-link"])(
    "%s reads on the topic being read (4.5:1)",
    (text) => expect(ratio(text, READING)).toBeGreaterThanOrEqual(4.5),
  );

  it("a header is never lighter than the text under it (T1, T2, T3, T4 in order on the panel)", () => {
    const steps = TEXT.map((text) => ratio(text, "surface-panel"));
    for (let i = 1; i < steps.length; i++) expect(steps[i - 1]!, TEXT[i]).toBeGreaterThan(steps[i]!);
  });

  it.each(CHIPS)("the %s chip's word reads on its fill (4.5:1)", (chip) => {
    expect(ratio(`chip-${chip}-fg`, chipBg(chip))).toBeGreaterThanOrEqual(4.5);
  });

  it.each(["surface-panel", ...ROWS])("the out-of-guideline ink reads on %s (4.5:1)", (surface) => {
    expect(ratio("signal-hot-text", surface)).toBeGreaterThanOrEqual(4.5);
  });

  it("a waiting count, mark or notice rule in the refer ink reads on the ground, the panel and its tint (4.5:1)", () => {
    for (const surface of ["surface-ground", "surface-panel", "surface-selected", READING, "row-refer-bg"]) {
      expect(ratio("chip-refer-fg", surface), surface).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("the refer chip's outline stands out on the panel and on the exception tint (3:1)", () => {
    for (const surface of ["surface-panel", ...ROWS]) {
      expect(ratio("chip-refer-border", surface), surface).toBeGreaterThanOrEqual(3);
    }
  });

  it("a lone fail or refer icon reads on the panel, the topic being read and the exception tint (3:1)", () => {
    for (const ink of ["signal-hot-text", "chip-refer-fg"]) {
      for (const surface of ["surface-panel", READING, ...ROWS]) {
        expect(ratio(ink, surface), `${ink} on ${surface}`).toBeGreaterThanOrEqual(3);
      }
    }
  });

  it.each(TIER_FILLS)("the tier's word reads on %s (4.5:1, %s:1)", (fill, expected) => {
    expect(ratio("tier-ink", fill)).toBeGreaterThanOrEqual(4.5);
    expect(ratio("tier-ink", fill)).toBeCloseTo(expected, 1);
  });

  it("the tier's fills and their word are the owner's values (depth contract T22, T23)", () => {
    expect(theme["tier-preferred"]).toBe("#68A68A");
    expect(theme["tier-considered"]).toBe("#E9A04D");
    expect(theme["tier-undesirable"]).toBe("#D37061");
    expect(theme["tier-na"]).toBe("#CFC2B7");
    expect(theme["tier-ink"]).toBe("#0B1A2E");
  });

  // Not a WCAG measure: a judgement that Preferred's green stays apart from the pass chip's
  // fill, so a tier is not read as a signal (plan section 14, point 68).
  it("Preferred's fill stands 2:1 or more from the pass chip's fill, so it is not read as pass", () => {
    expect(ratio("tier-preferred", "chip-pass-bg")).toBeGreaterThanOrEqual(2);
  });

  it("the tier's fills and their word are the same in both themes", () => {
    const light = tokensFor({ theme: "light" });
    for (const token of [...TIER_FILLS.map(([fill]) => fill), "tier-ink"]) expect(theme[token], token).toBe(light[token]);
    expect(theme["tier-ink"]).toBe(light["text-primary"]);
  });

  if (mode.theme === "light") {
    it.each(TIER_TEXT_IN_LIGHT)(
      "the owner's exception to 4.5:1: a line's tier as text in %s on %s reads at %s:1",
      (colour, surface, expected) => expect(ratio(colour, surface)).toBeCloseTo(expected, 1),
    );
  } else {
    it.each(TIER_TEXT_IN_LIGHT)(
      "a line's tier as text in %s reads on %s (4.5:1)",
      (colour, surface) => expect(ratio(colour, surface)).toBeGreaterThanOrEqual(4.5),
    );
  }

  it("there is one signal mode: no data-signals block", () => {
    expect(CSS).not.toMatch(/data-signals/);
  });

  it("the top bar's text reads on it (4.5:1)", () => {
    expect(ratio("chrome-bar-text", "chrome-bar")).toBeGreaterThanOrEqual(4.5);
    expect(ratio("chrome-bar-text-muted", "chrome-bar")).toBeGreaterThanOrEqual(4.5);
  });

  it("the primary button's text reads on it (4.5:1)", () => {
    expect(ratio("button-primary-text", "button-primary-bg")).toBeGreaterThanOrEqual(4.5);
  });

  it("links read on the ground and the panel (4.5:1)", () => {
    expect(ratio("text-link", "surface-ground")).toBeGreaterThanOrEqual(4.5);
    expect(ratio("text-link", "surface-panel")).toBeGreaterThanOrEqual(4.5);
  });

  it("field edges stand out on the field and the panel (3:1)", () => {
    for (const edge of ["border-field", "border-field-hover", "border-field-invalid"]) {
      expect(ratio(edge, "surface-field"), edge).toBeGreaterThanOrEqual(3);
      expect(ratio(edge, "surface-panel"), edge).toBeGreaterThanOrEqual(3);
    }
    expect(ratio("focus-ring", "surface-panel")).toBeGreaterThanOrEqual(3);
    expect(ratio("focus-ring", "surface-ground")).toBeGreaterThanOrEqual(3);
    expect(ratio("focus-ring", READING)).toBeGreaterThanOrEqual(3);
  });

  it("disabled text stays legible but below T4 (2:1 to 3:1)", () => {
    for (const surface of ["surface-panel", "surface-disabled"]) {
      expect(ratio("text-disabled", surface), surface).toBeGreaterThanOrEqual(2);
      expect(ratio("text-disabled", surface), surface).toBeLessThan(3);
      expect(ratio("text-disabled", surface), surface).toBeLessThan(ratio("text-quaternary", surface));
    }
  });

  it.each(SERIES)("the %s chart colour stands out on the panel (3:1)", (series) => {
    expect(ratio(series, "surface-panel")).toBeGreaterThanOrEqual(3);
  });

  it("text over the source highlight still reads (4.5:1)", () => {
    for (const surface of ["surface-panel", "surface-selected"]) {
      const under = blend(theme["highlight"], 0.45, theme[surface]);
      expect(contrast(rgb(theme["text-primary"]), under), surface).toBeGreaterThanOrEqual(4.5);
    }
  });
});

/*
 * The design rules, checked on every build (make check, CI). See AGENTS.md, "Web", and
 * plan section 11, M1b. It fails when a screen uses:
 *   - a colour, shadow or gradient outside the theme in src/index.css;
 *   - one of the four mark colours outside the shared marks (src/components/ui/marks.tsx);
 *   - bold text;
 *   - text or marks below WCAG AA contrast, in the light or the dark theme;
 *   - the disabled shade on anything but a control that cannot be used.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";

const SRC = join(__dirname);
const CSS = readFileSync(join(SRC, "index.css"), "utf8");
const MARKS_FILE = "components/ui/marks.tsx";
const CHART_FILE = "components/ui/chart.tsx";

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
  // One weight: hierarchy is shown by size and shade, never by weight.
  { name: "bold text", pattern: /\bfont-(medium|semibold|bold|extrabold|black)\b|<(b|strong)[\s>]|fontWeight/ },
  {
    name: "a mark colour outside the shared marks",
    pattern: /mark-(ochre|ultramarine|sienna|vermilion)/,
    allowedIn: [MARKS_FILE],
  },
  {
    // The disabled shade is below text contrast (WCAG exempts inactive controls), so it
    // is only ever applied through the disabled state, never to a value.
    name: "the disabled shade outside a disabled state",
    pattern: /(?<![\w-]disabled:|^disabled:|["'`\s]disabled:)\b(text|border|fill|stroke|bg)-disabled\b/,
  },
  {
    name: "a chart colour outside the shared chart",
    pattern: /\bchart-[1-9]\b/,
    allowedIn: [CHART_FILE],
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
    expect(breaches('className="font-semibold"')).toContain("bold text");
    expect(breaches('className="font-medium"')).toContain("bold text");
    expect(breaches("<strong>x</strong>")).toContain("bold text");
    expect(breaches('className="fill-mark-ochre"')).toContain("a mark colour outside the shared marks");
    expect(breaches('className="fill-mark-ochre"', MARKS_FILE)).toEqual([]);
    expect(breaches('className="bg-chart-2"')).toContain("a chart colour outside the shared chart");
    expect(breaches('className="bg-chart-2"', CHART_FILE)).toEqual([]);
    expect(breaches('className="text-disabled"')).toContain("the disabled shade outside a disabled state");
    expect(breaches('className="disabled:text-disabled aria-disabled:text-disabled"')).toEqual([]);
    expect(breaches('className="fill-mark-ochre-wash"')).toContain("a mark colour outside the shared marks");
    // Ordinary utilities pass.
    expect(breaches('className="text-xs text-muted-foreground border-b bg-accent ring-2 font-normal"')).toEqual([]);
  });

  it.each(FILES.map((file) => [file.name, file.text]))("%s follows them", (name, text) => {
    const found = text
      .split("\n")
      .flatMap((line, index) =>
        breaches(line, name).map((rule) => `line ${index + 1}: ${rule}: ${line.trim()}`),
      );
    expect(found).toEqual([]);
  });

  it("keep shadows, gradients and bold out of the stylesheet", () => {
    expect(CSS).not.toMatch(/box-shadow|gradient\(/);
    expect(CSS).not.toMatch(/font-weight:\s*(bold|bolder|[5-9]00)/);
  });
});

// -- the palettes and their contrast --------------------------------------------------

type Palette = { [token: string]: string };

function block(selector: string): Palette {
  const start = CSS.indexOf(selector);
  expect(start, `${selector} in index.css`).toBeGreaterThanOrEqual(0);
  const body = CSS.slice(CSS.indexOf("{", start) + 1, CSS.indexOf("}", start));
  const raw: Palette = {};
  for (const [, name = "", value = ""] of body.matchAll(/--([\w-]+):\s*([^;]+);/g)) raw[name] = value.trim();
  return raw;
}

function resolve(raw: Palette): Palette {
  const out: Palette = {};
  for (const [name, value] of Object.entries(raw)) {
    const reference = /^var\(--([\w-]+)\)$/.exec(value);
    out[name] = reference ? (raw[reference[1] ?? ""] ?? value) : value;
  }
  return out;
}

const DEFAULTS = {
  light: block(':root[data-theme="light"]'),
  dark: block(':root[data-theme="dark"]'),
};
// The other palette (Ciel, index.css) changes some tokens of the light or dark default.
const TRIALS = [...CSS.matchAll(/:root\[data-palette="([\w-]+)"\]\[data-theme="(light|dark)"\]/g)].map(
  ([selector, name = "", mode = "light"]) => ({ name: `${name} ${mode}`, mode: mode as "light" | "dark", selector }),
);
const THEMES: Record<string, Palette> = {
  light: resolve(DEFAULTS.light),
  dark: resolve(DEFAULTS.dark),
  ...Object.fromEntries(
    TRIALS.map(({ name, mode, selector }) => [name, resolve({ ...DEFAULTS[mode], ...block(selector) })]),
  ),
};
const MONOCHROME = new Set(["light", "dark"]);

function rgb(hex: string | undefined): [number, number, number] {
  const match = /^#([0-9a-f]{6})$/i.exec(hex ?? "");
  if (!match) throw new Error(`not a six-digit colour: ${hex}`);
  const n = parseInt(match[1] ?? "", 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function luminance([r, g, b]: [number, number, number]): number {
  const channel = (value: number) => {
    const c = value / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

function contrast(a: [number, number, number], b: [number, number, number]): number {
  const [x, y] = [luminance(a), luminance(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

type Rgb = [number, number, number];

function blend(top: string | undefined, alpha: number, under: string | undefined): Rgb {
  const [t, u] = [rgb(top), rgb(under)];
  const mix = (a: number, b: number) => Math.round(a * alpha + b * (1 - alpha));
  return [mix(t[0], u[0]), mix(t[1], u[1]), mix(t[2], u[2])];
}

const COLOUR_TOKENS = [
  "background", "foreground", "muted-foreground", "faint", "disabled", "card", "muted", "accent", "rail",
  "border", "input", "primary", "primary-foreground", "ring", "paper", "highlight",
  "mark-ochre", "mark-ultramarine", "mark-sienna", "mark-vermilion",
  "mark-ochre-wash", "mark-ultramarine-wash", "mark-sienna-wash", "mark-vermilion-wash",
  "chart-1", "chart-2", "chart-3", "chart-4", "chart-5",
]; // prettier-ignore
const MARKS = ["mark-ochre", "mark-ultramarine", "mark-sienna", "mark-vermilion"];
const WASHES = MARKS.map((mark) => `${mark}-wash`);
const CHARTS = ["chart-1", "chart-2", "chart-3", "chart-4", "chart-5"];
const TEXT = ["foreground", "muted-foreground", "faint"];
const SURFACES = ["background", "card", "muted", "accent", "rail"];

describe.each(Object.entries(THEMES))("the %s theme", (_, theme) => {
  const ratio = (a: string, b: string) => contrast(rgb(theme[a]), rgb(theme[b]));

  it("defines every colour token as a plain colour", () => {
    for (const token of COLOUR_TOKENS) expect(theme[token], token).toMatch(/^#[0-9a-f]{6}$/i);
  });

  it.skipIf(!MONOCHROME.has(_))("is monochrome apart from the marks, the charts and the source highlight", () => {
    const coloured = [...MARKS, ...WASHES, ...CHARTS, "highlight"];
    for (const token of COLOUR_TOKENS.filter((t) => !coloured.includes(t))) {
      const [r, g, b] = rgb(theme[token]);
      // Warm greys are allowed a slight tint.
      expect(Math.max(r, g, b) - Math.min(r, g, b), token).toBeLessThanOrEqual(16);
    }
  });

  it.each(TEXT.flatMap((text) => SURFACES.map((surface) => [text, surface])))(
    "%s text reads on %s (4.5:1)",
    (text, surface) => expect(ratio(text, surface)).toBeGreaterThanOrEqual(4.5),
  );

  it("the dark button's text reads on it (4.5:1)", () => {
    expect(ratio("primary-foreground", "primary")).toBeGreaterThanOrEqual(4.5);
  });

  it.each(MARKS.flatMap((mark) => SURFACES.map((surface) => [mark, surface])))(
    "the %s mark stands out on %s (3:1)",
    (mark, surface) => expect(ratio(mark, surface)).toBeGreaterThanOrEqual(3),
  );

  // Charts are never drawn in the side menu (the rail).
  it.each(CHARTS.flatMap((chart) => SURFACES.filter((s) => s !== "rail").map((surface) => [chart, surface])))(
    "the %s chart colour stands out on %s (3:1)",
    (chart, surface) => expect(ratio(chart, surface)).toBeGreaterThanOrEqual(3),
  );

  it.each(TEXT.flatMap((text) => WASHES.map((wash) => [text, wash])))(
    "%s text reads on the %s behind a notice (4.5:1)",
    (text, wash) => expect(ratio(text, wash)).toBeGreaterThanOrEqual(4.5),
  );

  it.each(MARKS.map((mark) => [mark, `${mark}-wash`]))("the %s mark stands out on its wash (3:1)", (mark, wash) =>
    expect(ratio(mark, wash)).toBeGreaterThanOrEqual(3),
  );

  it("the disabled shade is clearly fainter than faint text, and still visible", () => {
    // Every surface a disabled control sits on: the page, a panel, a hovered row.
    for (const surface of ["background", "card", "muted", "rail"]) {
      expect(ratio("disabled", surface), surface).toBeLessThan(3);
      expect(ratio("disabled", surface), surface).toBeGreaterThanOrEqual(2);
      expect(ratio("faint", surface) / ratio("disabled", surface), surface).toBeGreaterThanOrEqual(2);
    }
  });

  it("box outlines and dividers stay light (no more than 1.45:1)", () => {
    // The owner's calls: panels barely show their edges (2026-11-15), raised so edges
    // and the selected item read (2026-11-17, Step 3b).
    for (const surface of ["background", "card"]) {
      expect(ratio("border", surface), surface).toBeLessThanOrEqual(1.45);
      expect(ratio("accent", surface), surface).toBeLessThanOrEqual(1.45);
    }
  });

  it("field borders stand out (3:1)", () => {
    for (const surface of ["background", "card", "rail"]) {
      expect(ratio("input", surface), surface).toBeGreaterThanOrEqual(3);
    }
  });

  it("text over the source highlight still reads (4.5:1)", () => {
    for (const surface of ["card", "accent"]) {
      const under = blend(theme["highlight"], 0.45, theme[surface]);
      expect(contrast(rgb(theme["foreground"]), under), surface).toBeGreaterThanOrEqual(4.5);
    }
  });
});

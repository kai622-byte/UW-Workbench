/**
 * Find where a quoted piece of evidence sits on a page.
 *
 * A fact names its page and quote, not coordinates. Short quotes ("Closed",
 * "$0") can appear many times on one page, so the other values of the same
 * record (a claim's number, its dates) are used as anchors: the occurrence on
 * the same line as, or nearest to, the anchors is the one meant.
 */

/** A run of text on a rendered page, in the page's own pixel coordinates. */
export interface TextRun {
  text: string;
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

interface Occurrence {
  start: number;
  end: number; // exclusive, in squashed characters
}

const squash = (text: string) => text.replace(/\s+/g, "").toLowerCase();

function occurrences(haystack: string, needle: string): Occurrence[] {
  const found: Occurrence[] = [];
  if (!needle) return found;
  let from = haystack.indexOf(needle);
  while (from !== -1) {
    found.push({ start: from, end: from + needle.length });
    from = haystack.indexOf(needle, from + 1);
  }
  return found;
}

export function locate(runs: TextRun[], quote: string, anchors: string[] = []): Box[] {
  // The page as one string without spacing, remembering which run each character is from.
  let page = "";
  const owner: number[] = [];
  const offset: number[] = []; // position of the character within its run's squashed text
  runs.forEach((run, index) => {
    const text = squash(run.text);
    for (let i = 0; i < text.length; i++) {
      page += text[i];
      owner.push(index);
      offset.push(i);
    }
  });

  let candidates = occurrences(page, squash(quote));
  if (candidates.length === 0) return [];
  // "0.00" is also inside "12,000.00". Where the quote is a whole run of text somewhere,
  // only those places count.
  const whole = candidates.filter(
    (o) =>
      offset[o.start] === 0 &&
      (o.end === page.length || owner[o.end] !== owner[o.end - 1]),
  );
  if (whole.length > 0) candidates = whole;

  const middle = (o: Occurrence) => {
    const run = runs[owner[o.start]!]!;
    return run.top + run.height / 2;
  };
  let chosen = candidates[0]!;
  if (candidates.length > 1) {
    // Anchors that appear exactly once on the page say which line the record is on.
    const lines = anchors
      .map((anchor) => occurrences(page, squash(anchor)))
      .filter((found) => found.length === 1)
      .map((found) => middle(found[0]!));
    if (lines.length > 0) {
      const distance = (o: Occurrence) =>
        Math.min(...lines.map((line) => Math.abs(middle(o) - line)));
      chosen = candidates.reduce((best, o) => (distance(o) < distance(best) ? o : best));
    }
  }

  // One box per run the quote covers, narrowed to the part of the run it covers.
  const boxes: Box[] = [];
  let at = chosen.start;
  while (at < chosen.end) {
    const index = owner[at]!;
    const run = runs[index]!;
    const length = squash(run.text).length;
    const first = offset[at]!;
    let last = first;
    while (at + 1 < chosen.end && owner[at + 1] === index) {
      at++;
      last = offset[at]!;
    }
    boxes.push({
      left: run.left + (run.width * first) / length,
      top: run.top,
      width: (run.width * (last - first + 1)) / length,
      height: run.height,
    });
    at++;
  }
  return boxes;
}

/** "Claims!C7" as sheet name, column index (from 0) and row index (from 0). */
export function parseCell(cell: string): { sheet: string; column: number; row: number } | null {
  const split = cell.lastIndexOf("!");
  const match = /^([A-Za-z]+)(\d+)$/.exec(cell.slice(split + 1));
  if (split < 0 || !match) return null;
  let column = 0;
  for (const letter of match[1]!.toUpperCase()) column = column * 26 + letter.charCodeAt(0) - 64;
  return { sheet: cell.slice(0, split), column: column - 1, row: Number(match[2]) - 1 };
}

export function columnLetter(index: number): string {
  let letters = "";
  for (let n = index + 1; n > 0; n = Math.floor((n - 1) / 26)) {
    letters = String.fromCharCode(65 + ((n - 1) % 26)) + letters;
  }
  return letters;
}

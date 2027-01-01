/**
 * What carries "Next" on the screen, by the words of the thing it points at: the buttons in a
 * frame one after the other. Every label that can be seen has to name its thing, and a thing
 * named "Next step" has to have its label.
 */
export function nexts(): string[] {
  const labels = [...document.querySelectorAll('[aria-hidden="true"]')].filter((e) => seen(e) && e.textContent === "Next");
  const things = [...document.querySelectorAll("[aria-describedby=next-step]")].filter(seen);
  if (labels.length !== things.length) throw new Error(`${labels.length} labels for ${things.length} things`);
  return things.map(named);
}

/** What of it moves, in the same words: the ring and the label only ever together. */
export function moves(): string[] {
  const moving = [...document.querySelectorAll("[data-moving]")].filter(seen);
  const things = moving.filter((e) => !e.matches("[data-next-tag]"));
  if (moving.length !== 2 * things.length) throw new Error(`${moving.length - things.length} labels move with ${things.length} things`);
  return things.map(named);
}

const seen = (element: Element) => !element.closest("[hidden], .invisible");

function named(thing: Element): string {
  const controls = [thing, ...thing.querySelectorAll("*")].filter((e) => e.matches("a, button, input"));
  return controls.map((e) => (e.matches("input") ? "(box)" : words(e))).join(", ") || words(thing);
}

const words = (element: Element) => {
  const copy = element.cloneNode(true) as Element;
  copy.querySelectorAll("[aria-hidden]").forEach((hidden) => hidden.remove());
  return copy.textContent!.trim();
};

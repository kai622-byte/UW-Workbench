/**
 * What carries "Next" on the screen, by the words of the thing it points at: the buttons in a
 * frame one after the other. Every label that can be seen has to name its thing, and a thing
 * named "Next step" has to have its label.
 */
export function nexts(): string[] {
  const seen = (element: Element) => !element.closest("[hidden], .invisible");
  const labels = [...document.querySelectorAll('[aria-hidden="true"]')].filter((e) => seen(e) && e.textContent === "Next");
  const things = [...document.querySelectorAll<HTMLElement>("[aria-describedby=next-step]")].filter(seen);
  if (labels.length !== things.length) throw new Error(`${labels.length} labels for ${things.length} things`);
  return things.map((thing) => {
    const controls = [thing, ...thing.querySelectorAll("*")].filter((e) => e.matches("a, button, input"));
    return controls.map((e) => (e.matches("input") ? "(box)" : words(e))).join(", ");
  });
}

const words = (element: Element) => {
  const copy = element.cloneNode(true) as Element;
  copy.querySelectorAll("[aria-hidden]").forEach((hidden) => hidden.remove());
  return copy.textContent!.trim();
};

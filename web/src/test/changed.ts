/** The rows "What changed" on the screen, as a person reads them: ~~old~~ **new**. */
export function changes(): string[] {
  return [...document.querySelectorAll("[data-changed]")].filter((row) => !row.closest("[hidden]")).map((row) => marked(row).replace(/^What changed/, ""));
}

export function marked(element: Element): string {
  const copy = element.cloneNode(true) as Element;
  copy.querySelectorAll(".sr-only, [aria-hidden]").forEach((hidden) => hidden.remove());
  copy.querySelectorAll("del").forEach((old) => old.replaceWith(`~~${old.textContent}~~`));
  copy.querySelectorAll("ins").forEach((now) => now.replaceWith(`**${now.textContent}**`));
  return copy.textContent!.replace(/\s+/g, " ").trim();
}

/** A late source for a linked value must not pull the page away from the selected row. */
export function scrollToSource(target: HTMLElement, grid?: HTMLElement | null) {
  const pane = target.closest<HTMLElement>("[data-linked-source]");
  if (!pane) return target.scrollIntoView({ block: "center", inline: grid ? "center" : "nearest", behavior: "smooth" });
  const box = target.getBoundingClientRect();
  const view = pane.getBoundingClientRect();
  const across = grid?.getBoundingClientRect() ?? view;
  const left = box.left - across.left + (box.width - across.width) / 2;
  const top = box.top - view.top + (box.height - view.height) / 2;
  if (grid) grid.scrollBy({ left });
  pane.scrollBy({ top, left: grid ? 0 : left });
}

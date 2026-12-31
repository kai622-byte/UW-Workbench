/** The kinds of the marks drawn in a part of the page, in the page's order. */
export const kinds = (within: ParentNode = document) =>
  [...within.querySelectorAll<SVGElement>("svg[data-mark]")].map((mark) => mark.dataset.mark);

/*
 * Property-based exploration of the workbench with Bombadil (github.com/antithesishq/bombadil).
 *
 * Bombadil signs in as whoever it clicks on the sign-in screen, then clicks, types,
 * scrolls, goes back and reloads at random, and checks every property below in every
 * state it reaches. Run it with `make bombadil` against your workspace's stack, or
 * `pnpm test:bombadil` with E2E_BASE_URL set. It changes the data it works on, so run it
 * on a database you can reseed (`make reseed`), never on one someone is reviewing.
 *
 * Inspect a run: pnpm exec bombadil browser inspect bombadil/out/trace.bin
 */
import { always, eventually, now } from "@antithesishq/bombadil";
import { isAction } from "@antithesishq/bombadil/actions";
import { extract } from "@antithesishq/bombadil/browser";
import { defaultActions } from "@antithesishq/bombadil/browser/defaults";

// Bombadil's own properties: no uncaught exception or unhandled rejection, no console
// error, no HTTP 4xx or 5xx response.
export {
  noConsoleErrors,
  noHttpErrorCodes,
  noUncaughtExceptions,
  noUnhandledPromiseRejections,
} from "@antithesishq/bombadil/browser/defaults";

/*
 * Bombadil's explorers, less the few controls whose effect reaches past the data a reseed
 * restores or past this workbench: switching follow-ups off for the whole organisation,
 * issuing or revoking the key an outside product delivers with, deleting an email for
 * good, and sending a suggestion, which emails the owner's inbox on a copy with mail set
 * up. Matched on the words a person reads on the control, or its name for a screen reader
 * where the two differ: the suggestion's button reads "Send", like two others that stay
 * in bounds.
 */
const OUT_OF_BOUNDS = [
  /^Switch off\b/,
  /^Issue a new key\b/,
  /^Revoke the key\b/,
  /^Delete for good\b/,
  /^Send suggestion$/,
];

export const explore = defaultActions.filter((action) => {
  if (!isAction(action, "Click")) return true;
  const { accessibleName, textContent } = action.Click.fingerprint;
  const words = [accessibleName, textContent].filter((text): text is string => text !== null);
  return !words.some((text) => OUT_OF_BOUNDS.some((pattern) => pattern.test(text.trim())));
});

const visibleText = extract((state) => state.document.body?.innerText ?? "");

// A missing value is shown as "unknown", never as a value the screen failed to format.
const leakedValue = visibleText.map((text) => {
  const match = /\b(undefined|NaN|Invalid Date)\b|\[object Object\]/.exec(text);
  return match ? match[0] : null;
});
export const noLeakedJsValues = always(() => leakedValue.current === null);

// No white screen: a page that is blank fills in within five seconds.
const blank = visibleText.map((text) => text.trim().length === 0);
export const noBlankScreen = always(
  now(() => blank.current).implies(eventually(() => !blank.current).within(5, "seconds")),
);

// Work in progress (the `Working` dots) finishes, or at least stops showing, in time.
const working = extract((state) => state.document.querySelector("[data-working-dot]") !== null);
export const workingSettles = always(
  now(() => working.current).implies(eventually(() => !working.current).within(30, "seconds")),
);

// The page fills the screen's width and tables scroll inside their card: the page itself
// never scrolls sideways. Holds from 1024px wide; below that the CUO view's tab row does
// not wrap, so run at 1024 or wider.
const sidewaysOverflow = extract((state) => {
  const root = state.document.documentElement;
  return Math.max(0, root.scrollWidth - root.clientWidth - 1);
});
export const noSidewaysPageScroll = always(() => sidewaysOverflow.current === 0);

/*
 * No resource-leak property: Chrome's DOM and listener counters include detached nodes
 * awaiting collection, so in this single-page app they climb by about 5,000 between
 * collections and fall back to about 1,100. A growth limit over a sliding window reports
 * that sawtooth as a leak.
 */

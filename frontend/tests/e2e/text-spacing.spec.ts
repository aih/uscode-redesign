/**
 * WCAG 2.1 SC 1.4.12 Text Spacing: with line height 1.5, paragraph spacing 2em,
 * letter spacing 0.12em and word spacing 0.16em applied by the reader, no
 * content or function is lost.
 *
 * axe-core checks only that inline `style` attributes do not pin these
 * properties (`avoid-inline-spacing`). This applies the four values the
 * criterion names to every element, as a reader's stylesheet or extension would,
 * and measures two ways content is lost: the page scrolls sideways, or an
 * element that clips its overflow holds more than it shows.
 *
 * `text-overflow: ellipsis` rows are left out: they are one line by design
 * (the section contents list, the chapter rail) and print an ellipsis where
 * they cut, and each one's full text is its link's accessible name.
 */
import { expect, test } from "@playwright/test";

const SPACING = `
  * {
    line-height: 1.5 !important;
    letter-spacing: 0.12em !important;
    word-spacing: 0.16em !important;
  }
  p { margin-bottom: 2em !important; }
`;

const ROUTES = [
  "/app/",
  "/app/design",
  "/app/releases",
  "/app/us/usc/t16/s45f",
  "/app/us/usc/t16/ch1",
  "/app/versions/us/usc/t16/s45f",
  "/app/diff/us/usc/t16/s45f?from=119-99&to=119-102not101",
  "/app/guide/02-reading",
  "/app/classification/118/2",
  "/app/docs",
  "/app/accessibility",
];

/**
 * Clipping that is recorded rather than failed, each with the place the same
 * content is on the page.
 *
 * - The dateline under the wordmark is one line in a fixed-height header and
 *   drops its release label out of sight when the label does not fit
 *   (ADR-0085); the label stays in the accessibility tree. The footer's
 *   currency line and, on a section page, the release band state the same facts
 *   in flow.
 * - The section bar's number, heading and status badge share one row that may
 *   not wrap (ADR-0055). At 320px with this spacing a repealed section's badge
 *   is cut off; the page's heading carries the number, the heading and the
 *   badge in flow.
 */
const KNOWN_CLIPPING = [".dateline", ".sectionbar__id"];

for (const width of [320, 1280]) {
  test.describe(`at ${width}px`, () => {
    test.use({ viewport: { width, height: 800 } });

    for (const route of ROUTES) {
      test(`text spacing loses nothing on ${route}`, async ({ page }) => {
        await page.goto(route);
        await page.addStyleTag({ content: SPACING });
        await page.evaluate(
          () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
        );

        const result = await page.evaluate((known: string[]) => {
          const root = document.documentElement;
          const sideways = root.scrollWidth - root.clientWidth;
          const clipped: string[] = [];
          for (const el of document.querySelectorAll<HTMLElement>("body *")) {
            if (!el.getClientRects().length) continue;
            if (known.some((selector) => el.closest(selector))) continue;
            if (el.closest("details:not([open])") && !el.closest("summary")) continue;
            const style = getComputedStyle(el);
            if (style.textOverflow === "ellipsis") continue;
            if (el.classList.contains("usa-sr-only")) continue;
            const hides = (value: string) => value === "hidden" || value === "clip";
            const lostY = hides(style.overflowY) && el.scrollHeight > el.clientHeight + 2;
            const lostX = hides(style.overflowX) && el.scrollWidth > el.clientWidth + 2;
            if (lostY || lostX) {
              clipped.push(`${el.tagName.toLowerCase()}.${[...el.classList].join(".")}`);
            }
          }
          return { sideways, clipped };
        }, KNOWN_CLIPPING);

        expect(result.sideways, "the page scrolls sideways").toBeLessThanOrEqual(0);
        expect(result.clipped, "elements that clip their content").toEqual([]);
      });
    }
  });
}

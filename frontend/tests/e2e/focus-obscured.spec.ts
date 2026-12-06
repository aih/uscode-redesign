/**
 * WCAG 2.2 SC 2.4.11 Focus Not Obscured (Minimum): a control that receives
 * keyboard focus is not entirely hidden by content the author put on top of it.
 *
 * The content that can hide it here is the sticky chrome — `.topbar`, the
 * section bar, the chapter rail. Walking forward with Tab, the browser brings
 * each control in at the bottom of the viewport, where nothing sticks; walking
 * backward with Shift+Tab it brings each one in at the top, under the chrome.
 * `html { scroll-padding-top }` (site.scss) is what keeps it clear. Before it,
 * § 45f had 42 of 249 stops fully hidden at 1280px and 98 at 700px.
 *
 * axe-core has no rule for this criterion, so the scan in `a11y.spec.ts` cannot
 * see it. This walks the focus order backward from the footer and measures.
 */
import { expect, test, type Page } from "@playwright/test";

const ROUTES = ["/app/us/usc/t16/s45f", "/app/us/usc/t16/ch1"];

const WIDTHS = [
  { width: 375, height: 700 },
  { width: 700, height: 700 },
  { width: 1280, height: 800 },
];

/** Stops walked backward from the footer: past the footer and the notes, well
 * into the statutory text and its cross references. */
const STOPS = 120;

/** The share of the focused element's box covered by a sticky or fixed element
 * that does not contain it, and a name for the element. */
async function coverage(page: Page) {
  return page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    if (!el || el === document.body) return null;
    const r = el.getBoundingClientRect();
    const area = r.width * r.height;
    if (area === 0) return null;
    let covered = 0;
    for (const s of document.querySelectorAll<HTMLElement>("body *")) {
      const position = getComputedStyle(s).position;
      if (position !== "sticky" && position !== "fixed") continue;
      if (s.contains(el) || el.contains(s)) continue;
      const sr = s.getBoundingClientRect();
      if (sr.height === 0 || getComputedStyle(s).visibility === "hidden") continue;
      const x = Math.max(0, Math.min(r.right, sr.right) - Math.max(r.left, sr.left));
      const y = Math.max(0, Math.min(r.bottom, sr.bottom) - Math.max(r.top, sr.top));
      covered = Math.max(covered, x * y);
    }
    const name = `${el.tagName.toLowerCase()} ${(el.getAttribute("href") ?? el.textContent ?? "").trim().slice(0, 60)}`;
    return { name, share: covered / area };
  });
}

for (const size of WIDTHS) {
  test.describe(`at ${size.width}px`, () => {
    test.use({ viewport: size });

    for (const route of ROUTES) {
      test(`Shift+Tab never leaves the focused control under the sticky chrome on ${route}`, async ({
        page,
      }) => {
        await page.goto(route);
        await page.keyboard.press("End");
        await page.locator("footer a").last().focus();

        const hidden: string[] = [];
        for (let i = 0; i < STOPS; i++) {
          await page.keyboard.press("Shift+Tab");
          const c = await coverage(page);
          if (c && c.share >= 0.999) hidden.push(c.name);
        }
        expect(hidden, "focused controls entirely under sticky chrome").toEqual([]);
      });
    }
  });
}

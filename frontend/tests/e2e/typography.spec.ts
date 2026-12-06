/**
 * The statute typography spec, asserted against a rendered page (ADR-0054).
 *
 * Everything here is geometry, persistence or paged media — the three things a
 * unit test on the renderer cannot answer and a stylesheet cannot promise. The
 * markup side (which elements are rungs, that a block quotation is a
 * `<blockquote>`, that a table arrives inside a focusable region) is in
 * `tests/uslm.test.ts`, where it runs without a browser.
 *
 * The depth the ladder has to hold is not written down here twice: it is read
 * out of `docs/verification/ladder.json`, which `scripts/ladder.py` measures
 * from the committed samples.
 *
 * Needs the site running: `make dev-all`.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

import {
  BAND,
  DENSITIES,
  FULL_WIDTH,
  PAGE,
  WIDTHS,
  lineLengths,
  summarise,
  withDensity,
} from "../../scripts/measure-lines.mjs";

/** `playwright.config.ts` resolves `baseURL`; these run in their own contexts,
 *  which do not inherit it. */
const SITE = process.env.SITE ?? "http://localhost:8000";

const LADDER = JSON.parse(
  readFileSync(
    fileURLToPath(new URL("../../../docs/verification/ladder.json", import.meta.url)),
    "utf8",
  ),
);

/** A real section from the CI fixture corpus, with subsections and paragraphs
 *  under them. `/app/design`'s specimen goes five deep and reaches no data, so
 *  it is the one used where depth matters more than reality. */
const SECTION = "/app/us/usc/t16/s45f";
const DESIGN = "/app/design";

/** Every `.prov` on the page, with its nesting depth and the two x-positions
 *  the ladder is a claim about: where the box starts, and where its number
 *  starts. Relative to the reading column, so the copy gutter cancels out. */
async function ladder(page: import("@playwright/test").Page) {
  return page.evaluate(() => {
    const origin = document.querySelector(".section-body")!.getBoundingClientRect().left;
    return [...document.querySelectorAll(".section-body .prov")].map((el) => {
      let depth = 0;
      for (let a = el.parentElement; a; a = a.parentElement) {
        if (a.classList.contains("prov")) depth += 1;
      }
      const num = el.querySelector(":scope > .uslm-num");
      const box = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      // Sub-pixel throughout. The step is 25.2px, so rounding the positions
      // makes consecutive differences alternate between 25 and 26 and the
      // ladder looks uneven when it is exact.
      const at = (value: number) => Math.round((value - origin) * 100) / 100;
      return {
        depth,
        boxLeft: at(box.left),
        textLeft: at(box.left + parseFloat(style.paddingLeft)),
        numLeft: num ? at(num.getBoundingClientRect().left) : null,
        step: Math.round(parseFloat(style.paddingLeft) * 100) / 100,
      };
    });
  });
}

test.describe("the subsection ladder", () => {
  test("indents one step per level, cumulatively", async ({ page }) => {
    await page.goto(DESIGN);
    const rungs = await ladder(page);

    // The design page's specimen goes to depth 4 — (a), (1), (A), (i), (I) —
    // which is what makes it worth asserting against rather than § 45f's two.
    expect(Math.max(...rungs.map((r) => r.depth))).toBeGreaterThanOrEqual(4);

    const step = rungs[0].step;
    expect(step).toBeGreaterThan(0);

    // One offset per depth, and each exactly one step further than the last.
    // This is the assertion the whole feature is: before ADR-0054 every rung
    // reported the same `boxLeft`, and after the source's own `indentN`
    // classes were left composing with it, two siblings at one depth reported
    // two different ones.
    const byDepth = new Map<number, Set<number>>();
    for (const rung of rungs) {
      if (!byDepth.has(rung.depth)) byDepth.set(rung.depth, new Set());
      byDepth.get(rung.depth)!.add(rung.boxLeft);
    }
    for (const [depth, offsets] of byDepth) {
      expect(offsets.size, `depth ${depth} sits at one offset`).toBe(1);
    }

    const depths = [...byDepth.keys()].sort((a, b) => a - b);
    for (const depth of depths.slice(1)) {
      const here = [...byDepth.get(depth)!][0];
      const above = [...byDepth.get(depth - 1)!][0];
      expect(here - above, `depth ${depth} is one step in from ${depth - 1}`).toBeCloseTo(
        step,
        1,
      );
    }
  });

  test("hangs the number at the parent's text edge", async ({ page }) => {
    await page.goto(DESIGN);
    const rungs = await ladder(page);

    // The number is pulled back by exactly the step its own box added, so a
    // rung's number starts where its parent's text starts. `--indent-step` was
    // in `ch` first, and `.uslm-num` is bold: 3ch of Spectral Bold is 3px
    // wider than 3ch of Spectral, and every number overhung by that much.
    for (const rung of rungs) {
      expect(rung.numLeft, `depth ${rung.depth} number hangs to its box edge`).toBeCloseTo(
        rung.boxLeft,
        1,
      );
    }

    const byDepth = new Map<number, { textLeft: number; numLeft: number | null }>();
    for (const rung of rungs) byDepth.set(rung.depth, rung);
    for (const [depth, rung] of byDepth) {
      if (depth === 0) continue;
      expect(
        rung.numLeft,
        `depth ${depth} numbers align with depth ${depth - 1} text`,
      ).toBeCloseTo(byDepth.get(depth - 1)!.textLeft, 1);
    }
  });

  test("still leaves a column to read in at 320 CSS px", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 800 });
    await page.goto(DESIGN);

    const rungs = await ladder(page);
    const deepest = Math.max(...rungs.map((r) => r.textLeft));
    const column = await page.evaluate(
      () => document.querySelector(".section-body")!.getBoundingClientRect().width,
    );

    // The step degrades below 40em rather than the text wrapping under the
    // number. What is left has to be a column and not a gutter: the corpus
    // reaches depth 7 (`ladder.json`), so the budget is checked against that
    // rather than against the specimen's 4.
    const corpusDepth = Number(
      Object.keys(LADDER.sectionsByMaxDepth).sort((a, b) => Number(b) - Number(a))[0],
    );
    expect(corpusDepth).toBeGreaterThanOrEqual(7);

    const step = rungs[0].step;
    const worstCase = column - corpusDepth * step;
    expect(worstCase, `${corpusDepth} steps of ${step}px leaves a readable column`)
      .toBeGreaterThan(150);
    expect(deepest).toBeLessThan(column / 2);
  });

  test("the page does not scroll sideways at 320 CSS px", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 800 });
    await page.goto(SECTION);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
  });
});

test.describe("the five kinds of text", () => {
  test("sets the law in the reading face and the apparatus in the interface face", async ({
    page,
  }) => {
    await page.goto(DESIGN);

    const faces = await page.evaluate(() => {
      const family = (selector: string) => {
        const el = document.querySelector(selector);
        return el ? getComputedStyle(el).fontFamily.split(",")[0].replace(/["']/gu, "") : null;
      };
      return {
        operative: family(".section-body .uslm-content"),
        quoted: family(".section-body blockquote.uslm-quotedContent"),
        note: family(".section-body .uslm-note"),
        credit: family(".section-body .uslm-sourceCredit"),
        table: family(".section-body .uslm-table"),
      };
    });

    expect(faces.operative).toBe("Spectral");
    // Quoted amending text is statutory text and keeps the reading face, even
    // though it almost always sits inside a note that does not.
    expect(faces.quoted).toBe("Spectral");
    expect(faces.note).toBe("Archivo");
    expect(faces.credit).toBe("Archivo");
    expect(faces.table).toBe("Archivo");
  });

  test("never justifies statutory text", async ({ page }) => {
    await page.goto(SECTION);
    const aligns = await page.evaluate(() =>
      [...document.querySelectorAll(".section-body .uslm-content, .section-body .prov")]
        .map((el) => getComputedStyle(el).textAlign)
        .filter((value, i, all) => all.indexOf(value) === i),
    );
    expect(aligns).not.toContain("justify");
  });
});

/**
 * The reading measure, in characters (ADR-0052).
 *
 * `--measure` is a width and the claim it exists to keep is a character count,
 * so the two are related only through the face and the size: a face change, a
 * size change or a density change moves the count without moving the token.
 * `scripts/measure.mjs` has checked this since ADR-0052 and nothing ran it —
 * its numbers were three sessions stale when they were last regenerated — so
 * the check runs here, where CI runs it on every push, over the measuring code
 * that script uses (`scripts/measure-lines.mjs`). What stays in `make measure`
 * is the scroll length beside it, which is a record and gates nothing.
 */
test.describe("the reading measure", () => {
  for (const density of DENSITIES) {
    const label = density ?? "comfortable";
    for (const width of WIDTHS.filter((w) => w >= FULL_WIDTH)) {
      test(`holds ${BAND.low}-${BAND.high} characters a line at ${width}px, ${label}`, async ({
        browser,
      }) => {
        // A fresh context rather than the fixture's page: the density has to be
        // in storage before the first paint, or this measures a reflow.
        const context = await browser.newContext({ viewport: { width, height: 900 } });
        await withDensity(context, density);
        const page = await context.newPage();
        await page.goto(`${SITE}${PAGE}`, { waitUntil: "networkidle" });
        await page.evaluate(() => document.fonts.ready);

        const characters = summarise(await lineLengths(page));
        await context.close();

        expect(characters.lines, "no statutory text was measured").toBeGreaterThan(50);
        expect(
          characters.median,
          `median characters a line at ${width}px in ${label}`,
        ).toBeGreaterThanOrEqual(BAND.low);
        expect(
          characters.median,
          `median characters a line at ${width}px in ${label}`,
        ).toBeLessThanOrEqual(BAND.high);
      });
    }
  }
});

test.describe("reading density", () => {
  /** The control is a row of the navbar's More menu (ADR-0061), so reaching it
   * is one click further than it was. */
  const density = (page: import("@playwright/test").Page) =>
    page.locator(".navdrop__list .density-toggle");
  /** Below 64em there is no More to open: the sheet *is* the menu and these
   * rows are its own (ADR-0064), so the summary is `display: none` there. */
  const openMore = async (page: import("@playwright/test").Page) => {
    const summary = page.locator(".navdrop--more > summary");
    if (await summary.isVisible()) await summary.click();
  };

  test("defaults to comfortable, switches, and is remembered", async ({ page }) => {
    await page.goto(SECTION);
    await openMore(page);

    const read = () =>
      page.evaluate(() => {
        const text = getComputedStyle(document.querySelector(".section-body")!);
        return {
          density: document.documentElement.dataset.density ?? null,
          size: parseFloat(text.fontSize),
          leading: parseFloat(text.lineHeight),
          // The reading column itself, not `.reader-wrap`: a section page has
          // a rail, so its wrapper is `--measure-wide` and the prose is the
          // grid track inside it. That track is what has to narrow.
          measure: Math.round(
            document.querySelector(".section-body")!.getBoundingClientRect().width,
          ),
          height: Math.round(document.querySelector(".section-body")!.scrollHeight),
        };
      });

    const comfortable = await read();
    expect(comfortable.density).toBeNull();

    await density(page).click();
    const compact = await read();

    expect(compact.density).toBe("compact");
    expect(compact.size).toBeLessThan(comfortable.size);
    expect(compact.leading).toBeLessThan(comfortable.leading);
    // The column narrows with the text — `--measure` is a multiple of
    // `--reading-size` — which is what keeps the character count the same.
    expect(compact.measure).toBeLessThan(comfortable.measure);
    expect(compact.height).toBeLessThan(comfortable.height);

    await page.reload();
    expect((await read()).density).toBe("compact");

    await openMore(page);
    await density(page).click();
    expect((await read()).density).toBe("comfortable");
  });

  test("arrives before first paint rather than reflowing the column", async ({ page }) => {
    await page.goto(SECTION);
    await openMore(page);
    await density(page).click();

    // The attribute has to be on <html> by the time the first stylesheet-driven
    // layout happens. Read it before the page has finished loading: the
    // bootstrap is a blocking script in <head>, so it has run and the islands
    // have not.
    await page.goto(SECTION, { waitUntil: "commit" });
    // "commit" is the response's headers. Until the first bytes of the body are
    // parsed the document has no root element, and `document.documentElement`
    // is null. <body> being attached means <head> has been parsed, the
    // bootstrap with it.
    await page.locator("body").waitFor({ state: "attached" });
    const atCommit = await page.evaluate(() => document.documentElement.dataset.density);
    expect(atCommit).toBe("compact");
  });

  test("does not move the theme toggle when it changes", async ({ page }) => {
    await page.goto(SECTION);
    await openMore(page);
    const before = await page.locator(".navdrop__list .theme-toggle").boundingBox();
    await density(page).click();
    const after = await page.locator(".navdrop__list .theme-toggle").boundingBox();

    // The label names the destination, so it alternates between two words of
    // different length. Without a reserved width the row below it jumps.
    expect(Math.round(after!.y)).toBe(Math.round(before!.y));
    expect(Math.round(after!.x)).toBe(Math.round(before!.x));
  });

  test("costs the sticky stack nothing, open or closed", async ({ page }) => {
    // Adding a control to the chrome is a change to `--sticky-h` if it wraps
    // the row, and that token is what `scroll-margin-top` spends (CLAUDE.md
    // says so by name). The control is in a menu now (ADR-0061), so what has to
    // be free is the menu: closed it is not rendered, and open it is an
    // absolutely positioned panel over the page.
    //
    // 640 is the tightest of these — the first width at which the nav sticks —
    // and it is in this list because 700 alone passed here with 1px of slack
    // and failed in CI, where the scrollbar is 15px of the viewport.
    for (const width of [640, 700, 1024, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(SECTION);
      const header = page.locator(".usa-header");
      const closed = (await header.boundingBox())!.height;
      if (width < 1024) await page.locator(".navmenu__summary").click();
      await openMore(page);
      await expect(density(page)).toBeVisible();
      const open = (await header.boundingBox())!.height;
      expect(open, `the open menu costs no header height at ${width}px`).toBe(closed);
    }
  });

  test("leaves room on the chrome's row", async ({ page }) => {
    // The check above only sees a row that has already wrapped, and a row that
    // fits by a pixel passes it on one machine and fails on the next. This
    // measures the slack: what a flex line breaks on is the sum of its items'
    // hypothetical sizes, so that sum is what has to stay under the width.
    //
    // Only the band between the two breakpoints, which is the band that both
    // wraps and sticks. From 64em up the row is `flex-wrap: nowrap` on a line
    // of its own, so there is nothing here to measure.
    for (const width of [640, 700, 900, 1000]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(SECTION);
      const slack = await page.evaluate(() => {
        const row = document.querySelector(".navtools") as HTMLElement;
        const kids = [...row.children].filter(
          (c) => c.getBoundingClientRect().width > 0,
        ) as HTMLElement[];
        const gap = parseFloat(getComputedStyle(row).columnGap) || 0;
        const basis = kids.reduce((sum, c) => {
          const declared = parseFloat(getComputedStyle(c).flexBasis);
          const box = c.getBoundingClientRect().width;
          // `auto`/`content` parse to NaN, and an item that grew is wider than
          // the basis it asked for — the smaller of the two is what it asked
          // for either way.
          return sum + (Number.isNaN(declared) ? box : Math.min(declared, box));
        }, 0);
        return row.getBoundingClientRect().width - basis - gap * (kids.length - 1);
      });
      expect(slack, `the row has room to spare at ${width}px`).toBeGreaterThan(24);
    }
  });
});

test.describe("printing", () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ media: "print" });
  });

  test("drops the chrome and keeps the document", async ({ page }) => {
    await page.goto(SECTION);

    for (const gone of [".usa-header", ".usa-footer", ".copycol", ".rail", ".rpswitch"]) {
      const count = await page.locator(gone).count();
      if (count === 0) continue;
      await expect(page.locator(gone).first(), `${gone} is not printed`).toBeHidden();
    }

    await expect(page.locator(".section-body")).toBeVisible();
    // The release facts stay. They are a statement about the text on the page,
    // not a control, and a printout that does not carry them is statutory text
    // of unknown vintage.
    await expect(page.locator(".releasebar")).toBeVisible();
  });

  test("carries the citation and the release point in a running header", async ({ page }) => {
    await page.goto(`${SECTION}?release=119-102not101`);

    const head = page.locator(".printhead");
    await expect(head).toBeVisible();
    await expect(head).toContainText("16 U.S.C. § 45f");
    await expect(head).toContainText("119-102not101");

    // In the page's top margin rather than over the first line of it: `@page`
    // reserves the band and this hangs up into it, which is what makes it
    // repeat on every sheet without covering anything.
    const top = await head.evaluate((el) => getComputedStyle(el).top);
    expect(parseFloat(top)).toBeLessThan(0);
    expect(await head.evaluate((el) => getComputedStyle(el).position)).toBe("fixed");
  });

  test("prints the URL of every cross reference", async ({ page }) => {
    await page.goto(`${SECTION}?release=119-102not101`);

    const printed = await page.evaluate(() => {
      const link = document.querySelector(".section-body a[data-cite]");
      if (!link) return null;
      return {
        url: link.getAttribute("data-print-url"),
        after: getComputedStyle(link, "::after").content,
      };
    });

    expect(printed, "the fixture section carries a cross reference").not.toBeNull();
    // The citation URL, not the reader's own `/app` path, and carrying the
    // release so the printed reference resolves to the vintage it came from.
    expect(printed!.url).toMatch(/^\/us\/usc\//u);
    expect(printed!.url).toContain("release=119-102not101");
    expect(printed!.after).toContain(printed!.url);
  });

  test("opens the notes and the source credit", async ({ page }) => {
    await page.goto(SECTION);

    // Chromium implements `::details-content`, which is the hook the print
    // block uses. A browser without it prints whatever state the reader left,
    // recorded as ADR-0054's cost.
    const notes = page.locator(".uslm-notes").first();
    if ((await notes.count()) === 0) test.skip();
    const height = await notes.evaluate((el) => el.getBoundingClientRect().height);
    const summary = await notes
      .locator("summary")
      .evaluate((el) => el.getBoundingClientRect().height);
    expect(height, "the notes are taller than their own summary row").toBeGreaterThan(
      summary * 2,
    );
  });
});

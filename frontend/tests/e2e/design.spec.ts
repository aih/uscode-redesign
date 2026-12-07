/**
 * The design system page agrees with the committed contrast artifact (ADR-0053).
 *
 * `/app/design` computes its contrast ratios in the browser, from the tokens
 * the page has actually resolved, so the table is right in whichever theme is
 * on. `scripts/contrast.py` computes the same pairs from `site.scss` and writes
 * `docs/verification/contrast.json`. Two implementations of one formula, and
 * this is what stops them drifting: every pair, in both themes, compared digit
 * for digit against the artifact.
 *
 * Either one alone would be weaker. The artifact cannot see a colour the page
 * paints from something other than the token (ADR-0042's `.usa-nav__link`); the
 * page alone is a second unchecked source of numbers.
 *
 * Needs the site running: `make dev-all`.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

const ARTIFACT = JSON.parse(
  readFileSync(
    fileURLToPath(new URL("../../../docs/verification/contrast.json", import.meta.url)),
    "utf8",
  ),
);

const PAGE = "/app/design";

interface Row {
  fg: string;
  bg: string;
  ratio: string | null;
  text: string;
}

/** Every row of the page's pair table, as the page computed it. */
async function rows(page: Page): Promise<Row[]> {
  return page.$$eval("[data-pair-fg]", (found) =>
    found.map((row) => {
      const cell = row.querySelector("[data-pair-result]") as HTMLElement;
      return {
        fg: (row as HTMLElement).dataset.pairFg ?? "",
        bg: (row as HTMLElement).dataset.pairBg ?? "",
        ratio: cell.dataset.ratio ?? null,
        text: cell.textContent ?? "",
      };
    }),
  );
}

for (const theme of ["light", "dark"] as const) {
  test(`the contrast table matches contrast.json in ${theme}`, async ({ page }) => {
    // Before any document script, so the pre-paint bootstrap in `Base.astro`
    // stamps the attribute and the table is computed once, already themed.
    await page.addInitScript((value) => {
      try {
        localStorage.setItem("usc-theme", value);
      } catch {
        /* a browser refusing storage is not this test's subject */
      }
    }, theme);
    await page.goto(PAGE, { waitUntil: "load" });
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);

    const measured = await rows(page);
    expect(
      measured.length,
      "the page renders a row per declared pair",
    ).toBe(ARTIFACT.pairs.length);

    for (const [index, pair] of ARTIFACT.pairs.entries()) {
      const row = measured[index];
      expect(`${row.fg} on ${row.bg}`).toBe(`${pair.foreground} on ${pair.background}`);

      const expected = pair[theme];
      if (expected.skipped) {
        expect(row.text).toContain("not an opaque colour");
        continue;
      }
      expect(
        Number(row.ratio),
        `${pair.usage} [${theme}]: the page computed ${row.ratio}:1 from the rendered tokens, ` +
          `docs/verification/contrast.json has ${expected.ratio}:1 from site.scss. One of them ` +
          `is measuring something the other is not — re-run \`uv run python scripts/contrast.py\` ` +
          `and, if it still disagrees, a rule is painting a colour the token does not name.`,
      ).toBeCloseTo(expected.ratio, 2);

      // The verdict, not just the number: a pair whose requirement changed in
      // color-pairs.json without the ratio moving would otherwise pass here.
      if (expected.passes === null) expect(row.text).not.toMatch(/pass|FAIL/);
      else expect(row.text).toContain(expected.passes ? "pass" : "FAIL");
    }
  });
}

test("every declared colour token has a swatch showing its resolved value", async ({ page }) => {
  await page.goto(PAGE);

  const swatches = await page.$$eval("[data-swatch-value]", (found) =>
    found.map((el) => ({
      token: (el as HTMLElement).dataset.swatchValue ?? "",
      value: el.textContent ?? "",
    })),
  );

  const declared = new Set(
    ARTIFACT.pairs.flatMap((pair: { foreground: string; background: string }) => [
      pair.foreground,
      pair.background,
    ]),
  );
  expect(new Set(swatches.map((s) => s.token))).toEqual(declared);
  for (const swatch of swatches) {
    expect(swatch.value, `${swatch.token} resolved to nothing`).not.toBe("unset");
  }
});

test("the page reaches no data, so it renders the same on any corpus", async ({ page }) => {
  // Every other reader route's appearance depends on what is loaded. This one
  // is a fixed target for `make shots` and the axe matrix, and it is only fixed
  // for as long as nothing on it calls the API.
  const calls: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith("/api/") || path.startsWith("/app/preview")) calls.push(path);
  });

  await page.goto(PAGE);
  await expect(page.locator(".section-body")).toBeVisible();
  expect(calls, "/app/design asked the API for something").toEqual([]);
});

test.describe("the version timeline's two views (ADR-0075)", () => {
  // The fixture corpus's two release points produce only `initial` and `text`
  // transitions, so this page is the only place CI can see a notes-only or
  // metadata-only entry — and the only place the filtering is checkable.
  test("the default view hides the notes-only and metadata-only entries", async ({ page }) => {
    await page.goto(PAGE);
    const text = page.locator('.timeline[data-view="text"]');
    // `.first()`: the date-window answer specimen (ADR-0084) renders a second
    // all-view timeline further down the page.
    const all = page.locator('.timeline[data-view="all"]').first();

    await expect(text.locator("li")).toHaveCount(5);
    await expect(text.locator('li[data-change-kind="notes"]')).toBeHidden();
    await expect(text.locator('li[data-change-kind="structure"]').first()).toBeHidden();
    await expect(text.locator('li[data-change-kind="text"]').first()).toBeVisible();

    await expect(all.locator('li[data-change-kind="notes"]')).toBeVisible();
    await expect(all.locator('li[data-change-kind="structure"]').first()).toBeVisible();
  });

  test("a shown entry's run covers the entries the default view hides", async ({ page }) => {
    await page.goto(PAGE);
    const text = page.locator('.timeline[data-view="text"]');
    const all = page.locator('.timeline[data-view="all"]');

    // The oldest entry carries 119-95 and 119-96 of its own and stands through
    // the metadata-only entry at 119-97.
    await expect(
      text.locator("li").first().locator(".timeline__releases:visible"),
    ).toContainText("119-97");
    await expect(
      all.locator("li").first().locator(".timeline__releases:visible"),
    ).not.toContainText("119-97");
  });

  test("an attributed amendment carries its law chips", async ({ page }) => {
    await page.goto(PAGE);
    // Scoped to the entry, not to the list: a hidden entry's chips are still in
    // the DOM, and the notes-only specimen carries one.
    const chips = page.locator(
      '.timeline[data-view="text"] li[data-change-kind="text"] .timeline__law',
    );
    await expect(chips).toHaveCount(2);
    await expect(chips.first()).toContainText("Pub. L. 119–14");
    await expect(chips.last()).toContainText("new");
    await expect(chips.first()).toHaveAttribute("href", /\/app\/classification\?q=/u);
  });

  test("a chip's citation and its action word are two words", async ({ page }) => {
    // ADR-0053's `Neighbors` defect: alone inside an element, the text node
    // between two expressions does not survive the Astro compiler, and the
    // accessible name came out `Pub. L. 119–21new`. `toContainText("new")`
    // passes either way, so this reads the whole string.
    await page.goto(PAGE);
    const chip = page
      .locator('.timeline[data-view="text"] .timeline__law:has(.timeline__law-action)')
      .first();
    expect((await chip.innerText()).replace(/\s+/gu, " ").trim()).toBe("Pub. L. 119–21 new");
  });

  test("the chip list says what it is a list of", async ({ page }) => {
    await page.goto(PAGE);
    // ADR-0074 attributes notes-only transitions too, so a chip on one has to
    // say it is not an amendment.
    await expect(
      page.locator('.timeline[data-view="text"] .timeline__laws-label').first(),
    ).toHaveText("Amended by");
    await expect(
      page
        .locator('.timeline[data-view="all"] li[data-change-kind="notes"] .timeline__laws-label')
        .first(),
    ).toContainText("recorded for this change");
  });

  test("an unattributed amendment says no statute is recorded", async ({ page }) => {
    await page.goto(PAGE);
    await expect(
      page.locator('.timeline[data-view="text"] li').last().locator(".timeline__kind").first(),
    ).toContainText("No classifying statute recorded");
  });

  test("a concurrent entry says so, and offers no redline", async ({ page }) => {
    await page.goto(PAGE);
    const entry = page
      .locator('.timeline[data-view="all"]')
      .first()
      .locator('li[data-change-kind="notes"]');
    await expect(entry).toContainText("Another stored version of this section is mapped inside");
    await expect(entry).toContainText("do not run forwards");
    await expect(entry.locator(".timeline__diff")).toHaveCount(0);
    // Every other entry after the first still has one.
    await expect(
      page.locator('.timeline[data-view="all"]').first().locator(".timeline__diff"),
    ).toHaveCount(3);
  });

  test("the view switch is the sort bar with no direction to reverse", async ({ page }) => {
    await page.goto(PAGE);
    const bar = page.locator("#design-viewbar-label").locator("..");
    await expect(bar.locator(".sortbar__option--on")).toHaveText("Amendments (2)");
    // No arrow and no direction words: there is nothing to flip.
    await expect(bar.locator(".sortbar__arrow")).toHaveCount(0);
    await expect(bar.locator(".sortbar__direction")).toHaveCount(0);
    // The option in force is inert; the other is a link.
    await expect(bar.locator("a.sortbar__option--on")).toHaveCount(0);
    await expect(bar.locator("a.sortbar__option")).toHaveCount(1);
  });
});

test("a title enacted as positive law carries an asterisk and the list a legend", async ({
  page,
}) => {
  await page.goto(PAGE);
  const list = page.locator('section[aria-labelledby="spec-titles-heading"]');
  await expect(list.locator("[data-positive-law-legend]")).toHaveText(
    "* Titles marked with an asterisk: This title has been enacted as positive law. However, any Appendix to this title has not been enacted as part of the title.",
  );
  await expect(list.locator("[data-positive-law-legend] > [aria-hidden]")).toHaveText("*");
  const marked = list.locator("li[data-positive-law] a");
  await expect(marked).toHaveCount(1);
  await expect(marked).toHaveAccessibleName(/^Title 0 \(enacted as positive law\) Specimen Provisions/);
  await expect(marked.locator(".toc__pl")).toHaveText("*");
  await expect(marked.locator(".toc__pl")).toHaveAttribute("aria-hidden", "true");
  const appendix = list.locator("li:not([data-positive-law]) a");
  await expect(appendix.locator(".toc__num")).toHaveText("Title 0a");
});

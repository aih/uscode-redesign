/**
 * Which release point a page's links carry (ADR-0109).
 *
 * A page whose address names neither a release point nor a date links to
 * addresses that name neither; a page asked for at a release point or a date
 * carries the release point that answered on every link. The shared budget for
 * pinned pages (ADR-0104) counts an address by its `?release=`, so this is what
 * keeps moving between sections outside it.
 *
 * Needs the site running: `make dev-all`.
 */
import { expect, test } from "@playwright/test";

const SECTION = "/app/us/usc/t16/s45f";
const CHAPTER = "/app/us/usc/t16/ch1/schVI";
/** Every link the reader's own pages build to a provision. */
const READER_LINKS = 'a[href^="/app/us/usc/"]';

test.describe("a page that follows the newest release point", () => {
  test("has no link that names a release point", async ({ page }) => {
    await page.goto(SECTION);
    await expect(page.locator(".sectionbar a.sectionbar__step").first()).toBeVisible();
    await expect(page.locator(".usa-breadcrumb__link").first()).toBeVisible();
    await expect(page.locator(".rail__link").first()).toBeAttached();
    await expect(page.locator("article.section-body a[data-cite]").first()).toBeVisible();

    await expect(page.locator('a[href*="release="]')).toHaveCount(0);
    await expect(page.locator('[data-preview*="release="]')).toHaveCount(0);
  });

  test("moves to the next section at an address without one", async ({ page }) => {
    await page.goto(SECTION);
    await page.locator('.neighbors a[rel="next"]').click();
    await expect(page).toHaveURL(/\/app\/us\/usc\/t16\/s45g$/u);
    // And the page reached this way still links onward without one.
    await expect(page.locator('a[href*="release="]')).toHaveCount(0);
  });

  test("lists a chapter's sections at addresses without one", async ({ page }) => {
    await page.goto(CHAPTER);
    await expect(page.locator(`.toc ${READER_LINKS}`).first()).toBeVisible();
    await expect(page.locator('a[href*="release="]')).toHaveCount(0);
  });

  test("prints a cross reference with the release point of the text", async ({ page }) => {
    await page.goto(SECTION);
    const printed = await page
      .locator("article.section-body a[data-cite]")
      .first()
      .getAttribute("data-print-url");
    expect(printed).toContain("release=119-102not101");
  });

  test("a hover card asked for without a release point links without one", async ({ request }) => {
    const card = await request.get("/app/preview/us/usc/t16/s45f");
    expect(card.status()).toBe(200);
    const html = await card.text();
    expect(html).toContain('href="/app/us/usc/t16/s45f"');
    expect(html).not.toContain("release=");
  });
});

test.describe("a page at a named release point", () => {
  test("carries it on the breadcrumb, the steps, the rail and the text", async ({ page }) => {
    await page.goto(`${SECTION}?release=119-99`);
    const pinned = /release=119-99$/u;

    await expect(page.locator(".usa-breadcrumb__link").first()).toHaveAttribute("href", pinned);
    await expect(page.locator(".sectionbar a.sectionbar__step").first()).toHaveAttribute(
      "href",
      pinned,
    );
    await expect(page.locator(".sectionbar__up")).toHaveAttribute("href", pinned);
    await expect(page.locator(".rail__link").first()).toHaveAttribute("href", pinned);
    await expect(page.locator('.neighbors a[rel="next"]')).toHaveAttribute("href", pinned);
    await expect(page.locator("article.section-body a[data-cite]").first()).toHaveAttribute(
      "href",
      pinned,
    );
    await expect(
      page.locator("article.section-body a[data-cite]").first(),
    ).toHaveAttribute("data-preview", pinned);
  });

  test("a chapter at a release point lists its sections there", async ({ page }) => {
    await page.goto(`${CHAPTER}?release=119-99`);
    await expect(page.locator(`.toc ${READER_LINKS}`).first()).toHaveAttribute(
      "href",
      /release=119-99$/u,
    );
  });

  test("a hover card asked for at a release point links to the section there", async ({
    request,
  }) => {
    const card = await request.get("/app/preview/us/usc/t16/s45f?release=119-99");
    expect(await card.text()).toContain('href="/app/us/usc/t16/s45f?release=119-99"');
  });
});

test("a page asked for by date carries the release point the date resolved to", async ({
  page,
}) => {
  await page.goto(`${SECTION}?date=2026-07-12`);
  await expect(page.locator('.neighbors a[rel="next"]')).toHaveAttribute(
    "href",
    /release=119-102not101$/u,
  );
  await expect(page.locator(".usa-breadcrumb__link").first()).toHaveAttribute(
    "href",
    /release=119-102not101$/u,
  );
});

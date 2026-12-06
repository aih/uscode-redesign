/**
 * Footnotes on a section page (ADR-0111).
 *
 * What a browser has to answer: that a footnote is a raised number and its note
 * takes no room in the sentence, that the number opens the note for a pointer
 * and for a keyboard and `Escape` closes it, where the note is drawn at a wide
 * and at a narrow window, and that the list after the text leads back.
 *
 * Three sections of the fixture corpus: 16 U.S.C. 45a has one footnote; 21b has
 * one that four markers name; 410hhhh has one in its own heading.
 *
 * Needs the site running: `make dev-all`.
 */
import { expect, test, type Page } from "@playwright/test";

const SECTION = "/app/us/usc/t16/s45a";
const MARKER = ".section-body .fnref button";
const NOTE = ".section-body .fn";
const WORDS = "So in original. Probably should be “Fork”.";

async function box(page: Page, selector: string) {
  const found = await page.locator(selector).first().boundingBox();
  expect(found, `${selector} has no box`).not.toBeNull();
  return found!;
}

test.describe("a footnote in the text", () => {
  test("is a raised number, and its note takes no room in the sentence", async ({ page }) => {
    await page.goto(SECTION);
    const marker = page.locator(MARKER);

    await expect(marker).toHaveCount(1);
    await expect(marker).toHaveText("1");
    await expect(marker).toHaveAttribute("aria-label", "Footnote 1");
    await expect(marker).toHaveAttribute("title", WORDS);
    await expect(page.locator(NOTE)).toBeHidden();

    // The sentence reads on from the marker: the words after the note in the
    // source are on the marker's line or the next, not a note's length away.
    const sentence = page.locator(".section-body .uslm-p", { hasText: "South Fort" }).first();
    // The note is still where the source has it, which is what the text
    // stream reads (ADR-0101); what is drawn is the sentence without it.
    await expect(sentence).toContainText("South Fort 11 So in original");
    const visible = await sentence.evaluate((el) => (el as HTMLElement).innerText);
    expect(visible).toMatch(/South Fort\s*1\s+Kaweah River/u);
    expect(visible).not.toContain("So in original");
  });

  test("opens under its marker on a click, and Escape closes it", async ({ page }) => {
    await page.goto(SECTION);
    const marker = page.locator(MARKER);
    await marker.scrollIntoViewIfNeeded();
    const height = await page.evaluate(() => document.documentElement.scrollHeight);

    await marker.click();
    const note = page.locator(NOTE);
    await expect(note).toBeVisible();
    await expect(note).toHaveText(`1 ${WORDS}`);

    const from = await box(page, MARKER);
    const card = await box(page, NOTE);
    expect(card.y, "the card starts under the marker").toBeGreaterThanOrEqual(from.y + from.height);
    expect(card.y - (from.y + from.height), "and close to it").toBeLessThan(16);
    expect(card.x).toBeGreaterThanOrEqual(0);
    expect(card.x + card.width).toBeLessThanOrEqual(1280);
    // In the top layer: opening it moves nothing on the page.
    expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBe(height);

    await page.keyboard.press("Escape");
    await expect(note).toBeHidden();
    await expect(marker).toBeFocused();
  });

  test("opens and closes from the keyboard", async ({ page }) => {
    await page.goto(SECTION);
    const marker = page.locator(MARKER);

    await marker.focus();
    await page.keyboard.press("Enter");
    await expect(page.locator(NOTE)).toBeVisible();
    await expect(marker).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.locator(NOTE)).toBeHidden();
  });

  test("closes on a press anywhere else", async ({ page }) => {
    await page.goto(SECTION);
    await page.locator(MARKER).click();
    await expect(page.locator(NOTE)).toBeVisible();

    await page.locator(".doc-title").click();
    await expect(page.locator(NOTE)).toBeHidden();
  });

  test("opens above its marker where there is no room below", async ({ page }) => {
    await page.goto(SECTION);
    const marker = page.locator(MARKER);
    // A window that ends just under the marker's line, and a press without
    // the scroll into view a pointer's click starts with.
    const line = await box(page, MARKER);
    await page.setViewportSize({ width: 1280, height: Math.ceil(line.y + line.height) + 6 });
    await marker.evaluate((el: HTMLElement) => el.click());

    await expect(page.locator(NOTE)).toBeVisible();
    const from = await box(page, MARKER);
    const card = await box(page, NOTE);
    expect(card.y + card.height).toBeLessThanOrEqual(from.y);
  });
});

test.describe("at a phone's width", () => {
  test.use({ viewport: { width: 375, height: 812 } });

  test("the note is a sheet at the foot of the window", async ({ page }) => {
    await page.goto(SECTION);
    const marker = page.locator(MARKER);
    await marker.scrollIntoViewIfNeeded();
    await marker.click();
    await expect(page.locator(NOTE)).toBeVisible();

    const sheet = await box(page, NOTE);
    expect(sheet.x).toBe(0);
    expect(sheet.width).toBe(375);
    expect(Math.round(sheet.y + sheet.height)).toBe(812);
    // The page does not scroll sideways for it (WCAG 1.4.10).
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
  });

  test("the list after the text starts closed, and its button opens it", async ({ page }) => {
    await page.goto(SECTION);
    const list = page.locator(".uslm-footnotes");
    await expect(list.locator(".fnlist__item")).toBeHidden();
    await list.locator("summary").click();
    await expect(list.locator(".fnlist__item")).toBeVisible();
  });
});

test.describe("the list after the text", () => {
  test("has each note, between the text and the source credit, and leads back", async ({ page }) => {
    await page.goto(SECTION);
    const list = page.locator("#section-footnotes");

    await expect(list.locator("summary")).toHaveText("Footnotes");
    await expect(list.locator(".fnlist__item")).toHaveCount(1);
    await expect(list.locator(".fnlist__item")).toContainText(`1 ${WORDS}`);
    const order = await page.evaluate(() => {
      const top = (selector: string) =>
        document.querySelector(selector)!.getBoundingClientRect().top;
      return [top(".section-body .fnref"), top("#section-footnotes"), top("#section-source")];
    });
    expect([...order].sort((a, b) => a - b)).toEqual(order);

    await list.locator(".fnlist__back").click();
    await expect(page).toHaveURL(/#footnote-1-ref$/u);
    await expect(page.locator(MARKER)).toBeInViewport();
  });

  test("is in the section's contents", async ({ page }) => {
    await page.goto(SECTION);
    await page.locator(".contents__link", { hasText: "Footnotes" }).click();
    await expect(page).toHaveURL(/#section-footnotes$/u);
    await expect(page.locator("#section-footnotes > summary")).toBeInViewport();
  });

  test("links back to every marker of a note that several name", async ({ page }) => {
    await page.goto("/app/us/usc/t16/s21b");

    await expect(page.locator(MARKER)).toHaveCount(4);
    await expect(page.locator(NOTE)).toHaveCount(1);
    await expect(page.locator(".fnlist__back")).toHaveText(["a", "b", "c", "d"]);

    // The fourth marker opens the one note, under itself.
    await page.locator(MARKER).nth(3).click();
    await expect(page.locator(NOTE)).toBeVisible();
    const from = (await page.locator(MARKER).nth(3).boundingBox())!;
    const card = await box(page, NOTE);
    expect(card.y).toBeGreaterThanOrEqual(from.y + from.height);
    expect(card.y - (from.y + from.height)).toBeLessThan(16);
  });
});

test.describe("a footnote in a section's heading", () => {
  const HEADING = "Establishment of Jimmy Carter National Historic Site";

  test("is a marker on the page's heading, and its words are in none of the chrome", async ({ page }) => {
    await page.goto("/app/us/usc/t16/s410hhhh");

    const title = page.locator("h1.doc-title");
    await expect(title).toContainText(HEADING);
    await expect(title).not.toContainText("So in original");
    await expect(page.locator(".sectionbar")).not.toContainText("So in original");
    await expect(page.locator(".rail [aria-current]")).not.toContainText("So in original");
    expect(await page.title()).toMatch(new RegExp(`^§ 410hhhh ${HEADING} · `, "u"));

    const marker = title.locator(".fnref a");
    await expect(marker).toHaveAttribute("aria-label", "Footnote 1");
    await marker.click();
    await expect(page).toHaveURL(/#section-footnotes$/u);
    await expect(page.locator("#section-footnotes .fnlist__item").first()).toBeInViewport();

    // And back, to the marker on the heading.
    await page.locator("#footnote-1 .fnlist__back").click();
    await expect(marker).toBeInViewport();
  });
});

test.describe("the copy control", () => {
  test.use({ permissions: ["clipboard-read", "clipboard-write"] });

  test("copies the provision's words without the marker or the note", async ({ page }) => {
    await page.goto(SECTION);
    await page.getByRole("button", { name: "Whole section" }).click();
    await expect(page.locator("[data-copy-status]")).not.toBeEmpty();

    const copied = await page.evaluate(() => navigator.clipboard.readText());
    expect(copied).toContain("South Fort Kaweah River");
    expect(copied).not.toContain("So in original");
  });
});

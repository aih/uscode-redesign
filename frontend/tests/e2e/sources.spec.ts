/**
 * The Sources view on a section page (ADR-0103).
 *
 * What a browser has to answer: that a page load fetches neither a layer nor
 * the view's code, that the view marks the text without adding or dropping a
 * character and gives the page back as the server sent it, what the reader is
 * told while the layer loads and when it does not arrive, and that the card,
 * the legend and the keyboard do what the guide says.
 *
 * The section is 16 U.S.C. 1241, which the fixture corpus holds and the set
 * in `provenance/store` has a layer for (`make ci-layers`). Its sources are
 * the 1968 Act that enacted it, the 1978 and 1983 Acts that amended it, and
 * the Code's editors.
 *
 * The control under the heading marks the text; the list of sources after the
 * text is a disclosure of its own that starts closed (ADR-0126).
 *
 * Needs the site running: `make dev-all`.
 */
import { expect, test, type Page } from "@playwright/test";

const SECTION = "/app/us/usc/t16/s1241";
const LAYERS = "**/api/v1/layers/**";
const ARTICLE = "article.section-body";
const MARKS = `${ARTICLE} mark.lyr`;
/** The live regions of the control and of the list. */
const STATUS = ".lyrctl__status";
const LIST_STATUS = ".lyrlist__status";

/** The article's text and markup, for comparing before and after. */
async function article(page: Page): Promise<{ text: string; html: string }> {
  return page.locator(ARTICLE).first().evaluate((el) => ({ text: el.textContent ?? "", html: el.innerHTML }));
}

/** The address of the view's code, as the page holds it in its template. */
async function heldScript(page: Page): Promise<string> {
  return page.evaluate(() => {
    const template = document.querySelector<HTMLTemplateElement>("template[data-layer-code]");
    return template?.content.querySelector("script")?.getAttribute("src") ?? "";
  });
}

/** Wait for the islands that write into the article: the copy column's buttons. */
async function settled(page: Page): Promise<void> {
  await page.locator(".copybtn").first().waitFor({ state: "attached", timeout: 5000 });
}

async function openView(page: Page): Promise<void> {
  await page.locator(".lyrctl__summary").click();
  await expect(page.locator(MARKS).first()).toBeAttached();
}

async function openList(page: Page): Promise<void> {
  await page.locator(".lyrlist__summary").click();
  await expect(page.locator(".srcs__item").first()).toBeVisible();
}

test.describe("a page load", () => {
  test("asks for no layer and none of the view's code", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (request) => asked.push(new URL(request.url()).pathname));

    await page.goto(SECTION, { waitUntil: "networkidle" });

    await expect(page.locator(".lyrctl")).toBeVisible();
    await expect(page.locator(".lyrctl")).not.toHaveAttribute("open", "");
    const script = await heldScript(page);
    expect(script, "the page holds the view's script tag in a template").toMatch(/^\/app\/_astro\/.+\.js$/u);
    expect(asked.filter((path) => path.startsWith("/api/v1/layers"))).toEqual([]);
    expect(asked).not.toContain(script);
    // Held once, and nowhere in the document a browser would run it from.
    expect(await page.locator(`script[src="${script}"]`).count()).toBe(0);
    expect(await page.evaluate(() => "uscLayers" in window)).toBe(false);
    expect(await page.locator("mark.lyr").count()).toBe(0);
  });

  test("of a section with no layer carries no control and no code", async ({ page }) => {
    // 16 U.S.C. 1 is repealed, and the sets hold the sections in force.
    await page.goto("/app/us/usc/t16/s1");
    await expect(page.locator(".doc-title")).toBeVisible();
    await expect(page.locator(".lyrctl")).toHaveCount(0);
    await expect(page.locator(".lyrlist")).toHaveCount(0);
    await expect(page.locator("template[data-layer-code]")).toHaveCount(0);
  });

  test("at a release point that is not the newest carries no control", async ({ page }) => {
    await page.goto(`${SECTION}?release=119-99`);
    await expect(page.locator(".doc-title")).toBeVisible();
    await expect(page.locator(".lyrctl")).toHaveCount(0);
  });
});

test.describe("opening the control", () => {
  test("fetches the layer and the code, says it is loading, and marks the text", async ({ page }) => {
    // Held back, so the loading state is on screen long enough to be read.
    let release: () => void = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    await page.route(LAYERS, async (route) => {
      await held;
      await route.continue();
    });
    const asked: string[] = [];
    page.on("request", (request) => asked.push(new URL(request.url()).pathname));

    await page.goto(SECTION);
    await settled(page);
    const before = await article(page);
    const script = await heldScript(page);

    await page.locator(".lyrctl__summary").click();
    const status = page.locator(STATUS);
    await expect(status).toHaveText("Loading sources…");
    await expect(status).toBeVisible();
    await expect(page.locator(".lyrctl")).toHaveAttribute("aria-busy", "true");
    expect(await page.locator("mark.lyr").count()).toBe(0);

    release();
    await expect(page.locator(MARKS).first()).toBeAttached();
    await expect(status).toHaveText("Sources shown: 4 sources of 16 U.S.C. 1241.");
    await expect(page.locator(".lyrctl")).not.toHaveAttribute("aria-busy", "true");
    expect(asked.filter((path) => path.startsWith("/api/v1/layers"))).toHaveLength(1);
    expect(asked.filter((path) => path === script)).toHaveLength(1);

    const after = await article(page);
    expect(after.text, "the marks add and drop no character").toBe(before.text);
    expect(after.html).not.toBe(before.html);
    await expect(page).toHaveURL(/[?&]view=sources$/u);
  });

  test("and closing it gives the article back as the server sent it", async ({ page }) => {
    await page.goto(SECTION);
    await settled(page);
    const before = await article(page);

    await openView(page);
    await page.locator(".lyrctl__summary").click();

    await expect(page.locator(MARKS)).toHaveCount(0);
    expect((await article(page)).html).toBe(before.html);
    await expect(page).toHaveURL(new RegExp(`${SECTION}$`, "u"));

    // A second opening asks for nothing again.
    const asked: string[] = [];
    page.on("request", (request) => asked.push(new URL(request.url()).pathname));
    await openView(page);
    expect(asked).toEqual([]);
  });

  test("costs the sticky stack nothing", async ({ page }) => {
    await page.goto(SECTION);
    const stack = () => page.locator(".topbar").evaluate((el) => el.getBoundingClientRect().height);
    const closed = await stack();
    await openView(page);
    expect(await stack()).toBe(closed);
  });

  test("?view=sources on the address opens it on arrival", async ({ page }) => {
    await page.goto(`${SECTION}?view=sources`);
    await expect(page.locator(".lyrctl")).toHaveAttribute("open", "");
    await expect(page.locator(MARKS).first()).toBeAttached();
  });

  test("the key o opens and closes it", async ({ page }) => {
    await page.goto(SECTION);
    await settled(page);
    await page.locator("body").press("o");
    await expect(page.locator(".lyrctl")).toHaveAttribute("open", "");
    await expect(page.locator(MARKS).first()).toBeAttached();
    await page.locator("body").press("o");
    await expect(page.locator(".lyrctl")).not.toHaveAttribute("open", "");
    await expect(page.locator(MARKS)).toHaveCount(0);
  });
});

test.describe("a layer that does not arrive", () => {
  test("is said, with a control that tries again", async ({ page }) => {
    let fail = true;
    await page.route(LAYERS, (route) => (fail ? route.fulfill({ status: 500, body: "{}" }) : route.continue()));

    await page.goto(SECTION);
    await settled(page);
    const before = await article(page);
    await page.locator(".lyrctl__summary").click();

    const status = page.locator(STATUS);
    await expect(status).toHaveText("Sources could not be loaded.");
    await expect(status).toBeVisible();
    const retry = page.locator(".lyrctl__retry");
    await expect(retry).toBeVisible();
    expect((await article(page)).html).toBe(before.html);

    fail = false;
    await retry.click();
    await expect(page.locator(MARKS).first()).toBeAttached();
    await expect(retry).toBeHidden();
  });

  test("because the site answered 429 is said by name", async ({ page }) => {
    await page.route(LAYERS, (route) => route.fulfill({ status: 429, body: "{}" }));
    await page.goto(SECTION);
    await page.locator(".lyrctl__summary").click();
    await expect(page.locator(STATUS)).toContainText("Too many requests");
    await expect(page.locator(".lyrctl__retry")).toBeVisible();
  });

  test("built over another text marks nothing and says so", async ({ page }) => {
    await page.route(LAYERS, async (route) => {
      const answer = await route.fetch();
      const layer = await answer.json();
      layer.spans[layer.spans.length - 1].t += " and more";
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(layer) });
    });
    await page.goto(SECTION);
    await settled(page);
    const before = await article(page);

    await page.locator(".lyrctl__summary").click();

    await expect(page.locator(".lyrctl .srcs__none")).toHaveText("Sources are not available for this version of the text.");
    await page.locator(".lyrlist__summary").click();
    await expect(page.locator(".lyrlist .srcs__none")).toHaveText("Sources are not available for this version of the text.");
    await expect(page.locator("mark.lyr")).toHaveCount(0);
    expect((await article(page)).html).toBe(before.html);
  });
});

test.describe("the list of sources", () => {
  test("is after the text, closed, and opens without marking the text", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (request) => asked.push(new URL(request.url()).pathname));
    await page.goto(`${SECTION}?view=sources`);
    await expect(page.locator(MARKS).first()).toBeAttached();

    const list = page.locator(".lyrlist");
    await expect(list).not.toHaveAttribute("open", "");
    await expect(page.locator(".srcs__item").first()).toBeHidden();
    const order = await page.evaluate(() => {
      const text = document.querySelector("article.section-body")!;
      const after = document.querySelector(".lyrlist")!;
      return text.compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING;
    });
    expect(order, "the list follows the article").toBeTruthy();

    // Closing the marks leaves the list as it was, and opening the list asks
    // for nothing again and marks nothing.
    await page.locator(".lyrctl__summary").click();
    await expect(page.locator(MARKS)).toHaveCount(0);
    await openList(page);
    await expect(page.locator(".srcs__item")).toHaveCount(4);
    await expect(page.locator(MARKS)).toHaveCount(0);
    expect(asked.filter((path) => path.startsWith("/api/v1/layers"))).toHaveLength(1);
  });

  test("opened first fetches the sources, and a step to a passage marks the text", async ({ page }) => {
    await page.goto(SECTION);
    await settled(page);
    await openList(page);
    await expect(page.locator(".lyrctl")).not.toHaveAttribute("open", "");
    await expect(page.locator(MARKS)).toHaveCount(0);

    await page.locator(".srcs__item[data-source='pl-95-625'] .srcs__go").last().click();
    await expect(page.locator(".lyrctl")).toHaveAttribute("open", "");
    await expect(page.locator(".lyrcard")).toContainText("1 of 4");
    await expect(page.locator(`${MARKS}.lyr--at`).first()).toBeInViewport();
    await expect(page).toHaveURL(/[?&]view=sources$/u);
  });

  test("links from the control's panel, and the link opens it", async ({ page }) => {
    await page.goto(`${SECTION}?view=sources`);
    await expect(page.locator(MARKS).first()).toBeAttached();
    await page.locator(".srcs__listlink").click();
    await expect(page.locator(".lyrlist")).toHaveAttribute("open", "");
    await expect(page.locator(".srcs__item").first()).toBeInViewport();
  });
});

test.describe("the legend", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(SECTION);
    await settled(page);
    await openView(page);
    await openList(page);
  });

  test("lists the Act that enacted the section, the Acts that amended it, and the editors", async ({ page }) => {
    const items = page.locator(".srcs__item");
    await expect(items).toHaveCount(4);
    await expect(items.nth(0)).toContainText("Pub. L. 90–543");
    await expect(items.nth(0)).toContainText("National Trails System Act");
    await expect(items.nth(0)).toContainText("82 Stat. 919");
    await expect(items.nth(0)).toContainText("Its words are not marked.");
    await expect(items.nth(1)).toContainText("Pub. L. 95–625");
    await expect(items.nth(2)).toContainText("Pub. L. 98–11");
    await expect(items.nth(3)).toContainText("Code editors");
    await expect(items.nth(1).locator(".srcs__sample")).toHaveText("1978");
    await expect(items.nth(1).locator(".srcs__meta")).toHaveText(
      "National Parks and Recreation Act of 1978 · Nov. 10, 1978 · 92 Stat. 3467",
    );
    await expect(items.nth(1).locator("a.srcs__act")).toHaveAttribute(
      "href",
      "https://statutes.linkedlegislation.org/us/pl/95/625",
    );
  });

  test("marks each amending Act's words in its own class, and the base Act's when asked", async ({ page }) => {
    await expect(page.locator(`${MARKS}.lyr--t1`).first()).toHaveText("the preservation of,");
    expect(await page.locator(`${MARKS}.lyr--t2`).count()).toBeGreaterThan(0);
    expect(await page.locator(`${MARKS}.lyr--ed`).count()).toBeGreaterThan(0);
    await expect(page.locator(`${MARKS}.lyr--base`)).toHaveCount(0);

    await page.locator(".srcs__option", { hasText: "Pub. L. 90–543" }).locator("input").check();
    expect(await page.locator(`${MARKS}.lyr--base`).count()).toBeGreaterThan(0);
    await expect(page.locator(".srcs__item").nth(0)).not.toContainText("Its words are not marked.");
  });

  test("marks one source alone when its name is pressed, and every source when pressed again", async ({ page }) => {
    const all = await page.locator(MARKS).count();
    const name = page.locator(".srcs__item[data-source='pl-98-11'] .srcs__name");

    await name.click();
    await expect(name).toHaveAttribute("aria-pressed", "true");
    const sources = await page.locator(MARKS).evaluateAll((marks) => [
      ...new Set(marks.map((mark) => (mark as HTMLElement).dataset.s)),
    ]);
    expect(sources).toEqual(["pl-98-11"]);
    await expect(page.locator(LIST_STATUS)).toHaveText("Marking Pub. L. 98–11 alone: 4 passages.");

    await name.click();
    await expect(name).toHaveAttribute("aria-pressed", "false");
    await expect(page.locator(MARKS)).toHaveCount(all);
  });

  test("prints a key before each passage as generated content, and keeps the choice", async ({ page }) => {
    const before = await article(page);
    await page.locator(".srcs__option", { hasText: "key" }).locator("input").check();

    await expect(page.locator(ARTICLE).first()).toHaveClass(/lyr-keys/u);
    const first = page.locator(`${MARKS}.lyr--t1`).first();
    await expect(first).toHaveAttribute("data-key", "1978");
    expect(await first.evaluate((el) => getComputedStyle(el, "::before").content)).toBe('"1978"');
    expect((await article(page)).text, "a key is not in the text").toBe(before.text);

    await page.reload();
    await settled(page);
    await expect(page.locator(MARKS).first()).toBeAttached();
    await expect(page.locator(ARTICLE).first()).toHaveClass(/lyr-keys/u);
  });

  test("steps to a source's next passage, opens its card and moves focus into it", async ({ page }) => {
    const item = page.locator(".srcs__item[data-source='pl-95-625']");
    await item.locator(".srcs__go").last().click();

    const card = page.locator(".lyrcard");
    await expect(card).toBeVisible();
    await expect(card).toBeFocused();
    await expect(card).toContainText("Pub. L. 95–625");
    await expect(card).toContainText("1 of 4");
    // The Act's name at the top of the card is the link to the Act, and the
    // card has no other link to it and no sentence on the passage's kind.
    await expect(card.locator(".lyrcard__label a")).toHaveText("Pub. L. 95–625");
    await expect(card.locator(".lyrcard__label a")).toHaveAttribute(
      "href",
      "https://statutes.linkedlegislation.org/us/pl/95/625",
    );
    await expect(card.locator(".lyrcard__key")).toHaveText("1978");
    await expect(card.locator('a[href^="https://statutes.linkedlegislation.org"]')).toHaveCount(1);
    await expect(card.locator(".lyrcard__kind")).toHaveCount(0);
    await expect(page.locator(`${MARKS}.lyr--at`).first()).toBeInViewport();

    await card.locator(".lyrcard__go").last().click();
    await expect(card).toContainText("2 of 4");

    await page.keyboard.press("Escape");
    await expect(card).toBeHidden();
    await expect(item.locator(".srcs__go").last()).toBeFocused();
  });

  test("leaves the section's number and heading, which the page's h1 prints, out of the passages", async ({ page }) => {
    // The article holds both, not displayed, and both are the editors' words.
    const own = page.locator(`${ARTICLE} > .uslm-section > .uslm-num, ${ARTICLE} > .uslm-section > .uslm-heading`);
    await expect(own).toHaveCount(2);
    for (const element of await own.all()) await expect(element).toBeHidden();
    await expect(own.locator("mark.lyr")).toHaveCount(0);
    for (const mark of await page.locator(MARKS).all()) await expect(mark).toBeVisible();

    const item = page.locator(".srcs__item[data-source='ed']");
    await expect(item.locator(".srcs__count")).toHaveText("5 passages");
    await item.locator(".srcs__go").last().click();

    const card = page.locator(".lyrcard");
    await expect(card).toBeVisible();
    await expect(card).toContainText("1 of 5");
    const at = page.locator(`${MARKS}.lyr--at`).first();
    await expect(at).toHaveText("Considerations for determining establishment of trails");
    await expect(at).toBeInViewport();
    // The card is under its passage, and not at the corner of the page.
    const gap = await page.evaluate(() => {
      const mark = document.querySelector("article.section-body mark.lyr--at")!.getBoundingClientRect();
      const box = document.querySelector(".lyrcard")!.getBoundingClientRect();
      return { down: box.top - mark.bottom, across: box.left - mark.left };
    });
    expect(gap.down).toBeGreaterThanOrEqual(0);
    expect(gap.down).toBeLessThan(24);
    expect(Math.abs(gap.across)).toBeLessThan(24);

    // Going back from the first passage is the last one, not the heading.
    await card.locator(".lyrcard__go").first().click();
    await expect(card).toContainText("5 of 5");
    await expect(page.locator(`${MARKS}.lyr--at`).first()).toBeInViewport();
  });

  test("with keys printed, puts a key on a mark the page displays", async ({ page }) => {
    await page.locator(".srcs__option", { hasText: "key" }).locator("input").check();
    await page.locator(".srcs__option", { hasText: "Pub. L. 90–543" }).locator("input").check();
    const keyed = page.locator(`${MARKS}[data-key]`);
    expect(await keyed.count()).toBeGreaterThan(0);
    for (const mark of await keyed.all()) await expect(mark).toBeVisible();
  });

  test("puts a table of each provision's sources in the list", async ({ page }) => {
    const table = page.locator(".lyrlist #sources-by-provision");
    await expect(table).toBeAttached();
    await page.locator(".srcs-table__summary").click();
    await expect(table).toHaveAttribute("open", "");
    // The section's own number and heading, then subsections (a), (b) and (c).
    await expect(table.locator("tbody tr")).toHaveCount(4);
    await expect(table.locator("tbody tr").first()).toContainText("Code editors");
    await expect(table.locator("tbody tr").nth(3)).toContainText("Pub. L. 98–11");
  });
});

test.describe("the card over a passage", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(SECTION);
    await settled(page);
    await openView(page);
  });

  test("opens on hover, names the Act and quotes the note it rests on", async ({ page }) => {
    const passage = page.locator(`${MARKS}.lyr--t1`).first();
    await passage.hover();

    const card = page.locator(".lyrcard");
    await expect(card).toBeVisible();
    await expect(card).toHaveAttribute("role", "dialog");
    await expect(card).toContainText("Pub. L. 95–625");
    await expect(card).toContainText("National Parks and Recreation Act of 1978");
    await expect(card.locator(".lyrcard__quote")).toContainText("inserted “the preservation of,”");
    await expect(card.locator(".lyrcard__refhead a")).toHaveAttribute("href", "#section-notes");
  });

  test("can be moved into, and leaves when the pointer leaves both", async ({ page }) => {
    await page.locator(`${MARKS}.lyr--t1`).first().hover();
    const card = page.locator(".lyrcard");
    await expect(card).toBeVisible();

    await card.hover();
    await page.waitForTimeout(500);
    await expect(card).toBeVisible();

    await page.locator(".doc-title").hover();
    await expect(card).toBeHidden();
  });

  test("is dismissed with Escape and stays away while the pointer rests there", async ({ page }) => {
    const passage = page.locator(`${MARKS}.lyr--t1`).first();
    await passage.hover();
    const card = page.locator(".lyrcard");
    await expect(card).toBeVisible();

    await page.keyboard.press("Escape");
    await expect(card).toBeHidden();
    await page.waitForTimeout(500);
    await expect(card).toBeHidden();
  });

  test("is pinned by a click and closed by its own control", async ({ page }) => {
    await page.locator(`${MARKS}.lyr--t2`).last().click();
    const card = page.locator(".lyrcard");
    await expect(card).toBeVisible();
    await expect(card).toContainText("Pub. L. 98–11");

    await page.locator(".doc-title").hover();
    await page.waitForTimeout(500);
    await expect(card).toBeVisible();

    await card.locator(".lyrcard__close").click();
    await expect(card).toBeHidden();
  });

  test("says of the editors' words what they stand in place of", async ({ page }) => {
    await page.locator(`${MARKS}.lyr--ed`, { hasText: "chapter" }).first().click();
    const card = page.locator(".lyrcard");
    await expect(card).toContainText("Code editors");
    await expect(card.locator(".lyrcard__orig")).toContainText("Act");
  });
});

test.describe("at a phone's width", () => {
  test.use({ viewport: { width: 375, height: 812 } });

  test("the card is a sheet at the foot of the window and the page does not scroll sideways", async ({ page }) => {
    await page.goto(`${SECTION}?view=sources`);
    await expect(page.locator(MARKS).first()).toBeAttached();

    await page.locator(`${MARKS}.lyr--t1`).first().click();
    const card = page.locator(".lyrcard");
    await expect(card).toBeVisible();
    const box = await card.evaluate((el) => {
      const rect = el.getBoundingClientRect();
      return { position: getComputedStyle(el).position, left: rect.left, right: rect.right, bottom: rect.bottom };
    });
    expect(box.position).toBe("fixed");
    expect(box.left).toBe(0);
    expect(Math.round(box.right)).toBe(375);
    expect(Math.round(box.bottom)).toBe(812);

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
  });
});

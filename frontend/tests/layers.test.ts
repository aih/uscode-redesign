/**
 * The overlay over a rendered section, without a browser (ADR-0103).
 *
 * The section is 20 U.S.C. 1681 as the site's API answered it, rendered by the
 * reader's own `render()`, and the layer is the golden one
 * (`tests/fixtures/layers/`). The HTML is parsed, the marks are applied and
 * removed, and at each stage the text is the layer's text.
 */

import { readFileSync, readdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { DOMParser, XMLSerializer } from "@xmldom/xmldom";
import { describe, expect, it } from "vitest";

import { APPARATUS_CLASS, applyMarks, matches, pageText, type MarkRange } from "../src/layers/engine";
import type { Layer } from "../src/layers/format";
import { sha256Hex } from "../src/layers/sha256";
import {
  DEFAULT_OPTIONS,
  SLOTS,
  byProvision,
  card,
  dateLabel,
  excerpt,
  markRanges,
  model,
  provisionLabel,
  sampleClass,
  stepRun,
} from "../src/layers/sources";
import { APPARATUS_CLASSES, parseFragment, render, textStream } from "../src/lib/uslm";

const HERE = dirname(fileURLToPath(import.meta.url));
const FIXTURES = resolve(HERE, "../../tests/fixtures/layers");

const golden = JSON.parse(readFileSync(join(FIXTURES, "t20-s1681.layer.json"), "utf-8")) as Layer;

/** The section answer a fixture layer was built from, out of the cache of
 *  site answers kept beside it. */
function sectionXml(path = "t20/s1681"): string {
  const cache = join(FIXTURES, "cache");
  for (const dir of readdirSync(cache)) {
    for (const name of readdirSync(join(cache, dir))) {
      const entry = JSON.parse(readFileSync(join(cache, dir, name), "utf-8"));
      if (String(entry.url).endsWith(`/api/v1/us/usc/${path}`)) {
        const body = typeof entry.body === "string" ? JSON.parse(entry.body) : entry.body;
        return body.xml as string;
      }
    }
  }
  throw new Error(`the section answer for ${path} is not in the fixture cache`);
}

const fragment = parseFragment(sectionXml());
const html = render(fragment, { target: null, release: "119-121", labels: {}, anchors: true });

function page() {
  const document = new DOMParser().parseFromString(`<article>${html}</article>`, "text/html");
  return document.documentElement!;
}

const serialize = (node: unknown) => new XMLSerializer().serializeToString(node as never);

/** One range per span, each carrying its position in the layer. */
function everySpan(layer: Layer): MarkRange[] {
  const ranges: MarkRange[] = [];
  let at = 0;
  layer.spans.forEach((span, index) => {
    ranges.push({ start: at, end: at + span.t.length, attributes: { "data-i": String(index) } });
    at += span.t.length;
  });
  return ranges;
}

describe("SHA-256", () => {
  it("is the standard digest of the text as UTF-8", () => {
    expect(sha256Hex("")).toBe("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    expect(sha256Hex("abc")).toBe("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    expect(sha256Hex("§ 1681.—“Sex”")).toBe("feb89541ba63bd20da00c18884c1a791d8569c7678b9cc12dc6bd6e555f20887");
    // 55, 56 and 64 bytes: the lengths at which the padding takes another block.
    expect(sha256Hex("a".repeat(55))).toBe("9f4390f8d30c2dd92ec9f095b65e2b9ae9b0a925a5258e241c9f1e910f734318");
    expect(sha256Hex("a".repeat(56))).toBe("b35439a4ac6f0948b6d6f9e3c6af0f5f590ce20f1bde7090ef7970686ec6738a");
    expect(sha256Hex("a".repeat(64))).toBe("ffe054fe7ae0cb6dc65c3af9b61d5209f439851db43d0ba5997337df154668eb");
  });
});

describe("the page's text", () => {
  it("is the text stream, and the text the golden layer was built over", () => {
    const text = pageText(page());
    expect(text.text).toBe(textStream(fragment).text);
    expect(text.text).toBe(golden.spans.map((span) => span.t).join(""));
    expect(text.text.length).toBe(golden.text_length);
    expect(sha256Hex(text.text)).toBe(golden.text_sha256);
    expect(matches(text, golden)).toBe(true);
    expect(text.starts[0]).toBe(0);
    text.nodes.forEach((node, index) => {
      expect(text.text.startsWith(node.data, text.starts[index])).toBe(true);
    });
  });

  it("leaves out what render() puts in an apparatus disclosure", () => {
    for (const name of APPARATUS_CLASSES) expect(html).toContain(`class="${APPARATUS_CLASS} ${name}`);
    expect(html).toContain("Amendments");
    expect(pageText(page()).text).not.toContain("Amendments");
  });

  it("holds a footnote's marker and note where the source has them, and not the list after the text", () => {
    // ADR-0111: the marker is a button, the note a popover beside it, and the
    // notes are listed again in a third disclosure.
    const ns = 'xmlns="http://xml.house.gov/schemas/uslm/1.0"';
    const noted = parseFragment(
      `<section ${ns} identifier="/us/usc/t0/s1"><num>§ 1.</num><content>South Fort ` +
        `<ref class="footnoteRef" idref="fn1">1</ref>` +
        `<note type="footnote" id="fn1"><num>1</num> So in original.</note>` +
        ` Kaweah River.</content><sourceCredit>(Pub. L. 1–1.)</sourceCredit></section>`,
    );
    const rendered = render(noted, { target: null, release: null, labels: {}, anchors: true });
    const root = new DOMParser().parseFromString(`<article>${rendered}</article>`, "text/html")
      .documentElement!;
    const text = pageText(root);
    expect(rendered).toContain(`class="${APPARATUS_CLASS} uslm-footnotes"`);
    expect(text.text).toBe("§ 1.South Fort 11 So in original. Kaweah River.");
    expect(text.text).toBe(textStream(noted).text);

    const start = text.text.indexOf("11 So");
    const applied = applyMarks(text, [
      { start, end: start + "11 So in original.".length, attributes: { class: "lyr" } },
    ]);
    expect(serialize(root)).toContain('<mark class="lyr">1</mark></button>');
    expect(pageText(root).text).toBe(text.text);
    applied.remove();
    expect(pageText(root).nodes).toEqual(text.nodes);
  });

  it("does not match a layer for another text", () => {
    const text = pageText(page());
    expect(matches(text, { ...golden, text_length: golden.text_length + 1 })).toBe(false);
    expect(matches(text, { ...golden, text_sha256: "0".repeat(64) })).toBe(false);
    const other = page();
    const first = pageText(other).nodes[0];
    first.data = first.data.replace("1681", "1682");
    expect(matches(pageText(other), golden)).toBe(false);
  });

  it("does not match a layer whose spans are not the text, end to end", () => {
    const text = pageText(page());
    const spans = golden.spans.map((span) => ({ ...span }));
    const last = spans.length - 1;
    spans[last].t += " and more";
    expect(matches(text, { ...golden, spans })).toBe(false);
    // Two spans that trade a character keep the length and are refused too.
    const traded = golden.spans.map((span) => ({ ...span }));
    const moved = traded[0].t.slice(-1);
    traded[0].t = traded[0].t.slice(0, -1);
    traded[1].t = `${traded[1].t}${moved}`;
    expect(matches(text, { ...golden, spans: traded })).toBe(false);
    expect(matches(text, { ...golden, spans: spans.slice(0, last) })).toBe(false);
  });

  it("leaves out an element the overlay put there", () => {
    const root = page();
    const document = root.ownerDocument!;
    const added = document.createElement("span");
    added.setAttribute("data-layer-ui", "");
    added.appendChild(document.createTextNode("1974"));
    root.insertBefore(added, root.firstChild);
    expect(matches(pageText(root), golden)).toBe(true);
  });
});

describe("marks", () => {
  it("wrap each span's words and add or drop no character", () => {
    const root = page();
    const before = serialize(root);
    const text = pageText(root);
    const applied = applyMarks<{ textContent: string | null; getAttribute(name: string): string | null }>(
      text,
      everySpan(golden),
    );

    const after = pageText(root);
    expect(after.text).toBe(text.text);
    expect(matches(after, golden)).toBe(true);
    expect(serialize(root)).not.toBe(before);

    golden.spans.forEach((span, index) => {
      const marked = applied.elements[index].map((element) => element.textContent ?? "").join("");
      // A mark holds the span's words. White space between two elements of the
      // page is not wrapped, so only the words are compared.
      expect(marked.replace(/\s+/gu, "")).toBe(span.t.replace(/\s+/gu, ""));
      for (const element of applied.elements[index]) expect(element.getAttribute("data-i")).toBe(String(index));
    });

    applied.remove();
    expect(serialize(root)).toBe(before);
    expect(pageText(root).nodes).toEqual(text.nodes);
  });

  it("wrap a range inside one text node as three pieces", () => {
    const document = new DOMParser().parseFromString("<article><p>one two three</p></article>", "text/html");
    const root = document.documentElement!;
    const text = pageText(root);
    const applied = applyMarks(text, [{ start: 4, end: 7, attributes: { class: "lyr", "data-key": "1974" } }]);
    expect(serialize(root)).toContain('<p>one <mark class="lyr" data-key="1974">two</mark> three</p>');
    applied.remove();
    expect(serialize(root)).toContain("<p>one two three</p>");
  });

  it("wrap a range that crosses elements once in each, and skip white space alone", () => {
    const document = new DOMParser().parseFromString(
      "<article><p>(a) <b>Heading</b></p> <p>Body text.</p></article>",
      "text/html",
    );
    const root = document.documentElement!;
    const text = pageText(root);
    expect(text.text).toBe("(a) Heading Body text.");
    const applied = applyMarks(text, [
      { start: 0, end: 4, attributes: { class: "a" } },
      { start: 4, end: 16, attributes: { class: "b" } },
    ]);
    expect(serialize(root)).toContain(
      '<p><mark class="a">(a)</mark> <b><mark class="b">Heading</mark></b></p> <p><mark class="b">Body</mark> text.</p>',
    );
    expect(applied.elements.map((list) => list.length)).toEqual([1, 2]);
    expect(pageText(root).text).toBe("(a) Heading Body text.");
    applied.remove();
    expect(serialize(root)).toContain("<p>(a) <b>Heading</b></p> <p>Body text.</p>");
  });

  it("leave a page with no range in it untouched", () => {
    const root = page();
    const before = serialize(root);
    const applied = applyMarks(pageText(root), []);
    expect(serialize(root)).toBe(before);
    applied.remove();
    expect(serialize(root)).toBe(before);
  });
});

describe("the sources of 20 U.S.C. 1681", () => {
  const view = model(golden);
  const entry = (id: string) => view.byId.get(id)!;

  it("lists the base Act, the amending Acts by date, the editors, then an Act with no words", () => {
    expect(view.entries.map((item) => [item.id, item.role, item.key, item.slot])).toEqual([
      ["pl-92-318", "base", "1972", null],
      ["pl-93-568", "amending", "1974", 1],
      ["pl-94-482", "amending", "1976", 2],
      ["pl-96-88", "amending", "1979", 3],
      ["ed", "editors", "Ed.", null],
      ["pl-99-514", "unused", "1986", null],
    ]);
  });

  it("gives every character that is not white space to one entry", () => {
    const counted = view.entries.reduce((sum, item) => sum + item.characters, 0);
    expect(counted).toBe(golden.spans.map((span) => span.t).join("").replace(/\s+/gu, "").length);
    expect(entry("pl-99-514").characters).toBe(0);
  });

  it("names each Act as the Code does, and links it on the statutes site", () => {
    const act = entry("pl-94-482");
    expect(act.label).toBe("Pub. L. 94–482");
    expect(act.title).toBe("Education Amendments of 1976");
    expect(act.date).toBe("Oct. 12, 1976");
    expect(act.stat).toBe("90 Stat. 2081");
    expect(act.href).toBe("https://statutes.linkedlegislation.org/us/pl/94/482");
    expect(entry("ed").href).toBeNull();
    expect(dateLabel("1972-06-23")).toBe("June 23, 1972");
    expect(dateLabel("1972")).toBeNull();
  });

  it("says what each did in the Code's own notes", () => {
    expect(entry("pl-93-568").notes).toEqual(["N3.3"]);
    expect(golden.refs["N3.3"].text).toBe("1974—Subsec. (a)(6). Pub. L. 93–568 added par. (6).");
    expect(entry("pl-96-88").notes).toEqual(["N9.1"]);
    // No word of the text is the 1986 Act's: the note that names it is the
    // one the editors' "title 26" rests on.
    expect(entry("pl-99-514").notes).toEqual(["N3.1"]);
    expect(entry("pl-99-514").summary).toContain("Named in the source credit");
    expect(entry("pl-92-318").summary).toBe("Enacted this section.");
    expect(entry("pl-94-482").summary).toBeNull();
  });

  it("joins spans of one source into passages, across white space", () => {
    // The 1974 Act: the semicolon that ends paragraph (5) with "(6)" after
    // the paragraph break, then the paragraph on either side of "title 26".
    expect(entry("pl-93-568").runs.map((run) => run.spans)).toEqual([[23, 25], [28], [30]]);
    expect(entry("pl-94-482").runs.map((run) => run.spans)).toEqual([[27], [31, 34], [36, 38], [40, 42], [44]]);
    expect(entry("pl-96-88").runs.map((run) => run.kind)).toEqual(["editorial-under-law", "editorial-under-law"]);
    expect(entry("pl-96-88").under).toBe(true);
    expect(entry("pl-94-482").under).toBe(false);
    golden.spans.forEach((span, index) => {
      expect(view.runOf[index] < 0).toBe(/^\s*$/u.test(span.t));
    });
  });

  it("marks the amending Acts and the editors, and the base Act when asked", () => {
    const marked = markRanges(view);
    const sources = new Set(marked.map((range) => range.attributes["data-s"]));
    expect([...sources].sort()).toEqual(["ed", "pl-93-568", "pl-94-482", "pl-96-88"]);
    const classes = (index: number, options = DEFAULT_OPTIONS) =>
      markRanges(view, options).find((range) => range.attributes["data-i"] === String(index))?.attributes.class ?? null;
    expect(classes(25)).toBe("lyr lyr--t1");
    expect(classes(36)).toBe("lyr lyr--t2");
    expect(classes(13)).toBe("lyr lyr--t3 lyr--under");
    expect(classes(3)).toBe("lyr lyr--ed");
    expect(classes(4)).toBeNull();
    expect(classes(4, { ...DEFAULT_OPTIONS, base: true })).toBe("lyr lyr--base");
    expect(classes(3, { ...DEFAULT_OPTIONS, editorial: false })).toBeNull();
    expect(classes(13, { ...DEFAULT_OPTIONS, editorial: false })).toBeNull();
    // One source alone, whatever the other switches say.
    const alone = markRanges(view, { base: false, editorial: false, only: "ed" });
    expect(new Set(alone.map((range) => range.attributes["data-s"]))).toEqual(new Set(["ed"]));
    expect(markRanges(view, { ...DEFAULT_OPTIONS, only: "pl-92-318" }).every((range) => range.attributes.class === "lyr lyr--base")).toBe(true);
  });

  it("marks ranges that are in order, inside the text, and never white space alone", () => {
    const marked = markRanges(view, { base: true, editorial: true, only: null });
    let end = 0;
    for (const range of marked) {
      expect(range.start).toBeGreaterThanOrEqual(end);
      expect(range.end).toBeGreaterThan(range.start);
      end = range.end;
    }
    expect(end).toBeLessThanOrEqual(golden.text_length);
    expect(marked).toHaveLength(golden.spans.filter((span) => !/^\s*$/u.test(span.t)).length);
  });

  it("puts the marks on the rendered page and takes them off again", () => {
    const root = page();
    const before = serialize(root);
    const text = pageText(root);
    const applied = applyMarks<{ textContent: string | null }>(text, markRanges(view));
    expect(pageText(root).text).toBe(text.text);
    const html = serialize(root);
    expect(html).toContain('<mark class="lyr lyr--t3 lyr--under" data-i="13" data-s="pl-96-88">Secretary</mark>');
    expect(html).toContain('<mark class="lyr lyr--ed" data-i="29" data-s="ed">title 26</mark>');
    expect(applied.elements.flat().every((element) => (element.textContent ?? "").trim() === element.textContent)).toBe(true);
    applied.remove();
    expect(serialize(root)).toBe(before);
  });

  it("gives each entry a sample of its own mark", () => {
    expect(view.entries.map(sampleClass)).toEqual([
      "lyr lyr--base",
      "lyr lyr--t1",
      "lyr lyr--t2",
      "lyr lyr--t3 lyr--under",
      "lyr lyr--ed",
      "lyr lyr--none",
    ]);
  });

  it("says on a card what the passage is, what that rests on, and what it replaced", () => {
    const secretary = card(view, 13);
    expect(secretary).toMatchObject({
      source: "pl-96-88",
      key: "1979",
      label: "Pub. L. 96–88",
      title: "Department of Education Organization Act",
      date: "Oct. 17, 1979",
      stat: "93 Stat. 668",
      kind: "Changed by the Code’s editors to carry out a law that did not amend the text.",
      basis: "Rests on a note of the Code.",
      original: "Commissioner",
      error: null,
      position: 1,
      of: 2,
    });
    expect(secretary.ref).toMatchObject({ key: "N9.1", heading: "Transfer of Functions", onPage: true });
    expect(secretary.ref?.text).toBe(golden.refs["N9.1"].text);

    const enacted = card(view, 4);
    expect(enacted).toMatchObject({ key: "1972", basis: "Rests on the section’s source credit.", ref: null, original: null });
    expect(enacted.kind).toBe("Words of the Act that enacted this section.");
    // An amending Act's card and the editors' card name their source and say no more of the kind.
    expect(card(view, 30)).toMatchObject({
      source: "pl-93-568",
      kind: null,
      href: "https://statutes.linkedlegislation.org/us/pl/93/568",
      position: 3,
      of: 3,
    });
    expect(card(view, 0)).toMatchObject({ source: "ed", label: "Code editors", kind: null, href: null });
  });

  it("steps through a source's passages and goes round at the ends", () => {
    expect(stepRun(view, "pl-93-568", null, 1)).toBe(23);
    expect(stepRun(view, "pl-93-568", 23, 1)).toBe(28);
    expect(stepRun(view, "pl-93-568", 25, 1)).toBe(28);
    expect(stepRun(view, "pl-93-568", 30, 1)).toBe(23);
    expect(stepRun(view, "pl-93-568", 23, -1)).toBe(30);
    expect(stepRun(view, "pl-93-568", null, -1)).toBe(30);
    expect(stepRun(view, "pl-99-514", null, 1)).toBeNull();
    expect(stepRun(view, "nobody", null, 1)).toBeNull();
  });

  it("lists the sources of each provision's own text", () => {
    const rows = byProvision(view);
    expect(rows.map((row) => row.label).slice(0, 4)).toEqual(["20 U.S.C. 1681", "(a)", "(a)(1)", "(a)(2)"]);
    expect(new Set(rows.map((row) => row.id)).size).toBe(rows.length);
    const row = (label: string) => rows.find((candidate) => candidate.label === label)!;
    expect(row("(a)(2)").sources.map((item) => [item.key, item.kind, item.refs])).toEqual([
      ["1972", "enacted", []],
      ["Ed.", "editorial", []],
      ["1979", "editorial-under-law", ["N9.1"]],
    ]);
    expect(row("(a)(6)(A)").sources.map((item) => [item.key, item.kind, item.refs])).toEqual([
      ["1974", "amendment", ["N3.3"]],
      ["Ed.", "editorial", ["N3.1"]],
    ]);
    expect(row("(a)(7)(B)(ii)").sources.map((item) => item.key)).toEqual(["1976"]);
    expect(provisionLabel(golden, "/us/usc/t20/s1681/a/7/B/ii")).toBe("(a)(7)(B)(ii)");
    // Every row is a block of the layer, and so an element of the page.
    const ids = new Set(golden.blocks.map((block) => block.id));
    for (const item of rows) expect(ids.has(item.id)).toBe(true);
    for (const item of rows) expect(html).toContain(`id="${item.id}"`);
  });

  it("cuts a passage's words for a label", () => {
    expect(excerpt("  one\n\ntwo  ")).toBe("one two");
    expect(excerpt("a".repeat(80), 10)).toBe(`${"a".repeat(9)}…`);
  });
});

describe("keys for Acts of one year", () => {
  it("take a letter each, in date order", () => {
    const layer: Layer = {
      ...golden,
      sources: [
        { id: "pl-1", kind: "law", label: "Pub. L. 94–1", enacted: "1976-01-02" },
        { id: "pl-2", kind: "law", label: "Pub. L. 94–482", enacted: "1976-10-12" },
        { id: "pl-3", kind: "law", label: "Pub. L. 90–1", enacted: "1970-01-01" },
        { id: "pl-4", kind: "law", label: "Pub. L. 94–9" },
      ],
      refs: {},
      spans: [
        { t: "one ", s: "pl-3", k: "enacted", b: "credit" },
        { t: "two ", s: "pl-2", k: "amendment", b: "statute" },
        { t: "three ", s: "pl-1", k: "amendment", b: "statute" },
        { t: "four ", s: "pl-4", k: "amendment", b: "statute" },
        { t: "five", s: null, k: "open", b: "statute" },
      ],
    };
    const view = model(layer);
    expect(view.entries.map((item) => [item.id, item.key, item.slot, item.role])).toEqual([
      ["pl-3", "1970", null, "base"],
      ["pl-1", "1976a", 1, "amending"],
      ["pl-2", "1976b", 2, "amending"],
      ["pl-4", "94–9", 3, "amending"],
      ["open", "?", null, "open"],
    ]);
    expect(markRanges(view).map((range) => range.attributes.class)).toEqual([
      "lyr lyr--t2",
      "lyr lyr--t1",
      "lyr lyr--t3",
      "lyr lyr--open",
    ]);
  });

  it("stands the Act with the most words as the base where none enacted the text", () => {
    const layer: Layer = {
      ...golden,
      sources: [
        { id: "pl-1", kind: "law", label: "Pub. L. 90–1", enacted: "1968-01-02" },
        { id: "pl-2", kind: "law", label: "Pub. L. 99–2", enacted: "1986-10-12" },
      ],
      refs: {},
      spans: [
        { t: "The whole section as restated. ", s: "pl-2", k: "amendment", b: "note" },
        { t: "A word.", s: "pl-1", k: "amendment", b: "statute" },
      ],
    };
    const view = model(layer);
    expect(view.entries.map((item) => [item.id, item.role])).toEqual([
      ["pl-2", "base"],
      ["pl-1", "amending"],
    ]);
    expect(view.entries[0].summary).toBe("Supplied most of the section’s present words.");
  });
});

describe("a section the Revised Statutes enacted", () => {
  it("has them as its base, with no link and the note that names them", () => {
    const layer: Layer = {
      ...golden,
      sources: [
        {
          id: "rs",
          kind: "law",
          label: "R.S. § 4807",
          title: "Revised Statutes",
          enacted: "1874-06-22",
          text: "none",
          in_credit: true,
          cited: ["R.S. § 4807"],
        },
        { id: "ed", kind: "editors", label: "Code editors" },
      ],
      refs: {
        "N2.1": {
          kind: "note",
          note: 2,
          p: 1,
          topic: "codification",
          heading: "Codification",
          text: "R.S. § 4807 derived from acts Feb. 26, 1811, ch. 26, § 1, 2 Stat. 650.",
        },
      },
      spans: [
        { t: "§ 15. Superintendence of Navy hospitals", s: "ed", k: "editorial", b: "form" },
        { t: " The Secretary of the Navy shall have the general charge.", s: "rs", k: "enacted", b: "credit" },
      ],
    };
    const view = model(layer);
    expect(view.entries.map((item) => [item.id, item.key, item.role])).toEqual([
      ["rs", "1874", "base"],
      ["ed", "Ed.", "editors"],
    ]);
    const base = view.entries[0];
    expect([base.label, base.title, base.date, base.href]).toEqual([
      "R.S. § 4807",
      "Revised Statutes",
      "June 22, 1874",
      null,
    ]);
    expect(base.notes).toEqual(["N2.1"]);
    expect(base.summary).toBe("Enacted this section.");
  });
});

describe("16 U.S.C. 1241, the fixture corpus's section", () => {
  const layer = JSON.parse(readFileSync(join(FIXTURES, "t16-s1241.layer.json"), "utf-8")) as Layer;
  const rendered = render(parseFragment(sectionXml("t16/s1241")), {
    target: null,
    release: layer.release,
    labels: {},
    anchors: true,
  });
  const root = () =>
    new DOMParser().parseFromString(`<article>${rendered}</article>`, "text/html").documentElement!;

  it("is a layer over the text the reader renders", () => {
    expect(matches(pageText(root()), layer)).toBe(true);
  });

  it("has the 1968 Act as its base, two amending Acts and the editors", () => {
    const view = model(layer);
    expect(view.entries.map((item) => [item.id, item.key, item.role, item.slot])).toEqual([
      ["pl-90-543", "1968", "base", null],
      ["pl-95-625", "1978", "amending", 1],
      ["pl-98-11", "1983", "amending", 2],
      ["ed", "Ed.", "editors", null],
    ]);
  });

  it("is marked without a character added or dropped", () => {
    const element = root();
    const text = pageText(element);
    const before = text.text;
    const applied = applyMarks(text, markRanges(model(layer)));
    expect(pageText(element).text).toBe(before);
    applied.remove();
    expect(serialize(element)).toBe(serialize(root()));
  });

  // The section's number and heading are the layer's first two spans, and the
  // page prints them in its <h1> and not in the article.
  describe("with its number and heading not displayed", () => {
    const whole = model(layer);
    const view = model(layer, (index) => index > 1);

    it("has them in no passage", () => {
      expect(layer.spans.slice(0, 2).map((span) => [span.t.trim(), span.s])).toEqual([
        ["§ 1241.", "ed"],
        ["Congressional statement of policy and declaration of purpose", "ed"],
      ]);
      expect(whole.byId.get("ed")!.runs[0].spans).toEqual([0, 1]);
      expect(view.runOf.slice(0, 2)).toEqual([-1, -1]);
      expect(view.byId.get("ed")!.runs).toHaveLength(whole.byId.get("ed")!.runs.length - 1);
      expect(view.byId.get("ed")!.runs[0].spans).toEqual([3]);
    });

    it("marks neither and steps past both", () => {
      const marked = markRanges(view, { ...DEFAULT_OPTIONS, base: true }).map((range) =>
        Number(range.attributes["data-i"]),
      );
      expect(marked).not.toContain(0);
      expect(marked).not.toContain(1);
      expect(marked).toContain(3);
      expect(stepRun(view, "ed", null, 1)).toBe(3);
      const last = stepRun(view, "ed", null, -1)!;
      expect(stepRun(view, "ed", last, 1)).toBe(3);
      expect(card(view, 3).position).toBe(1);
      expect(card(view, 3).of).toBe(view.byId.get("ed")!.runs.length);
    });

    it("still counts their words to the editors and lists them by provision", () => {
      expect(view.byId.get("ed")!.characters).toBe(whole.byId.get("ed")!.characters);
      expect(byProvision(view)).toEqual(byProvision(whole));
      expect(byProvision(view)[0].sources.map((item) => item.key)).toEqual(["Ed."]);
    });

    it("leaves a source whose every word is undisplayed in the list, with no passage", () => {
      const editors = new Set(layer.spans.flatMap((span, index) => (span.s === "ed" ? [index] : [])));
      const none = model(layer, (index) => !editors.has(index));
      expect(none.entries.map((item) => item.id)).toContain("ed");
      expect(none.byId.get("ed")!.runs).toEqual([]);
      expect(stepRun(none, "ed", null, 1)).toBeNull();
    });
  });
});

describe("the stylesheet", () => {
  const css = readFileSync(resolve(HERE, "../src/styles/site.scss"), "utf-8");

  it("has a rule for every class a mark can carry", () => {
    const classes = [
      ...Array.from({ length: SLOTS }, (_, slot) => `lyr--t${slot + 1}`),
      "lyr--under",
      "lyr--ed",
      "lyr--base",
      "lyr--open",
      "lyr--none",
      "lyr--sic",
      "lyr--at",
    ];
    for (const name of classes) expect(css, name).toContain(`mark.${name} {`);
  });

  it("has a tint and a line colour for every slot, in both themes", () => {
    for (let slot = 1; slot <= SLOTS; slot += 1) {
      expect(css.split(`--mark-${slot}: #`).length - 1, `--mark-${slot}`).toBe(2);
      expect(css.split(`--mark-${slot}-line: #`).length - 1, `--mark-${slot}-line`).toBe(2);
    }
    expect(css.split("--mark-ed: #").length - 1).toBe(2);
  });
});

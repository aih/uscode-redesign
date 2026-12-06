import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { APPARATUS_CLASSES, parseFragment, render, textStream } from "../src/lib/uslm";
import type { UslmElement } from "../src/lib/uslm";

/**
 * The text stream (ADR-0101): the string a layer's offsets count into.
 *
 * Two programs build it from the same XML. `docs/verification/text-stream.json`
 * is the parser layer's answer for every section of the committed fixtures
 * (`scripts/text_stream.py`, held current by `tests/test_text_stream.py`); the
 * first block here holds the reader's answer equal to it. The second holds the
 * HTML `render` writes to the same string, so an offset into the stream is a
 * position in the page's own text.
 */

interface Digest {
  identifier: string;
  length: number;
  sha256: string;
  blocks: number;
}
interface Artifact {
  files: { path: string; sections: number; streams: Digest[] }[];
}

const artifact = JSON.parse(
  readFileSync(new URL("../../docs/verification/text-stream.json", import.meta.url), "utf8"),
) as Artifact;

/** Every real section of a document, in document order (ADR-0005: a
 * `<section>` with no `@identifier` is quoted text, not a section). */
function sections(path: string): UslmElement[] {
  const xml = readFileSync(new URL(`../../${path}`, import.meta.url), "utf8");
  const found: UslmElement[] = [];
  const walk = (el: UslmElement) => {
    const tag = el.localName ?? el.tagName;
    if (tag === "section" && el.getAttribute("identifier")) {
      found.push(el);
      return;
    }
    for (let i = 0; i < el.childNodes.length; i++) {
      const child = el.childNodes[i];
      if (child.nodeType === 1) walk(child as UslmElement);
    }
  };
  walk(parseFragment(xml));
  return found;
}

function unescape(text: string): string {
  return text
    .replace(/&lt;/gu, "<")
    .replace(/&gt;/gu, ">")
    .replace(/&quot;/gu, '"')
    .replace(/&amp;/gu, "&");
}

/** The text of `render`'s HTML outside the apparatus disclosures, read off the
 * markup: what a browser's text nodes hold, in order. */
function pageText(html: string): string {
  let out = "";
  let inside = 0;
  const token = /<(\/?)([a-zA-Z0-9]+)([^>]*)>|([^<]+)/gu;
  for (let m = token.exec(html); m; m = token.exec(html)) {
    if (m[4] !== undefined) {
      if (inside === 0) out += unescape(m[4]);
    } else if (m[2] === "details") {
      inside += m[1] ? -1 : 1;
    }
  }
  return out;
}

describe("the reader's text stream is the parser layer's", () => {
  for (const file of artifact.files) {
    it(`${file.path}: ${file.sections} sections`, () => {
      const found = sections(file.path);
      expect(found.length).toBe(file.sections);
      found.forEach((section, index) => {
        const want = file.streams[index];
        const stream = textStream(section);
        expect(section.getAttribute("identifier")).toBe(want.identifier);
        expect({
          identifier: want.identifier,
          length: stream.text.length,
          sha256: createHash("sha256").update(stream.text, "utf8").digest("hex"),
          blocks: stream.blocks.length,
        }).toEqual(want);
      });
    });
  }
});

describe("the page's text is the text stream", () => {
  for (const file of artifact.files) {
    it(`${file.path}: render() adds and drops no character`, () => {
      for (const section of sections(file.path)) {
        const html = render(section, { target: null, release: null, labels: {} });
        expect(pageText(html)).toBe(textStream(section).text);
      }
    });
  }

  it("the apparatus is the two disclosures render() writes, at any depth", () => {
    const ns = 'xmlns="http://xml.house.gov/schemas/uslm/1.0"';
    const xml =
      `<section ${ns} identifier="/us/usc/t0/s1"><num>§ 1.</num>` +
      `<subsection identifier="/us/usc/t0/s1/a"><content>Body &amp; more.</content><notes><note>Inner.</note></notes></subsection>` +
      `<sourceCredit>(Pub. L. 1–1.)</sourceCredit><notes><note>Outer.</note></notes></section>`;
    const fragment = parseFragment(xml);
    const html = render(fragment, { target: null, release: null, labels: {} });
    expect(textStream(fragment).text).toBe("§ 1.Body & more.");
    expect(pageText(html)).toBe("§ 1.Body & more.");
    for (const name of APPARATUS_CLASSES) expect(html).toContain(`class="uslm-details ${name}"`);
  });

  it("a block is the element's range, and its identifier is its id on the page", () => {
    const ns = 'xmlns="http://xml.house.gov/schemas/uslm/1.0"';
    const xml =
      `<section ${ns} identifier="/us/usc/t0/s1"><num>§ 1.</num>` +
      `<subsection identifier="/us/usc/t0/s1/a"><num>(a)</num><content>one</content></subsection></section>`;
    const fragment = parseFragment(xml);
    const stream = textStream(fragment);
    expect(stream.blocks.map((b) => [b.identifier, stream.text.slice(b.start, b.end)])).toEqual([
      ["/us/usc/t0/s1", "§ 1.(a)one"],
      ["/us/usc/t0/s1/a", "(a)one"],
    ]);
    const html = render(fragment, { target: null, release: null, labels: {} });
    expect(html).toContain('id="/us/usc/t0/s1/a"');
  });
});

/**
 * The same two comparisons over every section of the four whole samples,
 * 11,512 of them, against one digest a file
 * (`docs/verification/text-stream-samples.json`, written by
 * `scripts/text_stream.py --samples`). It parses 79 MB of XML, so it runs on
 * request:
 *
 *     TEXT_STREAM_SAMPLES=1 npx vitest run tests/textstream.test.ts
 */
interface SampleArtifact {
  sections: number;
  files: { path: string; sections: number; code_units: number; blocks: number; sha256: string }[];
}

describe.runIf(process.env.TEXT_STREAM_SAMPLES)("the whole samples", () => {
  const samples = JSON.parse(
    readFileSync(new URL("../../docs/verification/text-stream-samples.json", import.meta.url), "utf8"),
  ) as SampleArtifact;

  for (const file of samples.files) {
    it(
      `${file.path}: ${file.sections} sections`,
      () => {
        const whole = createHash("sha256");
        let codeUnits = 0;
        let blocks = 0;
        let pageDiffers = 0;
        const found = sections(file.path);
        for (const section of found) {
          const stream = textStream(section);
          const sha256 = createHash("sha256").update(stream.text, "utf8").digest("hex");
          const identifier = section.getAttribute("identifier");
          whole.update(`${identifier}\t${stream.text.length}\t${sha256}\t${stream.blocks.length}\n`, "utf8");
          codeUnits += stream.text.length;
          blocks += stream.blocks.length;
          const html = render(section, { target: null, release: null, labels: {} });
          if (pageText(html) !== stream.text) pageDiffers += 1;
        }
        expect({
          sections: found.length,
          code_units: codeUnits,
          blocks,
          sha256: whole.digest("hex"),
        }).toEqual({
          sections: file.sections,
          code_units: file.code_units,
          blocks: file.blocks,
          sha256: file.sha256,
        });
        expect(pageDiffers).toBe(0);
      },
      600_000,
    );
  }
});

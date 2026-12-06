/**
 * The part of the overlay that touches the page's text (ADR-0101, ADR-0103).
 *
 * It reads the text nodes of a rendered section, checks that they are the text
 * a layer was built over, wraps ranges of them in elements, and puts the page
 * back as it was. It adds and removes no character: a wrapped range holds the
 * same text nodes' text, and what the reader sees beside a mark (its key) is
 * drawn by the stylesheet.
 *
 * Written against the few DOM members it uses, so the same code runs in the
 * browser and, in the tests, over a parsed copy of the server's HTML.
 */

import { sha256Hex } from "./sha256";

/** `render()` writes the source credit and the notes into elements of this
 *  class (`lib/uslm.ts`), and the text stream leaves both out. */
export const APPARATUS_CLASS = "uslm-details";

/** An element the overlay itself put inside the section. Never part of the text. */
export const OVERLAY_ATTRIBUTE = "data-layer-ui";

interface NodeLike {
  nodeType: number;
  parentNode: NodeLike | null;
  childNodes: ArrayLike<NodeLike>;
  ownerDocument: DocumentLike | null;
  insertBefore(node: NodeLike, before: NodeLike | null): unknown;
  removeChild(node: NodeLike): unknown;
  appendChild(node: NodeLike): unknown;
}

interface TextLike extends NodeLike {
  data: string;
}

interface ElementLike extends NodeLike {
  getAttribute(name: string): string | null;
  setAttribute(name: string, value: string): void;
}

interface DocumentLike {
  createElement(name: string): ElementLike;
  createTextNode(data: string): TextLike;
}

const ELEMENT_NODE = 1;
const TEXT_NODE = 3;

/** The text of a rendered section: its text nodes in document order, and where
 *  each starts, in UTF-16 code units. */
export interface PageText {
  text: string;
  nodes: TextLike[];
  starts: number[];
}

export function pageText(root: unknown): PageText {
  const nodes: TextLike[] = [];
  const starts: number[] = [];
  const parts: string[] = [];
  let length = 0;
  const walk = (node: NodeLike): void => {
    if (node.nodeType === TEXT_NODE) {
      const data = (node as TextLike).data;
      if (data.length === 0) return;
      nodes.push(node as TextLike);
      starts.push(length);
      parts.push(data);
      length += data.length;
      return;
    }
    if (node.nodeType !== ELEMENT_NODE) return;
    const element = node as ElementLike;
    if (element.getAttribute(OVERLAY_ATTRIBUTE) !== null) return;
    const classes = element.getAttribute("class");
    if (classes && ` ${classes} `.includes(` ${APPARATUS_CLASS} `)) return;
    for (let i = 0; i < node.childNodes.length; i += 1) walk(node.childNodes[i]);
  };
  walk(root as NodeLike);
  return { text: parts.join(""), nodes, starts };
}

/** Whether the page's text is the text a layer was built over, and the
 *  layer's spans, end to end, are that text. */
export function matches(
  page: PageText,
  layer: { text_length: number; text_sha256: string; spans: { t: string }[] },
): boolean {
  if (page.text.length !== layer.text_length || sha256Hex(page.text) !== layer.text_sha256) return false;
  let at = 0;
  for (const span of layer.spans) {
    if (!page.text.startsWith(span.t, at)) return false;
    at += span.t.length;
  }
  return at === page.text.length;
}

/** A range of the text to wrap, in UTF-16 code units, and the attributes of
 *  the element that wraps it. Ranges are in order and do not overlap. */
export interface MarkRange {
  start: number;
  end: number;
  attributes: Record<string, string>;
}

export interface Applied<E> {
  /** The elements made for each range, by the range's position in the list. A
   *  range that crosses elements of the page has one element in each. */
  elements: E[][];
  /** Put every text node back where it was. */
  remove(): void;
}

const BLANK = /^\s*$/u;

/**
 * Wrap each range in `<mark>` elements. A text node a range covers in part is
 * replaced by pieces, the covered pieces inside marks. White space at either
 * end of a covered piece, and a piece that is only white space, stay outside
 * the marks. The original text nodes are kept and `remove()` puts each one
 * back.
 */
export function applyMarks<E = unknown>(page: PageText, ranges: MarkRange[]): Applied<E> {
  const elements: ElementLike[][] = ranges.map(() => []);
  const undo: { original: TextLike; parent: NodeLike; pieces: NodeLike[] }[] = [];
  let first = 0;
  for (let i = 0; i < page.nodes.length; i += 1) {
    const original = page.nodes[i];
    const from = page.starts[i];
    const to = from + original.data.length;
    while (first < ranges.length && ranges[first].end <= from) first += 1;
    if (first >= ranges.length) break;
    if (ranges[first].start >= to) continue;
    const parent = original.parentNode;
    const document = original.ownerDocument;
    if (!parent || !document) continue;

    const pieces: NodeLike[] = [];
    let at = from;
    const plain = (end: number): void => {
      if (end > at) pieces.push(document.createTextNode(original.data.slice(at - from, end - from)));
      at = Math.max(at, end);
    };
    let wrapped = false;
    for (let r = first; r < ranges.length && ranges[r].start < to; r += 1) {
      const range = ranges[r];
      let start = Math.max(range.start, from);
      let end = Math.min(range.end, to);
      const covered = original.data.slice(start - from, end - from);
      if (BLANK.test(covered)) continue;
      // A mark holds words: white space at either end of the piece stays
      // outside it.
      start += covered.length - covered.trimStart().length;
      end -= covered.length - covered.trimEnd().length;
      const text = original.data.slice(start - from, end - from);
      plain(start);
      const mark = document.createElement("mark");
      for (const [name, value] of Object.entries(range.attributes)) mark.setAttribute(name, value);
      mark.appendChild(document.createTextNode(text));
      pieces.push(mark);
      elements[r].push(mark);
      at = end;
      wrapped = true;
    }
    if (!wrapped) continue;
    plain(to);
    for (const piece of pieces) parent.insertBefore(piece, original);
    parent.removeChild(original);
    undo.push({ original, parent, pieces });
  }
  return {
    elements: elements as unknown as E[][],
    remove(): void {
      for (const { original, parent, pieces } of undo) {
        const live = pieces[0].parentNode;
        if (live !== parent) continue;
        parent.insertBefore(original, pieces[0]);
        for (const piece of pieces) parent.removeChild(piece);
      }
      undo.length = 0;
    },
  };
}

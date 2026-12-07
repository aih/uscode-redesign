/**
 * USLM → HTML, element for element (ADR-0015 decision 2). This is the sole
 * place outside the parsers allowed to know a USLM element name (CLAUDE.md
 * architecture rule 5) — `api/` ships only the verbatim `SectionOut.xml`
 * fragment, and everything downstream of that happens here.
 *
 * Three things this port does that the Python renderer it replaces could not:
 * references resolve rather than being copied through verbatim (`refs.ts`),
 * hover text comes from labels the page already batched, and heading depth
 * tracks USLM nesting instead of emitting `<h2>` at every level (Day 7's
 * accessibility debt, cleared here).
 */

import { DOMParser } from "@xmldom/xmldom";

import type { Labels } from "./types";
import { resolveRef } from "./refs";
import { citationHref, previewHref } from "./url";

/** The handful of members this module actually calls on an xmldom node —
 * narrower than xmldom's own types, so a real `Element`/`Text` satisfies it
 * structurally without importing xmldom's types into every call site. */
export interface UslmNode {
  nodeType: number;
  nodeValue: string | null;
  childNodes: ArrayLike<UslmNode>;
  /** Needed by `inRunningProse`: whether an element sits in a sentence is a
   * fact about its siblings, not about the element. */
  previousSibling?: UslmNode | null;
  nextSibling?: UslmNode | null;
}

export interface UslmElement extends UslmNode {
  tagName: string;
  localName: string | null;
  getAttribute(name: string): string | null;
}

const ELEMENT_NODE = 1;
const TEXT_NODE = 3;

export function parseFragment(xml: string): UslmElement {
  const doc = new DOMParser().parseFromString(xml, "application/xml");
  return doc.documentElement as unknown as UslmElement;
}

/** Every `<ref href="…">` in the fragment, in document order, verbatim — the
 * raw material `refs.citedIdentifiers` and `resolveRef` work from. */
export function hrefs(fragment: UslmElement): string[] {
  const found: string[] = [];
  walk(fragment, (el) => {
    if (tagOf(el) === "ref") {
      const href = el.getAttribute("href");
      if (href) found.push(href);
    }
  });
  return found;
}

function walk(el: UslmElement, visit: (el: UslmElement) => void): void {
  visit(el);
  for (let i = 0; i < el.childNodes.length; i++) {
    const child = el.childNodes[i];
    if (child.nodeType === ELEMENT_NODE) walk(child as UslmElement, visit);
  }
}

/**
 * Every provision in the fragment that is worth offering a copy control for, in
 * document order, the section itself first.
 *
 * "Worth offering" is two conditions, and both matter:
 *
 *   * It carries an `@identifier`, so there is something to cite and a URL that
 *     addresses it. Anything without one has no citation to copy.
 *   * It is a `LEVEL_TAGS` container — a subsection, paragraph, clause and so
 *     on. Not every identified element is a provision: `<num>`, `<heading>` and
 *     `<content>` can carry identifiers too, and a copy button on the number of
 *     a paragraph, immediately next to the one on the paragraph, is two
 *     controls that do almost the same thing an inch apart.
 *
 * This function is in `uslm.ts` rather than next to the widget because it is
 * the one module allowed to know USLM element names (CLAUDE.md architecture
 * rule 5) — `LEVEL_TAGS` is already the list, already maintained for the
 * heading outline, and a second copy of it in a component is exactly the kind
 * of duplication that rule exists to prevent.
 */
export function copyableIdentifiers(fragment: UslmElement): string[] {
  const found: string[] = [];
  const seen = new Set<string>();
  walk(fragment, (el) => {
    if (!LEVEL_TAGS.has(tagOf(el))) return;
    const identifier = el.getAttribute("identifier");
    // The source publishes the odd repeated identifier at one release point
    // (ADR-0021); the page renders every occurrence, so `getElementById` would
    // find only the first. One control, on the first, rather than a second that
    // silently copies the wrong body.
    if (!identifier || seen.has(identifier)) return;
    seen.add(identifier);
    found.push(identifier);
  });
  return found;
}

/** The `id` the section's own source credit and notes are rendered with when
 * `RenderOptions.anchors` is set, and the only fragment names the reader's
 * in-section navigation targets that USLM does not already supply.
 *
 * Every provision has an `@identifier` and is rendered with it as its `id`, so
 * `(a)` is reachable as `#/us/usc/t16/s45f/a` with nothing invented. The
 * apparatus has no identifier of its own — a `<notes>` container carries no
 * attribute distinguishing it from any other — so these two are named here. */
export const SOURCE_ANCHOR = "section-source";
export const NOTES_ANCHOR = "section-notes";
/** The `id` of the list of the text's footnotes, on the same terms. */
export const FOOTNOTES_ANCHOR = "section-footnotes";

/** One row of a section's own contents: a top-level provision, or the source
 * credit or notes block underneath them. */
export interface OutlineEntry {
  /** The fragment name to link to, without the `#`. */
  anchor: string;
  /** `(a)`, or the apparatus block's name. */
  num: string;
  /** The provision's heading where the source writes one. */
  heading: string | null;
}

/**
 * A section's own table of contents: its top-level provisions, then the
 * footnotes of its text, its source credit and its notes.
 *
 * Top level only, and deliberately. The ladder goes seven deep
 * (`docs/verification/ladder.json`), and a contents list that recursed would be
 * longer than the section it indexes for anything below `(a)(1)`. What a reader
 * wants from it is the shape of the section and a way into the apparatus, both
 * of which the first rung answers.
 *
 * Here rather than in the component that renders it, for the same reason
 * `copyableIdentifiers` is: `LEVEL_TAGS` is the list of what counts as a
 * provision, and architecture rule 5 keeps USLM element names in this module.
 */
export function outline(fragment: UslmElement): OutlineEntry[] {
  const entries: OutlineEntry[] = [];
  const seen = new Set<string>();
  let source = false;
  let notes = false;

  for (let i = 0; i < fragment.childNodes.length; i++) {
    const node = fragment.childNodes[i];
    if (node.nodeType !== ELEMENT_NODE) continue;
    const child = node as UslmElement;
    const tag = tagOf(child);

    if (tag === "sourceCredit") {
      source = true;
      continue;
    }
    if (tag === "notes") {
      notes = true;
      continue;
    }
    if (!LEVEL_TAGS.has(tag)) continue;

    const identifier = child.getAttribute("identifier");
    // Same rule as `copyableIdentifiers`: the source repeats the odd identifier
    // at one release point (ADR-0021) and a fragment name addresses the first
    // element carrying it, so a second row would link to the first one's text.
    if (!identifier || seen.has(identifier)) continue;
    seen.add(identifier);

    const num = normalizeSpace(childText(child, "num"));
    // A provision with no `<num>` has nothing to label a contents row with —
    // "" would render as an empty link, which is a WCAG 2.4.4 failure and no
    // use to anyone. There is no fallback worth inventing: the row is dropped
    // and the provision is still reachable by scrolling.
    if (!num) continue;
    entries.push({
      anchor: identifier,
      num,
      heading: normalizeSpace(childText(child, "heading")) || null,
    });
  }

  if (collectFootnotes(fragment).all.some((note) => note.owner === null)) {
    entries.push({ anchor: FOOTNOTES_ANCHOR, num: "Footnotes", heading: null });
  }
  if (source) entries.push({ anchor: SOURCE_ANCHOR, num: "Source credit", heading: null });
  if (notes) entries.push({ anchor: NOTES_ANCHOR, num: "Notes", heading: null });
  return entries;
}

/** The text of the first direct child with this tag — `<num>` or `<heading>`,
 * which is all `outline` asks for. Direct children only: a nested provision's
 * number is not this one's. */
function childText(el: UslmElement, tag: string): string {
  for (let i = 0; i < el.childNodes.length; i++) {
    const node = el.childNodes[i];
    if (node.nodeType !== ELEMENT_NODE) continue;
    const child = node as UslmElement;
    if (tagOf(child) === tag) return labelText(child);
  }
  return "";
}

/** `inlineText` without the footnotes set in the element: neither a reference
 * mark nor a note's own text, which the source writes beside its first mark
 * (ADR-0113). What a contents row prints for a designator or a heading; the
 * parser layer's `_label` reads the same text for the API's `heading`. */
function labelText(el: UslmElement): string {
  let out = "";
  for (let i = 0; i < el.childNodes.length; i++) {
    const node = el.childNodes[i];
    if (node.nodeType === TEXT_NODE) {
      out += node.nodeValue ?? "";
    } else if (node.nodeType === ELEMENT_NODE) {
      const child = node as UslmElement;
      const tag = tagOf(child);
      if (tag.includes(":") || SKIP_TAGS.has(tag)) continue;
      if (isFootnote(child) || isFootnoteRef(child)) continue;
      out += labelText(child);
    }
  }
  return out;
}

function tagOf(el: UslmElement): string {
  return el.localName ?? el.tagName;
}

/** Containers that can carry their own `<heading>` — entering one is a step
 * down the outline, so a heading's `<hN>` tracks how many of these sit between
 * it and the section root instead of a flat `<h2>` everywhere (Day 7 debt). */
const LEVEL_TAGS = new Set([
  "title",
  "subtitle",
  "chapter",
  "subchapter",
  "part",
  "subpart",
  "division",
  "subdivision",
  "article",
  "subarticle",
  "section",
  "subsection",
  "paragraph",
  "subparagraph",
  "clause",
  "subclause",
  "item",
  "subitem",
  "level",
]);

/** Body text at a leaf: rendered as `<p>` so it gets ordinary paragraph
 * spacing without a `uslm-{tag}` div wrapper pretending to be a section. */
const PARAGRAPH_TAGS = new Set(["content", "continuation", "proviso", "chapeau"]);

/**
 * Inline formatting — never a block, never renumbers the heading outline.
 *
 * Every element here was measured to occur in running prose rather than
 * guessed at from the schema: `scripts/inline_elements.py` counts, across the
 * committed samples, how often each element sits beside a non-whitespace text
 * node. `docs/verification/inline-elements.json` is the result, and
 * `tests/uslm.test.ts` walks it element by element.
 *
 * `date` and `footnote` occur that way **20,513 and 1,051 times and never
 * otherwise** — zero isolated occurrences between them. Both used to fall
 * through to the `<div>` at the bottom of `renderElement`, which put a block in
 * the middle of a sentence throughout the editorial notes. That is WCAG 1.3.2:
 * a block reorders the sequence a screen reader announces, mid-sentence, in the
 * one part of the page a drafter reads for amendment history.
 */
const INLINE_TAGS: Record<string, string> = {
  i: "i",
  b: "b",
  sub: "sub",
  sup: "sup",
  span: "span",
  inline: "span",
  a: "span",
  date: "span",
  footnote: "span",
};

/**
 * Elements the source uses both ways, decided per occurrence.
 *
 * `<note>` is an editorial note 30,981 times and an inline footnote marker 883
 * times ("…the Act of March 1, 1872, *1 See References in Text note below.*
 * reserving lands for park purposes…"). `<quotedContent>` is a block quotation
 * 875 times and a quoted phrase inside a sentence 2,701 times. Neither can be
 * classified by name, so `inRunningProse` asks the markup: an element with a
 * non-whitespace text node immediately beside it is in a sentence, whatever it
 * is called.
 *
 * `<p>` (50 of 58,865), `<table>` (26 of 822), `<list>` (8 of 36), `<heading>`
 * (3 of 87,190) and `<proviso>` (2 of 5) also appear beside text, and are
 * deliberately not here: at well under 1% those are the source being odd, and a
 * heading rendered as a span would cost the outline that A4 depends on more
 * than three sentences are worth.
 */
const CONTEXTUAL_TAGS = new Set(["note", "quotedContent"]);

/** Statutory text quoted by an amending act, rendered as a block quotation.
 * `quotedContent` reaches this only when `inRunningProse` says it is not part
 * of a sentence; `quotedText` occurs in neither schema's samples and is here
 * because the schema defines it and the two mean the same thing to a reader. */
const QUOTE_TAGS = new Set(["quotedContent", "quotedText"]);

/** A non-whitespace text node immediately before or after — the same test
 * `scripts/inline_elements.py` counts with. */
function inRunningProse(el: UslmElement): boolean {
  const filled = (node: UslmNode | null | undefined): boolean =>
    node?.nodeType === TEXT_NODE && (node.nodeValue ?? "").trim() !== "";
  return filled(el.previousSibling) || filled(el.nextSibling);
}

/** Real HTML table semantics, not `<div class="uslm-table">` soup.
 *
 * USLM 2.x writes these in the XHTML namespace — `xhtml:table`, `xhtml:td`,
 * 781 tables in `usc49.xml` alone — which arrive here as their local names and
 * so need no separate vocabulary. `caption` is one of them (766 occurrences)
 * and used to fall through to the `<div>` at the bottom of `renderElement`: a
 * `<div>` is not valid inside a `<table>`, so the browser hoisted it out and
 * the table lost its own title. It is also the only accessible name a table
 * carries, which is what `renderTable` labels the scroll region with. */
const TABLE_TAGS: Record<string, string> = {
  table: "table",
  caption: "caption",
  thead: "thead",
  tbody: "tbody",
  tr: "tr",
  td: "td",
  th: "th",
  colgroup: "colgroup",
  col: "col",
};

/** Document-structure elements that never belong inside a rendered section
 * fragment; if one turns up (schema drift, a bad extraction) it is dropped
 * rather than dumped into the reading column. */
const SKIP_TAGS = new Set([
  "meta",
  "toc",
  "tocItem",
  "docNumber",
  "docPublicationName",
  "property",
]);

export interface RenderOptions {
  /** The identifier the URL actually named — highlighted with `.target`. */
  target: string | null;
  /** The release point cross references and their previews carry: null on a
   *  page whose address named neither a release point nor a date (ADR-0109). */
  release: string | null;
  /** The release point a printed cross reference carries (ADR-0054), where it
   *  is not `release`: the one the page's text is from. */
  printRelease?: string | null;
  labels: Labels;
  /**
   * Name the section's own source credit and notes blocks, so the in-section
   * navigation has somewhere to point.
   *
   * Off by default, and a caller opts in exactly once per document. A fragment
   * name has to be unique in the page it lands in, and three things render this
   * markup into one page: the section, any further occurrence the source
   * publishes under the same identifier (ADR-0021), and the hover card, which
   * inserts a *different* section's body into the document the reader is on. If
   * this were unconditional, all three would carry `id="section-notes"` and the
   * link would go to whichever the browser met first.
   *
   * A footnote's marker opens its note by `id` (ADR-0113), so the same option
   * decides whether the markers are buttons. Without it a marker is the number
   * alone and the notes are read in the list under the text.
   */
  anchors?: boolean;
}

/** What `render` carries down the tree besides the caller's options. */
interface RenderContext extends RenderOptions {
  /** The fragment `render` was called with. */
  root: UslmElement;
  footnotes: Footnotes;
  /** True inside the root's own `<heading>`, which a section page prints as
   *  its `<h1>` and hides in the text. */
  inRootHeading: boolean;
}

/** Renders the section root itself (not just its children): CSS depends on it
 * arriving as `.section-body > .uslm-section`, e.g. to hide the section's own
 * `<num>`/`<heading>` (already the page's `<h1>`). */
export function render(fragment: UslmElement, opts: RenderOptions): string {
  const context: RenderContext = {
    ...opts,
    root: fragment,
    footnotes: collectFootnotes(fragment),
    inRootHeading: false,
  };
  return renderElement(fragment, context, 0);
}

function renderElement(el: UslmElement, opts: RenderContext, depth: number): string {
  const tag = tagOf(el);
  if (tag.includes(":") || SKIP_TAGS.has(tag)) return "";

  const elDepth = LEVEL_TAGS.has(tag) ? depth + 1 : depth;

  if (tag === "heading") {
    // A subsection's heading is an `<h2>`: the section's own heading is the
    // page's `<h1>`, and the copy of it rendered here is hidden. One level per
    // rung below that, capped at `<h6>`.
    const level = Math.min(Math.max(depth, 2), 6);
    return wrapTag(`h${level}`, el, opts, elDepth, ["uslm-heading"]);
  }
  if (tag === "ref") return isFootnoteRef(el) ? renderFootnoteRef(el, opts) : renderRef(el, opts);
  // Before the contextual test: a footnote's body is a `<note>` in USLM 1.x.
  if (isFootnote(el)) return renderFootnote(el, opts, elDepth);
  if (CONTEXTUAL_TAGS.has(tag) && inRunningProse(el)) {
    return wrapTag("span", el, opts, elDepth, [`uslm-${tag}`, "uslm-inlined"]);
  }
  // Statutory text quoted by an amending act, as its own block. `<blockquote>`
  // rather than a `<div>`, so that the boundary between the law in force and
  // the words an amendment is moving around is carried by the markup and not
  // only by the rule down its left edge (ADR-0054). A `<section>` inside one is
  // not a section (ADR-0005) — it renders here, with its own number and
  // heading, inside the quotation that owns it.
  if (QUOTE_TAGS.has(tag)) return wrapTag("blockquote", el, opts, elDepth, [`uslm-${tag}`]);
  // `depth === 1` is a direct child of the section root — the section's own
  // apparatus, as against a note hanging off a subsection deeper down. Only
  // that one is named, and only when the caller asked (`RenderOptions.anchors`).
  if (tag === "sourceCredit") {
    const id = opts.anchors && depth === 1 ? SOURCE_ANCHOR : null;
    return wrapDetails(el, opts, elDepth, "uslm-sourceCredit", "Source", id);
  }
  if (tag === "notes") {
    const id = opts.anchors && depth === 1 ? NOTES_ANCHOR : null;
    return wrapDetails(el, opts, elDepth, "uslm-notes", "Notes", id);
  }
  if (tag === "br") return "<br/>";
  if (tag === "table") return renderTable(el, opts, elDepth);
  if (tag in TABLE_TAGS) return wrapTag(TABLE_TAGS[tag], el, opts, elDepth, [`uslm-${tag}`]);
  if (tag in INLINE_TAGS) return wrapTag(INLINE_TAGS[tag], el, opts, elDepth, [`uslm-${tag}`]);
  if (tag === "num") return wrapTag("span", el, opts, elDepth, ["uslm-num"]);
  if (PARAGRAPH_TAGS.has(tag)) return wrapTag("p", el, opts, elDepth, [`uslm-${tag}`]);

  // ADR-0015: a `<div>` fallback for every element this table does not name.
  // A level below the section root also carries `prov`, which is the whole of
  // what the stylesheet needs to know to build the (a)/(1)/(A)/(i) ladder: one
  // step of indent per nesting, numbers hanging into it. The class is emitted
  // here rather than the stylesheet enumerating `uslm-subsection`,
  // `uslm-paragraph` and the rest, because `LEVEL_TAGS` is already that list
  // and architecture rule 5 keeps USLM element names in this module.
  //
  // `depth > 0` excludes the fragment's own root: the section is the column,
  // not a rung in it.
  const ladder = LEVEL_TAGS.has(tag) && depth > 0 ? ["prov"] : [];
  return wrapTag("div", el, opts, elDepth, [`uslm-${tag}`, ...ladder]);
}

/**
 * A table, inside a region a keyboard can reach.
 *
 * Wide tables scroll sideways inside themselves rather than pushing the page
 * sideways (`site.scss`). A scrollable box that nothing can focus is
 * unreachable without a pointer — axe's `scrollable-region-focusable`, and one
 * of the two instances already on `docs/a11y/known-violations.json`. The
 * wrapper is the fix and it ships with the table rather than after it.
 *
 * The region is named from the table's own `<caption>` where there is one; the
 * bare "Table" is the fallback for USLM 1.x, which writes none.
 */
function renderTable(el: UslmElement, opts: RenderContext, depth: number): string {
  const table = wrapTag("table", el, opts, depth, ["uslm-table"]);
  const label = captionText(el) || "Table";
  return (
    `<div class="uslm-tablewrap" role="region" tabindex="0" ` +
    `aria-label="${escapeAttr(label)}">${table}</div>`
  );
}

function captionText(table: UslmElement): string {
  for (let i = 0; i < table.childNodes.length; i++) {
    const node = table.childNodes[i];
    if (node.nodeType !== ELEMENT_NODE) continue;
    const child = node as UslmElement;
    if (tagOf(child) === "caption") return normalizeSpace(inlineText(child));
  }
  return "";
}

function renderChildren(el: UslmElement, opts: RenderContext, depth: number): string {
  const isRoot = el === opts.root;
  // The footnotes of the text are listed once, after the text: before the
  // root's source credit or notes, or last where it has neither.
  let list = isRoot ? footnotesDisclosure(opts, depth) : "";
  let out = "";
  for (let i = 0; i < el.childNodes.length; i++) {
    const node = el.childNodes[i];
    if (node.nodeType === ELEMENT_NODE) {
      const child = node as UslmElement;
      const tag = tagOf(child);
      if (list && APPARATUS_TAGS.has(tag)) {
        out += list;
        list = "";
      }
      const rootHeading = isRoot && tag === "heading";
      if (rootHeading) opts.inRootHeading = true;
      out += renderElement(child, opts, depth);
      if (rootHeading) opts.inRootHeading = false;
    } else if (node.nodeType === TEXT_NODE) {
      out += escapeText(node.nodeValue ?? "");
    }
  }
  return out + list;
}

function wrapTag(
  htmlTag: string,
  el: UslmElement,
  opts: RenderContext,
  childDepth: number,
  extraClasses: string[],
): string {
  const identifier = el.getAttribute("identifier");
  const classes = [...extraClasses];
  const sourceClass = el.getAttribute("class");
  if (sourceClass) classes.push(sourceClass);
  if (identifier && identifier === opts.target) classes.push("target");

  const attrs = [`class="${escapeAttr(classes.join(" "))}"`];
  if (identifier) attrs.push(`id="${escapeAttr(identifier)}"`);
  // ADR-0015: `@style` copied through verbatim. USLM's own values (e.g.
  // `-uslm-lc:I80`) are not real CSS declarations; a browser silently ignores
  // whatever it does not recognize, so this is inert rather than harmful.
  const style = el.getAttribute("style");
  if (style) attrs.push(`style="${escapeAttr(style)}"`);

  const inner = renderChildren(el, opts, childDepth);
  return `<${htmlTag} ${attrs.join(" ")}>${inner}</${htmlTag}>`;
}

function wrapDetails(
  el: UslmElement,
  opts: RenderContext,
  depth: number,
  className: string,
  summary: string,
  id: string | null = null,
): string {
  // No JS (Day 4): `<details>` toggles natively. Rendered without the `open`
  // attribute — closed is the honest default everywhere — and `site.scss`
  // forces the content visible on desktop viewports only, per the spec
  // ("open by default on desktop, closed on mobile").
  const sourceClass = el.getAttribute("class");
  const classes = ["uslm-details", className, ...(sourceClass ? [sourceClass] : [])];
  const inner = renderChildren(el, opts, depth);
  const idAttr = id ? ` id="${escapeAttr(id)}"` : "";
  // A footnote inside the source credit or the notes is listed at the end of
  // that block, under a label, since the block has a summary of its own.
  const own = opts.footnotes.all.filter((note) => note.owner === el);
  const list = own.length
    ? `<p class="fnlist__label">Footnotes</p>${footnoteList(own, opts, depth)}`
    : "";
  return (
    `<details class="${escapeAttr(classes.join(" "))}"${idAttr}>` +
    `<summary>${escapeText(summary)}</summary>${inner}${list}</details>`
  );
}

/* ---------------------------------------------------------------- footnotes
 *
 * A footnote of the Code is two elements side by side: a marker,
 * `<ref class="footnoteRef" idref="fn002001">1</ref>`, and the note itself,
 * `<note type="footnote" id="fn002001">` in USLM 1.x and `<footnote>` in 2.x.
 * The note follows the first marker that names it, in the middle of the
 * sentence; a later marker of the same note stands alone.
 *
 * On the page (ADR-0113) the marker is a superscript button and the note,
 * still where the source has it, is a `popover` the button opens. The notes of
 * the text are listed again after the text, in a disclosure. The text stream
 * (ADR-0101) is unchanged: the marker and the note keep their text nodes in
 * document order, and the list is inside a `<details>`, which the stream
 * leaves out.
 */

/** The class of the two kinds of element a reader operates or reads a footnote
 *  by: the marker and the note. */
export const FOOTNOTE_CLASSES = { marker: "fnref", note: "fn" } as const;

interface Footnote {
  el: UslmElement;
  /** Its place among the fragment's footnotes, from 1. The page's ids are
   *  built from it: the source's own ids are unique in a title, and a hover
   *  card puts a second title's text into the page. */
  index: number;
  /** The number the source prints for it. */
  num: string;
  /** Its words without the number. */
  text: string;
  /** The source credit or notes element it sits in, or null in the text. */
  owner: UslmElement | null;
  /** How many markers name it. */
  markers: number;
}

interface Footnotes {
  all: Footnote[];
  /** A note's element, or a marker's, to the footnote. */
  of: Map<UslmNode, Footnote>;
  /** A marker's place among the markers of its footnote, from 1. */
  ordinal: Map<UslmNode, number>;
}

function isFootnote(el: UslmElement): boolean {
  const tag = tagOf(el);
  return tag === "footnote" || (tag === "note" && el.getAttribute("type") === "footnote");
}

function isFootnoteRef(el: UslmElement): boolean {
  return (
    tagOf(el) === "ref" && (el.getAttribute("class") ?? "").split(/\s+/u).includes("footnoteRef")
  );
}

function collectFootnotes(fragment: UslmElement): Footnotes {
  const all: Footnote[] = [];
  const of = new Map<UslmNode, Footnote>();
  const ordinal = new Map<UslmNode, number>();
  const byId = new Map<string, Footnote>();
  const markers: UslmElement[] = [];

  const visit = (el: UslmElement, owner: UslmElement | null): void => {
    const tag = tagOf(el);
    if (tag.includes(":") || SKIP_TAGS.has(tag)) return;
    if (isFootnoteRef(el)) {
      markers.push(el);
      return;
    }
    if (isFootnote(el)) {
      const num = firstChild(el, "num");
      const note: Footnote = {
        el,
        index: all.length + 1,
        num: num ? normalizeSpace(inlineText(num)) : "",
        text: normalizeSpace(inlineText(el, num)),
        owner,
        markers: 0,
      };
      all.push(note);
      of.set(el, note);
      const id = el.getAttribute("id");
      if (id && !byId.has(id)) byId.set(id, note);
      return;
    }
    const inside = APPARATUS_TAGS.has(tag) ? el : owner;
    for (let i = 0; i < el.childNodes.length; i++) {
      const child = el.childNodes[i];
      if (child.nodeType === ELEMENT_NODE) visit(child as UslmElement, inside);
    }
  };
  visit(fragment, null);

  for (const marker of markers) {
    // By `@idref`, and failing that by position: the note a marker introduces
    // is the element after it.
    const next = marker.nextSibling;
    const note =
      byId.get(marker.getAttribute("idref") ?? "") ??
      (next?.nodeType === ELEMENT_NODE ? of.get(next) : undefined);
    if (!note) continue;
    note.markers += 1;
    of.set(marker, note);
    ordinal.set(marker, note.markers);
  }
  return { all, of, ordinal };
}

function firstChild(el: UslmElement, tag: string): UslmElement | null {
  for (let i = 0; i < el.childNodes.length; i++) {
    const node = el.childNodes[i];
    if (node.nodeType === ELEMENT_NODE && tagOf(node as UslmElement) === tag) {
      return node as UslmElement;
    }
  }
  return null;
}

/** The `id` of a footnote's row in the list, of its note in the text, and of
 *  each of its markers. */
const footnoteIds = {
  row: (note: Footnote) => `footnote-${note.index}`,
  note: (note: Footnote) => `footnote-${note.index}-text`,
  marker: (note: Footnote, ordinal: number) =>
    `footnote-${note.index}-ref${ordinal > 1 ? `-${ordinal}` : ""}`,
};

/** What a marker is called, to a reader who cannot see that it is raised. */
function footnoteName(note: Footnote, marker: string): string {
  const num = note.num || normalizeSpace(marker);
  return num ? `Footnote ${num}` : "Footnote";
}

function renderFootnoteRef(el: UslmElement, opts: RenderContext): string {
  const text = renderChildren(el, opts, 0);
  const note = opts.footnotes.of.get(el);
  // A button where the page can name the note it opens: `anchors` says the
  // ids are this document's alone, and the root's own heading is hidden on a
  // section page, where the `<h1>` carries the marker (`sectionHeading`).
  if (!note || !opts.anchors || opts.inRootHeading) {
    return `<sup class="${FOOTNOTE_CLASSES.marker}">${text}</sup>`;
  }
  const ordinal = opts.footnotes.ordinal.get(el) ?? 1;
  // The note is the button's description, so a screen reader that says
  // "Footnote 1, button" goes on to read it. `title` is the same text for a
  // pointer in a browser where `FootnoteHover`'s script does not run; the
  // script takes it off the marker it opens a card for.
  const title = note.text ? ` title="${escapeAttr(note.text)}"` : "";
  return (
    `<sup class="${FOOTNOTE_CLASSES.marker}"><button type="button"` +
    ` id="${footnoteIds.marker(note, ordinal)}" popovertarget="${footnoteIds.note(note)}"` +
    ` aria-label="${escapeAttr(footnoteName(note, inlineText(el)))}"` +
    ` aria-describedby="${footnoteIds.note(note)}"${title}>${text}</button></sup>`
  );
}

function renderFootnote(el: UslmElement, opts: RenderContext, depth: number): string {
  const inner = renderChildren(el, opts, depth);
  const note = opts.footnotes.of.get(el);
  if (!note || !opts.anchors || opts.inRootHeading || note.markers === 0) {
    return `<span class="${FOOTNOTE_CLASSES.note}" hidden>${inner}</span>`;
  }
  // No `aria-label`: the markers name this element as their description, and
  // a label would be read in place of the note's words.
  return (
    `<span class="${FOOTNOTE_CLASSES.note}" id="${footnoteIds.note(note)}" popover role="note">` +
    `${inner}</span>`
  );
}

/** `a`, `b`, … for the links from a note back to each of its markers. */
function markerLetter(ordinal: number): string {
  return ordinal <= 26 ? String.fromCharCode(96 + ordinal) : String(ordinal);
}

function footnoteList(notes: Footnote[], opts: RenderContext, depth: number): string {
  const rows = notes.map((note) => {
    const name = footnoteName(note, "").toLowerCase();
    let back = "";
    if (opts.anchors && note.markers === 1) {
      back =
        ` <a class="fnlist__back" href="#${footnoteIds.marker(note, 1)}"` +
        ` aria-label="Back to ${escapeAttr(name)} in the text">↩</a>`;
    } else if (opts.anchors && note.markers > 1) {
      const links = Array.from({ length: note.markers }, (_, i) => i + 1).map(
        (ordinal) =>
          `<a class="fnlist__back" href="#${footnoteIds.marker(note, ordinal)}"` +
          ` aria-label="Back to ${escapeAttr(name)} in the text, marker ${ordinal} of ${note.markers}">` +
          `${markerLetter(ordinal)}</a>`,
      );
      back = ` <span class="fnlist__backs"><span aria-hidden="true">↩</span> ${links.join(" ")}</span>`;
    }
    const id = opts.anchors ? ` id="${footnoteIds.row(note)}"` : "";
    return `<li class="fnlist__item"${id}>${renderChildren(note.el, opts, depth)}${back}</li>`;
  });
  return `<ul class="fnlist" role="list">${rows.join("")}</ul>`;
}

/** The footnotes of the text, as the third disclosure of a section. Empty when
 *  the text has none. */
function footnotesDisclosure(opts: RenderContext, depth: number): string {
  const own = opts.footnotes.all.filter((note) => note.owner === null);
  if (own.length === 0) return "";
  const id = opts.anchors ? ` id="${FOOTNOTES_ANCHOR}"` : "";
  return (
    `<details class="uslm-details uslm-footnotes"${id}>` +
    `<summary>Footnotes</summary>${footnoteList(own, opts, depth)}</details>`
  );
}

/** A section's heading where it carries a footnote, for the page's `<h1>`. */
export interface SectionHeading {
  /** The heading's words, without the marker or the note. */
  text: string;
  /** The same words as HTML, with each marker and the note it opens. */
  html: string;
}

/**
 * The heading of a section whose heading carries a footnote, or null where it
 * carries none.
 *
 * `text` is the heading's words alone, which is also what the API's `heading`
 * holds (the parser layer's `_label`). `html` is what a section page prints as
 * its `<h1>`: the words, and each footnote as `render` writes one in the text,
 * a marker that opens the note beside it. The marker and the note take the
 * ids `render` leaves off the hidden copy of the heading, so the list's links
 * back and a later marker of the same note arrive here. Pass the options
 * `render` was given; without `anchors` a marker is the number alone.
 */
export function sectionHeading(
  fragment: UslmElement,
  opts: RenderOptions = { target: null, release: null, labels: {} },
): SectionHeading | null {
  const heading = firstChild(fragment, "heading");
  if (!heading) return null;
  const context: RenderContext = {
    ...opts,
    root: fragment,
    footnotes: collectFootnotes(fragment),
    inRootHeading: false,
  };
  let found = false;
  let text = "";
  let html = "";
  const visit = (el: UslmElement): void => {
    for (let i = 0; i < el.childNodes.length; i++) {
      const node = el.childNodes[i];
      if (node.nodeType === TEXT_NODE) {
        text += node.nodeValue ?? "";
        html += escapeText(node.nodeValue ?? "");
        continue;
      }
      if (node.nodeType !== ELEMENT_NODE) continue;
      const child = node as UslmElement;
      const tag = tagOf(child);
      if (tag.includes(":") || SKIP_TAGS.has(tag)) continue;
      if (isFootnote(child)) {
        found = true;
        html += renderFootnote(child, context, 0);
      } else if (isFootnoteRef(child)) {
        found = true;
        html += renderFootnoteRef(child, context);
      } else {
        visit(child);
      }
    }
  };
  visit(heading);
  return found ? { text: normalizeSpace(text), html: html.trim() } : null;
}

function renderRef(el: UslmElement, opts: RenderContext): string {
  const href = el.getAttribute("href") ?? "";
  const resolved = resolveRef(href, opts.release, opts.labels);
  const text = renderChildren(el, opts, 0);

  if (!resolved.href) {
    return `<span class="uslm-ref-plain">${text}</span>`;
  }
  const title = resolved.title ? ` title="${escapeAttr(resolved.title)}"` : "";
  const external = /^https?:\/\//u.test(resolved.href);
  // A cross reference opens in a new tab, so that following one does not cost
  // the reader the provision they were reading — the case this is for is
  // "what does § 1531 say", asked in the middle of a sentence, and the answer
  // is useless if getting it means losing the sentence.
  //
  // Baked into the HTML rather than applied by script, because these pages are
  // served from a shared cache (ADR-0018) and cannot vary per reader. That
  // makes new-tab the behaviour with scripting off, which is the right default
  // to fail to; `data-newtab` is the handle the reader's preference uses to
  // take it back off again (`Base.astro`).
  //
  // `rel="noopener"` is not optional next to `target="_blank"`: without it the
  // opened page gets a live `window.opener` handle on this one. It is written
  // once here rather than appended to the external case's `rel`, because two
  // `rel` attributes on one tag is invalid HTML and the second is discarded —
  // which would have silently dropped exactly the protection govinfo links
  // need most.
  const rel = external
    ? ' target="_blank" rel="noopener" data-newtab class="usa-link usa-link--external"'
    : ' target="_blank" rel="noopener" data-newtab';
  // `data-cite` marks a reference the hover-preview island handles;
  // `data-preview` is the URL the island fetches, built by `previewHref`
  // (`url.ts`, architecture rule 5) so the identifier is percent-encoded here
  // rather than composed in the island's inline script, which can import
  // nothing. Internal references only: there is nothing to preview at govinfo,
  // and an unresolvable ref is not a link at all.
  //
  // `title` stays. It is what a reader with no JavaScript gets, what a screen
  // reader announces (the card is `aria-hidden` — see `CitePreview.astro`), and
  // what shows on a touch device, where the card never opens by design.
  // The release rides along in the preview URL so a preview is read at the same
  // release point as the page quoting it. Without it, a section being read at
  // 119-99 would show its cross references as they stand today — quietly mixing
  // two vintages of the law, which is the one thing this whole project exists
  // to avoid.
  const cite = resolved.identifier
    ? ` data-cite="${escapeAttr(resolved.identifier)}"` +
      ` data-preview="${escapeAttr(previewHref(resolved.identifier, opts.release))}"`
    : "";
  // What the print stylesheet prints after the link text (ADR-0054). A
  // reference is the one thing on a printed page that stops working, and
  // `attr(href)` would print `/app/us/usc/…` — the reader's own prefix, which
  // is not the form worth writing down. `citationHref` is (`url.ts`): the bare
  // citation URL, carrying the release point so the printed reference resolves
  // to the same vintage as the page it was printed from. An external reference
  // already has a whole URL in its href and keeps it.
  const printUrl = resolved.identifier
    ? citationHref(resolved.identifier, opts.printRelease ?? opts.release)
    : resolved.href;
  return (
    `<a href="${escapeAttr(resolved.href)}"${title}${rel}${cite}` +
    ` data-print-url="${escapeAttr(printUrl)}">${text}</a>`
  );
}

/* ------------------------------------------------------------- text stream
 *
 * The section's text nodes in document order, nothing normalized (ADR-0101):
 * every text node `render` emits outside the source credit and the notes. It is
 * the string a layer's offsets count into. The parser layer builds the same
 * string from the same fragment (`ingest/base.py`, `text_stream`), and
 * `tests/textstream.test.ts` holds the two equal on every section of the
 * fixture title.
 */

/** The two disclosures `render` writes for a section's apparatus. Their text is
 * on the page and outside the stream. */
const APPARATUS_TAGS = new Set(["sourceCredit", "notes"]);

/** The class `render` gives each apparatus disclosure, for a script that has to
 * walk the rendered page and leave the same text out. */
export const APPARATUS_CLASSES = ["uslm-sourceCredit", "uslm-notes"] as const;

export interface TextStreamBlock {
  /** The element's `@identifier`, which is also its `id` on the page. */
  identifier: string;
  /** Offsets into `TextStream.text` in UTF-16 code units; `end` is exclusive. */
  start: number;
  end: number;
}

export interface TextStream {
  text: string;
  /** Every element that carries an `@identifier`, the section first. */
  blocks: TextStreamBlock[];
}

export function textStream(fragment: UslmElement): TextStream {
  let text = "";
  const blocks: TextStreamBlock[] = [];
  const visit = (el: UslmElement): void => {
    const tag = tagOf(el);
    if (tag.includes(":") || SKIP_TAGS.has(tag) || APPARATUS_TAGS.has(tag)) return;
    const identifier = el.getAttribute("identifier");
    const block = identifier ? { identifier, start: text.length, end: text.length } : null;
    if (block) blocks.push(block);
    for (let i = 0; i < el.childNodes.length; i++) {
      const node = el.childNodes[i];
      if (node.nodeType === ELEMENT_NODE) visit(node as UslmElement);
      else if (node.nodeType === TEXT_NODE) text += node.nodeValue ?? "";
    }
    if (block) block.end = text.length;
  };
  visit(fragment);
  return { text, blocks };
}

/* ----------------------------------------------------------- reading text
 *
 * The same document, as lines of text rather than HTML — what the diff view
 * needs (ADR-0026). A redline of raw XML shows a reader `<ref href="…">` churn
 * and regenerated `@id`s; a redline of *this* shows what the law now says.
 *
 * It lives here because deciding where one line of statutory text ends is a
 * USLM question — `<num>` and its `<chapeau>` are one line to a reader, a
 * `<paragraph>` under them is another — and this module is the only place
 * outside the parsers allowed to ask one (architecture rule 5).
 */

/** Elements that end the line being accumulated. Every level, plus the
 * apparatus that is visibly its own block but is not a level: notes, source
 * credit, quoted statutory text, table rows. Everything else — `<num>`,
 * `<heading>`, `<content>`, `<chapeau>`, `<ref>`, `<i>` — flows into the
 * current line, which is what makes "(a) In general.—The Secretary shall…"
 * come out as one line instead of four. */
const LINE_BREAK_TAGS = new Set([
  ...LEVEL_TAGS,
  // `<p>` is how a note's own paragraphs are marked up, and a note can be an
  // entire Executive Order. Without this, one of them is a single "line" and a
  // three-word amendment inside it redlines as a wall of text.
  "p",
  "notes",
  "note",
  "sourceCredit",
  "quotedContent",
  "quotedText",
  "table",
  "tr",
  "toc",
]);

const NOTE_TAGS = new Set(["notes", "note", "sourceCredit"]);

export type ReadingKind = "text" | "note";

export interface ReadingBlock {
  /** Outline depth, counted in levels — the diff view spends it as indentation
   * so a changed clause still reads at the depth it lives at. */
  depth: number;
  /** Statutory text, or the apparatus around it. The two are worth telling
   * apart in a redline: a changed note is not a changed law. */
  kind: ReadingKind;
  /** Whitespace-normalized. Two release points differ in indentation of the
   * source constantly and in meaning rarely; normalizing here is what keeps
   * reformatting out of the redline. */
  text: string;
  /**
   * `@identifier` of the nearest enclosing element that carries one, or null.
   *
   * The redline needs it to answer "which of these lines is the subsection I
   * asked about" (task B5): a provision-level comparison still shows the whole
   * section, so the only way to mark the part in question is to know which
   * lines belong to it. Inherited rather than per-element — a `<content>` under
   * `(c)(5)` has no identifier of its own and is part of it.
   */
  owner: string | null;
}

/** The fragment as the lines a reader reads, in document order. */
export function readingBlocks(fragment: UslmElement): ReadingBlock[] {
  const blocks: ReadingBlock[] = [];
  collectBlocks(fragment, 1, "text", blocks, fragment.getAttribute?.("identifier") ?? null);
  return blocks;
}

function collectBlocks(
  el: UslmElement,
  depth: number,
  kind: ReadingKind,
  out: ReadingBlock[],
  owner: string | null,
): void {
  let line = "";

  const flush = (): void => {
    const text = normalizeSpace(line);
    line = "";
    if (text) out.push({ depth, kind, text, owner });
  };

  for (let i = 0; i < el.childNodes.length; i++) {
    const node = el.childNodes[i];
    if (node.nodeType === TEXT_NODE) {
      line += node.nodeValue ?? "";
      continue;
    }
    if (node.nodeType !== ELEMENT_NODE) continue;

    const child = node as UslmElement;
    const tag = tagOf(child);
    if (tag.includes(":") || SKIP_TAGS.has(tag)) continue;

    if (CONTEXTUAL_TAGS.has(tag) && inRunningProse(child)) {
      // The same judgement the renderer makes, for the same reason: a `<note>`
      // that is a footnote marker inside a sentence is part of that sentence.
      // Left to `LINE_BREAK_TAGS` below it would flush, and one sentence would
      // redline as three blocks.
      line += inlineText(child);
    } else if (LINE_BREAK_TAGS.has(tag)) {
      // Flush *before* descending, and keep accumulating after: a
      // `<continuation>` that follows a nested paragraph belongs after that
      // paragraph, not merged into the line that introduced it.
      flush();
      collectBlocks(
        child,
        LEVEL_TAGS.has(tag) ? depth + 1 : depth,
        NOTE_TAGS.has(tag) ? "note" : kind,
        out,
        child.getAttribute?.("identifier") || owner,
      );
    } else if (tag in INLINE_TAGS || tag === "ref") {
      // Inline formatting is part of the word it sits in — `10<sup>3</sup>` is
      // one token, not two.
      line += inlineText(child);
    } else {
      // A `<num>`, a `<heading>`, a `<content>`: separate blocks in the render,
      // one line here, and the source is free to put no whitespace between
      // them — so `(a)` and its chapeau must not run together as `(a)Whoever`.
      line = join(line, inlineText(child));
    }
  }

  flush();
}

function join(left: string, right: string): string {
  if (!left || !right) return left + right;
  return /\s$/u.test(left) || /^\s/u.test(right) ? left + right : `${left} ${right}`;
}

function inlineText(el: UslmElement, except: UslmElement | null = null): string {
  let out = "";
  for (let i = 0; i < el.childNodes.length; i++) {
    const node = el.childNodes[i];
    if (node.nodeType === TEXT_NODE) {
      out += node.nodeValue ?? "";
    } else if (node.nodeType === ELEMENT_NODE && node !== except) {
      const child = node as UslmElement;
      const tag = tagOf(child);
      if (tag.includes(":") || SKIP_TAGS.has(tag)) continue;
      out += inlineText(child);
    }
  }
  return out;
}

function normalizeSpace(value: string): string {
  return value.replace(/\s+/gu, " ").trim();
}

/** Exported for the diff view (Day 4): a redline of raw XML source has to
 * escape the same way a rendered text node does. */
export function escapeHtml(value: string): string {
  return value.replace(/&/gu, "&amp;").replace(/</gu, "&lt;").replace(/>/gu, "&gt;");
}

function escapeText(value: string): string {
  return escapeHtml(value);
}

function escapeAttr(value: string): string {
  return escapeText(value).replace(/"/gu, "&quot;");
}

/**
 * A search highlight fragment, made safe to put in `set:html`.
 *
 * OpenSearch's highlighter wraps matched terms in `<em>` and **does not escape
 * the field content around them** — it returns the stored text as it was
 * indexed. So the fragment is not trusted markup, it is untrusted text with two
 * known tags in it, and the safe reading is exactly that: escape everything,
 * then put back the one pair of tags the highlighter is documented to add.
 *
 * Not currently exploitable, and that is a property of the indexer rather than
 * of this page: `ingest/search_sync.strip_xml_tags` removes markup before
 * indexing and never decodes entities, so no raw `<` reaches the index today.
 * One change to that function and it would — which is the whole reason this
 * escapes at the boundary rather than trusting the pipeline to stay as it is.
 */
export function highlightHtml(fragment: string): string {
  return escapeHtml(fragment)
    .replace(/&lt;em&gt;/gu, "<em>")
    .replace(/&lt;\/em&gt;/gu, "</em>");
}

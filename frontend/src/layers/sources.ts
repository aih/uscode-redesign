/**
 * The `sources` layer as the reader shows it (ADR-0103): which source gets
 * which key and mark, what the legend lists, what a card says about a passage,
 * and the table of sources by provision. No DOM here: `view.ts` draws what
 * this computes, and the tests read it directly.
 *
 * Every sentence about what an Act did is the Code's own: a note paragraph or
 * a footnote, quoted from the layer's `refs`.
 */

import type { MarkRange } from "./engine";
import type { Layer, LayerRef, LayerSpan, SpanBasis, SpanKind } from "./format";

/** Tint and line pairs for the Acts that amended the section. A section with
 *  more amending Acts than this repeats the pairs; the keys stay unique. */
export const SLOTS = 6;

/** The statutes site, which serves an Act by the identifier a layer names. */
export const STATUTES_SITE = "https://statutes.linkedlegislation.org";

/** The source id used for words whose source is not determined. */
export const OPEN = "open";

export type Role = "base" | "amending" | "editors" | "open" | "unused";

export interface SourceEntry {
  id: string;
  role: Role;
  /** The short key printed beside a mark: `1974`, `1976a`, `Ed.`, `?`. */
  key: string;
  /** 1 to `SLOTS` for an amending Act, null otherwise. */
  slot: number | null;
  label: string;
  title: string | null;
  stat: string | null;
  /** `Dec. 31, 1974`. */
  date: string | null;
  /** The Act on the statutes site. */
  href: string | null;
  /** Characters of the section's text attributed to it, white space left out. */
  characters: number;
  /** Its passages, in the order of the text. */
  runs: Run[];
  /** The note paragraphs and footnotes that say what it did: those its spans
   *  cite, or, for an Act with none, those among the layer's that name it. */
  notes: string[];
  /** Every one of its words is a change the editors made under it. */
  under: boolean;
  /** One sentence on its part in the section, where the notes do not say. */
  summary: string | null;
}

/** A passage: spans of one source and one kind with nothing between them but
 *  white space and words the page does not display. `spans` are their
 *  positions in the layer. */
export interface Run {
  source: string;
  kind: SpanKind;
  spans: number[];
}

export interface SourcesModel {
  layer: Layer;
  /** The legend's order: the base Act, the amending Acts by date, the editors,
   *  words not determined, then Acts named for the section with no words in it. */
  entries: SourceEntry[];
  byId: Map<string, SourceEntry>;
  /** Where each span starts in the text. */
  starts: number[];
  runs: Run[];
  /** The run each span is part of, or -1 for a span of white space and for a
   *  span the page does not display. */
  runOf: number[];
}

export interface ViewOptions {
  /** Mark the base Act's words too. */
  base: boolean;
  /** Mark the editors' words and the changes they made under a law. */
  editorial: boolean;
  /** Mark one source alone: an entry's id. */
  only: string | null;
}

export const DEFAULT_OPTIONS: ViewOptions = { base: false, editorial: true, only: null };

const EDITORS =
  "Words the Code’s editors supplied: the section number, headings an Act did not write, and references in the Code’s form.";

const visible = (text: string): number => text.replace(/\s+/gu, "").length;

function sourceOf(span: LayerSpan): string {
  return span.s ?? OPEN;
}

const MONTHS = ["Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."];

/** `1974-12-31` as `Dec. 31, 1974`, the form the Code's source credits use. */
export function dateLabel(enacted: string | null | undefined): string | null {
  const parts = enacted?.match(/^(\d{4})-(\d{2})-(\d{2})$/u);
  if (!parts) return null;
  const month = MONTHS[Number(parts[2]) - 1];
  return month ? `${month} ${Number(parts[3])}, ${parts[1]}` : null;
}

/** `1974-12-31` as `1974`. */
function yearKey(enacted: string | undefined): string | null {
  return enacted?.match(/^(\d{4})-/u)?.[1] ?? null;
}

/**
 * `displayed` says whether the page displays a span's words. The section's
 * number and heading are in the section's text and the page prints them in its
 * `<h1>` instead. A span that is not displayed counts toward its source and is
 * in no passage: it gets no mark, no card and no place among the steps.
 */
export function model(layer: Layer, displayed: (index: number) => boolean = () => true): SourcesModel {
  const characters = new Map<string, number>();
  const enactedCharacters = new Map<string, number>();
  const refs = new Map<string, string[]>();
  const starts: number[] = [];
  const runs: Run[] = [];
  const runOf: number[] = [];
  let at = 0;
  layer.spans.forEach((span, index) => {
    starts.push(at);
    at += span.t.length;
    const source = sourceOf(span);
    const count = visible(span.t);
    // White space belongs to no passage and ends none.
    if (count === 0) {
      runOf.push(-1);
      return;
    }
    characters.set(source, (characters.get(source) ?? 0) + count);
    if (span.k === "enacted") enactedCharacters.set(source, (enactedCharacters.get(source) ?? 0) + count);
    for (const key of [span.ref, span.sic]) {
      if (!key) continue;
      const held = refs.get(source) ?? [];
      if (!held.includes(key)) held.push(key);
      refs.set(source, held);
    }
    if (!displayed(index)) {
      runOf.push(-1);
      return;
    }
    const previous = runs[runs.length - 1];
    if (previous && previous.source === source && previous.kind === span.k) previous.spans.push(index);
    else runs.push({ source, kind: span.k, spans: [index] });
    runOf.push(runs.length - 1);
  });

  const laws = layer.sources.filter((source) => source.kind === "law");
  const most = (counts: Map<string, number>): string | null => {
    let best: string | null = null;
    for (const law of laws) {
      const count = counts.get(law.id) ?? 0;
      if (count > 0 && (best === null || count > (counts.get(best) ?? 0))) best = law.id;
    }
    return best;
  };
  // The base Act enacted the section. A section a later Act restated in full
  // has no enacted words, and the Act with the most words stands as the base.
  const base = most(enactedCharacters) ?? most(characters);

  const byDate = [...laws].sort(
    (a, b) => (a.enacted ?? "9999").localeCompare(b.enacted ?? "9999") || a.label.localeCompare(b.label),
  );
  const years = new Map<string, number>();
  for (const law of byDate) {
    const key = yearKey(law.enacted);
    if (key) years.set(key, (years.get(key) ?? 0) + 1);
  }
  const used = new Map<string, number>();
  const keys = new Map<string, string>();
  for (const law of byDate) {
    const year = yearKey(law.enacted);
    if (!year) {
      keys.set(law.id, law.label.replace(/^Pub\. L\. /u, ""));
    } else if ((years.get(year) ?? 0) > 1) {
      const seen = used.get(year) ?? 0;
      used.set(year, seen + 1);
      keys.set(law.id, `${year}${String.fromCharCode(97 + seen)}`);
    } else {
      keys.set(law.id, year);
    }
  }

  const entry = (id: string, role: Role, key: string, slot: number | null): SourceEntry => {
    const source = layer.sources.find((candidate) => candidate.id === id);
    const count = characters.get(id) ?? 0;
    const own = runs.filter((run) => run.source === id);
    const cited = refs.get(id) ?? [];
    const label = source?.label ?? "Source not determined";
    const naming =
      source?.kind === "law" ? Object.keys(layer.refs).filter((ref) => layer.refs[ref].text.includes(label)) : [];
    let summary: string | null = null;
    if (role === "open") summary = "Words whose source the Code’s notes do not settle.";
    else if (role === "editors") summary = EDITORS;
    else if (role === "unused") {
      summary = `${source?.in_credit ? "Named in the source credit" : "Named in the section’s notes"}. None of the present words are attributed to it.`;
    } else if (role === "base") {
      summary = enactedCharacters.get(id) ? "Enacted this section." : "Supplied most of the section’s present words.";
    }
    return {
      id,
      role,
      key,
      slot,
      label,
      title: source?.title ?? null,
      stat: source?.stat ?? null,
      date: dateLabel(source?.enacted),
      href: source?.href ? `${STATUTES_SITE}${source.href}` : null,
      characters: count,
      runs: own,
      notes: cited.length > 0 ? cited : naming,
      under: own.length > 0 && own.every((run) => run.kind === "editorial-under-law"),
      summary,
    };
  };

  const entries: SourceEntry[] = [];
  if (base) entries.push(entry(base, "base", keys.get(base) ?? "", null));
  let slot = 0;
  for (const law of byDate) {
    if (law.id === base || !(characters.get(law.id) ?? 0)) continue;
    entries.push(entry(law.id, "amending", keys.get(law.id) ?? "", (slot % SLOTS) + 1));
    slot += 1;
  }
  for (const source of layer.sources) {
    if (source.kind === "editors" && (characters.get(source.id) ?? 0) > 0) {
      entries.push(entry(source.id, "editors", "Ed.", null));
    }
  }
  if ((characters.get(OPEN) ?? 0) > 0) entries.push(entry(OPEN, "open", "?", null));
  for (const law of byDate) {
    if (law.id !== base && !(characters.get(law.id) ?? 0)) {
      entries.push(entry(law.id, "unused", keys.get(law.id) ?? "", null));
    }
  }
  return { layer, entries, byId: new Map(entries.map((item) => [item.id, item])), starts, runs, runOf };
}

/** The classes of the mark over a span, or null where the span is unmarked. */
export function markClass(view: SourcesModel, index: number, options: ViewOptions): string | null {
  const span = view.layer.spans[index];
  if (view.runOf[index] < 0) return null;
  const source = sourceOf(span);
  if (options.only !== null && options.only !== source) return null;
  const entry = view.byId.get(source);
  const alone = options.only !== null;
  const classes = ["lyr"];
  if (source === OPEN || span.k === "open") {
    classes.push("lyr--open");
  } else if (span.k === "editorial" || span.k === "editorial-under-law") {
    if (!options.editorial && !alone) return span.sic ? "lyr lyr--sic" : null;
    if (span.k === "editorial-under-law" && entry?.slot) classes.push(`lyr--t${entry.slot}`, "lyr--under");
    else classes.push("lyr--ed");
  } else if (entry?.role === "base") {
    if (!options.base && !alone) return span.sic ? "lyr lyr--sic" : null;
    classes.push("lyr--base");
  } else if (entry?.slot) {
    classes.push(`lyr--t${entry.slot}`);
  } else {
    classes.push("lyr--open");
  }
  if (span.sic) classes.push("lyr--sic");
  return classes.join(" ");
}

/** The classes of an entry's sample in the legend. */
export function sampleClass(entry: SourceEntry): string {
  if (entry.role === "base") return "lyr lyr--base";
  if (entry.role === "editors") return "lyr lyr--ed";
  if (entry.slot) return `lyr lyr--t${entry.slot}${entry.under ? " lyr--under" : ""}`;
  if (entry.role === "open") return "lyr lyr--open";
  return "lyr lyr--none";
}

/** The ranges to mark, one for each marked span. `data-i` is the span's
 *  position in the layer and `data-s` its source. */
export function markRanges(view: SourcesModel, options: ViewOptions = DEFAULT_OPTIONS): MarkRange[] {
  const ranges: MarkRange[] = [];
  view.layer.spans.forEach((span, index) => {
    const classes = markClass(view, index, options);
    if (classes === null) return;
    ranges.push({
      start: view.starts[index],
      end: view.starts[index] + span.t.length,
      attributes: { class: classes, "data-i": String(index), "data-s": sourceOf(span) },
    });
  });
  return ranges;
}

// ------------------------------------------------------------------ wording

/** What a card says of a passage's kind, where the name of its source does
 *  not already say it. */
const KIND: Partial<Record<SpanKind, string>> = {
  enacted: "Words of the Act that enacted this section.",
  "editorial-under-law": "Changed by the Code’s editors to carry out a law that did not amend the text.",
};

/** The same, as the table of sources by provision says it. */
const KIND_WORD: Record<SpanKind, string> = {
  enacted: "enacted",
  amendment: "amendment",
  editorial: "editors’ words",
  "editorial-under-law": "editors’ change under this law",
  open: "not determined",
};

const BASIS: Record<SpanBasis, string> = {
  credit: "the section’s source credit",
  note: "a note of the Code",
  footnote: "a footnote of the Code",
  statute: "a comparison with the text of the Act",
  form: "the form of the Code: a section number, or a citation in brackets",
};

export function kindSentence(kind: SpanKind): string | null {
  return KIND[kind] ?? null;
}

export function kindWord(kind: SpanKind): string {
  return KIND_WORD[kind];
}

/** `Rests on the section’s source credit.` */
export function basisSentence(basis: SpanBasis): string {
  return `Rests on ${BASIS[basis]}.`;
}

export interface CardRef {
  key: string;
  /** The note's heading (`Amendments`), or `Footnote`. */
  heading: string;
  text: string;
  /** A note is on the page, under the section's notes. */
  onPage: boolean;
}

export function refOf(layer: Layer, key: string | null | undefined): CardRef | null {
  if (!key) return null;
  const ref: LayerRef | undefined = layer.refs[key];
  if (!ref) return null;
  return {
    key,
    heading: ref.kind === "footnote" ? "Footnote" : (ref.heading ?? "Note"),
    text: ref.text,
    onPage: ref.kind === "note",
  };
}

export interface Card {
  /** The source's id, as the legend has it. */
  source: string;
  key: string;
  label: string;
  title: string | null;
  stat: string | null;
  date: string | null;
  href: string | null;
  /** A sentence on the passage's kind, for the kinds that have one. */
  kind: string | null;
  basis: string;
  /** The note paragraph or footnote that states the attribution. */
  ref: CardRef | null;
  /** The Act's words that these words stand in place of. */
  original: string | null;
  /** The note or footnote recording an error in the statute at these words. */
  error: CardRef | null;
  /** The passage's place among its source's: 1 of 3. */
  position: number;
  of: number;
}

/** What the card over a span says. */
export function card(view: SourcesModel, index: number): Card {
  const span = view.layer.spans[index];
  const source = sourceOf(span);
  const entry = view.byId.get(source);
  const run = view.runs[view.runOf[index]];
  return {
    source,
    key: entry?.key ?? "?",
    label: entry?.label ?? "Source not determined",
    title: entry?.title ?? null,
    stat: entry?.stat ?? null,
    date: entry?.date ?? null,
    href: entry?.href ?? null,
    kind: kindSentence(span.k),
    basis: basisSentence(span.b),
    ref: refOf(view.layer, span.ref),
    original: span.orig ?? null,
    error: refOf(view.layer, span.sic),
    position: entry && run ? entry.runs.indexOf(run) + 1 : 0,
    of: entry?.runs.length ?? 0,
  };
}

/**
 * The passage after (`step` 1) or before (-1) a span among its source's, going
 * round at either end. With `from` null, the source's first or last passage.
 * Answers the passage's first span.
 */
export function stepRun(view: SourcesModel, source: string, from: number | null, step: 1 | -1): number | null {
  const entry = view.byId.get(source);
  if (!entry || entry.runs.length === 0) return null;
  const count = entry.runs.length;
  let at: number;
  if (from === null || view.runOf[from] < 0) {
    at = step === 1 ? 0 : count - 1;
  } else {
    const current = entry.runs.indexOf(view.runs[view.runOf[from]]);
    at = current < 0 ? 0 : (current + step + count) % count;
  }
  return entry.runs[at].spans[0];
}

// -------------------------------------------------- sources by provision

export interface ProvisionSource {
  source: string;
  key: string;
  label: string;
  kind: SpanKind;
  /** The notes and footnotes its spans in the provision cite. */
  refs: string[];
}

export interface ProvisionRow {
  /** The block's identifier, which is its element's `id` on the page. */
  id: string;
  /** `(a)(6)(A)`, or the section's citation for the section itself. */
  label: string;
  sources: ProvisionSource[];
}

/** `/us/usc/t20/s1681/a/6/A` under `/us/usc/t20/s1681` as `(a)(6)(A)`. */
export function provisionLabel(layer: Layer, id: string): string {
  if (id === layer.identifier) return layer.citation;
  const rest = id.startsWith(`${layer.identifier}/`) ? id.slice(layer.identifier.length + 1) : id;
  return rest
    .split("/")
    .map((part) => `(${part})`)
    .join("");
}

/**
 * One row for each provision that has text of its own: the text inside it and
 * outside the provisions it holds. A row lists each source of that text with
 * each kind it has there, in the order they first occur.
 */
export function byProvision(view: SourcesModel): ProvisionRow[] {
  const { layer } = view;
  // The deepest block at each offset: a later block inside an earlier one
  // takes the offsets it covers.
  const owner = new Int32Array(layer.text_length).fill(-1);
  layer.blocks.forEach((block, index) => {
    const end = Math.min(block.o + block.n, owner.length);
    for (let at = block.o; at < end; at += 1) owner[at] = index;
  });
  const rows: ProvisionRow[] = layer.blocks.map((block) => ({
    id: block.id,
    label: provisionLabel(layer, block.id),
    sources: [],
  }));
  layer.spans.forEach((span, index) => {
    const start = view.starts[index];
    const source = sourceOf(span);
    const entry = view.byId.get(source);
    const seen = new Set<number>();
    for (let offset = 0; offset < span.t.length; offset += 1) {
      const block = owner[start + offset];
      if (block < 0 || seen.has(block) || /\s/u.test(span.t[offset])) continue;
      seen.add(block);
      const held = rows[block].sources;
      let item = held.find((other) => other.source === source && other.kind === span.k);
      if (!item) {
        item = { source, key: entry?.key ?? "?", label: entry?.label ?? "Source not determined", kind: span.k, refs: [] };
        held.push(item);
      }
      for (const key of [span.ref, span.sic]) {
        if (key && !item.refs.includes(key)) item.refs.push(key);
      }
    }
  });
  return rows.filter((row) => row.sources.length > 0);
}

/** A passage's words for a label, cut to a length. */
export function excerpt(text: string, length = 60): string {
  const flat = text.replace(/\s+/gu, " ").trim();
  return flat.length <= length ? flat : `${flat.slice(0, length - 1).trimEnd()}…`;
}

/**
 * `usc-layer/1`: one document of data laid over one section's text (ADR-0101).
 * The JSON Schema is `provenance/schema/usc-layer-1.schema.json`.
 */

export interface LayerSource {
  id: string;
  kind: "law" | "editors";
  label: string;
  /** Where the Act's text came from: GPO's files, a scanned page, or none. */
  text?: "gpo" | "ocr" | "none";
  /** The Act's identifier on the statutes site, such as `/us/pl/92/318`. */
  href?: string;
  in_credit?: boolean;
  cited?: string[];
  /** The date of enactment, `YYYY-MM-DD`. */
  enacted?: string;
  title?: string;
  stat?: string;
}

export interface LayerRef {
  kind: "note" | "footnote";
  text: string;
  note?: number;
  p?: number;
  topic?: string;
  heading?: string;
  sha256?: string;
}

export interface LayerBlock {
  id: string;
  o: number;
  n: number;
}

export type SpanKind = "enacted" | "amendment" | "editorial" | "editorial-under-law" | "open";
export type SpanBasis = "credit" | "note" | "footnote" | "statute" | "form";

export interface LayerSpan {
  /** The span's text. The spans' `t`, joined in order, are the section's text. */
  t: string;
  /** A source id, or null where the source is not determined. */
  s: string | null;
  k: SpanKind;
  b: SpanBasis;
  /** The key in `refs` of the note paragraph or footnote that states it. */
  ref?: string;
  /** The Act's words that these words stand in place of. */
  orig?: string;
  /** The key in `refs` of a note or footnote recording an error in the statute here. */
  sic?: string;
}

export interface Layer {
  format: "usc-layer/1";
  layer: string;
  identifier: string;
  citation: string;
  content_hash: string;
  release: string;
  /** The text's length in UTF-16 code units. */
  text_length: number;
  /** SHA-256 of the text as UTF-8, in hexadecimal. */
  text_sha256: string;
  sources: LayerSource[];
  refs: Record<string, LayerRef>;
  blocks: LayerBlock[];
  spans: LayerSpan[];
  built: { pipeline: string; prompt: string; model: string };
}

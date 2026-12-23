import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { parseFragment, textStream } from "../src/lib/uslm";

/**
 * The text of built layers against the reader's text stream (ADR-0101).
 *
 * `scripts/layer_text.py` writes one line for each layer of the sets it is
 * given: the layer's `text_length` and `text_sha256`, the SHA-256 of its
 * spans' text, and the XML the Code site serves for the section. The reader's
 * `textStream` over that XML has to be the same string. It runs on request:
 *
 *     LAYER_TEXT=../data/layers/layer-text.jsonl npx vitest run tests/layertext.test.ts
 */
interface Line {
  set: string;
  identifier: string;
  text_length: number;
  text_sha256: string;
  spans_sha256: string;
  xml: string;
}

describe.runIf(process.env.LAYER_TEXT)("the layers of built sets", () => {
  it("each have the text the reader builds from the section's XML", () => {
    const lines = readFileSync(process.env.LAYER_TEXT as string, "utf8")
      .split("\n")
      .filter((line) => line.trim())
      .map((line) => JSON.parse(line) as Line);
    const differ: string[] = [];
    for (const line of lines) {
      const stream = textStream(parseFragment(line.xml));
      const sha256 = createHash("sha256").update(stream.text, "utf8").digest("hex");
      const same =
        stream.text.length === line.text_length && sha256 === line.text_sha256 && sha256 === line.spans_sha256;
      if (!same) differ.push(`${line.set} ${line.identifier}`);
    }
    console.log(`${lines.length} layers checked, ${differ.length} differ`);
    expect(lines.length).toBeGreaterThan(0);
    expect(differ).toEqual([]);
  }, 600_000);
});

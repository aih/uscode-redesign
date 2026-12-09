import { mkdtemp, rm, writeFile, mkdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { offeredPairs } from "../src/cli/precompute-diffs";
import type { DocumentDiff } from "../src/lib/diffdoc";
import {
  DiffMemo,
  DiffSource,
  decodeStoredDiff,
  encodeStoredDiff,
  envLimit,
  readStoredDiff,
  sourceInlineMax,
  storedDiffPath,
  writeStoredDiff,
} from "../src/lib/diffstore";
import type { DiffEnd } from "../src/lib/diffstore";
import type { VersionEntry } from "../src/lib/types";

const A = "a".repeat(64);
const B = "b".repeat(64);
const C = "c".repeat(64);

function diffOf(text: string): DocumentDiff {
  return {
    lines: [{ mark: "insert", depth: 0, kind: "text", spans: [{ mark: "insert", text }], owner: null }],
    changed: 0,
    inserted: 1,
    deleted: 0,
  } as DocumentDiff;
}

const SECTION = `<section xmlns="http://xml.house.gov/schemas/uslm/1.0" identifier="/us/usc/t0/s1"><num>§ 1.</num><heading>Test</heading><content><p>The rate is five percent.</p></content></section>`;
const AMENDED = SECTION.replace("five", "six");

describe("storedDiffPath", () => {
  it("files a pair under the format and the first two characters of the older hash", () => {
    expect(storedDiffPath("/d", A, B)).toBe(join("/d", "v1", "aa", `${A}.${B}.json.gz`));
  });

  it("refuses a hash that is not hex", () => {
    expect(storedDiffPath("/d", "../../etc", B)).toBeNull();
    expect(storedDiffPath("/d", A, "")).toBeNull();
  });
});

describe("the stored file", () => {
  it("round-trips a redline", async () => {
    const bytes = await encodeStoredDiff(A, B, diffOf("x"), "/us/usc/t0/s1");
    expect(await decodeStoredDiff(bytes, A, B)).toEqual(diffOf("x"));
  });

  it("is refused for another pair", async () => {
    const bytes = await encodeStoredDiff(A, B, diffOf("x"));
    expect(await decodeStoredDiff(bytes, A, C)).toBeNull();
    expect(await decodeStoredDiff(bytes, B, A)).toBeNull();
  });
});

describe("DiffMemo", () => {
  it("drops the least recently used redline past its budget", () => {
    const memo = new DiffMemo(10);
    memo.set("one", diffOf("12345"));
    memo.set("two", diffOf("12345"));
    expect(memo.get("one")).not.toBeNull(); // now the most recent
    memo.set("three", diffOf("12345"));
    expect(memo.get("two")).toBeNull();
    expect(memo.get("one")).not.toBeNull();
    expect(memo.get("three")).not.toBeNull();
    expect(memo.chars).toBe(10);
  });

  it("does not keep a redline larger than the whole budget", () => {
    const memo = new DiffMemo(4);
    memo.set("big", diffOf("12345"));
    expect(memo.size).toBe(0);
  });
});

describe("DiffSource", () => {
  let dir: string;
  beforeEach(async () => {
    dir = await mkdtemp(join(tmpdir(), "diffs-"));
  });
  afterEach(async () => {
    await rm(dir, { recursive: true, force: true });
  });

  const end = (xml: string, hash: string | null): DiffEnd => ({ xml, content_hash: hash });

  it("computes a pair under the cap, and answers it again from the memo", async () => {
    let computed = 0;
    const source = new DiffSource({
      dir,
      inlineMax: 1_000,
      memo: new DiffMemo(1_000),
      compute: () => {
        computed += 1;
        return diffOf("x");
      },
    });
    const first = await source.obtain(end(SECTION, A), end(AMENDED, B));
    const second = await source.obtain(end(SECTION, A), end(AMENDED, B));
    expect(first).toMatchObject({ kind: "diff", via: "computed" });
    expect(second).toMatchObject({ kind: "diff", via: "memo" });
    expect(computed).toBe(1);
  });

  it("builds the real redline with the default compute", async () => {
    const source = new DiffSource({ inlineMax: 10_000 });
    const outcome = await source.obtain(end(SECTION, A), end(AMENDED, B));
    expect(outcome.kind).toBe("diff");
    if (outcome.kind === "diff") expect(outcome.diff.changed).toBe(1);
  });

  it("computes nothing over the cap", async () => {
    const source = new DiffSource({
      dir,
      inlineMax: 100,
      compute: () => {
        throw new Error("computed over the cap");
      },
    });
    const outcome = await source.obtain(end(SECTION, A), end(AMENDED, B));
    expect(outcome).toEqual({ kind: "too-large", chars: SECTION.length + AMENDED.length, max: 100 });
  });

  it("counts one text once when the two hashes are equal", async () => {
    const source = new DiffSource({ inlineMax: SECTION.length });
    const outcome = await source.obtain(end(SECTION, A), end(SECTION, A));
    expect(outcome.kind).toBe("diff");
  });

  it("serves a stored redline over the cap", async () => {
    await writeStoredDiff(dir, A, B, diffOf("stored"));
    const source = new DiffSource({ dir, inlineMax: 100 });
    const outcome = await source.obtain(end(SECTION, A), end(AMENDED, B));
    expect(outcome).toMatchObject({ kind: "diff", via: "stored" });
    if (outcome.kind === "diff") expect(outcome.diff.lines[0].spans[0].text).toBe("stored");
  });

  it("treats an unreadable stored file as absent", async () => {
    const path = storedDiffPath(dir, A, B) as string;
    await mkdir(dirname(path), { recursive: true });
    await writeFile(path, "not gzip");
    expect(await readStoredDiff(dir, A, B)).toBeNull();
  });

  it("has no key without both hashes, and still applies the cap", async () => {
    const source = new DiffSource({ dir, inlineMax: 100 });
    expect((await source.obtain(end(SECTION, null), end(AMENDED, B))).kind).toBe("too-large");
  });
});

describe("limits", () => {
  it("reads a positive integer from the environment, or the default", () => {
    expect(envLimit("250000", 1)).toBe(250_000);
    expect(envLimit("", 7)).toBe(7);
    expect(envLimit("-3", 7)).toBe(7);
    expect(envLimit("1.5", 7)).toBe(7);
  });

  it("halves the cap for the source redline", () => {
    expect(sourceInlineMax(600_000)).toBe(300_000);
  });
});

describe("offeredPairs", () => {
  const entry = (hash: string, releases: string[], change_kind: string | null = "text") =>
    ({
      content_hash: hash,
      releases,
      first_seen: { label: releases[0] },
      change_kind,
      text_changed: change_kind === "text",
    }) as unknown as VersionEntry;

  it("pairs each text with the one before it", () => {
    const pairs = offeredPairs([entry(A, ["1"], "initial"), entry(B, ["2"]), entry(C, ["3"])]);
    expect(pairs.map(([a, b]) => [a.content_hash, b.content_hash])).toEqual([
      [A, B],
      [B, C],
    ]);
  });

  it("adds the pair Compare with… names past a notes-only entry", () => {
    const pairs = offeredPairs([entry(A, ["1"], "initial"), entry(B, ["2"]), entry(C, ["3"], "notes")]);
    const keys = pairs.map(([a, b]) => `${a.content_hash[0]}${b.content_hash[0]}`);
    expect(keys).toContain("ab");
    expect(keys).toContain("bc");
    expect(keys).toContain("ac");
  });
});

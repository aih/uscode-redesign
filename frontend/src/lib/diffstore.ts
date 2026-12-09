/**
 * Where the reader's redline comes from (ADR-0120): a memo in this process, a
 * file computed ahead of time, or `documentDiff` on the request — the last
 * only when the two texts are under a size cap.
 *
 * `documentDiff` runs on Node's one event loop. On 2026-12-09 the edge log
 * showed every reader request, fonts and `sw.js` included, waiting 10 to 30
 * seconds in bursts while the API answered in 30 ms; the requests in flight
 * were redlines of Title 42's largest sections. So:
 *
 *  1. **A memo.** Keyed on the two texts' `content_hash`es, which name the
 *     guid-stripped text (ADR-0007) and so decide the reading text and the
 *     redline. Least recently used, bounded by the characters it holds.
 *  2. **A store.** `DIFFS_DIR` holds redlines computed ahead of time by
 *     `src/cli/precompute-diffs.ts`, one gzipped JSON file per pair, at
 *     `{dir}/v1/{aa}/{from}.{to}.json.gz` (`storedDiffPath`).
 *  3. **A cap.** Two texts whose XML together is longer than
 *     `USC_DIFF_INLINE_MAX` characters (default `DEFAULT_INLINE_MAX`) are not
 *     diffed on a request. The page says so and links the version history.
 *
 * `v1` in the path is `DIFF_FORMAT`'s number. A change to `readingBlocks` or
 * to `documentDiff` that changes their output needs a new number, and the
 * store built again.
 */

import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { gunzip, gzip } from "node:zlib";
import { promisify } from "node:util";

import { documentDiff } from "./diffdoc";
import type { DocumentDiff } from "./diffdoc";
import { parseFragment, readingBlocks } from "./uslm";

const gunzipAsync = promisify(gunzip);
const gzipAsync = promisify(gzip);

export const DIFF_FORMAT = "usc-diff/1";
const FORMAT_DIR = "v1";

/** Characters of XML, both texts together, diffed on a request. Measured on
 *  the committed samples: a pair this size with 30% of its words changed
 *  takes 0.1 to 0.5 s in `documentDiff` on a development machine. */
export const DEFAULT_INLINE_MAX = 600_000;

/** The source redline (`?source=1`, `lib/xmlredline.ts`) costs two to five
 *  times the reading redline over the same pair, so its cap is half. */
export function sourceInlineMax(inlineMax: number): number {
  return Math.floor(inlineMax / 2);
}

/** Characters the memo holds, counted over the spans' text. */
export const DEFAULT_MEMO_CHARS = 32_000_000;

/** A positive integer from the environment, or the default. */
export function envLimit(value: string | undefined, fallback: number): number {
  if (!value) return fallback;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback;
}

/** The two ends of a comparison, as `Section` carries them. */
export interface DiffEnd {
  xml: string;
  content_hash?: string | null;
}

export type DiffOutcome =
  | { kind: "diff"; diff: DocumentDiff; via: "memo" | "stored" | "computed" }
  | { kind: "too-large"; chars: number; max: number };

const HASH = /^[0-9a-f]{16,128}$/u;

/** The file a redline from one text to another is stored at, or null when a
 *  hash is not one. */
export function storedDiffPath(dir: string, fromHash: string, toHash: string): string | null {
  if (!HASH.test(fromHash) || !HASH.test(toHash)) return null;
  return join(dir, FORMAT_DIR, fromHash.slice(0, 2), `${fromHash}.${toHash}.json.gz`);
}

interface StoredDiff {
  format: string;
  from: string;
  to: string;
  identifier?: string;
  diff: DocumentDiff;
}

export async function encodeStoredDiff(
  fromHash: string,
  toHash: string,
  diff: DocumentDiff,
  identifier?: string,
): Promise<Buffer> {
  const body: StoredDiff = { format: DIFF_FORMAT, from: fromHash, to: toHash, identifier, diff };
  return gzipAsync(Buffer.from(JSON.stringify(body)), { level: 9 });
}

/** The redline in a stored file, or null when the file is of another format
 *  or another pair. */
export async function decodeStoredDiff(
  bytes: Buffer,
  fromHash: string,
  toHash: string,
): Promise<DocumentDiff | null> {
  const body = JSON.parse((await gunzipAsync(bytes)).toString("utf8")) as Partial<StoredDiff>;
  if (body.format !== DIFF_FORMAT || body.from !== fromHash || body.to !== toHash) return null;
  const diff = body.diff;
  if (!diff || !Array.isArray(diff.lines)) return null;
  return diff;
}

/** Write a redline into the store: a temporary file and a rename, so a reader
 *  never sees half a file. */
export async function writeStoredDiff(
  dir: string,
  fromHash: string,
  toHash: string,
  diff: DocumentDiff,
  identifier?: string,
): Promise<string> {
  const path = storedDiffPath(dir, fromHash, toHash);
  if (!path) throw new Error(`not a content hash: ${fromHash} or ${toHash}`);
  await mkdir(dirname(path), { recursive: true });
  const temporary = `${path}.${process.pid}.tmp`;
  await writeFile(temporary, await encodeStoredDiff(fromHash, toHash, diff, identifier));
  await rename(temporary, path);
  return path;
}

export async function readStoredDiff(
  dir: string,
  fromHash: string,
  toHash: string,
): Promise<DocumentDiff | null> {
  const path = storedDiffPath(dir, fromHash, toHash);
  if (!path) return null;
  let bytes: Buffer;
  try {
    bytes = await readFile(path);
  } catch {
    return null;
  }
  try {
    return await decodeStoredDiff(bytes, fromHash, toHash);
  } catch {
    return null;
  }
}

/** The characters a redline holds, which is what the memo is bounded by. */
export function diffChars(diff: DocumentDiff): number {
  let chars = 0;
  for (const line of diff.lines) for (const span of line.spans) chars += span.text.length;
  return chars;
}

/** Least recently used, bounded by characters. A redline larger than the
 *  whole budget is not kept. */
export class DiffMemo {
  private readonly entries = new Map<string, { diff: DocumentDiff; chars: number }>();
  private held = 0;

  constructor(readonly maxChars: number) {}

  get(key: string): DocumentDiff | null {
    const entry = this.entries.get(key);
    if (!entry) return null;
    this.entries.delete(key);
    this.entries.set(key, entry);
    return entry.diff;
  }

  set(key: string, diff: DocumentDiff): void {
    const chars = diffChars(diff);
    const existing = this.entries.get(key);
    if (existing) {
      this.entries.delete(key);
      this.held -= existing.chars;
    }
    if (chars > this.maxChars) return;
    this.entries.set(key, { diff, chars });
    this.held += chars;
    for (const [oldest, entry] of this.entries) {
      if (this.held <= this.maxChars) break;
      this.entries.delete(oldest);
      this.held -= entry.chars;
    }
  }

  get size(): number {
    return this.entries.size;
  }

  get chars(): number {
    return this.held;
  }
}

function computeDiff(before: DiffEnd, after: DiffEnd, same: boolean): DocumentDiff {
  const to = readingBlocks(parseFragment(after.xml));
  // One text: parse it once. `documentDiff` over equal inputs is one equal run.
  const from = same ? to : readingBlocks(parseFragment(before.xml));
  return documentDiff(from, to);
}

export interface DiffSourceOptions {
  dir?: string | null;
  inlineMax?: number;
  memo?: DiffMemo | null;
  /** For tests: what computes a redline on a request. */
  compute?: (before: DiffEnd, after: DiffEnd, same: boolean) => DocumentDiff;
}

/** The memo, the store and the cap, in that order. */
export class DiffSource {
  readonly dir: string | null;
  readonly inlineMax: number;
  readonly memo: DiffMemo | null;
  private readonly compute: NonNullable<DiffSourceOptions["compute"]>;

  constructor(options: DiffSourceOptions = {}) {
    this.dir = options.dir ?? null;
    this.inlineMax = options.inlineMax ?? DEFAULT_INLINE_MAX;
    this.memo = options.memo === undefined ? new DiffMemo(DEFAULT_MEMO_CHARS) : options.memo;
    this.compute = options.compute ?? computeDiff;
  }

  async obtain(before: DiffEnd, after: DiffEnd): Promise<DiffOutcome> {
    const fromHash = before.content_hash ?? null;
    const toHash = after.content_hash ?? null;
    const key = fromHash && toHash ? `${fromHash}.${toHash}` : null;
    const same = Boolean(key) && fromHash === toHash;

    if (key && this.memo) {
      const held = this.memo.get(key);
      if (held) return { kind: "diff", diff: held, via: "memo" };
    }

    if (key && this.dir && fromHash && toHash) {
      const stored = await readStoredDiff(this.dir, fromHash, toHash);
      if (stored) {
        this.memo?.set(key, stored);
        return { kind: "diff", diff: stored, via: "stored" };
      }
    }

    const chars = same ? after.xml.length : before.xml.length + after.xml.length;
    if (chars > this.inlineMax) return { kind: "too-large", chars, max: this.inlineMax };

    const diff = this.compute(before, after, same);
    if (key) this.memo?.set(key, diff);
    return { kind: "diff", diff, via: "computed" };
  }
}

/** The process's one source, from `DIFFS_DIR`, `USC_DIFF_INLINE_MAX` and
 *  `USC_DIFF_MEMO_CHARS`. */
let shared: DiffSource | null = null;

export function diffSource(): DiffSource {
  shared ??= new DiffSource({
    dir: process.env.DIFFS_DIR || null,
    inlineMax: envLimit(process.env.USC_DIFF_INLINE_MAX, DEFAULT_INLINE_MAX),
    memo: new DiffMemo(envLimit(process.env.USC_DIFF_MEMO_CHARS, DEFAULT_MEMO_CHARS)),
  });
  return shared;
}

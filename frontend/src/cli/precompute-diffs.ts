/**
 * Build the store of redlines `lib/diffstore.ts` reads (ADR-0120).
 *
 *   node dist/cli/precompute-diffs.mjs --out DIR [--min-chars N] [--dry-run]
 *     (--title NUM … | IDENTIFIER …)
 *
 * For each section, the pairs of its version history the reader offers: each
 * text against the one before it, and each text against the one "Compare
 * with…" names (`previousChangedRelease`). A pair is computed when the two
 * texts' XML together is at least `--min-chars` long (default: the reader's
 * cap, `USC_DIFF_INLINE_MAX` or `DEFAULT_INLINE_MAX`) and the store does not
 * hold it. `--title` walks a title's table of contents and reads a section's
 * history only when its newest text is at least a quarter of `--min-chars`.
 *
 * Reads the API at `API_BASE_URL`. Bundled by `npm run build:cli`.
 */

import { stat } from "node:fs/promises";
import { parseArgs } from "node:util";

import { fetchIdentifier, fetchVersions } from "../lib/api";
import { previousChangedRelease } from "../lib/compare";
import {
  DEFAULT_INLINE_MAX,
  DiffSource,
  envLimit,
  storedDiffPath,
  writeStoredDiff,
} from "../lib/diffstore";
import type { Section, Toc, VersionEntry } from "../lib/types";
import { isToc } from "../lib/types";

interface Counts {
  sections: number;
  skippedSmall: number;
  pairs: number;
  held: number;
  small: number;
  written: number;
  failed: number;
}

/** The pairs of entries, older first, that the reader offers for a section. */
export function offeredPairs(versions: VersionEntry[]): Array<[VersionEntry, VersionEntry]> {
  const pairs = new Map<string, [VersionEntry, VersionEntry]>();
  const add = (a: VersionEntry | undefined, b: VersionEntry) => {
    if (a && a.content_hash !== b.content_hash) pairs.set(`${a.content_hash}.${b.content_hash}`, [a, b]);
  };
  versions.forEach((entry, index) => {
    if (index === 0) return;
    add(versions[index - 1], entry);
    const label = entry.releases[0];
    const before = label ? previousChangedRelease(versions, label) : null;
    if (before) add(versions.find((v) => v.releases.includes(before)), entry);
  });
  return [...pairs.values()];
}

async function exists(path: string): Promise<boolean> {
  try {
    await stat(path);
    return true;
  } catch {
    return false;
  }
}

async function sectionsOfTitle(title: string): Promise<string[]> {
  const found: string[] = [];
  const walk = async (identifier: string) => {
    const body = (await fetchIdentifier(identifier)) as Section | Toc;
    if (!isToc(body)) {
      found.push(identifier);
      return;
    }
    for (const section of body.sections) found.push(section.identifier);
    for (const child of body.children) await walk(child.identifier);
  };
  await walk(`/us/usc/t${title}`);
  return [...new Set(found)];
}

async function textAt(identifier: string, entry: VersionEntry): Promise<Section | null> {
  const label = entry.releases[0] ?? entry.first_seen.label;
  const body = await fetchIdentifier(identifier, { release: label });
  if (isToc(body) || body.content_hash !== entry.content_hash) return null;
  return body;
}

async function main(): Promise<number> {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      out: { type: "string" },
      title: { type: "string", multiple: true },
      "min-chars": { type: "string" },
      "dry-run": { type: "boolean", default: false },
    },
  });
  const out = values.out ?? process.env.DIFFS_DIR;
  if (!out) {
    console.error("--out DIR (or DIFFS_DIR) is required");
    return 2;
  }
  const minChars = envLimit(
    values["min-chars"],
    envLimit(process.env.USC_DIFF_INLINE_MAX, DEFAULT_INLINE_MAX),
  );
  const fromTitles = (values.title ?? []).length > 0;
  const identifiers = [...positionals];
  for (const title of values.title ?? []) identifiers.push(...(await sectionsOfTitle(title)));

  // No cap and no memo: this process exists to compute what the reader will not.
  const compute = new DiffSource({ dir: null, inlineMax: Number.MAX_SAFE_INTEGER, memo: null });
  const counts: Counts = { sections: 0, skippedSmall: 0, pairs: 0, held: 0, small: 0, written: 0, failed: 0 };

  for (const identifier of identifiers) {
    counts.sections += 1;
    try {
      if (fromTitles) {
        const newest = await fetchIdentifier(identifier);
        if (isToc(newest) || newest.xml.length < minChars / 4) {
          counts.skippedSmall += 1;
          continue;
        }
      }
      const { versions } = await fetchVersions(identifier);
      for (const [a, b] of offeredPairs(versions)) {
        counts.pairs += 1;
        const path = storedDiffPath(out, a.content_hash, b.content_hash);
        if (!path) continue;
        if (await exists(path)) {
          counts.held += 1;
          continue;
        }
        const [before, after] = await Promise.all([textAt(identifier, a), textAt(identifier, b)]);
        if (!before || !after) {
          counts.failed += 1;
          console.error(`${identifier}: no text for ${a.first_seen.label} or ${b.first_seen.label}`);
          continue;
        }
        if (before.xml.length + after.xml.length < minChars) {
          counts.small += 1;
          continue;
        }
        if (values["dry-run"]) {
          console.log(`would write ${identifier} ${before.release.label} → ${after.release.label}`);
          continue;
        }
        const started = performance.now();
        const outcome = await compute.obtain(before, after);
        if (outcome.kind !== "diff") continue;
        await writeStoredDiff(out, a.content_hash, b.content_hash, outcome.diff, identifier);
        counts.written += 1;
        console.log(
          `${identifier} ${before.release.label} → ${after.release.label}: ` +
            `${before.xml.length + after.xml.length} chars, ${Math.round(performance.now() - started)} ms`,
        );
      }
    } catch (error) {
      counts.failed += 1;
      console.error(`${identifier}: ${error instanceof Error ? error.message : String(error)}`);
    }
  }
  console.log(JSON.stringify({ min_chars: minChars, ...counts }));
  return counts.failed > 0 ? 1 : 0;
}

// Run only as the bundled script, not when a test imports `offeredPairs`.
if (process.argv[1]?.endsWith("precompute-diffs.mjs")) {
  main().then(
    (code) => process.exit(code),
    (error) => {
      console.error(error);
      process.exit(1);
    },
  );
}

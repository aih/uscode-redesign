/**
 * Fingerprints of section text for `/app/verify` (ADR-0127).
 *
 * A fingerprint is `sha256:` and 64 hex digits: the SHA-256 of a section's
 * canonical text under the `usc-text-v1` profile of `verify-law-doc`. This
 * module computes one from what a reader pastes, deciding whether the paste is
 * USLM XML or plain text, and formats a lookup's matches. The island in
 * `src/verify/` is the only caller in the browser.
 */

import { fingerprintText, fingerprintXml, parseXml } from "verify-law-doc";

import { resultCitation } from "./cite";
import type { FingerprintMatch } from "./types";
import { appHref } from "./url";

export const PROFILE = "usc-text-v1";

const FINGERPRINT = /^(?:sha256:)?([0-9a-f]{64})$/iu;

/** `sha256:` and 64 lower-case hex digits, or null when `value` is neither
 *  that nor the 64 digits alone. */
export function parseFingerprint(value: string | null | undefined): string | null {
  const match = FINGERPRINT.exec((value ?? "").trim());
  return match ? `sha256:${match[1].toLowerCase()}` : null;
}

/** True when a paste is USLM XML rather than text: its first character other
 *  than white space is `<`. */
export function looksLikeXml(paste: string): boolean {
  return paste.trimStart().startsWith("<");
}

export interface Computed {
  fingerprint: string;
  /** How the paste was read. */
  read: "xml" | "text";
}

/** The fingerprint of a paste, read as XML when it looks like XML. Throws
 *  when the XML does not parse. The browser's `DOMParser` unless one is given. */
export async function fingerprintPaste(
  paste: string,
  DOMParserClass?: Parameters<typeof parseXml>[1],
): Promise<Computed> {
  if (looksLikeXml(paste)) {
    const root = parseXml(paste, DOMParserClass);
    return { fingerprint: await fingerprintXml(root, PROFILE), read: "xml" };
  }
  return { fingerprint: await fingerprintText(paste), read: "text" };
}

export interface MatchLine {
  citation: string;
  href: string;
  releases: string;
}

/** One line of the lookup's answer: the section, a link to it at the last
 *  release point with this text, and the release points that publish it. */
export function matchLine(match: FingerprintMatch): MatchLine {
  const citation = resultCitation(match.title_num, match.num, "section") ?? match.identifier;
  const first = match.first_release.label;
  const last = match.last_release.label;
  const count = match.release_count === 1 ? "1 release point" : `${match.release_count} release points`;
  return {
    citation: match.heading ? `${citation} ${match.heading}` : citation,
    href: appHref(match.identifier, last),
    releases: first === last ? `at ${first}` : `from ${first} to ${last} (${count})`,
  };
}

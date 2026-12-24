/**
 * Which sections have sources, as `/app/sources` shows it (ADR-0140).
 *
 * The counts and rows are the API's (`GET /api/v1/layers/sources/coverage` and
 * `/coverage/{title}`). This module holds what the two pages do with them: the
 * `?show=` vocabulary, a title's standing, the share as printed, and a row's
 * citation.
 */

import { formatCitation } from "./cite";
import type { LayerCounts, LayerCoverage, LayerCoverageRow } from "./types";

/** The layer the pages are about. */
export const SOURCES_LAYER = "sources";

export const SHOWS = ["all", "with", "without"] as const;
export type Show = (typeof SHOWS)[number];

/** `?show=` as given, or every section in force for anything unreadable, so a
 *  hand-edited address still lists the title. */
export function parseShow(value: string | null | undefined): Show {
  return (SHOWS as readonly string[]).includes(value ?? "") ? (value as Show) : "all";
}

/** The API's `?state=` for a `?show=`. */
export function stateOf(show: Show): string | null {
  return show === "with" ? "current" : show === "without" ? "without" : null;
}

/** A title number as the pages' addresses carry it (`16`, `18a`), or null. */
export function parseTitle(value: string | null | undefined): string | null {
  const title = (value ?? "").trim().toLowerCase();
  return /^[0-9]{1,3}[a-z]?$/u.test(title) ? title : null;
}

export type Standing = "all" | "some" | "none";

/** Whether every section in force of a title has sources, some do, or none does. */
export function standing(counts: LayerCounts): Standing {
  if (counts.current === 0) return "none";
  return counts.current === counts.sections ? "all" : "some";
}

export interface CoverageSummary {
  titles: number;
  /** Titles in which every section in force has sources. */
  all: number;
  some: number;
  none: number;
}

export function summarize(coverage: Pick<LayerCoverage, "titles">): CoverageSummary {
  const summary: CoverageSummary = { titles: coverage.titles.length, all: 0, some: 0, none: 0 };
  for (const title of coverage.titles) summary[standing(title)] += 1;
  return summary;
}

/**
 * The share of a title's sections in force that have sources, as printed.
 *
 * `100%` and `0%` are printed only for every section and for none. A share
 * between them is given to one decimal place and held inside 0.1% to 99.9%:
 * 4,459 of 4,461 is `99.9%`.
 */
export function formatCoverage(counts: Pick<LayerCounts, "current" | "sections">): string {
  if (counts.sections === 0) return "—";
  if (counts.current === 0) return "0%";
  if (counts.current === counts.sections) return "100%";
  const percent = (counts.current / counts.sections) * 100;
  return `${Math.min(99.9, Math.max(0.1, percent)).toFixed(1)}%`;
}

/** `5a` → `Title 5, Appendix`. */
export function titleLabel(num: string): string {
  const appendix = /^(\d+)a$/iu.exec(num);
  return appendix ? `Title ${appendix[1]}, Appendix` : `Title ${num}`;
}

const MONTHS = [
  "Jan.",
  "Feb.",
  "Mar.",
  "Apr.",
  "May",
  "June",
  "July",
  "Aug.",
  "Sept.",
  "Oct.",
  "Nov.",
  "Dec.",
];

const APPENDIX = /^\/us\/usc\/t(\d+)a\/(.+)\/s([^/]+)$/u;
const BY_LAW = /^pl\/(\d+)\/(\d+)$/u;
const BY_ACT = /^act\/(\d{4})-(\d{2})-(\d{2})\/ch(.+)$/u;

/** `§ 106A.` → `106A`. */
function bare(num: string | null | undefined): string {
  return (num ?? "").replace(/\s+/gu, " ").replace(/^[§\s]+|[.\s]+$/gu, "");
}

/**
 * A row's citation: `16 U.S.C. § 1241`.
 *
 * An appendix title numbers the sections of each of its laws from 1, so a
 * section there is cited by its law, as its sources layer cites it
 * (ADR-0110): `Pub. L. 96–456, § 1 (18 U.S.C. App.)`, or `Act of May 18, 1917,
 * ch. 15, § 212 (50 U.S.C. App.)`.
 */
export function rowCitation(row: Pick<LayerCoverageRow, "identifier" | "num">): string {
  const appendix = APPENDIX.exec(row.identifier);
  if (!appendix) return formatCitation(row.identifier);
  const [, title, law, section] = appendix;
  const where = `(${title} U.S.C. App.)`;
  const number = bare(row.num) || section;
  const byLaw = BY_LAW.exec(law);
  if (byLaw) return `Pub. L. ${byLaw[1]}–${byLaw[2]}, § ${number} ${where}`;
  const byAct = BY_ACT.exec(law);
  if (byAct) {
    const month = MONTHS[Number(byAct[2]) - 1] ?? byAct[2];
    return `Act of ${month} ${Number(byAct[3])}, ${byAct[1]}, ch. ${byAct[4]}, § ${number} ${where}`;
  }
  return `${row.num?.trim() || `§ ${section}`} ${where}`;
}

/** What the Sources column says of a row. A lapsed row names the release point
 *  its newest earlier layer was built over, which is the last one listed. */
export function stateLabel(row: Pick<LayerCoverageRow, "state" | "earlier">): string {
  if (row.state === "current") return "Yes";
  if (row.state === "none") return "None";
  const built = row.earlier.at(-1)?.release;
  return built ? `For the text of ${built}` : "For an earlier text";
}

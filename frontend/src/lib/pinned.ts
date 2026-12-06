/**
 * Which reader requests draw on the shared budget for pinned pages (ADR-0104,
 * ADR-0109), and which release point a page's own links carry.
 *
 * A pinned page names a release point or a date: a section, chapter or title
 * under `/app/us/usc/` with `?release=` or `?date=`, a version history with
 * `?from=`, and every redline under `/app/diff/`. These are the pages a crawler
 * walking the release-point axis requests, and the reader renders each one
 * from several API calls. Pages that follow the newest release point are not
 * pinned and never draw on this budget, and neither does a page whose
 * `?release=` names the newest release point its title is loaded at
 * (`NewestReleases`).
 */

import { cachedReleases } from "./releasecache";
import type { Release } from "./types";

/** Whether the address names a release point, a date, a redline or a windowed
 *  history. */
export function isPinnedReaderRequest(url: URL): boolean {
  const path = url.pathname;
  if (path.startsWith("/app/diff/")) return true;
  if (path.startsWith("/app/versions/")) return url.searchParams.has("from");
  if (path === "/app/us/usc" || path.startsWith("/app/us/usc/")) {
    return url.searchParams.has("release") || url.searchParams.has("date");
  }
  return false;
}

/**
 * The shared budget from `USC_PINNED_BUDGET`, written `burst/per-second`
 * (`120/2`). Unset, empty or malformed means no shared budget: development,
 * Playwright and `make shots` request pinned pages faster than any reader and
 * share one address, so only the deployment sets it (`docker-compose.prod.yml`).
 */
export function pinnedBudget(
  value: string | undefined,
): { capacity: number; refillPerSecond: number } | null {
  const match = /^\s*(\d+(?:\.\d+)?)\s*\/\s*(\d+(?:\.\d+)?)\s*$/u.exec(value ?? "");
  if (!match) return null;
  const capacity = Number(match[1]);
  const refillPerSecond = Number(match[2]);
  return capacity >= 1 && refillPerSecond > 0 ? { capacity, refillPerSecond } : null;
}

/**
 * The release point a page's links carry (ADR-0109): the one that answered,
 * when the address named a release point or a date, and none otherwise. A page
 * that follows the newest release point links to addresses that follow it, so
 * moving between sections from one stays outside the shared budget.
 */
export function linkRelease(
  asked: { release?: string | null; date?: string | null },
  served: string | null | undefined,
): string | null {
  return asked.release || asked.date ? served || null : null;
}

/**
 * The title and the release point of a request that could be a pin to the
 * newest release point: a path under one title with a single `?release=` and no
 * `?date=`. Null for anything else.
 *
 * The title is one or two digits and an optional letter, so the lookups
 * `NewestReleases` makes are bounded by that form (2,673 keys) whatever paths a
 * caller invents.
 */
export function releasePin(url: URL): { title: string; release: string } | null {
  const match = /^\/app\/us\/usc\/t([1-9][0-9]?[a-z]?)(?:\/|$)/u.exec(url.pathname);
  if (!match) return null;
  if (url.searchParams.has("date")) return null;
  const named = url.searchParams.getAll("release");
  if (named.length !== 1 || named[0] === "") return null;
  return { title: match[1], release: named[0] };
}

/**
 * The newest release point each title is loaded at, for the middleware.
 *
 * It reads the per-title list the section page already keeps
 * (`lib/releasecache.ts`, one request per title per corpus generation), so a
 * title any page has rendered costs no request here. An answer that does not
 * arrive within `waitMs`, or a failed one, counts as unknown, and the title is
 * not asked for again for `retryMs`: a request the shared budget is about to
 * refuse spends at most that on the API.
 */
export class NewestReleases {
  private failedAt = new Map<string, number>();

  constructor(
    private lookup: (title: string) => Promise<Release[]> = cachedReleases,
    private now: () => number = Date.now,
    private waitMs: number = 500,
    private retryMs: number = 30_000,
  ) {}

  /** The newest release point the title is loaded at, or null when unknown. */
  async newest(title: string): Promise<string | null> {
    const failed = this.failedAt.get(title);
    if (failed !== undefined && this.now() - failed < this.retryMs) return null;

    const answer = this.lookup(title).then(
      (releases) => {
        this.failedAt.delete(title);
        return releases[0]?.label ?? null;
      },
      () => {
        this.failedAt.set(title, this.now());
        return null;
      },
    );
    let timer: ReturnType<typeof setTimeout> | undefined;
    const late = new Promise<null>((resolve) => {
      timer = setTimeout(() => {
        // A late answer clears this again when it arrives.
        this.failedAt.set(title, this.now());
        resolve(null);
      }, this.waitMs);
    });
    try {
      return await Promise.race([answer, late]);
    } finally {
      clearTimeout(timer);
    }
  }

  /** Whether the request's only pin is the newest release point of its title. */
  async isNewestPin(url: URL): Promise<boolean> {
    const pin = releasePin(url);
    if (!pin) return false;
    return (await this.newest(pin.title)) === pin.release;
  }
}

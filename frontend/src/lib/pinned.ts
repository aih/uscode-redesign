/**
 * Which reader requests draw on the shared budget for pinned pages (ADR-0101).
 *
 * A pinned page names a release point or a date: a section, chapter or title
 * under `/app/us/usc/` with `?release=` or `?date=`, a version history with
 * `?from=`, and every redline under `/app/diff/`. These are the pages a crawler
 * walking the release-point axis requests, and the reader renders each one
 * from several API calls. Pages that follow the newest release point are not
 * pinned and never draw on this budget.
 */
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

# ADR-0120 — A redline is capped, memoised, and built ahead of time for large sections

**Status:** accepted (2026-12-09). Amends ADR-0026 (the reader builds its own redline) and
ADR-0084 (the windowed history builds the same redline).

**Related:** ADR-0029 (the reader's rate limits), ADR-0066 (Compare with…), ADR-0073 (the proxy's
timeouts), ADR-0100 ("Reader errors" reads the edge log), ADR-0104 (the shared budget for pinned
pages).

## Context

"Reader errors" fired at 09:40 and 16:28 UTC on 2026-12-09 (6.1% and 9.2% of reader pages past
the edge's 403s). The edge log for the two windows:

- The 5xx came in bursts of one to six minutes: 09:14–15, 09:27–33, 09:47–48, 16:15–17 and
  16:23–26. 290 of the 472 were 504 at 30.0 s, the edge's `response_header_timeout`.
- In the same minutes the API answered in a median 0.03 s and no API request took 10 s. Reader
  requests for `/app/sw.js` and the font files took 10 to 30 s: the Node process answered nothing.
- Reader traffic was 100 to 200 requests a minute, as it was all day. About three quarters of the
  failed requests carried the User-Agents of the crawl ADR-0100 describes.
- Among the requests in flight when a burst began were redlines of Title 42's largest sections
  (`/app/diff/us/usc/t42/s1395m`, `s1396u–3`, `s1395w–4`), several with `source=1`.

`documentDiff` (`lib/diffdoc.ts`) and `sourceRedline` (`lib/xmlredline.ts`) run synchronously on
the reader's one event loop, with `Diff_Timeout = 0`. Measured on the committed samples on a
development machine, a pair of texts with 1,090,000 characters of XML between them, 30% of
words changed, took 470 to 620 ms in `documentDiff` and 1.1 to 2.3 s in `sourceRedline`; a pair
of 330,000 took 40 to 80 ms and 140 to 210 ms. Title 42's largest sections are several times the
largest sample section. Each redline was computed again for every request.

## Decision

1. **A cap.** The reader computes a redline on a request only when the two texts' XML together
   is at most `USC_DIFF_INLINE_MAX` characters (default 600,000), and a source redline only at
   half that. When both texts have one content hash, the one text's length is what is counted.
   Over the cap, `/app/diff` names the two release points, says the section is too long to
   compare on request and that the comparison has not been prepared, and links the version
   history, the two texts and the API's JSON diff, with `Cache-Control: public, max-age=300`.
   The windowed history (`/app/versions?from=`) gives its verdict from the content hashes and
   shows no redline.
2. **A memo.** `DiffSource` (`lib/diffstore.ts`) keeps redlines in the process, keyed on the two
   texts' `content_hash`es, least recently used first out, up to `USC_DIFF_MEMO_CHARS` characters
   of span text (default 32,000,000). A content hash names the guid-stripped text, so one pair of
   hashes is one redline whatever the identifiers or release points that reached it.
3. **A store built ahead of time.** `DIFFS_DIR` holds redlines as gzipped JSON
   (`usc-diff/1`) at `{dir}/v1/{aa}/{from}.{to}.json.gz`, `aa` the first two characters of the
   older text's hash. The reader looks in the memo, then the store, then applies the cap.
   `src/cli/precompute-diffs.ts`, bundled to `dist/cli/precompute-diffs.mjs` in the image, writes
   it: for each section, every text against the one before it and against the one Compare with…
   names (`previousChangedRelease`), when the pair is at least the cap and the store does not
   hold it. `--title` walks a title's table of contents and reads a section's history only when
   its newest text is at least a quarter of the cap. `deploy/diffs-build.sh` runs it on the box
   in a one-off frontend container at `nice -n 19`, for the titles in `DIFFS_TITLES` (default
   `42`), and a cron entry runs it daily at 08:13 UTC.
4. A change to `readingBlocks` or `documentDiff` that changes their output takes a new
   `DIFF_FORMAT` number, which is the path's `v1`, and the store is built again.

## Consequences

- A redline of a section over the cap between two texts the store does not hold is not shown.
  The pairs built ahead are the adjacent ones and Compare with…'s; any other pair of a large
  section gets the message.
- The memo is per process (ADR-0029's recorded cost for the limiters, again).
- The daily run reads the newest text of every section of each title it walks. For Title 42
  that is one API request per section, from a private address, outside the shared budget.
- The cap was set from the samples, not from the box. The box's CPU is slower; the number is an
  environment variable.
- A section under the cap is still diffed on a request, once per pair per process.

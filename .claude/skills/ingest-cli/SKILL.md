---
name: ingest-cli
description: The `python -m ingest` command-line reference for this project — inventory, fetch, backfill, mirror push/pull, load-all, load, reindex_search, verify, verify-downloads, classification, classification-check, version-changes, sections-update, headings, nested-sections, positive-law — plus scripts/vendor_apidocs.py. Use when running, resuming, or debugging any corpus download, load, search-index, classification-table, or verification job.
---

# `python -m ingest` — command reference

Moved out of `CLAUDE.md` so it loads only when ingest work is actually happening.
The `make` targets stay in `CLAUDE.md`; this file covers the module CLI beneath them.

## python -m ingest inventory [--from-file PATH] [--no-seed]
  Fetches uscode.house.gov/download/priorreleasepoints.htm, writes data/uscreleasepoints.json
  ({name, date, titlesAffected, url} per RP, loadusc-xcitedb's shape), and seeds release_points
  with real currency dates, titles_affected, and a global seq from page order.

  Records a `source_checks` row when it actually fetches (not for `--from-file`, and not for
  `--no-seed`, which is told to leave the database alone) — see `check` below and ADR-0036.

## python -m ingest check [--url U] [--out PATH]
  The daily poll (ADR-0036). One request to the release-points page; writes a `source_checks`
  row whatever happens — including when the fetch fails, which is the case the table exists
  for — seeds any new release points, and signals through its **exit code**: 0 nothing new,
  10 new release points published, 1 the check itself failed. `deploy/update-corpus.sh` runs
  the full download-and-load chain only on 10. Pass `--out` somewhere disposable when the
  canonical `data/uscreleasepoints.json` must survive: `mirror pull` overwrites it, and a
  backfill planned from the stale copy would miss the release point just found.

## python -m ingest fetch --release <label> --title <num>
  Downloads and unpacks one title's zip into data/releases/{label}/ (~1 req/sec, cached on disk).
  Raises on failure — the interactive single-title path. The bulk path records and continues.

## python -m ingest backfill [--title N]... [--release LABEL]... [--limit N] [--plan-only]
                          [--retry-unavailable] [--retry-recent N] [--no-baseline]
  The full corpus, resumably (ADR-0012). Plans from data/uscreleasepoints.json driven by
  titlesAffected — 3,197 downloads, not 382×58=22,156 — with the oldest RP fetched in full
  as the baseline a delta needs. Re-run to resume: outcomes live in data/releases/ledger.json
  (ok / unavailable / failed), and a zip on disk with no ledger entry is re-hashed and
  adopted, so a lost ledger costs a hashing pass rather than a re-download. Hours long and
  interruptible; Ctrl-C saves the ledger. An `unavailable` pair is not re-asked, except at
  the --retry-recent N newest release points (default 3; ADR-0082 addendum), where a zip
  can be listed before it is posted.

## python -m ingest mirror {push,pull} [--bucket B] [--title N]... [--release L]...
  S3 mirror of the corpus (ADR-0013; bucket from $USC_MIRROR_BUCKET; ops guide
  docs/remote-ops.md). push uploads zips+inventory+manifests then the ledger LAST, so the
  mirror never advertises files it lacks; pull fetches (a slice of) the mirror and
  re-hashes it against the ledger — transport is aws s3 sync, trust is ours. One writer
  rule: the ledger's writer is wherever the backfill runs; everyone else pulls.

## python -m ingest load-all [--title N]... [--release L]... [--limit N] [--plan-only]
                            [--defer-version-changes]
  Bulk load of the downloaded corpus (ADR-0014), ledger-driven, in inventory seq order so
  the baseline lands before the deltas. Resume state is the DATABASE, not a second ledger:
  `title_versions.sections_loaded` is stamped last, so a crash mid-title leaves NULL and the
  pair is redone (load_release is idempotent). Each zip is extracted to a temp dir and
  deleted, so the corpus never doubles on disk. `make load-all`.

  `--defer-version-changes` skips the per-load ADR-0074 hook; each load instead **deletes the
  change rows of every section it touched**, so the plain follow-up pass sees them as uncomputed
  rather than skipping them on its count equality. Follow the run with one
  `python -m ingest version-changes`, which computes each section once rather than once per
  release point that touched it. On a corpus with no change rows yet — what the flag is for —
  the delete matches nothing and costs an index probe (0.13s for Title 42's 8,939 sections;
  0.61s where the rows exist, against the 17.4s hook it replaces).

## python -m ingest.reindex_search [--if-changed | --recreate] [--all-versions] [--limit N] [--skip-sections]
  Rebuild the search indices from Postgres (ADR-0028). Normal loading keeps them in step
  incrementally, so this is the "start over" path: after a mapping change (OpenSearch will
  not add a field type to a live index) or over a corpus loaded before search existed.
  Defaults to the text in force: one document per section, 66k of them, which is what the
  default query reads. --all-versions adds every superseded version (490k) so `?release=`
  can reach back — much longer, and it buys the default query nothing. Both passes stream;
  ingest never requires a cluster (DISABLE_SEARCH_SYNC=1).

  --if-changed is the deploy's path (ADR-0051) and the one to reach for by hand. It
  compares the mapping the code declares against the fingerprint stamped in the live
  index's _meta and exits doing nothing when they agree. When they differ it builds the new
  generation under a name of its own (uscode_sections_<fingerprint>) and moves the alias in
  one call at the end, so search stays up throughout and a failure leaves the old index
  live. `ingest.search_sync.stale_aliases(client)` answers "does this need rebuilding" on
  its own.

  --recreate is the destructive one: it deletes every index for both aliases, including any
  half-built generation a failed --if-changed left behind, and rebuilds in place. Search
  answers 503 while it runs. Use it to reclaim disk or to start genuinely clean.

## uv run python scripts/vendor_apidocs.py [--check] [--update]
  Swagger UI and ReDoc, vendored into static/apidocs/ (ADR-0032). The site's CSP names no
  CDN, so FastAPI's stock docs pages loaded six blocked assets and rendered blank. --check
  recomputes each sha256 against static/apidocs/MANIFEST.json and is what
  tests/test_apidocs.py runs; bare re-downloads the pinned versions; --update accepts new
  hashes after a version bump. static/favicon.svg lives beside them and is served at the
  root by main.py, because /favicon.svg is not under /app.

## python -m ingest verify [--deep]      (`make verify` / `make verify-deep`)
  Shallow: recorded `sections_loaded` vs the rows `section_release_map` actually holds —
  seconds. --deep re-parses every source file for an INDEPENDENT recount, which is the only
  version that can catch a parser confirming its own bookkeeping. Writes
  docs/verification/database.json. Headline metric: the dedupe ratio.

## python -m ingest verify-downloads [--deep]
  Hash-dedupe over the downloaded corpus → docs/verification/downloads.json. Same title at
  two RPs with identical bytes is reported (OLRC republished it unchanged; also the u1
  substitution signature); two *different* titles sharing a zip fails the report, because
  that means URL construction collapsed two addresses. --deep re-hashes from disk.

## python -m ingest classification [--congress N] [--session S] [--force] [--from-file DIR]
                                  [--no-load] [--cache-dir DIR] [--out DIR] [--manifest PATH]
  OLRC's Classification Tables — which provision of which public law landed where (ADR-0067).
  Walks tables.shtml and priortables.shtml, loads every `pl` table and the ECCT, writes
  docs/verification/classification-{congress}-{session}.json per document and
  data/manifests/classification.json for the run. Pages are cached under data/classification/.

  Resumable with no ledger: the registry table is the state. Two gates — a file whose
  covered-law sentence still matches `classification_files` is skipped without a request (so a
  re-run is two requests, not 33), and one that is fetched is skipped anyway if its `<PRE>`
  text hashes the same. `--force` ignores both, which is what the first load on a box and the
  weekly sweep want. `--session 0` is the 104th's whole-congress file.

  The summary line ends `N with new content` — documents whose `<PRE>` text really differs from
  the loaded copy, which under `--force` is not the same as `N loaded`. That is the count
  `deploy/update-corpus.sh` reads to decide whether the version timeline's law attributions
  need `version-changes --reattribute` (ADR-0074).

  `--from-file DIR` reads the index pages and the tables off disk instead — the offline path
  `make ci-data` uses. What the directory holds is what loads: a linked file it lacks is
  skipped, and a table it holds that no index page links is loaded with its covered range read
  from its own header. Point `--out`/`--manifest` somewhere disposable when doing that, or a
  fixture slice overwrites the artifacts describing the real files.

## python -m ingest classification-check
  The daily poll for the tables (ADR-0067 decision 5). One request to tables.shtml; writes a
  `classification_source_checks` row whatever happens — a sibling of `source_checks` and not a
  reuse of it, because `/api/v1/status` reads the newest row of that table regardless of URL.
  Exit codes are `check`'s: 0 nothing changed, 10 a table's covered-law range moved, 1 the
  check failed. Change detection is that sentence and not a body hash — the pages embed a
  per-request jsessionid, so no two downloads are byte-identical. A change to the ECCT alone is
  invisible here; the next `classification` run fetches and hash-gates it.

## python -m ingest headings [--dry-run] [--no-structure] [--quiet]
  Reads each stored designator and heading again without the footnotes set in it (ADR-0113)
  and writes the ones that differ. A section version's `num` and `heading` are written when its
  text first arrives, so a change to how the parser reads them reaches the stored rows only
  through this. Sections come from the stored XML: only a version with the word `footnote`
  before the end of its first heading is parsed, asked of `left(xml, 2000)` in windows of
  20,000 ids. The levels above a section come from each title's newest loaded file under
  `data/releases`; a title with no file on disk is listed and left (`--no-structure` skips the
  pass). The changed rows' search documents get the new `num` and `heading` as partial
  updates, and the changed sections' version-change rows are computed again. Commits a window
  at a time; a second run writes nothing. `--dry-run` prints each change as `-`/`+` lines and
  writes nothing. On Titles 16 and 27 (5,142 versions): 4 parsed, 4 changed, under a second.
  `deploy/deploy-on-box.sh` runs it once and records that in
  `$DATA_ROOT/headings-footnotes.done`.

## python -m ingest nested-sections [--title N]... [--dry-run] [--quiet]
  Reads again the stored sections that were cut at a section their text sets out (ADR-0137).
  Before that decision the loader stored a `<section>` inside another section as a section of
  its own and the enclosing section without the text before it: 25 U.S.C. 5329 without its
  text, and its model agreement's "SECTION 1." as a second text of 25 U.S.C. 1. The pass finds
  the cut versions by reading every stored fragment for an emptied `<section/>`, or with
  `--title` the fragments of those titles alone. For each
  release point that maps one, oldest first, it reads the title's file under `data/releases`,
  stores and maps the file's text of the cut sections, unmaps the versions the file does not
  have under those identifiers, and writes each section's place in reading order and
  `sections_loaded` as the file gives them. It then deletes the versions no release point maps,
  writes the sections' search documents and computes their version-change rows again. Commits a
  release point at a time; a second run writes nothing. A release point with no file on disk,
  or assembled by `sections-update`, is listed and left, and the command exits 3. `--dry-run`
  lists the cut sections and the release points a run would read. On Title 25 at three release
  points (7,200 mappings): 3 files read, under 6 seconds. `deploy/deploy-on-box.sh` runs it
  once with `--title 25` and records a run that exits 0 in `$DATA_ROOT/nested-sections.done`.

## python -m ingest positive-law [--dry-run] [--quiet]
  Reads `<property role="is-positive-law">` from the `<meta>` of each title's newest loaded
  file under `data/releases` (the first 256 KB of the zip's XML member) and writes
  `titles.is_positive_law` where the stored flag differs, printing each change. A title whose
  file is not on disk, or whose file states no flag (USLM 2.x), is listed and left as stored.
  `load` sets the flag from a file that is the title's newest, so this is for rows written
  before that. `deploy/deploy-on-box.sh` runs it on every deploy.

## python -m ingest version-changes [--title N]... [--recompute] [--reattribute] [--report] [--out DIR]
  Classifies every version transition — `text` / `notes` / `structure`, `initial` for a
  section's first group — into `section_version_changes`, and attributes text changes to the
  Public Laws the classification tables record, into `section_version_change_laws` (ADR-0074).
  Back-fills `text_hash`/`notes_hash` on `section_versions` rows that lack them by re-parsing
  the stored fragments, which is the expensive part. Per-title, with commits per batch of 200
  sections; the whole corpus's 489,738 version groups measured **7m50s** (V4, the first full
  run — the ~1.5–2 h the spec estimated was before the streaming hash path). Resumable — a
  section whose change rows already number its version groups is skipped, so an interrupted
  run just continues; `--recompute` redoes them. `--title` naming no loaded title is an error
  (exit 2), not an empty run.

  **Attribution needs the classification tables loaded first.** A section computed while
  `classification_entries` is empty gets `attribution = 'none'` and is then *skipped* as
  complete. Both compute paths warn on stderr when the table is empty — this command and
  `load`/`load-all`'s own hook, which is the path `make dev-data` takes (it loads Title 16
  with no tables; `make ci-data` loads the tables first). `--reattribute` is the repair — it
  redoes only the attribution and law rows (what a changed classification table invalidates)
  and parses no XML, minutes rather than hours.

  `--report` composes with the run: after computing (or reattributing) it writes
  docs/verification/version-changes.json from the stored rows, so `--title 16 --report`
  computes Title 16 and then reports, and `--report` alone is a fast complete-check plus the
  artifact; `--out` redirects it. The artifact is **always corpus-wide** — `--title` bounds
  what is computed, never what is counted — and lands in the repository's docs/verification
  whatever directory the command ran from.

  `load` and `load-all` keep the rows current on their own: `load_release` recomputes the
  sections a release can have moved (a new version group, a version with no change row, a
  section that moved to a different group, or one whose in-force group departs into a
  successor), and a failure there warns, deletes the rows it was recomputing so the next run
  sees them as incomplete, and lets the load stand. `load-all --defer-version-changes` skips
  the hook for a bulk run — follow it with one `version-changes` pass, which computes each
  section once instead of once per release point that touched it.

## python -m ingest sections-update [--release LABEL] [--title N]... [--expected-only] [--plan-only]
                                   [--section-url TEMPLATE | --from-dir DIR | --title-file PATH]
                                   [--allow-not-found] [--defer-version-changes] [--report DIR]
  Assembles a release point section by section from the classification tables (ADR-0095).
  Default release: the newest in `release_points`. Per title, the base is its newest completed
  load before the release point; the laws in the window (`law_in_window`) are looked up in
  `classification_entries` and the ECCT, and only the sections their rows name are fetched.
  Every other section is mapped to its base version. The `title_versions` row says
  `load_method='sections'` and names `base_release_id`; `section_update_items` records each
  (section, law) and what the fetch found. `--plan-only` prints the plan and fetches nothing.
  Sources: `--section-url` / `$USC_SECTION_URL` (`{identifier}`, `{title}`, `{title_padded}`,
  `{section}`; cached under `data/sections/{release}/`), `--from-dir` (files named
  `t16-s45f.xml`), `--title-file` (a title XML, a per-title zip or the all-titles zip; one
  `--title`). Exit 0 done or nothing to do, 1 a title failed (a planned section not found;
  nothing written for it), 2 usage or no source, 3 the tables do not cover a law in the window.
  A later load of the title's file replaces the assembled load. `--expected-only` limits it to
  the titles the release point lists as changed; it is what `update-corpus.sh` runs after
  `load-all`. `uv run python scripts/section_update_check.py` rebuilds Title 16 at
  119-102not101 from 119-99 in a scratch database and compares every section with the file.

## python -m ingest load <xmlfile> --release <label> [--currency-date YYYY-MM-DD] [--source-url URL]
                                                  [--source-zip PATH]
  Parses one USLM title file into Postgres: content-hash dedupe (over the guid-stripped
  content_key — ADR-0007), guid_map upsert, structure_nodes from the TOC pass, per-release
  seq_in_title/parent_identifier, and a data/manifests/{release}.json provenance manifest.
  --currency-date is only needed for a release the inventory doesn't list.
  Example: uv run python -m ingest load samples/uslm1/usc16.xml --release 119-102not101

# ADR-0127 — A section version carries the fingerprint of its canonical text

**Status:** proposed (2026-12-17).

**Related:** ADR-0007 (the dedupe key, `content_hash`), ADR-0074 (`text_hash` for version
changes), ADR-0101 (the text stream), ADR-0018 (cache policy), ADR-0029 (rate limits), ADR-0046
(script budgets), ADR-0103 (the one processed `<script>` before this one).

## Context

Ari asked for a way to check that a copy of a section's text is the text of the Code, and for
the check to be reusable for other collections (the Congressional Record, bills). The plan is
in `aih/verify-law-doc`, `docs/plan.md`: a fingerprint of a section's canonical text (Phase 1),
records that sign each fingerprint (Phase 2), and a public log of those records (Phase 3).
This ADR is Phase 1 on this site.

`verify-law-doc` is the core library, in Python and JavaScript. Its `usc-text-v1` profile
(`profiles/usc-text-v1.md` there) says which elements of a USLM section are text, which are
left out, and how the text is normalized; the fingerprint is `sha256:` and the hex SHA-256 of
the result. Both implementations pass the profile's 45 test vectors.

The site already has two hashes of a section. `content_hash` (ADR-0007) is the SHA-256 of the
XML without its guids: it changes when markup, notes or the source credit change. `text_hash`
(ADR-0074) is over the reader's plain text and is the site's own rule. Neither can be
recomputed by someone holding only the text.

## Decision

1. **The core is a dependency pinned to a commit.** `pyproject.toml` and
   `frontend/package.json` name the tarball of commit `0f0e355d…` from GitHub. The repository
   uses SHA-256 commit ids, which `git+https` in uv and pip refuses ("mismatched
   algorithms"); the tarball works for both uv and npm.
2. **`section_versions.text_fingerprint`** holds the 32-byte digest under `usc-text-v1`,
   nullable, with an index (migration `f2c7a9e4b1d6`). A new profile is a new column.
3. **The parser computes it** in `_build_record` from the section element, beside `text_hash`,
   as `SectionRecord.text_fingerprint`, and `load_release` writes it with each new version.
4. **`python -m ingest fingerprints`** fills the versions that have none, 2,000 ids per commit,
   with `--title`, `--recompute` and `--report PATH`. `deploy-on-box.sh` runs it on every
   deploy under `timeout 1800`, never fatal.
5. **The section answer** carries `text_fingerprint` (`sha256:…`) and `fingerprint_profile`
   (`usc-text-v1`), and each entry of `duplicates` its own `text_fingerprint`.
6. **`GET /api/v1/fingerprints/{fingerprint}`** takes `sha256:` and 64 hex digits, or the 64
   digits alone, and lists every stored version with that fingerprint: identifier, title,
   number, heading, status, the first and last release point that publish it, how many do,
   and the API address of the section at the last. At most 100, with `truncated`. No match is
   a 200 with an empty list; a malformed fingerprint is a 422. Its rate limit is a person's:
   burst 60, 2 a second.
7. **The section page** prints the fingerprint under the text, beside the guid citation, with
   a link to `/app/verify` for that section at the release point the page's links carry.
8. **`/app/verify`** takes a paste and computes its fingerprint in the browser. A paste whose
   first character other than white space is `<` is read as USLM XML and anything else as
   text. With `?section=` (and `?release=`) the page compares the paste with that section's
   fingerprint; `?cite=` is resolved through `/api/v1/citation` and redirected to
   `?section=`. The page then sends the fingerprint alone to the lookup route and lists the
   matches. The paste does not leave the browser.
9. **The page's script is processed** (`src/verify/index.ts`, bundled by Astro under
   `/app/_astro/`), since it imports the core. It is the second processed script in the
   reader after `LayerCode`'s. Its bytes are outside `docs/js-budgets.json`'s inline count.

## Measured

- `docs/verification/fingerprints.json`: the 158 sections of `usc16_slice.xml` and the 39 of
  `usc01.xml`, one fingerprint each, all distinct. `frontend/tests/verify.test.ts` holds the
  JavaScript implementation equal to it on every push.
- `docs/verification/fingerprints-samples.json`: the 11,512 sections of the four samples, one
  digest per file. `FINGERPRINT_SAMPLES=1 npx vitest run tests/verify.test.ts` holds the
  JavaScript implementation equal to it: 11,512 of 11,512 agree.
- Title 16 in the two USLM generations: of 4,996 identifiers in both samples, 3,218 have one
  fingerprint. The samples are of different release points, and USLM 2.x writes a subsection
  heading in title case followed by `.—` where 1.x writes it in sentence case with nothing
  after it; ignoring case and `.—`, 4,808 of the 4,996 agree.
- The local corpus (Title 16 at 119-99 and 119-102not101): 5,097 versions, 5,097 distinct
  fingerprints, filled in 7.3 s. At that rate the box's 489,738 versions take about 12
  minutes.

## Consequences

- A section's fingerprint changes when its words change, and also when a heading's case or
  separator changes between USLM generations. A release point after OLRC moves a title from
  1.x to 2.x gives every headed section a new fingerprint.
- The fingerprint of text copied from the section page equals the fingerprint of the XML
  only when the copy holds the number, heading and text and nothing else. Footnote markers
  (ADR-0113), the copy control's buttons and the outline above the text are not in the
  canonical text. Measuring how often a copy from the page matches needs a browser, which the
  session that wrote this did not have; the measurement is owed.
- Phase 2 signs a record per fingerprint version; this column is what it reads.

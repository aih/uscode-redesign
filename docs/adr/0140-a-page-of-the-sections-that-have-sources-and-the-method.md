# ADR-0140 — A page of the sections that have sources, and the method

**Status:** accepted (2026-12-24). Amends ADR-0102 (the layers routes) and ADR-0103 (the link
from the Sources control).

**Related:** ADR-0101 (a source layer and its method), ADR-0102 (sets, and the directory the site
serves them from), ADR-0103 (the Sources view), ADR-0122 (a set can hold a layer for a version
that is no longer a section's newest), ADR-0078 (payloads cached at a corpus generation),
ADR-0029 (rate limits), ADR-0076 (the version-change data page).

## Context

A section has sources when a live set holds a `sources` layer for the hash of its text at the
newest release point of its title. The site said which sections those are in two places. Guide
chapter 11 had a list of titles written by hand after each build. `/api/v1/layers` lists the
sets, and each set's manifest lists its members.

A manifest's members are section versions. A member stays in its set when a release point gives
the section a newer text (ADR-0122), and two sets can hold the same section. A count of members
is therefore more than the number of sections that show a Sources control.

The method was in three places: fifteen rules in guide chapter 11, ADR-0101 and its amendments,
and the instructions the model is sent (`provenance/prompts/method-5.md`).

## Decision

1. **Coverage is computed from the corpus and the live sets on request.** Nothing is committed
   or synced. A title's sections come from `Repository.title_sections(title_num)`: the sections
   of the title's newest finished load (ADR-0082), each with its identifier, number, heading,
   status and content hash, one row for an identifier the source publishes twice (the occurrence
   a section answer carries, ADR-0021), and the label of the earliest release point the corpus
   holds the section at, from its `initial` change row (ADR-0074). The live layers come from
   `LayersRepository`: `available(content_hash)`, and two new members, `members(name)` (for each
   identifier, the layers the live sets hold for it, with the set, the content hash, the version
   and the release point each was built at) and `state()` (16 hex digits over the live sets'
   ids and manifest digests).
2. **A section in force is one with no status.** Repealed, omitted, transferred, reserved and
   renumbered sections are not counted.
3. **A section in force is in one of three states.** `current`: a live set holds a layer for its
   content hash. `lapsed`: no live set does, and a live set names its identifier under another
   hash. `none`: no live set names it.
4. **Two routes serve the comparison.** `GET /api/v1/layers/{name}/coverage` answers the four
   counts for each title that has a section in force and their sums.
   `GET /api/v1/layers/{name}/coverage/{title}` lists the title's sections in force in reading
   order, each with its state, the `layer` entry of a `current` row and the `earlier` layers of
   a `lapsed` one, with `?state=current|lapsed|none|without`, `?limit=` (200, at most 2,000) and
   `?offset=`. A layer name no live set holds is a 404, and so is a title the site does not
   hold. A row has no citation: `api/` imports nothing from `provenance/`, where a citation is
   written (`citation_of`).
5. **The first route's payload is cached at the corpus generation and the layers' state.** The
   key is `layer-coverage` with the layer's name and `LayersRepository.state()` (ADR-0078). A
   load moves the generation and a sync that changes `live.json` moves the state.
6. **Both routes share one limiter, 120 requests and 10 a second.** The reader calls them from
   its server, at one address for every reader.
7. **The reader has two pages.** `/app/sources` has a table with a row for each title (sections
   in force, with sources, the share, for another text, none), the method, and the addresses of
   the data. `/app/sources/{title}` lists a title's sections 200 to a page with `?show=all|with|
   without` and `?offset=` or `?page=`; the citation of a `current` row opens the section with
   `?view=sources`. The reader writes a row's citation (`rowCitation` in
   `frontend/src/lib/sourcescoverage.ts`), with the form of ADR-0110 for a section of an
   appendix title. Both pages answer 404 when `SOURCES_ENABLED` is false, and the menus leave
   the link out.
8. **A share is printed as 100% or 0% only when it is one of them.** Between them it has one
   decimal place and stays inside 0.1% to 99.9%: 4,459 of 4,461 is 99.9%.
9. **The method is one file, `frontend/src/data/sources-method.md`, rendered on
   `/app/sources`.** It has what is attributed, what is read, the steps, the rules of
   attribution, the file and the reader's check of it, and the limitations. Guide chapter 11
   keeps the description of the view and links to the page for the list of sections and for the
   method. The link **How the sources are found** in the Sources control's panel goes to
   `/app/sources#method`.
10. **The page is linked from More › Reference, the footer's Browse group, the About page and
    the 404's list of sections.**

## Consequences

- No list of covered titles is edited after a build. A set that goes live, and a release point
  that gives a section a new text, change the counts on the next request.
- A program that prepares sources again after a release point can read the `lapsed` and `none`
  rows of the second route.
- On the CI corpus (Title 16 at 119-102not101, with the 298 sets of `provenance/store`): 4,452
  sections in force, 3,744 `current`, 698 `lapsed` and 10 `none`. The store's layers of Title 16
  were built at 119-154, so the 698 are sections whose text differs between the two release
  points, and their rows read "For the text of 119-154".
- `lapsed` says the live sets hold a layer for another text of the section. It does not say
  which text is the later.
- Measured on that corpus: `title_sections("16")` takes 0.025 s for 5,095 sections once the
  connection is warm, the comparison 0.003 s, and the index of the 298 sets 0.67 s when
  `live.json` is first read or changes. The first route reads every title, one query each. Its
  time on the whole corpus is not measured.
- Without Redis the first route computes its answer on every request.
- `first_release` is null on a corpus whose version changes are not computed.
- The rules of attribution are written in two files that are not compared by a test: the page's
  `sources-method.md` and the model's `method-5.md`. A new prompt number changes both.
- The method says that a person has not read each section and that the Office of the Law
  Revision Counsel has not reviewed the attributions.
- The section route's inline script and the view's code are the sizes they were. `/app/sources`
  has a script budget of 23,500 bytes, which is the chrome's.

## Verification

`tests/test_layer_coverage.py`: the store's `members` and `state`, the two routes over a fake
repository (counts, states, filters, paging, the 404s and the 422 for an unknown state), the
cache's hit and miss on the generation and on the layers' state, the limiter, and two tests over
the loaded corpus (Title 16: 5,095 sections, 4,452 in force; 16 U.S.C. 45f `current` and 2201
`lapsed`).

`frontend/tests/sourcescoverage.test.ts`: `?show=`, a title in the address, a title's standing,
the share as printed, a row's citation in the three forms, the Sources column, and the pages'
addresses.

Guide scenarios `sources-coverage` (chapter 11) and `api-layer-coverage` (chapter 8) run in the
browser suite. `docs/a11y/routes.json` has `sources-coverage` and `sources-title`, scanned at
three widths in both themes and in forced colours. `frontend/scripts/screenshots.mjs` has both
pages, so `make shots` fails if either scrolls sideways.

## Addendum (2026-12-24): the table has three columns

The table on `/app/sources` has the title, its sections in force and the number with sources.
The share, the number for another text and the number with none are not on the page, and
neither page prints a percentage. The sentence above the table gives the two totals and the
number of titles with sources. `/app/sources/{title}` gives the two totals and the release
point, and its **Sources** column still says `Yes`, `None` or `For the text of` with a release
point. `formatCoverage` is removed from `frontend/src/lib/sourcescoverage.ts`.

The two routes are unchanged: `lapsed` and `none` are in their answers, and
`python -m provenance refresh` reads them (ADR-0141).

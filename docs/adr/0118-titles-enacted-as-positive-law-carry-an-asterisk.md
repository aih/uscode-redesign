# ADR-0118 — Titles enacted as positive law carry an asterisk

**Status:** accepted (2026-12-07).

**Related:** ADR-0002 (schema-plural parsers), ADR-0039 (the accessibility ratchet), ADR-0053
(`/app/design`), ADR-0095 (a release point assembled section by section).

## Context

uscode.house.gov marks each title enacted as positive law with an asterisk in its title list, under
the legend "* This title has been enacted as positive law. However, any Appendix to this title has
not been enacted as part of the title." The front page here listed titles without it.

`titles.is_positive_law` holds the flag `Uslm1Parser` reads from `<property
role="is-positive-law">` in a title's `<meta>`. It was written when a title's row was created, from
the first file loaded for that title, and never again. USLM 2.x files carry no such property.

## Decision

1. **The flag follows the title's newest file.** `load_release` sets `Title.is_positive_law` from
   the file it loads when that load is the title's newest and the file states a flag. A file that
   states none leaves the stored flag as it is.
2. **`python -m ingest positive-law` corrects rows written before that.** It reads the `<meta>` of
   each title's newest loaded file under `data/releases` and writes the flags that differ.
   `deploy/deploy-on-box.sh` runs it on every deploy, never fatal.
3. **`TitleList.astro` draws the mark.** A marked title's number is followed by an `aria-hidden`
   asterisk and the visually hidden words "(enacted as positive law)". The legend is a paragraph
   between the list's heading and the list, its asterisk `aria-hidden` and preceded by the visually
   hidden words "Titles marked with an asterisk:". The legend is rendered only when a title in the
   list is marked. The front page uses the component; `/app/design` renders it with a specimen
   title 0, marked, and 0a, not marked.
4. **The header's Titles menu carries no mark.** Its seven titles are a constant
   (`data/nav-titles.ts`) and `SiteHeader` reaches no data (ADR-0053).

## Consequences

- The CI fixture corpus is Title 16, which is not positive law, so on CI the front page shows no
  mark and no legend. `tests/e2e/design.spec.ts` and the axe matrix check the mark on
  `/app/design`; the guide's front-page scenario for it is `data: corpus`.
- A title whose newest load was assembled from the classification tables (ADR-0095) takes its flag
  from its newest file load, which is older.

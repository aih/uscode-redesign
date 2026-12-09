# ADR-0119 — A joint resolution cited by its number is a source

**Status:** accepted (2026-12-09). Amends ADR-0101's packet.

**Related:** ADR-0101 (the source layer, its packet and its closed list of sources), ADR-0110
(the Revised Statutes as a source), ADR-0105 (a build through Message Batches).

## Context

A source credit cites a joint resolution of the years before 1941 by its date and number, with
no chapter: `(May 28, 1908, No. 30, 35 Stat. 578.)` for 2 U.S.C. 2004,
`(Nov. 12, 1903, P. Res. No. 1, 33 Stat. 1.)` for 2 U.S.C. 5308, and
`(Joint Res. No. 9, Jan. 27, 1894, 28 Stat. 577; June 7, 1934, ch. 426, …)` for 2 U.S.C. 137c.
The Code's XML marks the date as a `<date>` and the page as a `<ref>` to `/us/stat/35/578`, and
has no reference for the resolution. The Statutes at Large site answers 404 for those pages:
`/api/v1/cite?q=35 Stat. 578` says no law on the site is printed there.

`_sources` in `provenance/collect.py` lists a law for each reference to `/us/pl/…` or
`/us/act/…`, so the resolution was in no packet's list. In the build of `t2` nine sections were
held for it (2 U.S.C. 137c, 2004 to 2009, 2182 and 5308): the list held the Code's editors alone,
or Acts that amended the section, and the method gives every provision a law as its base. Four
more passed with the resolution's words marked `open` or given to a later Act (132a, 2001, 2010
and 2011).

In the public dataset's `current` rows, 31 sections in force have such a credit: 13 in Title 2,
6 in Title 16, 4 in Title 43, 2 each in Titles 15 and 33, and 1 each in Titles 20, 22, 42 and 48.
29 are of the form `DATE, No. N`.

## Decision

1. **A joint resolution the credit cites by number is a source.** `_resolutions` reads the
   credit's text for `DATE, No. N`, `DATE, P. Res. No. N` and `Joint Res. No. N, DATE`, and adds
   one source for each resolution: id `res-1908-05-28-no30`, kind `law`, label
   `Joint Res. of May 28, 1908, No. 30`, enacted `1908-05-28`, `stat` the page that follows in
   the credit's entry (`35 Stat. 578`), no `href`, no title, and statute text `none` with the
   reason. `cited` holds the credit's words up to the page, `June 11, 1906, No. 27, § 1`; two
   entries for one resolution are one source with both.
2. **It stands in the list where the credit names it**: before the first law the credit names
   after it, and otherwise after the last law the credit names, ahead of a law that a note alone
   names.
3. **A credit that begins with a resolution names no Act as the section's own.** The first Act
   in such a credit amended the section, and its text is read at the length of an amending
   provision (`STATUTE_CHARS`), as for a credit that begins with the Revised Statutes.
4. **The prompts are unchanged**: `method-3`, `attribute-3`, `review-3`. The source appears in a
   packet's SOURCES as
   `res-1908-05-28-no30 | Joint Res. of May 28, 1908, No. 30 | 1908-05-28 | in the credit`.
5. **The reader needs no change.** A layer writes a law's `href` only when it has one
   (ADR-0110), and the Sources view shows the resolution unlinked under the key `1908`, with its
   date and page.
6. **`provenance/sets/t2-2.json`** lists the 13 sections of Title 2 with such a credit. Its
   attribution requests count to 70,822 input tokens, and the fit of ADR-0105's addendum gives
   $0.22 for the set.

## Costs

- **No text of the resolution is read.** A section based on one rests on the source credit and
  the notes, as for the Revised Statutes.
- **The requests of the sections with such a credit change**, and no other: of the 1,966
  attribution requests of `t50` and `t2`, the 13 of `t2-2` are not in the store with this
  collector and the other 1,953 are.
- **A date followed by `No.` is read as a resolution wherever the credit has it.** The 31
  credits found are all resolutions; a credit that printed another numbered instrument in that
  form would gain a source the method does not need.

## Verified

`tests/test_provenance.py`: the three forms of the citation, two sections of one resolution,
an Act's date left alone, and the source's place before a later Act and after the credit's last
Act. `python -m provenance sizes --set t2-2 --offline` reads the 13 packets from the cache, each
with the resolution in its list.

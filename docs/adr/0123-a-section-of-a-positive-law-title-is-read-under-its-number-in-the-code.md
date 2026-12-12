# ADR-0123 — A section of a positive-law title is read under its number in the Code

**Status:** accepted (2026-12-12). Amends ADR-0116's reading of a section an Act sets out.

**Related:** ADR-0101 (the source layer and its collector), ADR-0114 and ADR-0116 (the Act text
read for a section), ADR-0118 (the site's flag for a title enacted as positive law), ADR-0106 (a
build in a session).

## Context

`_set_out_in` in `provenance/collect.py` reads one section out of a cited provision longer than
`STATUTE_CHARS` (12,000) that sets sections out in quoted text (ADR-0116). It looks for a quoted
section numbered as the Code section is in its own Act: the `formerly §` numbers and the sections
the source credit lists under the credit's first law.

In a title enacted as positive law the credit names the Act's section and the Act prints the
section under its number in the Code. The credit of 3 U.S.C. 401 is
`(Added Pub. L. 104–331, § 2(a), Oct. 26, 1996, 110 Stat. 4054.)`, and section 2(a) adds chapter 5
of title 3 as quoted sections `“§ 401.` to `“§ 471.`. No quoted section is numbered 2, so each of
the chapter's 20 sections carried the provision whole, 41,103 characters. The packets of
35 U.S.C. 311 to 318 held the first 12,000 characters of Pub. L. 112–29, § 6(a), which sets out
chapter 31 of title 35.

The credit of 17 U.S.C. 501 begins `Pub. L. 94–553, title I, § 101`. That section amends title 17
"in its entirety to read as follows" and sets the title out without quotation. The Statutes at
Large site's XML for it is the section with a `title` below it that holds the chapters and their
73 sections (`/us/pl/94/553/tI/s101/t17/ch5/s501`); its text is 189,152 characters. The title's
first section is another section 101.

`GET /api/v1/titles` on the Code site lists each title with `is_positive_law` (ADR-0118): 27 of
the 58.

## Decision

1. **The collector asks which titles are enacted as positive law.** `_positive_law` reads
   `GET /api/v1/titles` through the fetcher and its cache. An answer other than 200 with a list
   raises `CollectError`.
2. **For a section of such a title, the number looked for is the section's number in the Code.**
   `collect` passes it to `_sources(…, number=)`, and it is the one number `_set_out_in` is given.
   The numbers the credit gives are not tried there.
3. **For such a section, a section set out without quotation is read as well.**
   `_set_out_in(…, unquoted=True)` takes a section that stands below the provision under a title,
   chapter or other level of `ACT.structure` and nothing else (`_levels_above`). The text is the
   provision's words before the outermost of those levels, then the section's:
   `Sec. 101. Title 17 of the United States Code, entitled “Copyrights”, is hereby amended in its
   entirety to read as follows: § 501. Infringement of copyright (a) Anyone who violates…`. A
   section that is a child of the provision, or that stands under any other element, is not read.
4. **The label and the length are ADR-0116's**:
   `Pub. L. 94–553, title I, § 101, the section it sets out as section 501`, carried to
   `SECTION_CHARS` (60,000).
5. **A section of any other title is read as before.** `number` is `None` and `unquoted` is false.
6. **The prompts are unchanged**: `method-3`, `attribute-3`, `review-3`.
7. **`provenance/sets/t3.json` and `t17.json`** are Titles 3 and 17, built with this collector:
   the 58 sections in force of Title 3, and the 149 of Title 17 other than 115, whose text is
   17,917 words. 22 packets of `t3` and 139 of `t17` hold a section read this way, 58 of them
   from Pub. L. 94–553, title I, § 101.

## Costs

- **50 of the 287 attribution requests of the positive-law sets built before this change read
  differently now**: 1 of `t1` (1 U.S.C. 112b), 18 of `t4` (4 U.S.C. 4 to 10 and 116 to 126), 31
  of `t35` (35 U.S.C. 156, 200 to 211, 311 to 319 and 321 to 329) and none of `t9`. Their layers
  stay as published, built from packets that held the provision's first part.
- **A quoted section is matched by its number alone.** A long provision that quoted a section of
  another title or Act under the Code section's number would be read as the section's text. A
  number the provision sets out twice gives nothing (ADR-0116). The 161 texts read this way in
  `t3` and `t17` are each the Code section's own: 156 hold the section's heading as the Code has
  it now, and the other 5 are 3 U.S.C. 6 and four sections whose heading a later Act changed
  (17 U.S.C. 117, 411, 602 and 1010).
- **A quoted heading is a quoted section in an Act's XML.** Pub. L. 98–497, § 107(e)(2)(A), amends
  the heading of 3 U.S.C. 6 to read `“§6. Credentials of electors; …”`. The packet of 3 U.S.C. 6
  holds section 107 up to that heading, 18,529 characters, where it held the first 12,000.
- **A run reads one more address**, and an offline run needs it in its cache.
- **An enacting Act cited without a section is read by page**, as before: the credits of Titles
  1, 3, 4, 9 and 35 cite `June 25, 1948, ch. 644, 62 Stat. 672` and the like.

## Verified

`tests/test_provenance.py`: a chapter added in quoted text is read under the Code's number, and
without that number the provision is carried whole; a title set out without quotation is read by
section, the title's own section 101 is read for 17 U.S.C. 101, a number the title does not hold
gives the provision, and a section under a `content` element or directly below the provision is
not read; outside a positive-law title the unquoted title is not read; the titles list answers
for `5`, `5a`, `20` and a title it does not hold, and a 404 raises.

On the two sites: the packet of 3 U.S.C. 401 holds 1,449 characters of Pub. L. 104–331, § 2(a),
and that of 17 U.S.C. 501 holds 1,997 characters of Pub. L. 94–553, title I, § 101. The 58
attribution requests of `t3` are 69,168 words, and were 188,278. The 287 sections of `t1`, `t9`,
`t4` and `t35` were collected again offline from the cache of their builds, and the request of
each was looked up among the answers those builds stored: 237 are there and 50 are not.
`uv run pytest -m 'not slow'` with no database: 1,070 passed, 290 skipped.

# ADR-0138 — A section of an enacted title cited by a page is read at its own address

**Status:** accepted (2026-12-24). Amends ADR-0101's collector and ADR-0123.

**Related:** ADR-0101 (the collector), ADR-0116 (the Act text read for a section is the section
as the Act enacted it), ADR-0123 (a section of a title enacted as positive law is read under its
number in the Code), ADR-0134 (the pages a credit prints).

## Context

The credit of a section that the enacting Act of its title set out cites that Act by a page and
names no section of it: `Pub. L. 95–598, Nov. 6, 1978, 92 Stat. 2559` for 11 U.S.C. 303,
`June 25, 1948, ch. 645, 62 Stat. 756` for 18 U.S.C. 1111, `June 25, 1948, ch. 646, 62 Stat.
930` for 28 U.S.C. 1331. For a law cited without a section the collector read the cited page
as printed.

A page is not a section. The first requests of Title 11's 278 sections held one page of the
1978 Act each. Section 303 runs from 92 Stat. 2559 to 2560: the page gave 3,316 of its 5,376
characters and stopped in subsection (g). The workers that answered those requests reported a
text cut short in about 60 sections, and marked words `open` where the missing text would have
settled them (11 U.S.C. 1145(a)(4)). A page of the 1948 Acts holds four or five sections.

The Statutes at Large site holds each section such an Act sets out as a section of its own,
under the title: `/us/pl/95/598/tI/s101/t11/ch3/schI/s303`, `/us/pl/80/772/t18/ptI/ch51/s1111`,
`/us/pl/80/773/t28/ptIV/ch85/s1331`, `/us/pl/89/554/t5/ptI/ch1/s101`. Its answer for a page
(`/us/stat/92/2559`) lists the units on the page, each with its address, its number and whether
it is a section.

## Decision

1. **`_enacted_on_pages` in `provenance/collect.py`** reads the section. It applies to a
   reference that names a law without a section, where the law is the section's own law
   (ADR-0116) and the section's title is enacted as positive law (ADR-0123).
2. **The section is found on the cited page.** Among the units the site lists on a page the
   credit cites for the law, it is the one that is a section, has the section's number in the
   Code, and stands under the title: a level `t11` in its address for a section of Title 11.
   The Act's own section of the same number on the page (`/us/pl/95/598/tI/s101` beside
   11 U.S.C. 101) stands under no such title.
3. **The text is the site's answer at that unit's address**, carried to `SECTION_CHARS`. Its
   label is `Pub. L. 95–598, the section it sets out as section 303`, the form ADR-0123 gives a
   section read from inside a provision.
4. **Otherwise the page is read as printed, as before**: where no cited page lists such a
   section, a page lists more than one, the site holds more than one section under the
   address, the law is one that amended the section, or the title is not enacted as positive
   law.
5. `collect` passes the title's number to `_sources`, and `_sources` to `_statute_text`
   (`title`).
6. **The prompts are unchanged.**

## Consequences

- The requests of Titles 11, 18 and 28 hold the enacted section whole. Title 11's first
  attributions, on the page texts, are not used: the sections whose request changed are
  attributed again.
- The requests of a section of Titles 1, 3, 4, 5, 9 and 35 that the enacting Act set out read
  differently with this collector. Their layers stay as published, and how many of their
  requests differ is not measured.
- One more request to the Statutes at Large site for each such section.
- The text is the site's reading of the volume: vendor OCR for the Acts of 1948, 1966 and
  1978. A section the volume's markup does not hold as a unit is read from the page.

## Verification

- `tests/test_provenance.py::test_a_section_of_an_enacted_title_cited_by_a_page_is_read_at_its_own_address`:
  the title's section and not the Act's own section 101, the section whole, and each case of
  decision 4.
- `python -m provenance collect` for 11 U.S.C. 303 (5,376 characters, 3,316 before), 101
  (13,935), 1145, 18 U.S.C. 1111 and 2, 28 U.S.C. 1 and 1331 and 5 U.S.C. 101: each has the
  enacted section, from its number to its end. 11 U.S.C. 1532, which Pub. L. 109–8 added, and
  17 U.S.C. 501, whose credit cites a section of the 1976 Act, read as before.

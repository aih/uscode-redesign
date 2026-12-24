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
(`/us/stat/92/2559`) lists the units on the page, each with its address, its number, its heading
and whether it is a section.

The site's text of the 1948 Acts is vendor OCR, and its numbers are not always the Act's. On
62 Stat. 955 it holds the text of 28 U.S.C. 1917 under the number 1916 and that of section 1918
under 1917, each under its own heading, and no unit there has the heading of section 1916. A
section that a later Act renumbered stands in the enacting Act under its first number: the
credit of 11 U.S.C. 930 begins `92 Stat. 2623, § 927` and says `renumbered § 930`, and 18 U.S.C.
210 was enacted as section 214.

## Decision

1. **`_enacted_on_pages` in `provenance/collect.py`** reads the section. It applies to a
   reference that names a law without a section, where the law is the section's own law
   (ADR-0116) and the section's title is enacted as positive law (ADR-0123).
2. **The candidates are on the cited page.** They are the units the site lists on a page the
   credit cites for the law that are sections and stand under the title: a level `t11` in
   their address for a section of Title 11. The Act's own section of the same number on the
   page (`/us/pl/95/598/tI/s101` beside 11 U.S.C. 101) stands under no such title.
3. **The section is the candidate with the Code's heading, and otherwise the candidate with
   one of the section's numbers.** Headings are compared by their letters and digits alone,
   without case (`_letters`). One candidate with the Code's heading is the section, whatever
   number the site gives it. With none, or several, the section is the one candidate with one
   of the section's numbers.
4. **The section's numbers** are its number in the Code and the number it was enacted under.
   `_Credit.enacted_as` is the second: the section number that ends the credit's first
   citation (`92 Stat. 2623, § 927`), read where the credit says `renumbered §`. The section's
   own law is read at the enacted number alone, and a later law at the Code's number and then
   at the enacted one.
5. **The text is the site's answer at that unit's address**, carried to `SECTION_CHARS`. Its
   label is `Pub. L. 95–598, the section it sets out as section 303`, the form ADR-0123 gives a
   section read from inside a provision. A section found by its heading under another number
   has `June 25, 1948, ch. 646, the section it sets out under this section's heading, numbered
   1916 in this text`.
6. **Otherwise the page is read as printed, as before**: where no cited page has one such
   candidate, the site holds more than one section under the address, the law is one that
   amended the section, or the title is not enacted as positive law.
7. `collect` passes the title's number and the section's heading to `_sources`, and `_sources`
   to `_statute_text` (`title`, `heading`).
8. **The prompts are unchanged.**

## Alternatives

A match by number that also asked for a heading like the Code's (`SequenceMatcher`, a
threshold) was built and measured on Title 28: 47 requests changed, about 40 of them sections
whose heading a later Act rewrote, which went back to the page as printed. It was removed.

## Consequences

- 246 of Title 11's 278 requests, 558 of Title 28's 766 and 803 of Title 18's 1,321 hold a
  section an Act set out, read whole. The others are sections a later law added, read at the
  section of that law the credit cites.
- 175 of Title 11's requests changed with the match by number, on the page texts of the first
  collection, and those sections were attributed again. 1 more (11 U.S.C. 930) changed with
  the enacted number, and 7 of Title 28's (28 U.S.C. 172, 257, 567, 568, 1745, 1917 and 1918)
  with the heading and the enacted number.
- A section that a later Act restated under a heading another section had in the enacting Act
  is given that other section: 28 U.S.C. 172 has the 1948 Act's section 173, and 18 U.S.C. 603
  and 607 have each other's. The label names the number, and the three answers give the
  heading to the later Act.
- 28 U.S.C. 1916 has the site's unit numbered 1916, which holds the text of section 1917. Its
  headings are attributed on the credit.
- A section on no page its credit cites reads the page as printed: 28 U.S.C. 1781 and 1919,
  and 18 U.S.C. 2390.
- The requests of a section of Titles 1, 3, 4, 5, 9 and 35 that the enacting Act set out read
  differently with this collector. Their layers stay as published, and how many of their
  requests differ is not measured.
- One more request to the Statutes at Large site for each such section.
- The text is the site's reading of the volume: vendor OCR for the Acts of 1948, 1966 and
  1978.

## Verification

- `tests/test_provenance.py::test_a_section_of_an_enacted_title_cited_by_a_page_is_read_at_its_own_address`:
  the title's section and not the Act's own section 101, the section whole, and each case of
  decision 6.
- `tests/test_provenance.py::test_a_section_of_an_enacted_title_is_found_by_its_heading_and_by_the_number_it_was_enacted_under`:
  28 U.S.C. 1916 to 1919 on a page that numbers them as the site does, a heading two units
  have, a unit with no heading, and `enacted_as` for the credits of 11 U.S.C. 930 and of a
  section renumbered at once.
- `python -m provenance collect` for 11 U.S.C. 303 (5,376 characters, 3,316 before), 101
  (13,935), 1145, 18 U.S.C. 1111 and 2, 28 U.S.C. 1 and 1331 and 5 U.S.C. 101: each has the
  enacted section, from its number to its end. 11 U.S.C. 1532, which Pub. L. 109–8 added, and
  17 U.S.C. 501, whose credit cites a section of the 1976 Act, read as before.

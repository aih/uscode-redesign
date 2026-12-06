# ADR-0114 — A cited section is read in the division the Code names, and a law a Codification note names as the basis of the text is a source

**Status:** accepted (2026-12-06). Amends ADR-0101's collector.

**Related:** ADR-0101 (the packet and the closed list of sources), ADR-0106 (a run in a session),
ADR-0110 (the Revised Statutes as a source).

## Context

The collector (`provenance/collect.py`) builds a section's packet: the closed list of sources, and
for each law the text of the provisions the Code cites, read from the Statutes at Large site.

**The list of sources.** The list held each law the source credit names and each further law an
Amendments note names. 8 U.S.C. 1231(i) is the text of former 8 U.S.C. 1252(j), which Pub. L.
104–208, § 306(a)(1), redesignated and moved. The section's Codification note says that text "was
based on section 242(j) of act June 27, 1952, ch. 477, title II, ch. 5, as added Sept. 13, 1994,
Pub. L. 103–322, title II, § 20301(a)". The source credit does not cite Pub. L. 103–322, so the
list had no entry for it, and the answer for the section left the fifteen passages of subsec. (i)
`open`. The answer passed its review, since `open` was the only kind the list allowed.

**The text of a cited section.** The Code's notes cite a section of a law by its number:
`Pub. L. 104–208, § 306(a)(1)`, with the reference `/us/pl/104/208/s306/a/1`. The Statutes at
Large site answers such a reference with `resolution: "section_number"`: the first section of that
number in the law. Pub. L. 104–208 has five divisions. Division A's title III and division C's
title III each have a section 306, and the site serves division A's. The source credit of
8 U.S.C. 1231 cites `Pub. L. 104–208, div. C, title III`. The packet for the section held "Sec.
306. None of the funds available to the Judiciary…" as the text of § 306(a)(1).

The site also numbers some elements alike: division A of Pub. L. 104–208 holds several
appropriations Acts, three of which have a title III with a section 306, and all three are
`/us/pl/104/208/dA/tIII/s306`. The site's answer gives the count as `occurrences` and the text of
one.

Workers of the Title 8 run reported both: the statute text for Pub. L. 104–208, Pub. L. 108–447
and Pub. L. 105–277 was another section of the Act. In that run's report the statute match for
Pub. L. 104–208 was 0 in 63 of the 88 sections that name it.

## Decision

1. **A law that a Codification note names in a paragraph that says what text was "based on" is in
   the section's list of sources.** `_sources` reads the references of such a paragraph as it
   reads those of an Amendments note. The source has `in_credit` false, and a request shows it as
   "named in a note only". A Codification paragraph without those words adds no source.
2. **A section the site found by number alone has to be in the division the Code names for it.**
   That division is, in order: the one in the reference's own path; the one the source credit
   lists the section under; the one division the Code names for the law in the section's other
   references and in the credit. `_placed` reads the credit's words for the second: in `Pub. L.
   106–386, div. A, § 107(f), div. B, title V, §§ 1506(a)(1), 1513(f), Oct. 28, 2000`, section 107
   is in division A and sections 1506 and 1513 in title V of division B, and only the first of the
   three is a reference. Where the section the site served is outside that division, or the Code
   names more than one division and lists the section under none, `_sections_in` reads the site's
   list of what the named title holds, then of what its division holds, and the one section of
   that number found there is read in its place. Where there is none, or more than one, the
   provision has no statute text, and the packet says why.
3. **Where the Code names no division for the law, the section found by number is taken**, as
   before.
4. **An identifier that the site holds more than one section under gives no statute text**
   (`occurrences` above 1). The packet says how many sections the identifier has.
5. **A law cited more than once without a section has one statute text.** Each such reference
   leads to the same pages of the Statutes at Large (`_narrowest`).
6. **The prompts are unchanged**: `method-3`, `attribute-3` and `review-3`. The layers already
   published stay as built.

## Consequences

- Over the 282 sections of Title 8 that were built, the packets of 88 differ. Of 2,191 statute
  texts, 1,928 are as they were. 125 were another section of the Act and are now the section cited:
  111 of Pub. L. 104–208, 7 of Pub. L. 114–113, 3 of Pub. L. 108–447, 2 of Pub. L. 117–103 and 1
  each of Pub. L. 108–7 and Pub. L. 118–42. 133 are new, each for a reference that had led to a
  text another reference already gave. 5 provisions that had a text have none, each with its
  reason: two references to `/us/pl/105/277/dA/tI/s116` (3 sections under it), one to
  `/us/pl/101/515/tII/s210` (2 sections), and two to sections Pub. L. 106–113 enacted by
  reference. 8 U.S.C. 1231 gains Pub. L. 103–322 as a source and 8 U.S.C. 1222 gains Pub. L.
  101–649.
- Thirteen sections of Title 8 are built again under this collector: the eight whose packet had
  another division's section of a law GPO publishes (8 U.S.C. 1103, 1186b, 1187, 1255, 1356, 1380,
  1381 and 1612), the two that gain a source, and 1201, 1324 and 1324b. The other 75 whose packets
  differ do so in a text the Statutes at Large site holds from OCR, and stay as built.
- The first packet that names a division reads the site's lists for it: up to `PARTS_READ`, 120,
  requests for one lookup, kept in the collector's cache.
- A packet built before this change and one built after it differ for the same section, so a
  build that is waiting on a batch when this change is deployed sends the changed requests again.
- A section cited by number alone in a law with divisions, where the Code names no division
  anywhere in the section, is still the first the site finds.
- The source credit's list of sections, `§§ 305(a)(3), 306(a)(1), 328(a)(1)`, is printed without
  references. The collector reads it for where a section is, and reads no statute text for a
  section that only that list names.

## Verified

`tests/test_provenance.py` holds the cases against a stand-in for the Statutes at Large site: a
section read in the title the credit names, the division taken from a reference that names a
section and from the credit's words, a section found in another title of the division, one that
the division does not hold, a law with no division named, a shared identifier, a Codification
note's law, and a law cited twice without a section. The packet of 20 U.S.C. 1681 and the two
golden layers are unchanged.

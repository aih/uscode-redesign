# ADR-0116 — A section's own Act text is read whole, from the provision that sets it out and from the words of the source credit

**Status:** accepted (2026-12-07). Amends ADR-0101's collector and ADR-0114.

**Related:** ADR-0101 (the packet), ADR-0106 (a run in a session), ADR-0108 (`method-3`), ADR-0114
(the division a cited section is read in).

## Context

The collector (`provenance/collect.py`) gives each law in a section's packet the text of the
provisions the Code cites, read from the Statutes at Large site, and cut each text at
`STATUTE_CHARS`, 12,000 characters.

**One provision that sets out many sections.** Pub. L. 98–549, § 2, inserts title VI of the
Communications Act of 1934 as quoted text: 21 sections, 68,106 characters. The credit of each of
those sections cites `Pub. L. 98–549, § 2`, so each packet held the first 12,000 characters, which
end within section 612. The packets of 47 U.S.C. 533, 541, 542, 544 to 547, 551 and 553 to 559 held
no Act text of their own section. Pub. L. 104–208, div. C, § 304(a)(3), inserts sections 239 to
240C of the Immigration and Nationality Act the same way, and section 240 (8 U.S.C. 1229a) begins
4,400 characters in and is 13,400 long.

**A long section.** Section 302(a) of that Act restates section 235 (8 U.S.C. 1225) in 13,700
characters and § 306(a)(2) restates section 242 (8 U.S.C. 1252) in 14,300.

**Sections the credit prints as words.** A credit's reference stops before a list of sections:
`Pub. L. 104–208, div. C, title III, §§ 308(g)(8)(D), 384` is the reference
`/us/pl/104/208/dC/tIII` followed by words, and `June 27, 1952, ch. 477, title II, ch. 4, § 235`
is the reference `/us/act/1952-06-27/ch477` followed by words. ADR-0114 read those words for the
division a section is in and read no text for a section only they name. Section 384 enacted
8 U.S.C. 1367 and no reference names it, and the packet of a section of the 1952 Act held the
pages the credit cites in place of the section.

**A section added by a later law.** `June 27, 1952, ch. 477, title II, ch. 4, § 240, as added
Pub. L. 104–208` cites the 1952 Act for a section it did not have in 1952. The Act as enacted had
another section 240, and the packet printed it as the 1952 Act's text.

**A renumbered section.** `Pub. L. 95–87, title IV, § 413, formerly § 412, Aug. 3, 1977` cites
the section by the number it has now. Section 413 of the Act as enacted is the section now
numbered 414, and the packets of 30 U.S.C. 1242 and 1243 each held the text of the next section.

**A section that another law's section sets out.** The Act of Feb. 25, 1913, ch. 72, has one
section, which amends the Act of May 16, 1910, to read as five quoted sections. The credit of
30 U.S.C. 3 cites `Feb. 25, 1913, ch. 72, § 2`, the site holds no section 2 of that Act, and the
packet said "not in this law as enacted".

## Decision

1. **A section the credit prints as words is read like a referenced one.** `_read_credit` walks
   the words between the credit's references, as `_placed` did, and returns for each law a
   reference for every section in them: the path the credit has reached (`div. C, title III`),
   the section's number and what follows it (`308(g)(8)(D)` gives `/s308/g/8/D`). A subsection
   after a comma belongs to the last section (`§ 1196(a), (b)`), and anything else after a number
   (`(e)–(g)`) leaves the section alone. Such a reference is read unless a reference of the Code
   already names the same section and provision of the law. One that the site has no text for
   adds no line to the packet. Where every one of them fails, the law's text is what it was
   before: the provision or the pages its own reference gives.
2. **The section's own law** is the first law the credit cites, or the law after `as added`
   where those words follow the first law's reference. A credit that begins with the Revised
   Statutes has none. The **section's own numbers** are those the credit gives it in the first
   law, the number after `formerly` before the others.
3. **A provision longer than `STATUTE_CHARS` that sets out the section is read as that section.**
   `_set_out_in` reads the provision's XML (the `provision.xml` of the site's answer, or for a
   whole section its `?format=xml`, through `Fetcher.text`) for `section` elements inside
   `quotedContent`, and takes the one whose number is one of the section's own. The text is the
   provision's words before the quotation, then that section. The packet's line reads
   `Pub. L. 104–208, div. C, title III, § 304(a)(3), the section it sets out as section 240`.
   The numbers are tried in order, and a number the provision sets out two sections under gives
   the provision as before.
4. **The section's own text is carried up to `SECTION_CHARS`, 60,000 characters**: a section read
   under decision 3 or 7, and a provision of the section's own law. Every other provision is cut
   at `STATUTE_CHARS` as before.
5. **Where the credit says a later law added the section, the first law has no statute text.**
   The packet's line gives the reason: "the credit says Pub. L. 104–208 added the section". The
   law stays in the list of sources.
6. **A reference the credit follows with `formerly § 412` is read at that number**, and the
   packet's line reads `Pub. L. 95–87, title IV, § 413, formerly § 412`. Words after the date
   (`renumbered § 413`) are not read.
7. **A section a small law sets out is read where the law has no section of that number.** Where
   the site answers a cited section with the law itself, and the law has at most `SETTING_OUT`,
   three, sections and nothing else, `_set_out_by` reads each for a quoted section of that
   number. One match is the text, and the line reads `Feb. 25, 1913, ch. 72, § 2, as section 1
   of the Act sets it out`.
8. **Two texts of one law longer than `STATUTE_CHARS`, one of which contains the other, are one
   text.** `§ 306(a)(2)` and `§ 306(a)` both set out section 242.
9. **The prompts are unchanged**: `method-3`, `attribute-3` and `review-3`. The layers already
   published stay as built, except the sections of the sets named under Consequences.

## Consequences

- The packet of 8 U.S.C. 1229a holds section 240 as § 304(a)(3) sets it out, 13,199 characters,
  where it held the first 12,000 of the provision: section 239 and the start of 240. 8 U.S.C.
  1183a holds section 213A whole (12,454 characters), 1225 section 235 (13,723) and 1252 section
  242 (14,327). 8 U.S.C. 1367 holds § 384 of Pub. L. 104–208 (3,800). 47 U.S.C. 531 holds section
  611 as Pub. L. 98–549, § 2, sets it out (2,234). 30 U.S.C. 3 holds section 2 as the 1913 Act
  sets it out, and 30 U.S.C. 1242 holds § 412 of Pub. L. 95–87.
- A section of an Act the credit cites as `June 27, 1952, ch. 477, title II, ch. 4, § 235` has
  the section's text (5,012 characters for § 235) where it had the page the credit cites.
- Most packets differ from the ones built before: a packet gains a text for each listed section
  no reference names, and the first law's line changes in every section a later law added. A
  build that is waiting on a batch when this change is deployed sends the changed requests again,
  so a build on the box is started after the deploy that carries this change, or finished before
  it.
- The requests of the sets already built had a text cut at `STATUTE_CHARS` in 187 sections: 91 of
  Title 47, 27 of Title 30, 25 of `t8` and 2 of `t8-2`, 21 of Title 45, 19 of Title 52 and 1 each
  of Title 24 and Title 18 Appendix. Three sets hold the sections built again:
  `t8-3` (91 sections: the 75 of ADR-0114 whose packets had another division's text from OCR, the
  other 14 of `t8` with a cut text, and 8 U.S.C. 1324b and 1356), `t47-2` (the 91 of Title 47) and
  `t30-2` (26 sections: 18 of the 27 of Title 30, and 30 U.S.C. 3, 5, 6, 665, 666, 668, 1242 and
  1243; the requests of the other nine, 30 U.S.C. 812 to 819 and 821, are unchanged). A set that
  sorts after another supplies a section both hold (`storage/layers.py`). The sections of Titles
  45, 52, 24 and 18 Appendix stay as built.
- The three sets were built on 2026-12-07. 90 of the 91 sections of `t8-3` passed (8 U.S.C. 1356
  is held), all 91 of `t47-2`, and 23 of the 26 of `t30-2` (30 U.S.C. 226, 613 and 1232 are held
  and keep their layers of `t30`).
- A request for a section with a long text of its own is larger: up to 60,000 characters of that
  text in place of 12,000.
- The collector asks the Statutes at Large site for more: one request for each listed section, and
  one for the XML of a whole section longer than `STATUTE_CHARS` that a reference names without a
  provision. Each is kept in the collector's cache.
- A provision under `STATUTE_CHARS` that sets out several sections is printed whole, as before.
- Pub. L. 95–164, § 201, restates title I of the Federal Coal Mine Health and Safety Act of 1969,
  and the site's file of § 201 ends after section 101 of that title. 30 U.S.C. 811 has section
  101 as § 201 sets it out. 30 U.S.C. 812 to 825 have the first 12,000 characters of § 201, as
  before.
- A list the credit gives as a range (`§§ 401–403`) is read as one number, which the site does
  not hold, and adds no text.
- A provision that sets out a section of the same number of another Act would be read as the
  section's own text. The packet's line names the provision and the number.

## Verified

`tests/test_provenance.py` holds the cases against a stand-in for the Statutes at Large site: the
credit's words read into references, a former number and the law after `as added`; a section the
credit prints as words read once, dropped where the law has none, and the pages kept where no
listed section can be read; a long provision read as the section it sets out, from the answer's
XML and from a whole section's; the section's own law carried to `SECTION_CHARS` and another law
cut at `STATUTE_CHARS`; a section read at its former number; a section a one-section law sets out,
and a law of five sections not searched; and a body that is not JSON fetched and cached as text.
The packet of 20 U.S.C. 1681 gains the text of `Pub. L. 96–88, title V, § 507`, which its credit
prints as words, and the two golden layers are unchanged.

## Addendum (2026-12-07): the heading an Act prints above a quoted section's number

Pub. L. 105–220, title IV, §§ 403, 405, 407 and 409, set out sections of the Rehabilitation Act
of 1973 in quoted text, and the site's XML has each section's heading beside the section, in a
wrapper that holds the two alone: `<level><heading class="centered">…</heading><section>…
</section></level>`. `_set_out_in` read the `<section>` element, so the text it gave began at
`Sec. 14.` and left the heading out. The cache holds 42 quoted sections of that form, all in those
four provisions.

`_heading_above` returns the heading of such a wrapper, and `_set_out_in` puts it before the
section's words: `“transfer of funds “Sec. 14. (a) Except as provided…`. A section with a
heading of its own, and a wrapper that holds a third element, give none.

The requests of 34 sections of Title 29 change, and no other request in the cache: 29 U.S.C. 701
to 716, 718, 760 to 765, 780 to 785, 795g, 795h, 795j, 795k and 795m. `provenance/sets/t29-2.json`
is those sections built again on 2026-12-07; all 34 passed, 29 U.S.C. 705, 713, 714 and 715 among
them, which `t29` holds back. In 19 of the sections `t29` supplied, the heading is now the Act's:
17 had it as the editors' (702 to 704, 706 to 708, 710 to 712, 760, 763 and 780 to 785), and 765
and 795g had it as Pub. L. 105–277's. `t29-2` sorts after `t29` and supplies the 34.

`tests/test_provenance.py` holds the case: a heading in a wrapper beside each of two quoted
sections is read with the section the credit names, and a wrapper with a third element gives the
section's words alone.

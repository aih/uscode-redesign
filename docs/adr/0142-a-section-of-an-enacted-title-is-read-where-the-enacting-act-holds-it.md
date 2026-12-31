# ADR-0142 — A section of an enacted title is read where the enacting Act holds it

**Status:** accepted (2026-12-30). Amends ADR-0101's collector, ADR-0123 and ADR-0138.

**Related:** ADR-0116 (the Act text read for a section is the section as the Act enacted it),
ADR-0123 (a section of a title enacted as positive law is read under its number in the Code),
ADR-0138 (a section cited by a page is read at its own address).

## Context

Titles 23, 46 and 49 are enacted as positive law. Title 23's credits cite Pub. L. 85–767 by a
page alone, and ADR-0138 reads those sections at their own addresses. The credits of Titles 46
and 49 have three other forms, and the first ten sample packets of the two titles held, for
the section's own law, a printed page, one sentence, or nothing.

- **Pub. L. 103–272, § 1(d) and (e)** enacted subtitles II, III and V to X of title 49:
  `Pub. L. 103–272, § 1(e), July 5, 1994, 108 Stat. 863` for 49 U.S.C. 20101. The Statutes at
  Large site holds no subsection (e) of section 1 and answers the reference with section 1 by
  prefix, so the packet said "not in this law as enacted". It holds subsection (d) as one
  sentence, "Title 49, United States Code, is amended by adding the following immediately after
  subtitle I:". The sections themselves are units beside the law's own sections, with no level
  for the title: `/us/pl/103/272/stV/ptA/ch201/schI/s20101`. 676 of Title 49's 1,311 sections in
  force have such a credit.
- **Pub. L. 97–449, § 1(b)** enacted subtitle I of title 49. The site holds the provision as one
  sentence and the sections under the title, `/us/pl/97/449/t49/stI/ch3/schI/s301`. ADR-0138
  reads such a unit only where the credit cites the law without a section. 43 sections.
- **Pub. L. 98–89** enacted subtitle II of title 46, and its credits cite it by a page alone:
  `Pub. L. 98–89, Aug. 26, 1983, 97 Stat. 510` for 46 U.S.C. 3301. The law has four sections on
  the site. Section 1 holds the subtitle as quoted text, 277 sections in 470,152 bytes of XML,
  and the site's answer for a page of it lists no unit. The packet had the page as printed,
  which holds the end of section 3101, section 3301 and the start of section 3302. 241 of Title
  46's 1,004 sections in force.

Pub. L. 109–304, 99–509, 100–424, 100–710 and 104–88 set their sections out as quoted text in
the provision the credit cites, and ADR-0123 reads them.

## Decision

1. **A provision that enacts the title and does not hold the section.** For the section's own
   law, in a title enacted as positive law, `_statute_text` in `provenance/collect.py` looks for
   the section on the pages the credit cites for the law (`_enacted_on_pages`, ADR-0138) in two
   more cases: the site answers the cited provision by prefix and no section of the law sets
   the section out; or the site holds the provision and its words print no section under the
   section's number (`_prints_section`: `§ 40122.` or `Sec. 40122.`). The label is `Pub. L.
   103–272, § 1(e), the section it sets out as section 20101`. A provision the site holds
   whose words give the section's number (`_names_section`) is the text: the credit of 49
   U.S.C. 41107 cites `Pub. L. 103–272, §§ 1(e), 4(k)(1)`, and section 4(k)(1) reads "In
   sections 41107, 41901(b)(1), 41902(a), and 41903(a) and (b), strike".
2. **Units with no level for the title.** Where a cited page lists no section under the title
   (`t49` in the address), `_enacted_on_pages` takes the sections on the page that stand under a
   chapter of the law and under no section of it (`_under_a_chapter`). The section is chosen
   among them as ADR-0138 chooses: the one with the Code's heading, and otherwise the one with
   one of the section's numbers.
3. **A law whose section sets the title out.** Where the credit cites the law by a page alone
   and no cited page lists the section, and the law has at most `ENACTING` (6) sections and
   nothing else, `_enacted_in_sections` reads each of them in order and takes the section the
   first one sets out under the section's number (`_set_out_in`, with ADR-0123's reading of
   text set out without quotation). The text begins with the provision's words before the
   quotation, as ADR-0116 has it.
4. **A section set out in quoted text is found by the number it prints.** `_set_out_in` finds
   a section by the number its `<num>` prints (`_printed_number`: `§ 12302.`) and otherwise by
   that element's `value`. The site's XML of Pub. L. 98–89, § 1, gives 9 of its 277 sections
   another `value` than the number printed: `value="7304"` on section 7305, `121302` to `121307`
   on sections 12302 to 12307, and `121308` on sections 12308 and 12309. Read by `value`, 46
   U.S.C. 7304, 7305 and 12302 to 12309 had the page as printed.
5. **A provision whose text on the site ends inside the section it adds.** Where the site's
   text of a cited provision opens a quotation and does not close it (`_left_open`), the
   section is read from the whole section of the Act that holds the provision: from the mark
   that opens it (`“§ 3507.`) to the next quoted section's mark or the section's end
   (`_quoted_in_text`), after the provision's words before the quotation. A number the Act's
   section marks twice gives no text. Pub. L. 111–207, § 3(a), ends on the site at 3,141
   characters, inside the section 3507 it adds, and the rest of that section and section 3508
   stand in the Act's section 3 under `/us/pl/111/207/s3/ii`. 46 U.S.C. 3507 has 15,214
   characters of the Act and 3508 has 3,925.
6. **A section the site holds as no unit.** Where no cited page lists the section, it is read
   from the words of a cited page (`_printed_on_pages`): from its mark (`§ 20114.`), printed
   once on the page and outside quotation, to the next section's mark or the next chapter's
   heading, on that page or on at most `PAGES_READ` (6) pages after it. The label is `Pub. L.
   103–272, § 1(e), the section it sets out as section 20114 (108 Stat. 870)`. The site's
   answer for 108 Stat. 870 lists sections 20113 and 20115 of the law and no section 20114,
   and the page's words print `§ 20114. Judicial procedures`.
7. **A section a later law restated.** A credit cites a law that restated the section the way
   it cites the law that enacted it: `renumbered § 31504 and amended Pub. L. 103–272, § 1(c),
   (e), July 5, 1994, 108 Stat. 745, 1030` for 49 U.S.C. 31504. For a law that is not the
   section's own, where the site answers the cited provision by prefix, the section is looked
   for on every page the credit prints for the law (`law_pages`, which `_sources` passes to
   `_statute_text`) as decision 1 looks for it. `§ 1(e)` of that credit has the text of
   `/us/pl/103/272/stVI/ptB/ch315/s31504`, on 108 Stat. 1030, and `§ 1(c)` keeps its sentence.
   49 U.S.C. 31501 to 31504 have such a credit.
8. **A section a law adds, held beside the section that adds it.** The site's section 205 of
   Pub. L. 103–305 ends at "Chapter 413 of subtitle VII is amended by adding at the end the
   following:", and the section it adds is a section of its own beside it,
   `/us/pl/103/305/tII/s41311`. Where a cited page lists no section under the title and none
   under a chapter of the law, `_enacted_on_pages` takes the sections on the page that stand
   beside the section holding the cited provision, under one of the section's numbers
   (`_beside_its_provision`), and reads one whose text begins with the section's mark in
   quotation (`“§41311.`). 49 U.S.C. 41311 and 41719 are read this way, the second under
   41715, the number it was enacted under.
9. **A section set out under a provision the site does not hold.** The site holds no (A)
   under paragraph (51) of section 6 of Pub. L. 103–429 and answers the reference `§ 6(51)(A)`
   with section 6, whose words print `(51) (A) Chapter 413 is amended by adding immediately
   after section 41311 the following: “§41312. …”. (B)`. For the section's own law, where no
   rule above finds the section, it is read from the words of the section the site served
   (`_quoted_under`): from the last print before the section's mark of the first designator
   the reference names below the Act's section (`(51)`), to the quotation mark that closes
   the section, the first one followed by a designator outside quotation, by `SEC.` or by the
   end of the text. A mark the text prints twice gives no text. 49 U.S.C. 41312 is read this
   way.
10. **Otherwise as before.** A provision that prints the section is the text, and no page is
    read for it. A reference no rule reads has the text it had: the provision, the page as
    printed, or none.
11. **The prompts are unchanged.**

## Consequences

- The packets of Titles 46 and 49 hold the section as its own Act set it out. The counts by
  label are in BUILDLOG 203.
- The requests of a section of Titles 1, 3, 4, 5, 9, 11, 17, 18, 28, 35 and 54 can differ from
  the ones their layers were built on where a credit has one of these forms. Those layers stay
  as published, and a refresh (ADR-0141) that builds such a section again reads it this way.
- A section of a provision that the site holds whole and under 12,000 characters is read with
  its neighbours: Pub. L. 109–304, § 4, sets out the 27 sections of subtitle I of title 46, and
  each of their requests holds all of section 4.

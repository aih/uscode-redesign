# ADR-0139 — A public law a credit prints as words is a source

**Status:** accepted (2026-12-24). Amends ADR-0101's collector.

**Related:** ADR-0101 (the collector and a layer's sources), ADR-0110 (the Revised Statutes,
printed as words), ADR-0116 (a section the credit prints as words after a reference), ADR-0119
(a joint resolution cited by its number), ADR-0138 (a section of an enacted title cited by a
page).

## Context

The collector takes a section's laws from the references in its source credit: the source marks
`Pub. L. 89–554` up as a reference to `/us/pl/89/554`.

Two credits of the Code at release point 119-154 print a public law as words with no reference.
The credit of 5 U.S.C. 3108 is `(Pub. L. 89– 554, Sept. 6, 1966, 80 Stat. 416.)`, with a space
after the dash, and its one reference is the page. The credit of 8 U.S.C. 1104 has `Pub. L.
87-510, § 4(a)(2), June 28, 1962, 76 Stat. 123`, with a hyphen, between two laws that have
references.

The packet of 5 U.S.C. 3108 had the Code's editors as its one source, and the section had no
layer. The packet of 8 U.S.C. 1104 had Pub. L. 87–510 from the section's Amendments note,
"named in a note only", with no statute text.

## Decision

1. **A public law the credit prints as words outside its references gets a reference.**
   `_with_laws_in_words` in `provenance/collect.py` finds `Pub. L.`, a Congress, an en dash or a
   hyphen, any space and a number (`_LAW_IN_WORDS`) in the credit's text. Where the words are
   inside no reference, it adds a reference whose target is `/us/pl/{congress}/{number}` and
   whose text is the words as printed, in the place the credit prints them.
2. **The reference is read like the others.** `_sources` passes the references it returns to
   `_read_credit` and reads the credit's laws from them. The sections printed after the law
   are read as words (`§ 4(a)(2)`, ADR-0116), the pages printed after it are its pages, the law
   is in the credit, and a section of an enacted title whose law is cited by a page is read at
   its own address (ADR-0138).
3. **A law a reference names adds none.** The words of `Pub. L. 104–208, div. C, title III`
   are inside their reference.
4. **The source has the law's label**, `Pub. L. 89–554`. Its `cited` has the words as printed,
   and so has a statute text's label that begins with the reference's text: `Pub. L. 89– 554,
   the section it sets out as section 3108`.
5. **The prompts are unchanged.**

## Consequences

- The request of 5 U.S.C. 3108 has the source `pl-89-554`, dated 1966-09-06, and the text of
  section 3108 as Pub. L. 89–554 sets it out. The section is the set `t5-s3108`, and it passed
  its first review. With it every section in force of Title 5 has a layer: 1,127.
- The request of 8 U.S.C. 1104 has Pub. L. 87–510 in the credit and the text of its section
  4(a)(2). The section is the set `t8-s1104`, which sorts after `t8`, `t8-2`, `t8-3` and
  `t8-long` and supplies the section; it passed its first review.
- No other request changes: no other credit of the 51,006 sections in force that have one at
  release point 119-154 prints a public law as words outside a reference.
- `scripts/amendment_counts.py` counts from the parser's references. It counts no Act for
  5 U.S.C. 3108 and does not count Pub. L. 87–510 for 8 U.S.C. 1104.
- An Act cited by a date and a chapter that the credit prints as words (`Apr. 12, 1926, § 1,
  ch. 117, 44 Stat. 242`, 16 U.S.C. 616) is not read, and that section has no layer.

## Verification

`tests/test_provenance.py::test_a_public_law_the_credit_prints_as_words_is_a_source` holds the
rule on the two credits: the reference added and its place, the pages and the section read for
it, the source built from it, and a credit whose law is inside a reference.

The count is from OLRC's `xml_uscAll@119-154.zip`: each `sourceCredit` of a section in force,
its text outside its `ref` elements, searched for `Pub\. L\. \d+[–-]\s*\d+`. 58 files, 51,006
credits, 2 with a match.

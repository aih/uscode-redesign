# ADR-0125 — A section's amendments are counted from its source credit

**Status:** proposed (2026-12-17).

**Related:** ADR-0101 (the apparatus, and a layer's sources), ADR-0102 (a layer is published
for a section's `content_hash`), ADR-0074 (version changes between release points), ADR-0119 (a
joint resolution cited by its number).

## Context

Ari asked which sections have been amended many times, as sections to show the Sources view
on beside 29 U.S.C. 206, and for a deterministic program that counts the amendments with no
model.

The version history of ADR-0074 begins at the first release point, in 2013. A source credit
goes back to the section's enactment: it cites the Act the section came from, then each Act
that has amended it, with a semicolon between citations. `apparatus()` (ADR-0101) gives a
credit's text and its references.

In the Code at release point 119-154, 51,019 of 60,493 sections have a credit, and the credits
hold 144,911 citations. 1,294 citations have no reference to a law: the Revised Statutes
(`R.S. § 18`), reorganization plans, executive orders, proclamations, joint resolutions cited
by number (ADR-0119), resolutions of one House, and two Public Laws printed as words
(`Pub. L. 87-510`, `Pub. L. 89– 554`).

## Decision

1. **`scripts/amendment_counts.py` counts from the credit.** It reads title files through the
   parsers and `apparatus()`, calls no model and reads no database or network.
2. **A citation** is the text between semicolons inside the credit's parentheses. A semicolon
   inside square brackets does not end one.
3. **An Act** is a law a citation's references point to (`/us/pl/…`, `/us/act/…`). A citation
   with no such reference is read by its words: a Public Law, the Revised Statutes and a joint
   resolution cited by its number are Acts, and anything else is an **other instrument**, named
   by its words before the first comma (`1946 Reorg. Plan No. 3`).
4. **The Acts a section came from** are the first Act of the first citation and each further
   Act of that citation that follows "as added" or does not follow "amended": the Act after
   "as added" or "as added and amended", a second Act after "and", an Act after "formerly".
5. **Amending Acts** are the other Acts the credit cites, each once. Other instruments after
   the first citation are counted apart.
6. **Years.** A chapter Act's year is in its reference, and a Public Law's is the first date
   printed after it in its citation. `enacted` is the year of the Act after "as added", and of
   the first Act otherwise; the Revised Statutes are 1874. `last_amended` is the latest year
   among the amending Acts and other instruments.
7. **Changes noted** are the paragraphs of the section's notes of topic `amendments`.
8. **Output.** With no path the program reads `tests/fixtures/usc16_slice.xml` and
   `samples/uslm2/USLM2/usc01.xml` and writes `docs/verification/amendment-counts.json`, which
   `tests/test_amendment_counts.py` holds equal to a fresh run. With paths (title files, or a
   zip of them) `--json` writes the same summary and `--csv` one row per section with a
   credit, most amending Acts first. The summary has the totals, the number of sections at
   each count, a line per title and the `--top` most amended sections.
9. **`--layers DIR`** adds two columns from a layer store: `layer`, the set that holds a sources
   layer for the section's `content_hash` (the set that sorts last, as in `storage/layers.py`),
   and `acts_in_text`, the number of sources of that layer's `amendment` spans.

## Measured

`docs/verification/amendment-counts-119-154.json` is the run over OLRC's
`xml_uscAll@119-154.zip` with `--top 100`; a second run wrote the same bytes.

| | |
|---|---|
| sections | 60,493 (60,492 under ADR-0137) |
| with a source credit | 51,019 |
| with at least one amending Act | 25,679 |
| amending Acts, summed over sections | 93,348 |
| other instruments | 828 |
| changes noted | 216,783 |

The artifact was written again on 2026-12-24 with the parser of ADR-0137, which reads the
"SECTION 1." inside 25 U.S.C. 5329 as part of that section: 60,492 sections, and every other
figure as above.

Sections by amending Acts: none 25,340; one 10,184; 2 to 4 10,128; 5 to 9 3,507; 10 to 19
1,357; 20 to 49 459; 50 or more 44. The five highest are 5 U.S.C. 5315 (180), 5 U.S.C. 5314
(137), 5 U.S.C. 5316 (95), 42 U.S.C. 1396a (92), and 15 U.S.C. 636 and 26 U.S.C. 6103 (85
each). 29 U.S.C. 206 has 14.

10,881 sections at 119-154 have a sources layer for their version in `provenance/store`. A
layer's sources with `in_credit` are the collector's reading of the same credit (ADR-0101).
For 10,879 sections the program's Acts are those sources. The other two are 8 U.S.C. 1104,
whose credit prints `Pub. L. 87-510` with no reference, which the program counts and the
collector does not list, and 42 U.S.C. 1981a (`R.S. § 1977A, as added Pub. L. 102–166`), where
the layer lists the Revised Statutes also and the count is the same.

## Costs

- **The count is what the credit lists.** A section of a title enacted as positive law is
  credited from the title's enactment, so 5 U.S.C. 5315 begins in 1966. An Act that renumbered
  a section counts as an Act that changed its words does.
- **An Act counts once however many changes it made.** `changes_noted` counts the changes the
  editors describe, and a section's Amendments notes do not reach back to every Act in its
  credit.
- **9,474 sections have no credit** (repealed, omitted, transferred and reserved sections, and
  four in force) and no count.
- **Five years are blank.** Two credits print a date in another form (`May, 31, 1966`,
  `Oct 11, 1966`) and three cite an amending Act or plan with no date.
- **A second section under one citation's reference is not looked for.** The Revised Statutes
  before "as added" in 42 U.S.C. 1981a are not listed among the Acts the section came from.
- **`acts_in_text` is what a layer says**, and a layer is built with a model (ADR-0101). The
  other columns are not.
- **The run over the whole Code needs the release point's zip**, 108 MB, which is not
  committed.

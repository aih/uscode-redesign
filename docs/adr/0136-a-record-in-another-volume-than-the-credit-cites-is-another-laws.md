# ADR-0136 — A record in another volume than the credit cites is another law's

**Status:** accepted (2026-12-24). Amends ADR-0101's collector.

**Related:** ADR-0101 (the collector and a layer's sources), ADR-0130 (a law the Statutes at
Large site does not hold takes the credit's date), ADR-0134 (the pages a credit prints after a
reference).

## Context

The collector reads a law's record from the Statutes at Large site at the law's address: its
date, its citation, its short titles and the text of the provisions the Code cites.

The site's `/us/pl/85/177` is an Act of June 4, 1958, 72 Stat. 177, "To amend the Agricultural
Adjustment Act of 1938, as amended, with respect to rice acreage allotments". The credits of
22 U.S.C. 2021 to 2026 cite Pub. L. 85–177, Aug. 28, 1957, 71 Stat. 453 to 455, the
International Atomic Energy Agency Participation Act of 1957. The packets of those six sections
dated the source 1958-06-04 and gave section 2 of the 1958 Act as the statute text of
22 U.S.C. 2021.

A credit can also print another law's number. The credit of 26 U.S.C. 108 cites Pub. L. 88–496,
June 8, 1960, 74 Stat. 164, and the site's Pub. L. 88–496 is 78 Stat. 612, of Aug. 27, 1964. The
credit of 26 U.S.C. 7402 cites Pub. L. 93–310, June 6, 1972, 86 Stat. 209, and the site's
Pub. L. 93–310 is 88 Stat. 235, of June 8, 1974.

## Decision

1. **A record whose citation is to another volume of the Statutes at Large than the credit
   prints for the law is another law's.** `_another_law` in `provenance/collect.py` compares the
   volume of the record's `citation` (`72` in `72 Stat. 177`) with the volumes of the pages the
   credit prints after the law's references (`/us/stat/71/453`). The record is another law's
   when the credit prints a page for the law and none is in the record's volume.
2. **Nothing is read from such a record.** The law has one statute text of kind `none`, whose
   reason is `the Statutes at Large site holds the law of 72 Stat. 177 as Pub. L. 85–177, and
   the credit cites 71 Stat. 453`, and the run's warnings carry it. The source's date is the
   one the credit prints (`_credit_date`, ADR-0130). It has no `stat`, no `title` and no `name`,
   and no Statute Compilation is asked for under its numbers.
3. **The source keeps its id, label and `href`**: `pl-85-177`, `Pub. L. 85–177`,
   `/us/pl/85/177`.
4. **The rule reads laws the credit cites.** A law named in a note alone has no page in the
   credit and is read as before, and so is a record without a citation.

## Consequences

- The requests of 22 U.S.C. 2021 to 2026 change, and the six sections were attributed and
  reviewed again in `t22-03`. No other request of Title 22's 2,984 sections changes.
- A layer built under this rule shows Pub. L. 85–177 under the key `1957`. Its card links
  `/us/pl/85/177` on the Statutes at Large site, which serves the 1958 Act there.
- A record in the credit's volume under another law's number is not found. The credit of
  15 U.S.C. 57c cites Pub. L. 93–367, Jan. 4, 1975, 88 Stat. 2203, for Pub. L. 93–637, and the
  site's Pub. L. 93–367 is 88 Stat. 419.
- A credit that prints a page with another volume's number for a law the site holds takes the
  credit's date and has no statute text.
- The requests of 26 U.S.C. 108 and 7402 read differently under this rule. Their layers, in
  `t26-01` and `t26-05`, stay as published.
- The prompts are unchanged.

## Verification

`tests/test_provenance.py::test_a_record_in_another_volume_than_the_credit_cites_is_another_laws`
holds the rule: the record of 72 Stat. 177 under a credit that cites 71 Stat. 453, a record in
the credit's volume, a record without a citation, and a credit that prints no page.

A run of `t22-01`, `t22-02` and `t22-04` with the rule read every stored answer and gave the
reports of the runs before it: 451 passed and 1 held, 454 and 1, 408 and 0. A run of `t22-03`
had six requests without an answer, those of 22 U.S.C. 2021 to 2026.

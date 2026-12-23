# ADR-0133 — The fifth prompts: words the editors left out, and a heading that differs by a word

**Status:** accepted (2026-12-23). Amends ADR-0129's prompts.

**Related:** ADR-0101 (the method), ADR-0105 (a changed prompt gets a new number), ADR-0106 and
ADR-0121 (a reader's findings), ADR-0129 (`method-4`), ADR-0134 (a page read as printed).

## Context

The build of Title 42 on `method-4` left two points without a sentence in the method (BUILDLOG
184).

- **"title 5, United States Code" printed as "title 5".** The findings of `held-15` leave
  "title 5" with the Act in 42 U.S.C. 1864: Pub. L. 90–407, § 3, reads "section 5313 of title 5,
  United States Code", and the editors dropped ", United States Code" and supplied no word. Nine
  returns of chapter 84 took such marks out (42 U.S.C. 7142, 7174, 7192, 7194, 7237, 7261a,
  7279a, 7292 and 7384o). The layer of 42 U.S.C. 18933 marks the citation as the editors' after
  a review listed it as missed.
- **A heading in which the Code leaves out "the".** `method-4` gives a heading to the Act "when
  the Act's own text carries it, allowing for capitals and for the dash that follows it". The
  workers and reviewers of the energy chapters gave such a heading to the editors in 42 U.S.C.
  7157 and 7159 and to the Act in 2286c, 7154, 7156, 7172 and 13263. The findings of `held-8`
  and `held-15` give it to the editors ("Director of Foundation" where the Act of May 10, 1950,
  § 5, and Pub. L. 90–407, § 3, print "Director of the Foundation").

## Decision

1. **The prompts are `attribute-5`, `review-5` and `method-5`.** `attribute-5` and `review-5`
   are the fourth prompts over `{method-5}`.
2. **`method-5` has a settled point, Words the editors left out.** Where the Code leaves out
   words of the Act and puts none in their place, nothing is marked, and the words on either side
   keep their source. "title 5" where the Act reads "title 5, United States Code" is the Act's. A
   citation that differs from the Act's by such words alone is not one the editors rewrote, and a
   mark that runs through it keeps its source.
3. **A heading is the Act's when the Act carries it word for word.** A heading that leaves out,
   adds or changes a word of the Act's heading is the editors', and "the" is a word. A word more
   or a word fewer is not one of the differences of `ocr` text the method sets aside.
4. **`method-5` says what a page read as printed is** (ADR-0134): a statute text whose label ends
   "the page as printed" is a whole page of the Statutes at Large on which the provision is
   printed, with whatever else the page holds.
5. **The earlier layers stay as published**, 42 U.S.C. 18933, 2286c, 7154, 7156, 7172 and 13263
   among them.

## Consequences

- A request's digest holds its prompt, so every request of a set built from here on is new, and a
  set built before is read from the store.
- The layers of Titles 54, 16, 33, 43 and 25 name `attribute-5+review-5` in `built`.
- The sections of Title 42 named in decision 5 keep a reading the fifth method does not give.
  A set of those six on the fifth prompts would replace them (ADR-0106: the set that sorts last
  supplies a section).

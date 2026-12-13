# ADR-0124 — A quotation its `within` holds more than once is the one `within` ends with

**Status:** accepted (2026-12-12). Amends ADR-0101's form of an answer and the cost ADR-0121
records for 42 U.S.C. 203.

**Related:** ADR-0101 (the answer and its check), ADR-0106 (a build in a session and a reader's
findings), ADR-0108 (`method-3`: the smallest run that changed), ADR-0121 (a review after a
reader's return).

## Context

A mark names its place by `quote`, and by `within` where the words of `quote` occur more than
once in the segment. `Segment.locate` in `provenance/packet.py` took a `quote` that occurs once
in the segment, or once in a `within` that occurs once in the segment.

The method marks the smallest run that changed, and where a note says an Act substituted “years”
for “year” the mark is the letter “s”. Some letters have no `within` of that form:

- 17 U.S.C. 109(b)(2)(B) reads “as the Register of Copyrights considers appropriate, the
  Register of Copyrights, after consultation” and later “that the Register of Copyrights
  considers necessary”. Pub. L. 105–80 substituted “Copyrights” for “Copyright” in the first
  place. A run that holds that “s” and occurs once reaches back to “as the” or forward to
  “considers a”, and holds a second “s” either way.
- 42 U.S.C. 203 is held in `held-1` for three such letters (ADR-0121).

The attribution of 17 U.S.C. 109 in `t17` marked the word “Copyrights” whole and said why. The
review of its return disputed the mark, and the section was held.

## Decision

1. **Where `within` occurs once in the segment, holds `quote` more than once and ends with
   it, the place is the end of `within`.** `quote` “s” with `within` “as the Register of
   Copyrights” is the last letter of “Copyrights” in that run. `_find_once` returns that place.
2. **A `within` that holds `quote` more than once and ends with other words names no place.**
   The fault reads “quotation occurs more than once in `within`, which does not end with it”.
   A `within` still has to occur once in the segment.
3. **A review request shows such an entry as `'s' (the occurrence that ends 'as the Register of
   Copyrights')`.** Every other entry reads as before (`_words` in `provenance/review.py`), so
   no request that an earlier build sent changes.
4. **The prompts are unchanged**: `attribute-3`, `review-3` and `method-3`. An answer learns the
   form from the fault line of the check, or from a reader's finding that gives the `within`.
5. **`provenance/sets/held-3.json`** is 17 U.S.C. 109, 119 and 701, the sections `t17` held,
   with `"review": "informed"` and a reader's findings for each. The finding for 109 gives the
   `within` of decision 1.

## Costs

- **The attribution prompt does not state the form.** Its Quoting paragraph says `within`
  contains `quote` once. A first answer reaches the form only after the check has refused one.
- **42 U.S.C. 203 stays held.** Its stored answers are as `held-1` left them, and the section
  passes only after another return.
- **A `within` that ends with `quote` by chance, and holds it earlier too, now names the end.**
  Such an answer was a fault before, so no stored answer reads differently.

## Verified

`tests/test_provenance.py`: the “a” of “may” in “the Secretary may wait” is found with `within`
“the Secretary ma”; `within` “the Secretary may” for the same letter is a fault; a `within`
that occurs twice is a fault; a letter its `within` holds once is found where it stands; a
review request shows the entry with “the occurrence that ends”.

`python -m provenance run --set held-3 --session --offline` exits 0: 3 of 3 passed. The layer of
17 U.S.C. 109 gives Pub. L. 105–80 the one letter “s” after “as the Register of Copyright”, and
Pub. L. 100–617 the “p” of the first “copyright” in subsection (d), where 90 Stat. 2549 prints
“coyright”. `uv run pytest -m 'not slow'` with no database: 1,071 passed, 290 skipped.

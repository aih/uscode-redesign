# ADR-0121 — A review after a reader's return reads the reader's findings

**Status:** accepted (2026-12-09). Amends ADR-0106's decision 5.

**Related:** ADR-0101 (the pipeline and its review), ADR-0106 (a descriptor's `findings`),
ADR-0105 (a build through Message Batches and its store), ADR-0108 (`method-3`, `review-3`).

## Context

A set's descriptor may hold `findings` (ADR-0106, decision 5): sentences that someone who read a
section of the set found in it. The run sends such a section back once more with its last answer,
what the last review left standing, and the findings, and reviews what comes back. A section
that review disputes is held.

The review's request holds the packet and the attribution's entries (`review.params`). It does
not hold the findings. On 2026-12-09, 21 sections whose answers are in the store were held in the
sets `t2`, `t2-2`, `t8-3`, `t15-sb`, `t19`, `t29`, `t30`, `t34`, `t48` and `t50`, 20 of them after
such a return. Their stored answers show what that leaves out:

- **An answer that comes back unchanged is given the review it already had.** The request is the
  same, so the store answers it. The review of 48 U.S.C. 1986 gave the base at `H*` the verdict
  `dispute` with a reason that ends "nothing here is wrong". Each return left the base as it was
  and read that review again.
- **A review lists as missed what a finding took out, or disputes what a finding put in.** N3.1
  of 50 U.S.C. 4025 gives a dash at the end of both the old and the new words, the finding
  removed the dash's mark for that reason, and the review of the return lists the dash as missed.
  The reviews of 30 U.S.C. 39 and 50 U.S.C. 1871 list the same mark as missed before and after a
  finding that gave a reason against it.
- **Two reviews of one section take opposite sides.** The review of 2 U.S.C. 6112 lists a mark
  of the "E" of "Effective" as missed, and the review of the return disputes that mark. The
  review of 50 U.S.C. 3520 lists a base for the heading as missed, and the next disputes it.

The last reviews of the 21 sections hold 38 disputes and 16 missed changes. 9 of the disputes are
of entries the last return changed or added. 29 are of entries that the review before had
confirmed and that came back as they were, in 9 sections. Read against the notes and the Acts' texts, 18 of
those 29 are right by the method: the comma that N4.2 of 8 U.S.C. 1356 gives at the end of both
texts is in a mark, eight marks of 19 U.S.C. 1451 split a citation the editors rewrote, a mark
of 15 U.S.C. 648 is `open` where the gpo text of Pub. L. 115–232 settles it. The other 11 are
not: one disputes a base that ADR-0108 keeps (29 U.S.C. 213(b)(15)), and ten say that words the
1948 Act's text does not hold should carry no mark in 50 U.S.C. 3803, where `open` is the
method's kind.

## Decision

1. **A descriptor may have `"review": "informed"`.** In a run of such a set, the review that
   follows the return of decision 5 holds the reader's findings after the entries:

   ```
   A READER'S FINDINGS
   A reader of the set sent this section back with the findings below, and the attribution above
   answers them. Where a finding gives a note or an Act's text in this request as its reason, read
   that note or text: if it says what the finding says, the finding settles the point, for an
   entry and for words that carry no mark alike. Dispute such an entry, or list such words as
   missed, only where a note or a statute text in this request contradicts the finding, and name
   it in your reason.
   - {finding}
   ```

   `review.params(packet, entries, findings=…)` writes it, and `command_run` passes the
   descriptor's findings for the section. The reviews before the return are as they were.
2. **A dispute or a missed change in that review holds the section**, whatever entry it is of.
3. **No verdict is carried over from an earlier review.** A rule that kept the verdict of an
   entry the review before had confirmed, where the return left the entry as it was, would have
   passed four of the 21 sections (8 U.S.C. 1356, 15 U.S.C. 648, 19 U.S.C. 1451 and 50 U.S.C.
   3809) over 13 disputes, and all 13 are right.
4. **The prompts are unchanged**: `method-3`, `attribute-3`, `review-3`. The findings are in
   the request's user turn, after the entries. The report of such a run has
   `"review": "informed"`.
5. **A set without the key is reviewed as before**, and each of its requests is the one in the
   store: a run of `t48` with this code sends nothing.
6. **A finding names a mark by its words and its segment.** The return and its review read the
   same sentences, and an entry's id (`M57`) can differ between the answer that went back and
   the answer that came back. A descriptor's findings for a section are the whole list: a run
   with a new list starts from the answer before any finding.
7. **`provenance/sets/held-1.json`** lists 33 sections that passed in no set, with
   `"review": "informed"`: the 34 sections held on 2026-12-09 less 15 U.S.C. 644, whose
   attribution stops at the limit of an answer. Its first list of findings is for the 21 whose
   earlier steps are in the store. It takes up the 18 disputes above and gives the notes' words
   against the other 11.
8. **`scripts/layer_cost.py` leaves a set whose report has `review` out of its fit.** The report
   of such a set has no usage for the answers it read from the store.

## The build of `held-1`

The set was run four times on 2026-12-09 through Message Batches. Each run after the first had a
longer list of findings, written from the reviews and the check's faults of the run before. A
section whose findings were the same was read from the store.

| List | Findings | Sections with findings | Requests | Passed after it |
|---|---|---|---|---|
| First | 45 | 21 | 76 | 20 |
| Second | 56 | 25 | 24 | 28 |
| Third | 63 | 24 | 8 | 30 |
| Fourth | 64 | 24 | 2 | 31 |

The four runs were 110 requests in 13 batches, billed $17.33. The first run's 76 requests are 12
attributions, 9 returns and 14 reviews for the 12 sections whose earlier steps are in no store,
and 21 returns and 20 reviews for the other 21.

- **12 of the 21 passed on the first list**, and 8 of the other 12 passed with no finding.
- **A review of a return named passages that no review before it had named.** The second list
  has a finding for each: “subchapter” in “Notwithstanding any other section of this subchapter”
  in 8 U.S.C. 1356, which N4.100 gives to Pub. L. 101–515; “of title 6” in 15 U.S.C. 648; the
  semicolon that ends 15 U.S.C. 662(6); the heading of 29 U.S.C. 213; the period that ends 50
  U.S.C. 3809(b)(8). 29 U.S.C. 213 was reviewed four times after a return, and each review but
  the last named an entry or a passage that the one before had let stand.
- **42 U.S.C. 203 is held on a fault of the check.** `Segment.locate` takes a quotation that
  occurs once in its segment, or once in a `within` that occurs once in the segment. The Act of
  June 16, 1948, made “National Institute of Health” plural in three places of the section, and
  each mark is the letter “s”. In “The National Institutes of Health shall be administered”
  every `within` that occurs once in the segment holds a second “s”, in “Institutes” or in
  “shall”. A way to name that letter is a change to the attribution prompt and its number.
- **50 U.S.C. 3806 is held on seven disputes.** Its returns on the first two lists failed the
  check, and the review of the third list's return was its first: 115 entries confirmed and 7
  disputed, each a citation or a phrase marked whole where the note gives some of the same words
  on both sides (“section 10147 of title 10” for “section 270 of title 10”, “twelve consecutive
  weeks” for “four consecutive months”). It was not sent again: $0.67 was left of the $18
  approved for the build.
- **The layer of 34 U.S.C. 20101 was built on the section's version at 119-121.** The
  section's notes changed at release point 119-154, and the site lists a layer for the version
  it was built on. The set was published again with the layer on the version of 119-154, from
  the same answers (ADR-0122).

## The build of `held-2`

`provenance/sets/held-2.json` is the three sections `t6` held on 2026-12-09: 6 U.S.C. 464c, 563
and 571. 10 requests in six batches, billed $0.58, and all three passed.

- **Each finding keeps the attribution as it was.** The second review of 464c listed as missed a
  capital letter the answer reports in `differences`. The second review of 563 asked for a mark
  on a semicolon that an Act struck with “; and” and inserted again. The second review of 571
  asked for whole phrases (“Emergency Communications Division”, “Executive Assistant Director”)
  where the answer marked “Division” and “Executive”. A finding for 563 and one for 571 that
  followed that review were sent in `t6` without the key, and the third review disputed each
  mark the second had asked for.
- **A return's request holds the last review's findings with the reader's.** The first two
  returns of 571 followed the review and marked the whole phrases, and the review that read the
  reader's findings disputed them. The third list says that the review's findings are set aside
  and gives the rule (a word that stood before and after a substitution is not the substituting
  Act's, wherever in the phrase it stands), and the return kept the answer.

## Costs

- **A finding that is wrong is more likely to pass.** The review is told that a finding settles
  a point where a note or a text in the request says what the finding says. The findings are in
  the descriptor, in the repository.
- **A section can still be held.** The review of a return reads every entry again, and what it
  disputes on that reading holds the section. A further return is a new list of findings and a
  new run.
- **The review of a return is a new request whenever the findings change**, and is not read
  from the store.

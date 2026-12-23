# ADR-0129 — Layers are built by `claude-opus-5-6` on the fourth prompts

**Status:** accepted (2026-12-23). Amends ADR-0101's model and ADR-0108's prompts.

**Related:** ADR-0101 (the pipeline), ADR-0105 (a changed prompt gets a new number), ADR-0106 (a
build in a session, and a reader's findings), ADR-0108 (`method-3`), ADR-0121 (a review after a
reader's return).

## Context

The 2,400 sections of Title 42 built by 2026-12-19 were answered by `claude-opus-5-5` workers on
`attribute-3` and `review-3`. 3,871 sections in 109 chapters were left, and `claude-opus-5-6` was
available to a session's workers.

Forty built sections were answered again by `claude-opus-5-6` on the same requests
(`docs/verification/layer-models.json`). They were drawn at random among sections whose request is
1,200 to 8,000 words: 14 of chapter 7, 13 of chapter 6A and 13 of other chapters; 19 that had
passed their first review with `claude-opus-5-5`, 13 their second, and 8 a reader's return. The
forty requests are word for word the ones the earlier builds sent.

- **The pipeline.** All 40 attributions passed the mechanical check at the first try. The first
  review passed 37 and returned 3 with 4 disputes, and the 3 passed their second review. With
  `claude-opus-5-5` the same forty had 29 disputes and 36 missed changes at the first review.
- **The text.** Of 273,356 characters, the first `claude-opus-5-6` answers have 271,051 (99.2%)
  as the served layers have them, and the first `claude-opus-5-5` answers 272,114 (99.5%). Of the
  1,242 characters the earlier reviews and readers corrected, `claude-opus-5-6` has 919 as served
  at its first answer. It differs in 1,982 of the others, 1,156 of them in 42 U.S.C. 1104, where
  it keeps subsections (c), (d) and (f) on the Act of 1935 under ADR-0108 and the served layer
  gives them to Pub. L. 86–778. The differences read are extents of marks and that reading; none
  gives words to an Act that did not supply them.
- **The review.** A `claude-opus-5-6` review of the first `claude-opus-5-5` answers passed 27 of
  the 40, where the `claude-opus-5-5` reviews had passed 19. Of ten sections it passed and they
  had returned, nine have a correction in the served layer, most of them a mark's extent under
  the smallest-run rule.
- **With the readers' points.** The sentences the readers of the earlier sets wrote most often in
  their findings were given to the workers. A `claude-opus-5-6` review with them returned all 10
  of 10 sections the earlier reviews had returned and 2 of 8 they had passed. Attributions with
  them on 12 sections differ from the served layers in 407 of 87,636 characters, against 800
  without, and 11 of the 12 passed that review.
- **Tokens.** By the harness's count the `claude-opus-5-6` attribution workers used 764,604
  tokens where the earlier builds' fit gives 787,714 for the same requests, and the first reviews
  859,174 against 951,424.

## Decision

1. **`provenance.attribute.MODEL` is `claude-opus-5-6`.** A run names another with `--model`. A
   layer's `built` and a set's report name the model, as before.
2. **The prompts are `attribute-4`, `review-4` and `method-4`.** `method-4` is `method-3` with a
   paragraph, **Settled points**, before **Headings**:
   - the words that stand in both the old and the new words of a substitution keep their source,
     at the ends and in the middle, so one substitution leaves several marks or none;
   - a number or a year takes the smallest run of digits that changed;
   - a citation the editors rewrote is one run that begins with its first word, and its `orig`
     begins with the same word;
   - a Code citation, or "chapter" or "subchapter", inside words an Act inserted is the
     editors', and the Act's only where a note says the Act substituted one Code form for another;
   - a designator an Act inserted or redesignated is marked with its parentheses.

   `attribute-4` and `review-4` are the third prompts over `{method-4}`. `method-4` also says what
   `compiled` statute text is (ADR-0130).
3. **The earlier layers stay as published.** A request's digest holds its model and prompt, so a
   set built before this ADR is read from the store and is not run again.
4. **A worker opens each file by the exact path its group file gives.** The briefs in
   `provenance/session/` say so. In the build of chapter 85 four reviewers read with a wildcard,
   which opened other requests of the same sections; the two second reviews that had read a
   return's findings that way were set aside and made again.

## Consequences

- The layers of chapter 85 and after name `claude-opus-5-6` and `attribute-4+review-4` in `built`.
- A `claude-opus-5-6` review returns fewer sections than a `claude-opus-5-5` review did: in
  chapter 85 the first review passed 170 of 177. The settled points are in the method for that
  reason, and a reader's return (ADR-0106) is still how a section a review should have returned
  is corrected.
- The reading of ADR-0108 where a note lists an Act's separate changes and the Act restates the
  provision in full (42 U.S.C. 1104) is not settled by this ADR.
- `docs/verification/layer-models.json` is a record of one run. Workers of a session made its
  answers, and no command regenerates it.

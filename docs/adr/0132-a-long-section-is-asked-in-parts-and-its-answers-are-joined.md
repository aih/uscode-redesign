# ADR-0132 — A long section is asked in parts and its answers are joined

**Status:** accepted (2026-12-23). Amends ADR-0101's pipeline and ADR-0106's session run.

**Related:** ADR-0101 (the packet, the answer, the check and the layer), ADR-0105 and ADR-0106
(a run and its report), ADR-0121 (a reader's findings), ADR-0129 (`attribute-4`, `review-4`,
`method-4`).

## Context

Every set of sections left out a section whose text is over 12,000 words. Title 42 has 25 of
them in force, 20 in chapter 7: 42 U.S.C. 402, 405, 1383, 1395i–3, 1395l, 1395m, 1395u, 1395w–4,
1395w–23, 1395w–104, 1395x, 1395ss, 1395ww, 1396a, 1396b, 1396d, 1396n, 1396r, 1396r–8, 1397dd,
1437f, 1786, 6295, 7412 and 7545. Their texts are 12,011 to 57,727 words, 551,959 in all. A
request for one of them whole is 33,522 to 239,899 words: 42 U.S.C. 1395ww has 910 paragraphs of
Amendments notes, and its request holds the texts of the Acts those paragraphs cite.

## Decision

1. **A descriptor's `parts` is the most words of text one request holds.** A section of the set
   with more words is asked in parts; a section with fewer, and every section of a set without
   the key, is asked whole, and its request is byte for byte what it was. `parts.split(packet,
   limit)` in `provenance/parts.py` makes the parts.
2. **A section is cut between its provisions.** A provision of at most `limit` words stays whole.
   A longer one is cut between the provisions inside it, to any depth; its own words before an
   inner provision go with that provision, and its closing words with the provision before them.
   A provision that stands out of its series goes with the one before it. The pieces are packed
   into as few parts as hold the words, each piece in the part its middle falls in, so the parts
   are near one size.
3. **A part is a unit of the run.** It has a request of its own for the attribution, the check,
   the return and the review, under the name `t42-s402.p2of4`, and a report lists it as
   `42 U.S.C. 402, part 2`. `Packet.part` (`Part` in `provenance/collect.py`) holds the part's
   number, its segments, the provisions an answer may give a base, and what its request leaves
   out.
4. **A part's request has the part's segments alone, under the ids they have in the whole
   section.** After the section's heading it has the line `PART 2 of 4` and a paragraph that names
   the provisions the part holds, says that the section's other words are asked apart, and says
   which provisions of the part continue in another part. The prompts are unchanged: the
   paragraph is in the user turn.
5. **A part is given the paragraphs of the notes that bear on its provisions.** A paragraph of an
   Amendments note is left out where its opening words name provisions of other parts alone
   (`Subsec. (b)(2). Pub. L. …`). A paragraph without such an opening is given with the paragraph
   before it. A paragraph that opens a year and names no provision, one that speaks of the whole
   section, and one that names a provision the section no longer has are given to every part.
   Provisions that a paragraph redesignates, renumbers or transfers are one provision under
   either designation for this purpose, so a paragraph on former subsection (h) reaches the part
   that holds subsection (i) where (h) became (i). A paragraph of a References in Text note is
   left out the same way. A paragraph keeps its id (`N4.17`), so the ids of a part have gaps, and
   a year is printed before a paragraph whose year's first paragraph was left out. Codification
   and every other note are given to every part.
6. **A part is given the statute texts its paragraphs cite.** A text is left out where the
   paragraphs that cite its provision are all left out, and where narrower provisions with texts
   of their own hold everything the other paragraphs cite in it. A text no paragraph cites, and
   every text of the Act the source credit names first, is given to every part.
7. **The check of a part's answer takes the part's segments and provisions alone.** A base or a
   mark at a heading, provision or segment of another part is a fault. What is built from a
   part's answer covers the whole section, with the other parts' words on the part's bases, and
   serves to show that the answer holds up.
8. **`parts.join` makes one answer of the parts' answers.** A provision in one part has the base
   that part gives it. The section, and a provision divided among parts, has the base of the
   first part that gives it one. Where the parts' answers give such a provision different
   sources, each of those parts has a finding that says what the others give, and is returned
   with it. `H*` in the joined answer is the base most headings have from their own parts, and a
   heading it does not fit is named. Marks, errors and differences follow in the order of the
   parts. The section's layer is built from the joined answer, by the check a whole section
   gets.
9. **A section passes when every part passed.** A part is returned once on its faults or its
   review's findings and reviewed again, as a section is. A section with a held part is held, and
   its report entry has `parts`, `by_part` and the part in `held_for`. `answers.attribute` in a
   report counts requests, so it is the parts of the split sections and the other sections.
10. **A reader's finding names the part**: `"42 U.S.C. 1396a, part 1"` in a descriptor's
    `findings`. The descriptor of the held sections has the same `parts` value, so its requests
    are the ones already answered and the store answers every part but the returned one.
11. **`collect` and `check-answer` take `--part N --words LIMIT`.** `check-answer` for a part
    also reports an entry that rests on a note paragraph the part's request leaves out. The
    run's check takes such an entry, since the paragraph is one of the section's, and leaves it
    to the review.
12. **The workers' briefs change with it** (`provenance/session/`): a worker that needs a scratch
    file makes a directory with `mktemp -d`, a reviewer does not write its answer with a script,
    and the attribution brief says what a part's faults are.

## Trial

`docs/verification/layer-parts.json`. 42 U.S.C. 1758 (10,178 words, built whole in `t42-ch13`)
and 1437d (8,995 words, built whole in `t42-ch8`) were built again in two parts each at 6,000
words: 4 attributions, 7 reviews and 3 returns. Both passed. 65,197 of 65,228 characters of 1758
and 57,993 of 58,026 of 1437d have the source they have in the layer built whole, 123,190 of
123,254 (99.95%). The layers built in parts have 620 and 510 spans against 491 and 433. The
join of the parts' answers has no finding in either section.

## Consequences

- The 25 sections are 117 parts at 6,000 words, in the sets `t42-long-1` (13 sections, 65
  parts), `t42-long-2` (7 sections, 31 parts) and `t42-long-3` (5 sections, 21 parts). A part's
  attribution request is 4,759 to 70,168 words, 3,271,184 in all. All 117 attributions passed the check, the parts of every
  section gave the section one base, and no join had a finding. 92 parts passed their first
  review and 23 their second. 42 U.S.C. 1396a, part 1, and 1396b, part 3, were held on one
  finding each and passed in `held-16` on a reader's findings. The 25 layers have 3,539,797
  characters of text and 34,095 spans; 42 U.S.C. 1395ww has 3,439 spans and 1396a has 96
  sources. With them every section in force of Title 42 has a layer: 6,673.
- The build read 117 attributions, 27 returns and 144 reviews from 289 workers of the session,
  which used 56.7 million tokens (BUILDLOG 184).
- A footnote's text is printed in the part that holds its first mark. A part that holds a
  repeated mark of the same footnote shows the mark as a digit and has no text of the footnote;
  workers gave such a digit to the editors or left it, and reviewers recorded it in
  `differences`.
- The filter reads a paragraph's opening words. A paragraph that opens with one provision and
  speaks of another is given to the part of the first alone. The reviews of the 117 parts found
  no entry that such a paragraph would have changed.
- Redesignation makes classes of provisions, and a section with many has coarse ones: subsections
  (h) to (t) of 42 U.S.C. 6295 are one class, and a paragraph on any of them is given to each
  part that holds one.
- Each part answers `H*` for its own headings. The joined answer names every heading whose base
  differs from the one most headings have.
- Some statute texts are cut off or absent in a packet (Pub. L. 101–549, § 301, after subsection
  (j) of the section it sets out). That is so for a whole request too, and a part is not given
  more of a text than the whole request holds.
- `parts` counts the words of a section's text, and a request holds notes and statute text
  besides: the return of 42 U.S.C. 1395l, part 1, is 79,108 words.
- Requests of built sections are unchanged, and no layer built whole is built again.

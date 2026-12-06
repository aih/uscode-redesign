# ADR-0108 — A note's list of changes governs a provision an Act reprinted, and a word of the Code is marked whole

**Status:** accepted (2026-12-06). Amends ADR-0101's method. Settles the three questions of ADR-0106.

**Related:** ADR-0101 (the source layer and its method), ADR-0105 (a changed prompt gets a new
number), ADR-0106 (the sets built in a session, and the questions that run left).

## Context

ADR-0101's method gives a provision that a later Act restated in full ("amended generally", "to
read as follows") to the restating Act for all of its words. It also makes the source credit and
the Code's notes the authority where they and an Act's text disagree. In four provisions the two
point different ways: the Act's text, read from page images, says the provision is "amended to
read as follows" and prints it again, and the Code's note lists the separate changes that Act
made. They are 52 U.S.C. 10301 (Pub. L. 97–205), 15 U.S.C. 1, 27 U.S.C. 204(h) and
29 U.S.C. 206(a). The session build of ADR-0106 followed the note in each.

ADR-0106 recorded two more questions. The Code's notes state Pub. L. 100–690's change to six
sections of Title 27 as "substituted 'subchapter' for 'chapter'", where the Act struck "this Act"
and inserted "this title". And the second method's example marks the letter "t" where an Act
substituted "this" for "This", which one reviewer applied to "subchapter" for "chapter", asking
for a mark on "sub". 27 U.S.C. 203 and 207 were held on that.

## Decision

1. **Where the Code's note lists the separate changes an Act made to a provision, the note
   governs**, although the Act's text says the provision is "amended to read as follows". The
   provision keeps its base, and each change the note lists that still stands is a mark. Ari
   decided this on 2026-12-06, asked with 52 U.S.C. 10301 as the example: "Option 1, where the
   Code's Notes show the granular changes". A provision goes to the restating Act for all of its
   words where the note says the Act amended it generally, and where no note describes what the
   Act did and the Act's text restates it.
2. **Where a note says an Act substituted one of the Code's words for another, the new word is
   that Act's amendment**: its source is the Act, its basis the note, and it has no `orig`.
3. **The smallest run that changed can be part of a word or of a date**: "s" where "year" became
   "years", "July" where "March 1, 1936" became "July 1, 1936". **A word the Code uses in place
   of a word of the Act is one run and is marked whole**: "subchapter", and not "sub".
4. **The prompts are `method-3`, `attribute-3` and `review-3`.** `method-3` is `method-2` with the
   three rules above. `review-3` adds that an entry that follows the note is right where the
   note lists separate changes and the Act's text restates the provision. `attribute.PROMPT` and
   `review.PROMPT` name them, so a build from this commit on records
   `attribute-3+review-3` in `built.prompt`.
5. **The set `t27-s203-s207`** holds 27 U.S.C. 203 and 207, built under the third prompts in the
   session with `run --set t27-s203-s207 --session`: 2 attribution answers and 2 reviews by
   `claude-opus-5-5` workers, 17 entries confirmed, none disputed, none missed. Its files are in
   `provenance/store`. With `t27` it gives every section of Title 27 in force a layer.

The 50 layers built under `attribute-2` stay as published. Each of the four provisions of the
context already follows its note, and 27 U.S.C. 204 and 211 mark "subchapter" whole as
Pub. L. 100–690's amendment.

## Costs

- **Title 27 is in two sets under two prompt numbers.** A build of the whole title under the third
  prompts replaces both.
- **The 50 earlier layers were not reviewed again under `review-3`.**
- **A reader sees one letter or one word marked inside a date or a word** where that is all an
  amendment changed: "July" in "July 1, 1936".

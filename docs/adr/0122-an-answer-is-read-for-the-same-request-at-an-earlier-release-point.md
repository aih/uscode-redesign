# ADR-0122 — An answer is read for the same request at an earlier release point

**Status:** proposed (2026-12-09). Amends ADR-0105's store and ADR-0106's run.

**Related:** ADR-0101 (the packet and the pipeline), ADR-0102 (a layer is published for a
section's `content_hash`), ADR-0105 (the store of answers), ADR-0106 (a run in a session),
ADR-0121 (`held-1`).

## Context

A request begins with the packet, and the packet's second line is `Release point: {label}`
(`attribute.render`). The store names an answer by the digest of its request's parameters
(`batches.digest`), so the label is part of the name of every answer.

The site lists a layer for the version of the section it was built on: a section answer's
`layers` are those published for its `content_hash` (ADR-0102). Release point 119-154
(2026-12-02, Titles 16 and 34) was loaded after `t34` was built on 119-121. On 2026-12-09
`/api/v1/search?q=title:34&sort=recent` gave 143 sections of Title 34 whose newest version is
first seen at 119-154: 133 with a change of kind `structure`, 7 `notes`, 2 `text`, and one new
section, 34 U.S.C. 21132. 141 of them are members of `t34` and 34 U.S.C. 20101 is a member of
`held-1`, and the section answer of each had `layers: []`.

Read again from the site, each of the 142 sections has an attribution request that the store
does not answer. For 135 of them the request differs from the stored one in the release point
line and in nothing else. Among the 135 are 34 U.S.C. 10101 and 20101, whose change is of kind
`notes`: the notes that changed are not in the packet.

## Decision

1. **`python -m provenance run --carry-from LABEL`.** Where the store holds no answer to a
   request, the run asks for the answer to the request as it was at release point `LABEL`: the
   same parameters, with the packet's release point line reading `LABEL`
   (`attribute.at_release`). Where the store holds that answer, it is stored for the request
   with `"carried": true` and read (`batches.run(…, earlier=)`).
2. **Every step is looked up that way.** The request of a return and of a review begins with
   the packet and holds the earlier answers as they were given, so a section's whole chain of
   answers is found where its attribution is.
3. **A request that differs in anything else is not carried.** A changed text, note, credit,
   statute text or prompt gives a request with no answer at `LABEL`. In a session the run waits
   for it, and otherwise it is sent.
4. **The report says so**: `carried_from`, and `carried` with the number of carried answers in
   each step.
5. **`provenance/sets/t34-2.json`** lists the 134 members of `t34` with a newer version at
   119-154 whose requests are those of 119-121 but for that line. `run --set t34-2 --session
   --offline --carry-from 119-121` read 134 attributions, 13 returns and 147 reviews from the
   store and sent nothing. `t34` stays as it is, and `t34-2` supplies the 134 sections
   (ADR-0102: the set that sorts last).
6. **`held-1` is published again** with the layer of 34 U.S.C. 20101 on its version of
   119-154, from a run with `--carry-from 119-121` (1 attribution, 2 returns and 3 reviews
   carried). The object of the layer of the version before is deleted (`publish.prune`).
7. **Seven members of `t34` are not carried and have no layer on their newest version**: 34
   U.S.C. 10152 and 10281, whose text changed, and 10251, 10381, 21112, 21116 and 30109, whose
   notes in the packet changed. 34 U.S.C. 21132 is in no set. The eight were sent to the model
   later on 2026-12-09 as `t34-3`: 23 requests, billed $2.13, and all 8 passed.

## Costs

- **The model read another request than the one the layer is built from.** The two differ in
  the label of the release point. A layer's `built` does not say that its answers were carried;
  the set's report does.
- **`--carry-from` takes one label.** A set whose sections were read at several release points
  is run once for each.
- **Nothing finds the sections to carry.** A release point that changes a built title is
  noticed by reading the site, and the sections are read again by hand. A command that does
  both is not built.
- **`t34` keeps 141 layers of versions that are no longer the newest**, which the site lists
  for no page that offers the control.

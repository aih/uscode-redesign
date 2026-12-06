# ADR-0106 — A set built in a session: requests answered as files, findings a descriptor records, and three sets held in the repository

**Status:** accepted (2026-12-06)

**Related:** ADR-0101 (the layer and the pipeline), ADR-0102 (sets, the sync, the store),
ADR-0103 (the Sources view and the repository's store), ADR-0105 (a run that is continued, the
box build, a set's report).

## Context

ADR-0101's `python -m provenance run` sends its requests through the Message Batches API with
`LAYERS_ANTHROPIC_API_KEY`, and ADR-0105 runs that on the box. On 2026-12-06 Ari asked for the
demonstration sections and one title to be attributed inside the Claude Code session that was
working on the pipeline, without the API, and chose Git over S3 for the sets that session built.
This decides how a run takes its answers from a session, what a session-built set records, how a
section a reader finds fault with goes back, and where these sets are stored.

## Decision

### 1. `run --session` writes each request as files and reads the answers written beside them

`provenance.batches.Session` is a transport beside the Batches one. Under
`{LAYERS_WORK_DIR}/session/{set}/`:

```
instructions/{digest}.md   a request's instructions (its system prompt)
schemas/{digest}.json      the JSON Schema of its answer
requests/{id}.md           what the request says (its user message)
answers/{id}.json          the answer, written by the session
pending.json               the requests that have no answer yet
```

`{id}` is the section's name and the first twelve hexadecimal digits of the digest of the request's
parameters, so a section's attribution, each return and each review have ids of their own.

`python -m provenance run --set ID --session` runs the steps of ADR-0101 in their order. At each
step it reads the answer file of every request, stores each answer that is a JSON object in the
form of the request's schema, lists the rest in `pending.json` (with `refused` and the reason for
an answer file that was not in that form), and exits with status 75 while any request has no
answer. The same command run again goes on from the stored answers, as a run that waited for a
batch does (ADR-0105). No request is sent anywhere and no key is read.

The requests are the ones a batch run makes: the same instructions, packet and schema. The step-3
check, the review, the one return and the second review are the same code.

### 2. `check-answer` checks one answer file

`python -m provenance check-answer CITATION FILE` validates an attribution answer against the
answer schema and runs the step-3 checks against the section's packet, read from the cache. It
prints `ok: N spans` or one `fault:` line for each problem and exits 1. With `--review REQUEST` the
file is a review: it is validated against the review schema, and every entry the request's
ATTRIBUTION lists must have a verdict and no other id may have one.

### 3. Who answered, in the session of 2026-12-06

Each request was answered by a subagent of the session running as `claude-opus-5-5`. A worker was
given a brief, the instructions file, the schema file and the request files of its group. It was
told to read nothing else, to write each answer file, and to check it with `check-answer`. An
attribution and its review were answered by different workers, and a reviewer was given the review
request alone. The two briefs are in `provenance/session/`, as the workers were given them.

### 4. What a session-built set records

The run's report has `priced_as: "session"`, and `answers`, the number of answers each step read
(`attribute`, `revise`, `review`). Every run's report has `answers`. A session answer carries no
token counts, so `usage` and `total` are zero. A layer's `built.model` is the run's `--model`,
`claude-opus-5-5` by default.

### 5. A descriptor's `findings` return a section once more

A set's descriptor may hold `findings`: a map from a citation of the set to sentences that someone
who read that section wrote about its attribution. After the review, its one return and the second
review, the run sends each section that has findings back to step 2 with the previous answer, what
the last review left standing, and the findings, each prefixed `a reader of the set:`. It reviews
what comes back. The section passes when that review confirms every entry and lists nothing
missed, and is held otherwise, for `the review disputes it after a reader returned it`. The
report's entry for the section has `returned_for`, the findings. A finding for a citation the set
does not hold stops the run.

A section that passed can be returned this way, and so can a held one.

### 6. Three sets are held in the repository

`provenance/store` holds, beside `demo-hand`:

| Set | Sections | Passed | Held |
| --- | --- | --- | --- |
| `t20-ch38` | 20 U.S.C. 1681 to 1689 | 9 | 0 |
| `demo-sections` | 42 U.S.C. 2000d to 2000d–7 and 2000e–2; 15 U.S.C. 1 to 7; 47 U.S.C. 230; 52 U.S.C. 10301; 29 U.S.C. 206 | 21 | 0 |
| `t27` | Title 27, the 22 sections in force | 20 | 2 |

27 U.S.C. 203 and 207 are held. Each descriptor has `published`, so the sets are live after the
deploy that carries them (ADR-0103). The store is 464 KB. Later sets are stored in S3 (ADR-0102).

`scripts/layer_fixture.py` replaces the files of `demo-hand` alone when the fixture layers change.
`tests/test_layers.py` checks every set the store holds: each descriptor's digest, every member and
report against its manifest, no file that no manifest names, and a sync from the store that makes
them live.

20 U.S.C. 1681 is in `demo-hand` and in `t20-ch38`. The site serves the layer of the set whose id
sorts last (ADR-0102), which is the built one.

## What the run of 2026-12-06 showed

- 52 sections took 52 attribution answers, 10 returns and 62 reviews.
- 46 sections passed their first review. 6 were returned with a reviewer's findings, and 4 of those
  passed the second review.
- 4 sections went back on findings recorded in a descriptor: 15 U.S.C. 1 and 27 U.S.C. 204, which
  the second review had held, and 27 U.S.C. 203 and 207, which had passed. 15 U.S.C. 1 and
  27 U.S.C. 204 passed. 203 and 207 are held.
- The four sections the pilot of ADR-0101 held (42 U.S.C. 2000d–3, 15 U.S.C. 2, 4 and 6a) passed
  under `attribute-2` and `review-2`.
- The layer built for 20 U.S.C. 1681 gives each of the section's 6,068 characters the source and
  the kind that the hand-made layer gives it. The hand-made layer has `orig` on two amendment spans
  (`;` for `.`, `t` for `T`), and the built one has none there.
- The `content_hash` of each of the 50 layers was the one
  `https://uscode.linkedlegislation.org/api/v1` served for its section on 2026-12-06.

## Questions the run left for the next prompt number

ADR-0108 settles the three.

1. **A note that states an Act's change in the Code's words.** Pub. L. 100–690 struck "this Act"
   and inserted "this title" in six sections of the Federal Alcohol Administration Act. The Code's
   notes say it "substituted 'subchapter' for 'chapter'". Workers marked the word as the editors'
   in 27 U.S.C. 203, 204 and 207 and as that Act's amendment in 211, and reviewers confirmed both.
   The findings of section 5 above take the note's statement: the word is the Act's amendment.
2. **How much of a word a mark covers.** The method's example marks the letter "t" where an Act
   substituted "this" for "This". One reviewer applied it to "subchapter" for "chapter" and asked
   for a mark on "sub", and to "July 1, 1936" for "March 1, 1936" and asked for a mark on "July".
   Other reviewers confirmed the whole word and the whole date. This is why 203 and 207 are held.
3. **A scanned Act that restates text where the note lists separate changes.** In
   52 U.S.C. 10301, 15 U.S.C. 1, 27 U.S.C. 204(h) and 29 U.S.C. 206(a) the Act's text, read from
   page images, says "amended to read as follows", and the Code's note lists insertions and
   substitutions. The method follows the note, so the earlier Act stays the base and the listed
   changes are marked. In 27 U.S.C. 205 the note says "amended subsec. (e) generally" and the
   Act's scanned text restates one paragraph. The method follows the note there too.

## Costs

- **The transport cannot tell which model wrote an answer file.** `built.model` is what the run was
  told. For the sets of section 6 each worker reported its model id, and the session recorded it.
- **No token counts.** A session-built set's report says how many answers each step read and
  nothing about their size.
- **The findings of section 5 were written by the session's own model**, Claude Fable 5.2, after
  reading the reviews. They are in the descriptors, and the commit that added them names their
  author.
- **A third reviewer can dispute what two confirmed.** 27 U.S.C. 203 and 207 passed, were returned
  for a change of kind, and are held on a point of extent that the reviewers of 204 and 211 did not
  raise.
- **The model's answers are in neither the repository nor S3.** A box build copies them to
  `model/` (ADR-0105). This run's requests, answers and reviews are an archive outside both.
- **The repository holds 424 KB more.**

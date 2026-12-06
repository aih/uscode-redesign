# ADR-0101 — A source layer over a section's text: the text stream, the layer file and the method

**Status:** accepted (2026-12-06)

**Related:** ADR-0001 (sections as the storage atom), ADR-0002 (the schema-plural parser layer),
ADR-0005 (what counts as a section), ADR-0021 (several elements under one identifier), ADR-0040 (the
inline and block partition), ADR-0054 (the reading column), the statutes repository's ADR-0011 (which
source a law's text comes from).

## Context

The site is to show, for each passage of a section's current text, the Act the passage comes from
and the Code note that says so. The model is a report made by hand for 20 U.S.C. 1681
(`aih/Crowther-vii-v-ix`, `docs/title-ix-901.md`). The aim is every section of the non-positive law
titles, starting with a set of thirty demonstration sections.

The display is an overlay on the page the site already serves. The data for it is fetched when a
reader asks for it, is stored outside this repository, and has to be usable by a site that shows
nothing else. The text on the page has to stay the Code's text, character for character.

## Decision

### 1. The text stream

A section's **text stream** is the text nodes of its XML in document order, outside the source
credit and the notes, with nothing normalized. Offsets into it are UTF-16 code units.

Two programs build it. The parser layer does in `StreamingSectionParser.text_stream`
(`ingest/base.py`), which returns the text, the range of every element that carries an
`@identifier` (the **blocks**, in document order) and the ranges of four kinds of **part**: `num`
and `heading` of an identified element, `footnote-ref` (a footnote's mark in the text) and
`footnote` (its body). The reader does in `textStream` (`frontend/src/lib/uslm.ts`).
`StreamingSectionParser.apparatus` returns what the stream leaves out: the source credit with its
references, and each note as paragraphs, each paragraph with the references on it.

The stream is also the text of the page. `render()` writes the source credit and the notes into two
`<details>` elements (`APPARATUS_CLASSES`) and everything else as the stream's text nodes, so an
offset into the stream is a position among the page's text nodes outside those two elements.

### 2. The layer file, `usc-layer/1`

One JSON document for one section at one release point.

| Member | Content |
|---|---|
| `format`, `layer` | `usc-layer/1`, `sources` |
| `identifier`, `citation` | `/us/usc/t20/s1681`, `20 U.S.C. 1681` |
| `content_hash`, `release` | the site's hash of the section version, and the release point it was read at |
| `text_length`, `text_sha256` | the stream's length, and the SHA-256 of the stream as UTF-8 |
| `sources` | the closed list of sources: `{id, kind, label, text, href, in_credit, cited, enacted, title, stat}`. `kind` is `law` or `editors`; `text` is `gpo`, `ocr` or `none` |
| `refs` | the note paragraphs and footnotes that spans point to, by key. `N3.2` is paragraph 2 of the section's third note: `{kind: "note", note, p, topic, heading, text, sha256}`. `F1` is its first footnote: `{kind: "footnote", text}` |
| `blocks` | `{id, o, n}`: each identified element as an offset and a length, in document order |
| `spans` | `{t, s, k, b, ref, orig, sic}`, described below |
| `built` | `{pipeline, prompt, model}` |

The spans tile the stream: their `t` members, joined in order, are the stream. A span has a source
`s` (an id in `sources`, or null), a kind `k`, a basis `b`, and where they apply `ref` (the key of
the note paragraph or footnote that states the attribution), `orig` (the Act's words that these
words stand in place of) and `sic` (the key of a footnote or note recording an error in the statute
at these words). Adjacent spans differ in at least one member other than `t`.

`provenance/schema/usc-layer-1.schema.json` states the format as JSON Schema.
`provenance.layer.validate` checks it and the rules a schema cannot state: the tiling, the two
digests, every pointer into `sources` and `refs`, block order and block ranges.

A layer has one byte form: keys sorted, no optional whitespace, UTF-8, one trailing line feed
(`provenance.layer.canonical`), compressed by gzip with no timestamp and no file name
(`gzip_bytes`).

### 3. The method

1. Only the text of the current release point is attributed.
2. A passage goes to the Act that enacted its words as they now read. A provision that a later Act
   restated in full ("amended subsec. (b) generally", "to read as follows") goes to the restating Act
   for all of its words, including words the earlier text also had. The earlier origin of those
   words is not recorded.
3. The source credit and the Code's notes are the authority. Statute text is used to find passages
   and to recognise the editors' changes. Where a note and the statute text disagree about what an
   Act did, the note is followed.
4. Statute text is `gpo` when it comes from GPO's public law files (the 113th Congress onward) or
   from a Statutes at Large volume from 117 onward, and `ocr` otherwise. A difference between the
   Code and `ocr` text is never recorded as a change. A difference from `gpo` text that no note
   explains is listed in the set's report and does not change a span.
5. Span kinds: `enacted` (words of the Act that enacted the section), `amendment` (words a later
   Act supplied: inserted, substituted, added as a provision, or restated), `editorial` (words the
   Code's editors put in place of the Act's, source `ed`), `editorial-under-law` (an editors' change
   that carries out a law which did not amend the text, such as a transfer of functions), and `open`
   (words that are not the provision's base Act's and whose source the material does not settle; `s`
   is null). A section that a note says a later Act restated in full has no `enacted` span.
6. Bases: `credit` (the source credit alone), `note` and `footnote` (the paragraph or footnote named
   in `ref`), `statute` (a comparison with the statute text for that source) and `form` (the form of
   the Code itself: the section number, a citation in square brackets).
7. A heading is the Act's where the Act's text carries it and the editors' otherwise. The section
   number is the editors'. A footnote's mark and body are the editors', with the footnote as `ref`.
8. Where a footnote or a note records an error in the statute ("So in original."), the words it is
   about carry `sic`. Their source is unchanged.
9. The work does not test the Code's editorial decisions. An error in the Code is recorded only when
   `gpo` text shows it.

### 4. The pipeline, `provenance/`

`python -m provenance` builds layers from what the two sites serve.

1. **Collect** (`collect.py`). The section from `/api/v1`, its text stream, credit and notes from
   the parser layer, and the text of each cited provision from
   `statutes.linkedlegislation.org/api/v1`. The sources are the laws in the source credit, the laws
   named only in an Amendments note, and `ed`. Each statute text is cut at 12,000 characters. Notes
   are sent in full for the topics `amendments`, `codification`, `referencesInText`,
   `transferOfFunctions` and `changeOfName`, and by heading otherwise.
2. **Attribute** (`attribute.py`). One request per section to `claude-opus-5-5` with a structured
   answer: a base source for the section and for each provision whose base differs, marks inside
   provisions, noted errors, and differences from `gpo` text. The text is sent cut into segments,
   running text (`S1`…) and headings (`H1`…), each named with its provision's path. A mark quotes
   the words it covers.
3. **Check and build** (`check.py`). No model. Every source is on the list, every provision path,
   note paragraph and footnote exists, every quotation picks out one place, no two marks overlap.
   The claims are laid over the stream and merged into spans, and the layer is validated.
4. **Review** (`review.py`). A second request lists the bases, marks and noted errors and asks for
   a verdict on each and for any change the notes state that the attribution leaves out. A layer
   passes when every entry is confirmed and nothing is missed.
5. A section that fails step 3 or step 4 goes back to step 2 once, with what was found. A section
   that fails again is held, and the set's report says why.

Requests go through the Message Batches API. An answer is stored under the SHA-256 of its request,
so a run repeats no request it has an answer to. The key is read from `LAYERS_ANTHROPIC_API_KEY`.
The prompts are `provenance/prompts/method-2.md`, `attribute-2.md` and `review-2.md`; a changed
prompt gets a new number, and a layer names the prompt and the model it was built with. The cost
run of 2026-12-06 used `method-1.md`, `attribute-1.md` and `review-1.md`. The second method marks
the word that changed and not the words beside it ("chapter" for "title" in "this chapter"), says
that `ed` is a base only for headings and that `note` holds one id; the second review prompt shows
a mark's `within`.

A section that holds two provisions under one identifier (16 U.S.C. 460cc–2 has two subsections
(j)) names the second `j~2` in a request. The layer's `blocks` repeat the identifier.

### 5. Boundaries

`provenance/` imports the parsers from `ingest/` and nothing from `api/`, `storage/` or `db/`, and
reads both sites over HTTPS. Nothing in the site imports `provenance/`. It names no element of a
Code section. `tests/test_architecture.py` holds all three.

### 6. The golden layer

`tests/fixtures/layers/t20-s1681.layer.json` is the layer for 20 U.S.C. 1681 at release point
119-121, built by step 3 from an answer written by hand
(`tests/fixtures/layers/t20-s1681.answer.json`) over cached answers from the two sites
(`tests/fixtures/layers/cache`). `scripts/layer_fixture.py` rebuilds it.

It has 54 spans over 6,068 code units, 6 sources and 5 note paragraphs: 13,889 bytes in canonical
form and 4,017 compressed. It gives every character other than white space the source the hand
report gives it, except in two places: the report marks "Secretary of Education" as Pub. L. 96–88,
and the layer marks "Secretary", which is the word the Transfer of Functions note says was
substituted for "Commissioner".

## Consequences

- `textStream()` and the layer format have no reader surface yet. The overlay, the API route and
  the store in S3 are later changes, and the guide ratchet lists this ADR as infrastructure until a
  chapter covers the overlay.
- The dev dependency group gains `jsonschema`. A `layers` group holds `anthropic`, which the site's
  image does not install.
- 7 of Title 16's 5,095 sections repeat an identifier inside themselves.
- Thirty demonstration sections (`provenance/sets/pilot.json`) come to 268,397 characters of
  request text against 66,224 characters of section text. 29 U.S.C. 206 is 15,305 words of the
  45,261.
- A statute provision longer than 12,000 characters reaches the model cut short, and the request
  says so.
- A law the statutes site has no text for (4 of the 87 cited by the thirty sections) is a source
  with `text: "none"`; passages from it rest on the notes alone.

## Verification

- `uv run python scripts/text_stream.py` writes `docs/verification/text-stream.json`: the stream's
  length and digest for the 197 sections of the two committed fixtures. `make test` holds the file
  current; `make test-web` holds the reader's stream, and the text of `render()`'s HTML, equal to
  it.
- `uv run python scripts/text_stream.py --samples` writes
  `docs/verification/text-stream-samples.json`: one digest per file over the 11,512 sections of the
  four whole samples. `make test-slow` holds it current, and
  `TEXT_STREAM_SAMPLES=1 npx vitest run tests/textstream.test.ts` in `frontend/` holds the reader
  and `render()` to it. CI runs that on every push.
- In Chromium, the text nodes of a rendered section outside `details.uslm-sourceCredit` and
  `details.uslm-notes` equalled the stream for all 11,512 sections (measured once, 2026-12-06; the
  browser suite gains the check with the overlay).
- `uv run pytest tests/test_provenance.py` builds the golden layer from the hand answer with no
  network and no model, compares it with the hand report's runs
  (`tests/fixtures/layers/t20-s1681.hand.json`), and runs `python -m provenance run` end to end from
  stored answers.

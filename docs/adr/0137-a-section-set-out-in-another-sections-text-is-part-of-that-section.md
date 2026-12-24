# ADR-0137 — A section set out in another section's text is part of that section

**Status:** accepted (2026-12-24). Amends ADR-0005.

**Related:** ADR-0005 (a `<section>` inside `<quotedContent>` is not a section), ADR-0007 (a
section version is written once), ADR-0021 (several elements under one identifier), ADR-0074
(version-change rows), ADR-0113 (`python -m ingest headings`, the pass this one is modelled on).

## Context

25 U.S.C. 5329(c) prints the model agreement of the Indian Self-Determination and Education
Assistance Act. The source marks up the agreement's "SECTION 1." as a `<section>` that is a
child of section 5329, outside `<quotedContent>`, with the identifier `/us/usc/t25/s1` and
identifiers of that form on everything in it (`/us/usc/t25/s1/a/1`).

`iter_sections` reads the end of each `<section>` element. It took any `<section>` with an
identifier and no `<quotedContent>` above it for a section of the Code, emitted it and cleared
it, with everything before it in its parent. For Title 25 that gave:

- a second text of 25 U.S.C. 1, numbered `“SECTION 1.` and headed `AGREEMENT BETWEEN THE
  SECRETARY AND THE ______ TRIBAL GOVERNMENT.`, which the section page of 25 U.S.C. 1 showed as
  occurrence 2 of 2;
- 25 U.S.C. 5329 stored as `<section …><section/><sourceCredit>…`: no designator, no heading
  and no text, with its source credit and notes.

The site served the section that way at all 60 release points Title 25 is loaded at, as
25 U.S.C. 450l until release point 114-183 and as 25 U.S.C. 5329 from 114-221. A change to the
words of section 5329 changed no stored version of it.

In OLRC's `xml_uscAll@119-154.zip` this is the only `<section>` with an identifier that stands
inside another section outside `<quotedContent>`: 1 in 58 files.

## Decision

1. **A `<section>` inside another `<section>` is not a section of the Code.**
   `_is_real_section` in `ingest/base.py` refuses an element with a `<section>` or a
   `<quotedContent>` above it. The element stays in the XML of the section that holds it, and
   it is not stored, counted or given a place in reading order. `count_section_elements` still
   counts it.
2. **A guid inside such a section is recorded under the provision that holds the section.**
   `_collect_guids` gives every `@id` in it the identifier it inherits at the nested
   `<section>`: `/us/usc/t25/s5329` for the agreement's elements. `?id=` then answers section
   5329. The identifiers the source writes on those elements lead to 25 U.S.C. 1.
3. **`sections_set_out(fragment)`** lists the identifiers of the sections a section's text sets
   out, and **`emptied_section()`** is the element with nothing in it, which a fragment stored
   before this decision holds where it set a section out. Both are the parsers'.
4. **`python -m ingest nested-sections [--title N]… [--dry-run]`** (`ingest/nested_sections.py`)
   reads the stored rows again.
   - It finds the cut versions by reading every stored fragment for the emptied element, or
     the fragments of the titles `--title` names.
   - For each release point that maps one, oldest first, it reads the title's file under
     `data/releases`. It stores the file's text of each cut section as a load does, maps it,
     and writes the section's guids. It unmaps every version of a cut section, and of a section
     one sets out, whose content hash the file does not have under that identifier. It writes
     the place and parent the file gives each section of the title where the stored ones
     differ, and `title_versions.sections_loaded`.
   - It then takes the cut sections and the sections their stored texts set out, deletes
     each version of theirs that no release point maps and a section left with no version,
     computes their version-change rows again, writes a search document for each version
     they hold, and removes the documents of the deleted versions that no kept version
     writes (`search_sync.delete_versions`).
   - A release point is committed when it is read, and the step after the last of them is
     one commit. A run that is stopped before that commit leaves the cut versions, and the
     next run finishes it.
   - A release point whose file is not on disk, or whose load was assembled from the
     classification tables (ADR-0095), is listed and left as stored, and the command exits 3.
     A later run reads it. A run over a repaired database writes nothing.
5. **`deploy/deploy-on-box.sh` runs the pass once, for Title 25** (`--title 25`), under
   `timeout 1800`, never fatal, and records a run that exits 0 in
   `$DATA_ROOT/nested-sections.done`.
6. **The reader is unchanged.** `render()` writes the nested section as a provision one step
   in, **In this section** lists it after the provisions before it, and the text stream
   (ADR-0101) holds its words.

## Consequences

- After the pass, 25 U.S.C. 5329 has its designator, heading and text at every release point,
  and 25 U.S.C. 1 has one text. Title 25 has one section fewer at each release point (2,399 at
  119-154).
- A stored version of 25 U.S.C. 5329 changes where its words change. Before, one stored
  version stood for every release point between two changes to its credit or notes.
- The identifiers `/us/usc/t25/s1/a` and below are on elements of section 5329. A request for
  `/us/usc/t25/s1/a/1` is answered as a provision of 25 U.S.C. 1, which has none.
- The scan reads every stored fragment whole. `python -m ingest headings` reads 2,000
  characters of each.
- Whether a title other than Title 25 held such a section at an earlier release point is not
  measured: OLRC serves no file of the release points before 119-99. The deploy's run names
  Title 25, and `python -m ingest nested-sections --dry-run` over a whole database lists every
  cut section it holds.
- Until the pass has run on a database loaded before this decision, that database serves the
  cut rows, and a load of a new release point stores section 5329 whole beside them.
- 25 U.S.C. 5329 has no sources layer (ADR-0101) until one is built on the text the site
  serves after the pass.
- `docs/verification/amendment-counts-119-154.json` counts 60,492 sections (60,493 before).

## Verification

- `tests/fixtures/usc25_slice.xml` is 25 U.S.C. 1 and 5329 at 119-102not101, verbatim
  (`scripts/extract_fixture.py --title25`). `tests/test_nested_sections.py` reads it: two
  sections, three `<section>` elements, the text of 5329 with the agreement in it, and the
  guids.
- The same file loads the slice into a scratch database under the rule before, at three release
  points, and runs the pass: each release point then maps what its file reads, a release point
  with no file is left and read on a later run, a run stopped before its last commit is
  finished by the next, and a run after that writes nothing.
- Title 25 whole, at 119-99 and 119-102not101 from OLRC and at a third release point made from
  119-99's file with one word of 5329(a)(1) changed: a database loaded under the rule before
  and passed over holds the same sections, versions, mappings, guid rows, load counts and
  version-change rows as one loaded under this rule (2,399 sections, 2,400 versions, 7,197
  mappings, 22,790 guid rows).
- `docs/verification/text-stream.json` has the slice, and `frontend/tests/textstream.test.ts`
  holds the reader's text stream of both sections, and the text of `render()`'s HTML, equal to
  the parser layer's: 21,147 code units for 25 U.S.C. 5329.

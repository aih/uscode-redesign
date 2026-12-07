# ADR-0117 — A law's name in a layer is the short title the law gives itself

**Status:** accepted (2026-12-07). Amends ADR-0101's packet and layer.

**Related:** ADR-0101 (the packet and the layer's list of sources), ADR-0102 (sets, objects and
manifests), ADR-0103 and ADR-0107 (the Sources card, which prints a law's `title`), ADR-0114 (the
division a cited section is read in).

## Context

A law in a layer's `sources` has a `title`, which the Sources card, the legend and **Sources by
provision** print with the law's date and Statutes at Large page. The collector took it from the
Statutes at Large site's answer for the law: the first entry of `law.short_titles`.

The site lists the short titles a law's file marks, in the order of its text, at most eight. In a
law that has one short title, that is the law's name. In the layers of `provenance/store` the first
entry was also:

- **A part's name.** Pub. L. 104–208, the Omnibus Consolidated Appropriations Act, 1997, lists
  `Child Pornography Prevention Act of 1996` first, the name of section 121 of title I of
  division A. 180 layers gave the law that title. Pub. L. 109–280 lists one entry,
  `Miscellaneous Trade and Technical Corrections Act of 2006`, the name of its title XIV; its
  section 1 says `This Act may be cited as the “Pension Protection Act of 2006”`.
- **A name with the words after it.** `Rehabilitation Act of 1973”:` for Pub. L. 93–112
  (123 layers), and `Second Chance Act of 2007: Community Safety Through Recidivism
  Prevention” or the` for Pub. L. 110–199.
- **Words of another Act that the law quotes.** `Title 28, United States Code, section —”, as
  follows:` for the Act of June 25, 1948, ch. 646.

The site's search finds the sections of a law that hold `may be cited as`, and a rule over its
answers was tried first. For Pub. L. 100–202 the search answers 503 with `sort=citation` or
`limit=100`, and a request that fails four times stops a run.

## Decision

1. **`Source.name` is the short title a law gives itself, and a layer writes it as the source's
   `title`.** `_act_name` in `provenance/collect.py` reads it. A law with no name has no `title`
   in a layer. The Revised Statutes keep the title `Revised Statutes` (ADR-0110).
2. **The name is read from the sentence in which the Act names itself.** `_DECLARES` matches
   `This Act may be cited as` at the start of a sentence or a parenthesis, with `That this Act`,
   `This joint resolution`, `shall be known as`, `may be known as`, `shall be known and may be
   cited as`, `That this Act be cited as`, and words about a table of contents after the subject
   (`This Act, with the following table of contents, may be cited as`). It takes `This Art` and
   `may lie cited` from the conversion of a scanned page. `This title may be cited as`, `Titles II
   through VII of this Act may be cited as` and a sentence about another Act are not matched. The
   name is the listed short title the sentence gives, without what follows its closing quotation
   mark, and otherwise the words the sentence gives between double quotation marks.
3. **The sentence is looked for in the law's first section, and in its last where the first gives
   no name.** `_end_section` finds each from the site's `children` lists, at most `NAME_DEPTH` (4)
   levels below the law. In the first section the sentence begins within `NAME_OPENS` (300)
   characters of the section's start, or its name ends the section. In the last section its name
   ends the section. A sentence in the body of a section names an Act the section sets out:
   section 101(c) of Pub. L. 98–473 sets out the Department of the Interior and Related Agencies
   Appropriations Act, 1985. A section inside a division is not read. A law the site lists no
   short title for is not read.
4. **A request is unchanged.** `Source.title` is still the first listed short title, and the
   SOURCES line of a request prints it. A stored answer is read as before, and no section is
   attributed again.
5. **`python -m provenance names [--set ID] [--store DIR] [--offline] [--write]`** gives each law
   in the layers a store holds the name the collector reads now: a source that has a `title` takes
   the name, or loses the `title`. It prints how many layers of each set change. With `--write` it
   writes each changed set again with its report (`publish.write_set`), records the new manifest
   in the set's descriptor, and deletes the objects no manifest names (`publish.prune`).
6. **The layers of `provenance/store` are written again.** 693 laws had a title in its layers:
   549 keep it, 66 have another, and 78 have none. 981 of 3,508 layers in
   16 of the 19 sets change; `demo-hand` and the two golden layers do not. Nothing but `title`
   changes in a layer: each has its spans, its `content_hash` and its `text_sha256` as before, and
   a new version in its object key.

## Consequences

- **The card of a law without a name shows its citation, date and page.** Of the 78, the laws
  most layers cite are Pub. L. 104–208 (180 layers), Pub. L. 98–473 (93, which had the name of
  the appropriations Act its section 101(c) sets out), Pub. L. 105–277 (86) and Pub. L. 103–414
  (58, whose title I is the Communications Assistance for Law Enforcement Act).
- **Of the 66 names that change, 39 lose the words after their closing quotation mark and 27 are
  another title.** Pub. L. 109–280 is `Pension Protection Act of 2006` (50 layers), Pub. L.
  104–132 `Antiterrorism and Effective Death penalty Act of 1996` (40), Pub. L. 108–405 `Justice
  for All Act of 2004` (30), Pub. L. 104–204 `Departments of Veterans Affairs and Housing and
  Urban Development, and Independent Agencies Appropriations Act, 1997` (14), and Pub. L. 103–160
  `National Defense Authorization Act for Fiscal Year 1994` (4). Eighteen of the 27 are
  appropriations Acts, most of which had the name of their first title.
- **A collection asks the Statutes at Large site for more.** For each law with a listed short
  title: the law's answer, the answers of the parts above its first section, that section, and the
  same for its last section where the first gives no name. These are 2 to 9 requests a law, each
  kept in the cache.
- **A set built on the box** (ADR-0105) reads the names when it collects, and its requests are the
  ones it already sent.

## Costs

- **A law that names itself elsewhere has no name.** The Tax Reform Act of 1976 (Pub. L. 94–455)
  does so in section 101, after a section 1 that holds its table of contents. The Revenue Act of
  1918 does so in section 1405 of 1409. Pub. L. 112–175 does so in a paragraph after its last
  numbered section, which the site holds under no section.
- **An omnibus law has no name.** Pub. L. 104–208 names itself in no sentence of its own, and its
  divisions are not read.
- **A name is spelled as the site's text spells it.** Pub. L. 104–132 is in a volume converted
  from a scan, and its sentence reads `Death penalty`.
- **The request prints the first listed title**, so the model reads `Child Pornography Prevention
  Act of 1996` beside Pub. L. 104–208 in the list of sources.
- **The Statutes at Large site's list is as it was.** It is that site's to change
  (`ingest/statute.py`, `_short_titles`): it lists a part's short title among the law's, and keeps
  `:` after a closing quotation mark.

## Verified

- `uv run pytest tests/test_provenance.py`: 125 passed. The tests of the name hold 18 sentences,
  the law that names only its parts, the sentence in the body of a section, the addresses asked
  for, and `names --write` over a store of two sets.
- `python -m provenance names` over `provenance/store`, with the Statutes at Large site read
  online: `693 laws with a title: 615 named, 78 without a name`. Each of the 66 changed names and
  each of the 78 laws without one was read against the sentences of the law's first and last
  sections.
- After `names --write`, a second `python -m provenance names --offline` changes no layer.
- `python -m provenance run --set t29-2 --session --offline` reads the 34 stored answers, writes
  no request, and its 34 layers are the ones `names --write` left in the store.
- Every layer of the store compared with the one at the commit before: 3,508 layers, 981 differ,
  and none differs once `title` is taken out of each source. Each set's report is the same file.
- `uv run python scripts/layer_fixture.py` leaves the two golden layers and the store unchanged.
  `make ci-layers`: `live.json` lists 19 sets.
- `uv run pytest -m 'not slow'` against a local database of Titles 16 and 27: 1,328 passed, 9
  skipped. `npx vitest run`: 616 passed, 4 skipped.
- The deployed reader was not opened in a browser here.

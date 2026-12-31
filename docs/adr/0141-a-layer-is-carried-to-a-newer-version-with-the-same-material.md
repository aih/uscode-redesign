# ADR-0141 — A layer is carried to a newer version with the same material, and a daily run finds the sections

**Status:** proposed (2026-12-24). Amends ADR-0122.

**Related:** ADR-0101 (the packet, the text stream and a layer's form), ADR-0102 (a layer is
published for a section's `content_hash`, in sets), ADR-0105 (a build through Message Batches),
ADR-0106 (a build in a session), ADR-0122 (an answer read for the same request at an earlier
release point), ADR-0132 (a long section asked in parts), ADR-0140 (the coverage of the layers,
which the survey reads).

## Context

The site lists a layer for the version of a section it was built on (ADR-0102). A release point
that gives the section a newer version leaves it with `layers: []`, and its page offers no
Sources control. Release point 119-154 did that to the 141 members of `t34` it gave a newer
version (ADR-0122).

ADR-0122 reads the model's answer stored for the same request at an earlier release point. Its
costs name what it leaves open:

- Nothing finds the sections. The 143 of Title 34 were found by reading
  `/api/v1/search?q=title:34&sort=recent`.
- The store of answers is a session's work directory, or `model/` under the mirror for a build
  on the box. It is not in the repository.
- An answer is named by the digest of its request, and a request holds the prompts, the model
  and everything the collector reads. A layer built under `attribute-3` has no stored answer for
  the request `attribute-5` writes for the same section, and neither has a layer built before a
  change to the collector.

The repository holds each published layer itself, under `provenance/store`.

For 135 of the 142 sections ADR-0122 read again at 119-154, the request differed from the
stored one in the release point line alone. Six of them read here at both release points
differ between the two in a footnote's `idref` (`fn002004` to `fn002005`) or, for 34 U.S.C.
10101, in a paragraph of a note that a request gives by its heading.

The site's newest release point on 2026-12-24 is `119-162not155`, for Titles 15, 26, 40 and 41.

## Decision

1. **`python -m provenance refresh` surveys the titles that have layers.** `survey` in
   `provenance/refresh.py` reads `/api/v1/releases`, `/api/v1/layers/sources/coverage`
   (ADR-0140), and, for each title the store has a layer of where the site counts a section
   without a current layer, `/api/v1/layers/sources/coverage/{title}?state=without` in pages of
   2,000 rows. A row is a section in force with the `content_hash` of the version the site
   serves and the release point the corpus first holds the section at.
2. **A row is judged against the store in the checkout.** `Holdings` reads the published sets
   under `provenance/store` and the descriptors in `provenance/sets`. A row whose version has a
   layer in the store is passed over. A row the store has a layer of for another version is
   *lapsed*. A row the store has no layer of is *new* where the corpus first holds the section
   at a release point later than the earliest one the title has a layer built at; any other
   such row is a section its title's build left out (16 U.S.C. 616), and is not listed.
3. **A reading's material is what a request and its layer take from the Code.**
   `collect.read` reads a section from the Code site, at the newest release point or at
   `?release=`, and `collect` builds its packet from that reading. `Reading.material()` is the
   identifier, the title, the number and the heading; the text stream with its blocks, segments
   and number; each footnote's key, words and place; the source credit and its references; and
   the notes, as the paragraphs and citations of a note whose topic is in `NOTE_TOPICS` and as
   the heading of any other. It leaves out the release point's label, the `content_hash`, the
   XML, and a footnote's id in the XML.
4. **A layer is carried where the two versions have the same material.** For a lapsed row,
   `settle` reads the section as the site serves it and at the release point of each layer the
   store has for it, newest first. A reading at the earlier release point counts when its
   `content_hash` is the layer's. `carry` compares the two readings' material. Where it is
   equal, the carried layer is the layer with its `content_hash` and `release` replaced by the
   newer version's, and it is validated against the newer text (`layer.validate`). Where it
   differs, the section waits to be built, with what differs as its reason: `text`,
   `footnotes`, `heading`, `credit`, `notes`, joined by `+`. A section no earlier reading
   counts for has the reason `earlier-version-not-served`.
5. **A title's carried layers are one published set.** `write` writes them under the store as
   `t{title}-r{release}` (`t34-r119-154`), or with `-2`, `-3` where a descriptor has that id.
   The set's report has `"method": "carried"` and, for each section, `carried_from`: the set,
   release point, `content_hash` and version of the layer it was carried from. The descriptor
   has `"refresh": {"title", "release", "carried": true}` and `published`.
6. **The sections that wait are listed in descriptors of sets to build.**
   `t{title}-r{release}-new` lists the lapsed sections whose material differs and the new
   sections that have a source credit, and `t{title}-r{release}-new-long`, with `"parts":
   6000`, those over 12,000 words (ADR-0132). The descriptor's `refresh.sections` gives each
   section's `content_hash` and reason. A run replaces the descriptors of this kind that a
   title has and that no build was run for.
7. **`refresh --build` builds the sets that wait.** For each it runs the steps of `run`
   through Message Batches, or with `--session` as files (ADR-0106), writes the layers that
   passed under the store with the run's report, and records `refresh.built` (`on`, `passed`,
   `held`) and `published` in the descriptor. It exits 75 while a batch is open. A layer built
   on another version than the set lists is refused.
8. **A build has a limit.** `--limit N`, 25 by default (`refresh.BUILD_LIMIT`), builds nothing
   where more than N sections wait in all, and `--limit 0` builds whatever waits. Without
   `LAYERS_ANTHROPIC_API_KEY` and without `--session` nothing is built. The summary says which
   of the two applied.
9. **A section a build did not pass is held.** A row whose version a built set lists, and
   that has no layer, is reported as held with that set's id and is listed in no further set
   for that version.
10. **`.github/workflows/refresh-layers.yml` runs the two steps daily at 10:17 UTC**, and on
    request with `limit` and `build`. It surveys with `--write`, builds with the limit where
    the repository has the secret `LAYERS_ANTHROPIC_API_KEY`, runs `tests/test_layers.py`,
    `tests/test_layer_refresh.py` and `make ci-layers` over what was written, commits
    `provenance/sets` and `provenance/store` on the branch `layers-refresh`, and opens a pull
    request against `main` or comments on the one that is open. The body is the run's summary
    (`--body`). It starts CI on the branch with `gh workflow run ci.yml`. The model's answers
    and open batches are kept between runs in the Actions cache.
11. **Merging the pull request publishes the sets.** The deploy syncs the published sets of
    `provenance/store` to the site (ADR-0103).

## Consequences

- A carried layer costs two requests to the Code site and none to the model or to the Statutes
  at Large site. A new section costs one request before its build.
- `scripts/layer_refresh_check.py` replays Title 34 from 119-121 to 119-154 against the site
  (`docs/verification/layer-refresh.json`). Of the 142 members of `t34-2` and `t34-3`, 134 are
  carried, they are the members of `t34-2`, and each carried layer is byte for byte the file
  `t34-2` holds. The 7 not carried (5 for a note, 1 for a note and the text, 1 for a footnote
  and the text) and the 1 new section are the members of `t34-3`.
- A layer built under earlier prompts or an earlier collector is carried as it is. A request
  written for the newer version today can differ from the one the layer was built from; the
  same holds for a section no release point touched.
- A change in a note a request gives by its heading does not stop a carry, as under ADR-0122
  (34 U.S.C. 10101, 20101).
- `run --carry-from` stays as ADR-0122 describes it.
- The sets `refresh` writes sort among the title's other sets by id. A carried layer is for a
  `content_hash` no other set holds, so the order decides nothing for it.

## Costs

- The survey reads ADR-0140's routes. Against a site that does not serve them the command
  exits with the address and the 404.
- The survey sees what the site has loaded. A release point is found after the box's daily
  poll has loaded it.
- A carried layer's file does not say it was carried: the layer schema's `built` is closed. The
  set's report says so, and `/api/v1/layers/sets/{id}/report` serves it.
- The Statutes at Large site is not read. A law's text that became available there since a
  layer was built is no reason to build the section again.
- A held section stays held until it is built in a set of its own, with a reader's findings
  (ADR-0121).
- The workflow has not run. Its build step was exercised against a stand-in for Message
  Batches (`tests/test_layer_refresh.py`), and a pull request opened with the workflow's token
  needs the repository setting "Allow GitHub Actions to create and approve pull requests".
- A push made with the workflow's token starts no workflow, so CI on the branch is the run the
  workflow starts by dispatch, and it is not a `pull_request` run.
- A title with no layer is not surveyed. The titles not yet built are outside this step.

## Verification

`tests/test_layer_refresh.py` (28 tests) holds the material, the carry, the survey's three
judgements, the sets and descriptors written, a second run that writes nothing more, the held
rule, the limit and the missing key, a build in a session, a build through a stand-in for
Message Batches, and the summary. `tests/test_layers.py` checks every set the store holds, a
carried one by its report's `carried_from`.

```
LAYERS_WORK_DIR=/tmp/refresh env -u LAYERS_ANTHROPIC_API_KEY uv run python scripts/layer_refresh_check.py
```

reads the 142 sections at both release points, about 285 requests, and writes
`docs/verification/layer-refresh.json`.

## Addendum, 2026-12-31: the first runs

The site served ADR-0140's routes from 2026-12-24, 23:41 UTC. `python -m provenance refresh`
against it found 30 sections of Title 34 whose version at 119-154 had no layer: 34 U.S.C. 10449,
10452, 10453, 20944, 20985, 20986, 20988, 20990, 21301, 21307, 21501, 21502, 21503, 21504, 21506,
21731, 30103, 30507, 40102, 40301, 40314, 40316, 40504, 40506, 40917, 41306, 41307, 41309, 41505
and 50107. The site's coverage counted the same 30 as `lapsed` and no other section of a title
with layers. Each had a layer in `t34` for its version at 119-121, and its XML at 119-154 differs
from that version's in the digits of a footnote's id (`fn002036` and `fn002037` in section 10449,
in the reference and in the note), which `Reading.material()` leaves out. All 30 were carried.

ADR-0122's list of Title 34's changes at 119-154 came from `/api/v1/search?q=title:34&sort=recent`
and did not hold these 30. The version each takes at 119-154 is one the corpus stored at an
earlier release point (116-282not260 for three, 118-65 for five and 118-44 for 22), and the
search orders a section by the release point its version was first stored at.

The workflow's first run was the scheduled one of 2026-12-25 (run 51769543581). It wrote
`t34-r119-154` with those 30 sections, passed `tests/test_layers.py` and
`tests/test_layer_refresh.py` (84 passed, 5 skipped) and `make ci-layers` (299 sets), pushed
`layers-refresh`, and stopped at `gh pr create`: `GitHub Actions is not permitted to create or
approve pull requests`. Pull request 172 was opened from the branch with a person's token, which
started CI as a `pull_request` run, and was merged on 2026-12-31. The six scheduled runs between
found the open pull request, read the store on its branch, carried 0 and wrote nothing.

`scripts/layer_text.py t34-r119-154` over the branch: none of the 30 layers has another content
hash than the site serves, and `tests/layertext.test.ts` over its output passes. No run has built
a set, and no request has been sent to the model by this workflow.

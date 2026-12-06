# Sets

A set is a list of sections built and published together. Its descriptor is a
JSON file here: `id`, `title`, and `sections`, each a citation the site's
`/api/v1/citation` resolves.

`pilot.json` is the thirty demonstration sections the token and cost
measurement runs over.

`demo-hand.json` is the two sections attributed by hand, 16 U.S.C. 1241 and
20 U.S.C. 1681. Its `published` member names the manifest under
`provenance/store/`, which holds that set's files in the published layout
(ADR-0102, ADR-0103). `scripts/layer_fixture.py` writes the descriptor and the
store from the hand answers under `tests/fixtures/layers/`.

`t20-ch38.json` is 20 U.S.C. chapter 38, sections 1681 to 1689.

A set is built on the box with `bash deploy/layers-build.sh ID`, which copies
it to S3 and stages it (ADR-0105). `python -m provenance record --set ID
--write` then reads the staged set from the site and writes `published` into
the descriptor here.

A descriptor with a `published` member is live on the site after the deploy
that carries it. The sync reads `provenance/store/` first and the S3 prefix
second, so every other set's files are in S3.

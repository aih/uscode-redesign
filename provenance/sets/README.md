# Sets

A set is a list of sections built and published together. Its descriptor is a
JSON file here: `id`, `title`, and `sections`, each a citation the site's
`/api/v1/citation` resolves or an identifier that begins `/us/usc/`. A section
of an appendix title is listed by its identifier (ADR-0110).

`pilot.json` is the thirty demonstration sections the token and cost
measurement runs over.

`demo-hand.json` is the two sections attributed by hand, 16 U.S.C. 1241 and
20 U.S.C. 1681. Its `published` member names the manifest under
`provenance/store/`, which holds that set's files in the published layout
(ADR-0102, ADR-0103). `scripts/layer_fixture.py` writes the descriptor and the
store from the hand answers under `tests/fixtures/layers/`.

`t20-ch38.json` is 20 U.S.C. chapter 38, sections 1681 to 1689.
`demo-sections.json` is the other demonstration sections: 42 U.S.C. 2000d to
2000d–7 and 2000e–2, 15 U.S.C. 1 to 7, 47 U.S.C. 230, 52 U.S.C. 10301 and
29 U.S.C. 206. `t27.json` is Title 27, the 22 sections in force, of which 20
passed. The three were built in a session with `python -m provenance run
--set ID --session` (ADR-0106), and their files are under `provenance/store/`
too. `t27-s203-s207.json` is the two sections `t27` held, built the same way
under the third prompts (ADR-0108).

`t18a.json` is Title 18 Appendix, 26 sections: the Interstate Agreement on
Detainers Act (Pub. L. 91–538, sections 1 to 9) and the Classified Information
Procedures Act (Pub. L. 96–456, sections 1 to 16 and 9A). `t24.json` is
Title 24, the 59 sections in force. Both were built in a session under the
third prompts on 2026-12-06 (ADR-0110), and every section of both passed.

`t52.json` is Title 52, the 170 sections in force other than 10301, which
`demo-sections` holds. It was built the same way on 2026-12-06, and 168
passed. Its `findings` are for 52 U.S.C. 20301, 30111 and 30113, which went
back a second time: 30113 passed, and 20301 and 30111 are held.

`findings` in a descriptor maps a citation of the set to sentences that
someone who read that section wrote about its attribution. A run returns the
section once more with them and reviews what comes back (ADR-0106).

A set is built on the box with `bash deploy/layers-build.sh ID`, which copies
it to S3 and stages it (ADR-0105). `python -m provenance record --set ID
--write` then reads the staged set from the site and writes `published` into
the descriptor here. The script refuses a set whose descriptor has
`published`.

A descriptor with a `published` member is live on the site after the deploy
that carries it. The sync reads `provenance/store/` first and the S3 prefix
second, so every other set's files are in S3.

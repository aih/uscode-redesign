"""Source layers for the U.S. Code: which Act each passage of a section's
current text comes from (ADR-0101).

A layer is one JSON document per section version, keyed by the section's
`content_hash`. It tiles the section's text stream with spans, each naming a
source: the Act that enacted the words as they now read, an amending Act, or the
Code's editors. The Code's own source credit and notes are the authority for
every attribution.

The package is the pipeline that builds layers and nothing else. It reads a
section through the site's public API and a statute through the Statutes at
Large site's, parses with the parser layer (`ingest.parser`), and writes files.
It imports nothing from `api/`, `storage/` or `db/`, and the site imports
nothing from it: `tests/test_architecture.py` holds both.

    python -m provenance collect "20 U.S.C. 1681"   one section's packet, as the model reads it
    python -m provenance sizes --set pilot           the size of every request in a set
    python -m provenance run --set pilot             steps 1 to 4, with a report of tokens and cost
    python -m provenance publish --set pilot         the passed layers in the layout they are stored in

The two sites' answers are cached under `data/layers/cache`, stored model
answers under `data/layers/model`, a run's layers and `report.json` under
`data/layers/sets/{set}`, and a published set's objects and manifest under
`data/layers/publish` (`provenance/publish.py`, ADR-0102). `sizes` and `run` read the API key from
`LAYERS_ANTHROPIC_API_KEY` and need the `layers` dependency group
(`uv run --group layers python -m provenance …`).
"""

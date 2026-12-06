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

    python -m provenance collect "20 U.S.C. 1681"     one section's input packet
    python -m provenance requests --set pilot         the model requests, sized
"""

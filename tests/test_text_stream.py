"""The text stream and the apparatus (ADR-0101): what a layer's offsets count
into, and what the Code says about a section's text.

`frontend/tests/textstream.test.ts` holds the reader's `textStream` equal to
`docs/verification/text-stream.json`; the test at the bottom of this file holds
that artifact equal to what the parser layer computes now.
"""

import importlib.util
from functools import lru_cache
from pathlib import Path

import pytest

from ingest.parser import iter_sections, parser_for_fragment
from ingest.records import utf16_length
from ingest.uslm1 import Uslm1Parser
from ingest.uslm2 import Uslm2Parser

REPO_ROOT = Path(__file__).resolve().parent.parent
NS1 = 'xmlns="http://xml.house.gov/schemas/uslm/1.0"'
NS2 = 'xmlns="http://schemas.gpo.gov/xml/uslm"'


@lru_cache(maxsize=1)
def records(path):
    return {record.identifier: record for record in iter_sections(str(path))}


def stream_of(xml: str):
    return parser_for_fragment(xml).text_stream(xml)


def test_stream_is_the_text_nodes_with_nothing_normalized():
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s1"><num>§ 1.</num><heading> Name</heading>\n'
        f'<subsection identifier="/us/usc/t0/s1/a"><num>(a)</num><content>  Two  spaces\nkept.</content></subsection>'
        f"</section>"
    )
    stream = stream_of(xml)
    assert stream.text == "§ 1. Name\n(a)  Two  spaces\nkept."


def test_source_credit_and_notes_are_outside_the_stream():
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s1"><num>§ 1.</num><content>Body.</content>'
        f"<sourceCredit>(Pub. L. 1–1.)</sourceCredit> tail"
        f"<notes><note><heading>Amendments</heading><p>1999—Changed.</p></note></notes></section>"
    )
    assert stream_of(xml).text == "§ 1.Body. tail"


def test_a_footnote_stays_in_the_stream_and_is_reported_as_a_part():
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s1"><content>section section '
        f'<ref class="footnoteRef" idref="fn1">1</ref><note type="footnote" id="fn1"><num>1</num> So in original.</note>'
        f" 7801</content></section>"
    )
    stream = stream_of(xml)
    assert stream.text == "section section 11 So in original. 7801"
    kinds = {(p.kind, p.ref): stream.text[p.start : p.end] for p in stream.parts}
    assert kinds == {("footnote-ref", "fn1"): "1", ("footnote", "fn1"): "1 So in original."}


def test_uslm2_writes_the_footnote_as_its_own_element():
    xml = (
        f'<section {NS2} identifier="/us/usc/t0/s1"><content>Fort'
        f'<ref class="footnoteRef" idref="fn2">1</ref><footnote id="fn2"><num><sup>1</sup></num> So in original.</footnote>'
        f" Kaweah</content></section>"
    )
    stream = stream_of(xml)
    assert isinstance(parser_for_fragment(xml), Uslm2Parser)
    assert [(p.kind, stream.text[p.start : p.end]) for p in stream.parts] == [
        ("footnote-ref", "1"),
        ("footnote", "1 So in original."),
    ]


def test_blocks_are_the_identified_elements_in_document_order():
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s1"><num>§ 1.</num>'
        f'<subsection identifier="/us/usc/t0/s1/a"><num>(a)</num>'
        f'<paragraph identifier="/us/usc/t0/s1/a/1"><num>(1)</num><content>one</content></paragraph>'
        f"<continuation>after</continuation></subsection></section>"
    )
    stream = stream_of(xml)
    assert [(b.identifier, stream.text[b.start : b.end]) for b in stream.blocks] == [
        ("/us/usc/t0/s1", "§ 1.(a)(1)oneafter"),
        ("/us/usc/t0/s1/a", "(a)(1)oneafter"),
        ("/us/usc/t0/s1/a/1", "(1)one"),
    ]


def test_a_provisions_designator_and_heading_are_parts_and_quoted_ones_are_not():
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s1"><num>§ 1.</num><heading> Name</heading>'
        f'<subsection identifier="/us/usc/t0/s1/a"><num>(a)</num><heading> Rule</heading>'
        f"<content>Insert <quotedContent><subsection><num>(b)</num><heading>Quoted</heading></subsection></quotedContent></content>"
        f"</subsection></section>"
    )
    stream = stream_of(xml)
    assert [(p.kind, p.ref, stream.text[p.start : p.end]) for p in stream.parts] == [
        ("num", "/us/usc/t0/s1", "§ 1."),
        ("heading", "/us/usc/t0/s1", " Name"),
        ("num", "/us/usc/t0/s1/a", "(a)"),
        ("heading", "/us/usc/t0/s1/a", " Rule"),
    ]


def test_offsets_count_utf16_code_units():
    # U+1D7D8 is outside the Basic Multilingual Plane: two code units.
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s1"><num>\U0001d7d8</num>'
        f'<subsection identifier="/us/usc/t0/s1/a"><content>x</content></subsection></section>'
    )
    stream = stream_of(xml)
    assert utf16_length(stream.text) == 3
    assert (stream.blocks[1].start, stream.blocks[1].end) == (2, 3)


def test_every_block_of_the_fixture_title_lies_inside_its_section(slice_path):
    for record in records(slice_path).values():
        stream = stream_of(record.xml)
        total = utf16_length(stream.text)
        assert stream.blocks[0].identifier == record.identifier
        assert (stream.blocks[0].start, stream.blocks[0].end) == (0, total)
        for block in stream.blocks:
            assert 0 <= block.start <= block.end <= total


def test_the_stream_holds_the_reading_text(slice_path):
    """Whitespace aside, the stream is `plain_text()` plus what that leaves out
    (a footnote's body), so no word of the reading text is missing from it."""
    for record in records(slice_path).values():
        parser = parser_for_fragment(record.xml)
        stream = parser.text_stream(record.xml)
        if any(part.kind.startswith("footnote") for part in stream.parts):
            continue
        assert "".join(stream.text.split()) == "".join(parser.plain_text(record.xml).split())


def test_apparatus_reads_the_credit_and_its_references(slice_path):
    record = records(slice_path)["/us/usc/t16/s45f"]
    apparatus = parser_for_fragment(record.xml).apparatus(record.xml)
    assert apparatus.credit.startswith("(Pub. L. 95–625, title III, § 314")
    assert apparatus.credit_refs[0].href == "/us/pl/95/625/tIII/s314"
    assert apparatus.credit_refs[0].text == "Pub. L. 95–625, title III, § 314"


def test_apparatus_paragraphs_are_the_lines_of_notes_text(slice_path):
    for record in records(slice_path).values():
        parser = parser_for_fragment(record.xml)
        notes = parser.notes_text(record.xml)
        apparatus = parser.apparatus(record.xml)
        assert len(apparatus.notes) == len(notes)
        for note, text in zip(apparatus.notes, notes):
            assert (note.topic, note.role, note.heading) == (text.topic, text.role, text.heading)
            assert [p.text for p in note.paragraphs] == [
                line for line in text.text.split("\n") if line
            ]


def test_a_reference_is_reported_on_the_paragraph_it_sits_in():
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s1"><notes>'
        f'<note topic="amendments"><heading>Amendments</heading>'
        f'<p>1986—<ref href="/us/pl/99/514">Pub. L. 99–514</ref> substituted one.</p>'
        f'<p>1976—<ref href="/us/pl/94/482">Pub. L. 94–482</ref> added two.</p></note>'
        f"</notes></section>"
    )
    assert isinstance(parser_for_fragment(xml), Uslm1Parser)
    (note,) = parser_for_fragment(xml).apparatus(xml).notes
    assert [(p.text[:4], [r.href for r in p.refs]) for p in note.paragraphs] == [
        ("1986", ["/us/pl/99/514"]),
        ("1976", ["/us/pl/94/482"]),
    ]


def test_the_committed_artifact_is_what_the_parser_computes_now():
    spec = importlib.util.spec_from_file_location(
        "text_stream_script", REPO_ROOT / "scripts" / "text_stream.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for relative, _schema in module.FIXTURES:
        if not (REPO_ROOT / relative).exists():
            pytest.skip(f"{relative} is not in this checkout")
    committed = module.OUT.read_text(encoding="utf-8")
    assert committed == module.render(module.build()), (
        "docs/verification/text-stream.json is stale: run `uv run python scripts/text_stream.py`"
    )


@pytest.mark.slow
def test_the_whole_sample_digests_are_what_the_parser_computes_now():
    """All 11,512 sections of the four samples, one digest a file. The reader
    is held to the same file by `TEXT_STREAM_SAMPLES=1 npx vitest run
    tests/textstream.test.ts` in `frontend/`."""
    spec = importlib.util.spec_from_file_location(
        "text_stream_script", REPO_ROOT / "scripts" / "text_stream.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for relative, _schema in module.SAMPLES:
        if not (REPO_ROOT / relative).exists():
            pytest.skip(f"{relative} is not in this checkout")
    committed = module.SAMPLES_OUT.read_text(encoding="utf-8")
    assert committed == module.render(module.build_samples()), (
        "docs/verification/text-stream-samples.json is stale: "
        "run `uv run python scripts/text_stream.py --samples`"
    )

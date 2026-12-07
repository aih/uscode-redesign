"""A designator and a heading are stored without the footnotes set in them
(ADR-0113): what the parser reads, and `python -m ingest headings`, which reads
the stored rows again.

The source writes a footnote beside its first reference mark, inside whatever
element the mark is in. In a heading that is the heading itself, and its full
text is `Small Unmanned 11 So in original. … aircraft safety standards`.
"""

import io
from unittest.mock import MagicMock, patch

import pytest

from ingest.parser import iter_sections
from ingest.search_sync import update_section_labels, update_structure_labels
from ingest.uslm1 import Uslm1Parser
from ingest.uslm2 import Uslm2Parser

from .conftest import USLM1_USC16, USLM2_USC49, require

NS1 = 'xmlns="http://xml.house.gov/schemas/uslm/1.0"'
NS2 = 'xmlns="http://schemas.gpo.gov/xml/uslm"'

RUN_IN = (
    "Establishment of Jimmy Carter National Historic Site 11 So in original. "
    "Probably should be “Historical Park”. See Codification note below."
)
CLEAN = "Establishment of Jimmy Carter National Historic Site"


def test_uslm1_heading_leaves_out_the_mark_and_the_note():
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s1"><num value="1">§ 1.</num>'
        f'<heading> Establishment of the Site <ref class="footnoteRef" idref="fn1">1</ref>'
        f'<note type="footnote" id="fn1"><num>1</num> So in original. Probably should be “Park”.</note>'
        f"</heading><content>Body.</content></section>"
    )
    assert Uslm1Parser().labels(xml) == ("§ 1.", "Establishment of the Site")


def test_uslm2_heading_keeps_the_words_after_a_note_set_inside_it():
    xml = (
        f'<section {NS2} identifier="/us/usc/t0/s2"><num value="2">§ 2. </num>'
        f'<heading class="bold">Small Unmanned <ref class="footnoteRef" idref="fn2">1</ref>'
        f'<footnote id="fn2"><num><sup>1</sup></num> So in original. Probably should not be capitalized.</footnote>'
        f" aircraft safety standards</heading><content>Body.</content></section>"
    )
    assert Uslm2Parser().labels(xml) == ("§ 2.", "Small Unmanned aircraft safety standards")


def test_a_designator_leaves_out_a_note_too():
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s3"><num value="3">§ 3.'
        f'<ref class="footnoteRef" idref="fn3">1</ref>'
        f'<note type="footnote" id="fn3"><num>1</num> So in original.</note></num>'
        f"<heading> Name</heading></section>"
    )
    assert Uslm1Parser().labels(xml) == ("§ 3.", "Name")


def test_a_second_mark_for_a_note_written_elsewhere_is_left_out():
    """A note's later marks stand alone, with no body beside them."""
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s4"><num value="4">§ 4.</num>'
        f'<heading> Name <ref class="footnoteRef" idref="fn9">1</ref></heading></section>'
    )
    assert Uslm1Parser().labels(xml) == ("§ 4.", "Name")


def test_a_heading_with_no_footnote_reads_as_it_did():
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s5"><num value="5">§ 5.</num>'
        f'<heading> Repealed. <ref href="/us/pl/113/287/s7">Pub. L. 113–287, § 7</ref>,'
        f' <date date="2014-12-19">Dec. 19, 2014</date>, 128 Stat. 3272</heading></section>'
    )
    assert Uslm1Parser().labels(xml) == (
        "§ 5.",
        "Repealed. Pub. L. 113–287, § 7, Dec. 19, 2014, 128 Stat. 3272",
    )


def test_the_section_record_and_the_stored_fragment_agree(slice_path):
    """`labels()` is what the stored rows are read again with, so it has to be
    what a load writes."""
    parser = Uslm1Parser()
    records = list(iter_sections(str(slice_path)))
    assert records
    for record in records:
        assert parser.labels(record.xml) == (record.num, record.heading)


def test_a_chapter_heading_leaves_out_its_footnote():
    xml = (
        f'<uscDoc {NS1} identifier="/us/usc/t0"><main><title identifier="/us/usc/t0">'
        f"<num value=\"0\">Title 0—</num><heading>SPECIMENS</heading>"
        f'<chapter identifier="/us/usc/t0/ch1"><num value="1">CHAPTER 1—</num>'
        f'<heading>GENERAL PROVISIONS <ref class="footnoteRef" idref="fn1">1</ref>'
        f'<note type="footnote" id="fn1"><num>1</num> So in original. No chapter 2 has been enacted.</note>'
        f"</heading></chapter></title></main></uscDoc>"
    ).encode("utf-8")
    nodes = {
        node.identifier: node for node in Uslm1Parser().iter_structure(io.BytesIO(xml))
    }
    assert nodes["/us/usc/t0/ch1"].heading == "GENERAL PROVISIONS"
    assert nodes["/us/usc/t0/ch1"].num == "CHAPTER 1—"


@pytest.mark.slow
def test_the_samples_headings_hold_no_footnote():
    """The seven section headings of the samples that carry a footnote."""
    found = {}
    for path in (require(USLM1_USC16), require(USLM2_USC49)):
        for record in iter_sections(str(path)):
            found[record.identifier] = record.heading
            assert "So in original" not in (record.heading or ""), record.identifier
    assert found["/us/usc/t16/s410hhhh"] == CLEAN
    assert found["/us/usc/t16/s410hhhh–2"] == (
        "Administration of historic site and preservation district"
    )
    assert found["/us/usc/t16/s566b"].endswith("sections 564, 565, and 566")
    assert found["/us/usc/t49/s22406"] == "Authorization of appropriations."
    assert found["/us/usc/t49/s44805"] == "Small Unmanned aircraft safety standards"
    assert found["/us/usc/t49/s44933"] == "Federal Security Managers"


# ------------------------------------------------------- the search documents


@pytest.fixture
def bulk(monkeypatch):
    monkeypatch.delenv("DISABLE_SEARCH_SYNC", raising=False)
    with patch("ingest.search_sync.get_search_client", return_value=MagicMock()), \
         patch("ingest.search_sync.helpers") as helpers:
        yield helpers.bulk


def test_a_changed_heading_is_a_partial_update_of_its_document(bulk):
    update_section_labels(
        [{"identifier": "/us/usc/t16/s410hhhh", "first_release_id": 3, "num": "§ 410hhhh.", "heading": CLEAN}]
    )
    (action,) = bulk.call_args.args[1]
    assert action == {
        "_op_type": "update",
        "_index": "uscode_sections",
        "_id": "/us/usc/t16/s410hhhh@3",
        "doc": {"num": "§ 410hhhh.", "heading": CLEAN},
    }
    assert bulk.call_args.kwargs["raise_on_error"] is False


def test_a_changed_structure_heading_is_a_partial_update_too(bulk):
    update_structure_labels([{"identifier": "/us/usc/t16/ch1", "heading": "PARKS"}])
    (action,) = bulk.call_args.args[1]
    assert (action["_index"], action["_id"], action["doc"]) == (
        "uscode_structure",
        "/us/usc/t16/ch1",
        {"heading": "PARKS"},
    )


def test_no_change_writes_nothing_to_the_index(bulk):
    update_section_labels([])
    update_structure_labels([])
    bulk.assert_not_called()


# ------------------------------------------------------------ the stored rows


def _version_of(session, identifier):
    from sqlalchemy import select

    from db.models import Section, SectionVersion, Title

    return session.scalars(
        select(SectionVersion)
        .join(Section, Section.id == SectionVersion.section_id)
        .join(Title, Title.id == Section.title_id)
        .where(Section.identifier == identifier, Title.num == "16")
        .order_by(SectionVersion.id)
    ).first()


def test_the_api_serves_the_heading_without_its_footnote(client):
    section = client.get("/api/v1/us/usc/t16/s410hhhh").json()
    assert section["heading"] == CLEAN

    toc = client.get("/api/v1/us/usc/t16/ch1/schLIX–FFF").json()
    assert "So in original" not in str(toc)


def test_a_stored_heading_with_its_footnote_run_in_is_read_again(loaded_database):
    from db.base import SessionLocal
    from ingest import headings

    with SessionLocal() as session:
        version = _version_of(session, "/us/usc/t16/s410hhhh")
        version.heading = RUN_IN
        session.flush()

        candidates = [vid for window in headings.candidate_versions(session) for vid in window]
        assert version.id in candidates
        # The scan is of the XML, so a heading with no footnote is not parsed:
        # § 45f has none in its first lines.
        assert _version_of(session, "/us/usc/t16/s45f").id not in candidates

        stats = headings.HeadingStats()
        documents, sections = headings.fix_versions(session, candidates, stats)
        session.expire_all()

        assert _version_of(session, "/us/usc/t16/s410hhhh").heading == CLEAN
        assert stats.versions_changed == 1
        assert sections == {version.section_id}
        assert documents == [
            {
                "identifier": "/us/usc/t16/s410hhhh",
                "first_release_id": version.first_release_id,
                "num": "§ 410hhhh.",
                "heading": CLEAN,
            }
        ]
        assert [(c.field, c.before, c.after) for c in stats.changes] == [
            ("heading", RUN_IN, CLEAN)
        ]

        # A second pass finds nothing to write.
        again = headings.HeadingStats()
        assert headings.fix_versions(session, candidates, again) == ([], set())
        assert again.versions_changed == 0
        session.rollback()


def test_a_dry_run_reports_and_writes_nothing(loaded_database):
    from db.base import SessionLocal
    from ingest import headings

    with SessionLocal() as session:
        version = _version_of(session, "/us/usc/t16/s410hhhh")
        version.heading = RUN_IN
        session.flush()

        stats = headings.HeadingStats()
        headings.fix_versions(session, [version.id], stats, dry_run=True)
        session.expire_all()

        assert stats.versions_changed == 1
        assert _version_of(session, "/us/usc/t16/s410hhhh").heading == RUN_IN
        session.rollback()


def test_a_structure_heading_is_read_again_from_the_titles_file(loaded_database, slice_path):
    from sqlalchemy import select

    from db.base import SessionLocal
    from db.models import StructureNode
    from ingest import headings

    with SessionLocal() as session:
        load = next(l for l in headings.newest_file_loads(session) if l.title_num == "16")
        assert load.release_label == "119-102not101"
        node = session.scalars(
            select(StructureNode).where(
                StructureNode.title_id == load.title_id,
                StructureNode.identifier == "/us/usc/t16/ch1",
            )
        ).one()
        heading = node.heading
        node.heading = heading + " 11 So in original."
        session.flush()

        stats = headings.HeadingStats()
        documents = headings.fix_structure(session, load, slice_path, stats)

        assert node.heading == heading
        assert stats.nodes_changed == 1
        assert documents == [{"identifier": "/us/usc/t16/ch1", "heading": heading}]
        session.rollback()

"""A section set out in another section's text (ADR-0137): what the parser
reads, and `python -m ingest nested-sections`, which reads the stored rows
again.

25 U.S.C. 5329(c) prints a model agreement, and the source marks up the
agreement's "SECTION 1." as a `<section>` with the identifier `/us/usc/t25/s1`,
outside `<quotedContent>`. `tests/fixtures/usc25_slice.xml` holds that section
and 25 U.S.C. 1 verbatim.

The integration tests build their own scratch database, load the slice under
the rule the loader had before, and run the pass over it; they skip without a
Postgres (and fail under `USC_REQUIRE_INTEGRATION`, like the rest).
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import subprocess
import sys
import zipfile
from contextlib import contextmanager
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from ingest.base import StreamingSectionParser
from ingest.parser import parser_for
from ingest.records import GuidRef
from ingest.search_sync import delete_versions
from tests.conftest import FIXTURES, REPO_ROOT, SLICE, _unavailable, require

T25 = FIXTURES / "usc25_slice.xml"
MODEL = "/us/usc/t25/s5329"
SECTION_1 = "/us/usc/t25/s1"


def _records(path=T25):
    path = require(path)
    return list(parser_for(path).iter_sections(path))


# ------------------------------------------------------------------ the parser


def test_a_section_set_out_in_another_is_not_a_section_of_the_code():
    one, model = _records()
    assert (one.identifier, one.num, one.heading) == (
        SECTION_1, "§ 1.", "Commissioner of Indian Affairs",
    )
    assert (model.identifier, model.num, model.heading) == (
        MODEL, "§ 5329.", "Contract or grant specifications",
    )
    assert (one.seq, model.seq) == (0, 1)
    assert parser_for(T25).count_section_elements(T25) == 3


def test_the_section_keeps_its_own_text_and_the_section_it_sets_out():
    parser = parser_for(T25)
    one, model = _records()
    assert parser.emptied_section() not in model.xml
    assert '<num value="1">“SECTION 1.</num>' in model.xml
    assert parser.sections_set_out(model.xml) == (SECTION_1,)
    assert parser.sections_set_out(one.xml) == ()

    stream = parser.text_stream(model.xml)
    assert stream.text.startswith("§\u202f5329. Contract or grant specifications(a) Terms")
    assert "“SECTION 1. AGREEMENT BETWEEN THE SECRETARY" in stream.text
    assert len(stream.text) == 21147
    assert model.source_credit.startswith("(Pub. L. 93–638, title I, § 108, as added")


def test_a_guid_inside_the_section_set_out_is_recorded_under_what_holds_it():
    _one, model = _records()
    by_guid = {ref.guid: ref.identifier for ref in model.guid_refs}
    assert {i for i in by_guid.values() if not i.startswith(MODEL)} == set()
    assert f"{MODEL}/c" in by_guid.values()
    set_out = re.search(r'<section [^>]*id="([^"]+)" identifier="/us/usc/t25/s1"', model.xml)
    paragraph = re.search(r'id="([^"]+)" identifier="/us/usc/t25/s1/a/1"', model.xml)
    assert by_guid[set_out.group(1)] == MODEL
    assert by_guid[paragraph.group(1)] == MODEL


def test_no_section_of_the_title_16_slice_sets_one_out(slice_path):
    parser = parser_for(slice_path)
    records = _records(slice_path)
    assert len(records) == 158
    assert [r.identifier for r in records if parser.sections_set_out(r.xml)] == []


USLM2 = """<uscDoc xmlns="http://schemas.gpo.gov/xml/uslm" identifier="/us/usc/t99">
<meta><docNumber>99</docNumber></meta><main><title identifier="/us/usc/t99">
<section identifier="/us/usc/t99/s5" id="a"><num value="5">§ 5.</num><heading>Form</heading>
<subsection identifier="/us/usc/t99/s5/a" id="b"><num value="a">(a)</num><content>The form reads:</content></subsection>
<section identifier="/us/usc/t99/s1" id="c"><num value="1">“SECTION 1.</num><content id="d">Text.</content></section>
<sourceCredit>(Pub. L. 1–1.)</sourceCredit>
<notes><note><quotedContent><section><num>Sec. 2.</num><content>Quoted.</content></section></quotedContent></note></notes>
</section>
</title></main></uscDoc>"""


def test_the_rule_is_the_same_in_uslm_2():
    source = io.BytesIO(USLM2.encode("utf-8"))
    parser = parser_for(source)
    (record,) = parser.iter_sections(source)
    assert (record.identifier, record.num, record.heading) == ("/us/usc/t99/s5", "§ 5.", "Form")
    assert "“SECTION 1." in record.xml and "(a)</num>" in record.xml
    assert parser.sections_set_out(record.xml) == ("/us/usc/t99/s1",)
    assert parser.count_section_elements(source) == 3
    assert {ref.guid: ref.identifier for ref in record.guid_refs} == {
        "a": "/us/usc/t99/s5",
        "b": "/us/usc/t99/s5/a",
        "c": "/us/usc/t99/s5",
        "d": "/us/usc/t99/s5",
    }


# ------------------------------------------------------- the search documents


def test_a_deleted_version_takes_its_document_out_of_the_index(monkeypatch):
    monkeypatch.delenv("DISABLE_SEARCH_SYNC", raising=False)
    with patch("ingest.search_sync.get_search_client", return_value=MagicMock()), \
         patch("ingest.search_sync.helpers") as helpers:
        delete_versions([(SECTION_1, 7)])
        (action,) = helpers.bulk.call_args.args[1]
        assert action == {
            "_op_type": "delete",
            "_index": "uscode_sections",
            "_id": "/us/usc/t25/s1@7",
        }
        helpers.bulk.reset_mock()
        delete_versions([])
        helpers.bulk.assert_not_called()


# ------------------------------------------------------------ the stored rows


SCRATCH_DB = f"uscode_nested_sections_{os.getpid()}"

EARLIER, MIDDLE, NEWEST = "119-95", "119-99", "119-102not101"
WORDS = "(with modifications where indicated"
EARLIER_WORDS = "(with changes where indicated"


def _before_adr_0137_is_real_section(self, element, quoted_tag, section_tag):
    if not element.get("identifier"):
        return False
    return not any(a.tag == quoted_tag for a in element.iterancestors())


def _before_adr_0137_collect_guids(self, element, section_identifier):
    refs = []
    stack = [(element, section_identifier)]
    while stack:
        current, inherited = stack.pop()
        identifier = current.get("identifier") or inherited
        guid = current.get("id")
        if guid:
            refs.append(GuidRef(guid=guid, identifier=identifier))
        stack.extend((child, identifier) for child in reversed(current))
    return tuple(refs)


@contextmanager
def _the_rule_before():
    """The loader as it read a section inside another before ADR-0137."""
    with patch.object(StreamingSectionParser, "_is_real_section", _before_adr_0137_is_real_section), \
         patch.object(StreamingSectionParser, "_collect_guids", _before_adr_0137_collect_guids):
        yield


def _alembic(url: str, *args: str) -> None:
    env = dict(os.environ, DATABASE_URL=url)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def _zip(releases, label: str, xml: bytes) -> None:
    directory = releases / label
    directory.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(directory / f"xml_usc25@{label}.zip", "w") as archive:
        archive.writestr("usc25.xml", xml)


@pytest.fixture(scope="module")
def cut(tmp_path_factory):
    """A scratch database holding the slice at three release points as the
    loader stored it before ADR-0137, and a releases directory with the files
    of the first two. The earliest file differs in one word of 5329(a)(1)."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    from db.config import settings
    from db.models import ReleasePoint
    from ingest.load import load_release
    from ingest.release_label import parse_label

    source = require(T25).read_bytes()
    assert source.count(WORDS.encode()) == 1
    earlier = source.replace(WORDS.encode(), EARLIER_WORDS.encode())
    releases = tmp_path_factory.mktemp("releases")
    files = tmp_path_factory.mktemp("files")
    (files / "earlier.xml").write_bytes(earlier)
    _zip(releases, EARLIER, earlier)
    _zip(releases, MIDDLE, source)

    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{SCRATCH_DB}"'))
            conn.execute(text(f'CREATE DATABASE "{SCRATCH_DB}"'))
    except Exception as exc:  # pragma: no cover - environment-dependent
        _unavailable(f"cannot create a scratch database: {exc}")
    finally:
        admin.dispose()

    url = settings.database_url.rsplit("/", 1)[0] + f"/{SCRATCH_DB}"
    engine = create_engine(url)
    try:
        _alembic(url, "upgrade", "head")
        factory = sessionmaker(bind=engine)
        with factory() as session:
            for seq, (label, day) in enumerate(
                ((EARLIER, date(2026, 5, 20)), (MIDDLE, date(2026, 6, 12)), (NEWEST, date(2026, 7, 12))),
                start=1,
            ):
                parsed = parse_label(label)
                session.add(ReleasePoint(
                    congress=parsed.congress, law_num=parsed.law_num,
                    excluded_laws=list(parsed.excluded_laws), update_num=parsed.update_num,
                    label=label, currency_date=day, seq=seq,
                ))
            session.commit()
            with _the_rule_before():
                load_release(files / "earlier.xml", EARLIER, session)
                load_release(T25, MIDDLE, session)
                load_release(T25, NEWEST, session)
        yield factory, releases, source
    finally:
        engine.dispose()
        admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{SCRATCH_DB}" WITH (FORCE)'))
        admin.dispose()


def _mapped(session, label: str) -> set[tuple[str, str, int, str | None]]:
    """What a release point maps: (identifier, content hash, place, parent)."""
    from sqlalchemy import select

    from db.models import ReleasePoint, Section, SectionReleaseMap, SectionVersion

    return {
        (identifier, bytes(content_hash).hex(), seq, parent)
        for identifier, content_hash, seq, parent in session.execute(
            select(
                Section.identifier,
                SectionVersion.content_hash,
                SectionReleaseMap.seq_in_title,
                SectionReleaseMap.parent_identifier,
            )
            .select_from(SectionReleaseMap)
            .join(SectionVersion, SectionVersion.id == SectionReleaseMap.section_version_id)
            .join(Section, Section.id == SectionVersion.section_id)
            .join(ReleasePoint, ReleasePoint.id == SectionReleaseMap.release_id)
            .where(ReleasePoint.label == label)
        )
    }


def _as_the_file_reads(xml: bytes) -> set[tuple[str, str, int, str | None]]:
    source = io.BytesIO(xml)
    return {
        (
            record.identifier,
            hashlib.sha256(record.content_key.encode("utf-8")).hexdigest(),
            record.seq,
            record.ancestors[-1][1] if record.ancestors else None,
        )
        for record in parser_for(source).iter_sections(source)
    }


def _versions(session, identifier: str):
    from sqlalchemy import select

    from db.models import Section, SectionVersion

    return list(
        session.scalars(
            select(SectionVersion)
            .join(Section, Section.id == SectionVersion.section_id)
            .where(Section.identifier == identifier)
            .order_by(SectionVersion.id)
        )
    )


def _sections_loaded(session) -> dict[str, int]:
    from sqlalchemy import select

    from db.models import ReleasePoint, TitleVersion

    return dict(
        session.execute(
            select(ReleasePoint.label, TitleVersion.sections_loaded).join(
                ReleasePoint, ReleasePoint.id == TitleVersion.release_id
            )
        ).all()
    )


def test_the_rule_before_stored_the_section_cut_and_its_agreement_as_section_1(cut):
    from ingest import nested_sections

    factory, releases, _source = cut
    with factory() as session:
        (model,) = _versions(session, MODEL)
        assert (model.num, model.heading) == (None, None)
        assert "<section/>" in model.xml and "Each self-determination contract" not in model.xml
        one, agreement = _versions(session, SECTION_1)
        assert (one.num, agreement.num) == ("§ 1.", "“SECTION 1.")
        assert _sections_loaded(session) == {EARLIER: 3, MIDDLE: 3, NEWEST: 3}
        # The word that differs between the first two files is in the text the
        # loader dropped, so one cut version stood for both.
        assert len(_mapped(session, EARLIER)) == len(_mapped(session, MIDDLE)) == 3

        found = nested_sections.cut_versions(session)
        assert [sorted(v) for sections in found.values() for v in sections.values()] == [[model.id]]
        # A scan of named titles reads those titles alone and finds the same.
        assert nested_sections.plan(session, ["25"]) == found
        assert nested_sections.plan(session, ["16"]) == {}

        before = {label: _mapped(session, label) for label in (EARLIER, MIDDLE, NEWEST)}
        stats = nested_sections.run(session, dry_run=True, releases_dir=releases)
        assert (stats.cut_versions, stats.cut_sections, stats.titles) == (1, 1, ["25"])
        assert stats.releases_read == 0
        assert before == {label: _mapped(session, label) for label in (EARLIER, MIDDLE, NEWEST)}


def test_the_pass_writes_each_release_point_as_its_file_reads(cut):
    from sqlalchemy import select

    from db.models import GuidMap
    from ingest import nested_sections

    factory, releases, source = cut
    earlier = source.replace(WORDS.encode(), EARLIER_WORDS.encode())
    with factory() as session:
        stats = nested_sections.run(session, titles=["25"], releases_dir=releases)
        assert stats.versions_scanned == 3
        assert stats.left == [f"25@{NEWEST} (no file on disk)"]
        assert (stats.releases_read, stats.versions_written, stats.versions_deleted) == (2, 2, 0)

    with factory() as session:
        assert _mapped(session, EARLIER) == _as_the_file_reads(earlier)
        assert _mapped(session, MIDDLE) == _as_the_file_reads(source)
        assert len(_mapped(session, NEWEST)) == 3  # left as stored
        assert _sections_loaded(session) == {EARLIER: 2, MIDDLE: 2, NEWEST: 3}

        cut_version, first, second = _versions(session, MODEL)
        assert "<section/>" in cut_version.xml
        for version in (first, second):
            assert (version.num, version.heading) == (
                "§ 5329.", "Contract or grant specifications",
            )
            assert "“SECTION 1." in version.xml
        assert EARLIER_WORDS in first.xml and WORDS in second.xml

        set_out = re.search(r'<section [^>]*id="([^"]+)" identifier="/us/usc/t25/s1"', second.xml)
        assert session.scalar(
            select(GuidMap.identifier).where(GuidMap.guid == set_out.group(1))
        ) == MODEL


def test_a_release_point_left_is_read_once_its_file_is_there(cut):
    from sqlalchemy import func, select

    from db.models import Section, SectionVersionChange
    from ingest import nested_sections

    factory, releases, source = cut
    _zip(releases, NEWEST, source)

    # A run that is stopped after its last release point and before its last
    # commit: the release point is as its file reads, and the cut version and
    # the agreement stored as section 1 are still there for the next run.
    with factory() as session, \
         patch("ingest.search_sync.sync_sections", side_effect=KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            nested_sections.run(session, releases_dir=releases)
    with factory() as session:
        assert _mapped(session, NEWEST) == _as_the_file_reads(source)
        assert len(nested_sections.cut_versions(session)) == 1
        assert len(_versions(session, MODEL)) == 3
        assert [v.num for v in _versions(session, SECTION_1)] == ["§ 1.", "“SECTION 1."]

    with factory() as session, \
         patch("ingest.search_sync.sync_sections") as sync, \
         patch("ingest.search_sync.delete_versions") as removed:
        stats = nested_sections.run(session, releases_dir=releases)
        assert stats.left == []
        assert (stats.releases_read, stats.versions_written, stats.versions_deleted) == (0, 0, 2)
        documents = sync.call_args.args[0]
        # Each deleted version's document is one a kept version writes again.
        assert list(removed.call_args.args[0]) == []

    assert [(d["identifier"], d["num"], d["is_current"]) for d in documents] == [
        (MODEL, "§ 5329.", False),
        (SECTION_1, "§ 1.", True),
        (MODEL, "§ 5329.", True),
    ]
    with factory() as session:
        assert nested_sections.cut_versions(session) == {}
        assert _mapped(session, NEWEST) == _as_the_file_reads(source)
        assert _sections_loaded(session) == {EARLIER: 2, MIDDLE: 2, NEWEST: 2}
        assert [v.num for v in _versions(session, SECTION_1)] == ["§ 1."]
        assert len(_versions(session, MODEL)) == 2
        assert session.scalar(select(func.count()).select_from(Section)) == 2

        (model_id,) = {v.section_id for v in _versions(session, MODEL)}
        kinds = session.execute(
            select(SectionVersionChange.change_kind, SectionVersionChange.text_changed)
            .where(SectionVersionChange.section_id == model_id)
            .order_by(SectionVersionChange.id)
        ).all()
        assert [tuple(row) for row in kinds] == [("initial", False), ("text", True)]


def test_a_second_run_writes_nothing(cut):
    from ingest import nested_sections

    factory, releases, _source = cut
    with factory() as session:
        before = {label: _mapped(session, label) for label in (EARLIER, MIDDLE, NEWEST)}
        stats = nested_sections.run(session, releases_dir=releases)
        assert (stats.cut_versions, stats.releases_read, stats.versions_written) == (0, 0, 0)
        assert (stats.versions_deleted, stats.placements_written, stats.left) == (0, 0, [])
        assert before == {label: _mapped(session, label) for label in (EARLIER, MIDDLE, NEWEST)}


def test_the_title_16_slice_has_nothing_to_read_again(loaded_database):
    """The shared fixture corpus: no stored version holds an emptied section."""
    from db.base import SessionLocal
    from ingest import nested_sections

    assert SLICE.exists()
    with SessionLocal() as session:
        assert nested_sections.cut_versions(session) == {}

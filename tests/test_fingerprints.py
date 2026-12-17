"""`usc-text-v1` fingerprints of section text (ADR-0127).

The unit tests read the committed slice through the parser. The integration
tests need the loaded Title 16 (`make dev-data` or `make ci-data`), where
`/us/usc/t16/s2201` and `/us/usc/t16/s2206` are the only sections whose text
differs between 119-99 and 119-102not101.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest
from verify_law_doc import canonical_xml, fingerprint_xml

from ingest import iter_sections
from ingest.records import text_fingerprint_of

REPO_ROOT = Path(__file__).resolve().parent.parent
SLICE = Path(__file__).parent / "fixtures" / "usc16_slice.xml"
API = "/api/v1"
SECTION = "/us/usc/t16/s45f"
AMENDED = "/us/usc/t16/s2201"
CURRENT = "119-102not101"
PRIOR = "119-99"
FINGERPRINT = re.compile(r"^sha256:[0-9a-f]{64}$")


@pytest.fixture(scope="module")
def records():
    with SLICE.open("rb") as handle:
        return list(iter_sections(handle))


def test_every_record_carries_the_fingerprint_of_its_own_xml(records):
    assert records
    for record in records:
        assert record.text_fingerprint == bytes.fromhex(
            fingerprint_xml(record.xml).removeprefix("sha256:")
        ), record.identifier


def test_the_fingerprint_ignores_guids(records):
    record = next(one for one in records if one.identifier == SECTION)
    xml = record.xml if isinstance(record.xml, str) else record.xml.decode()
    regenerated = re.sub(r'\bid="[^"]*"', 'id="idsomethingelse"', xml)
    assert regenerated != xml
    assert text_fingerprint_of(regenerated) == record.text_fingerprint


def test_the_canonical_text_leaves_out_the_source_credit_and_notes(records):
    record = next(one for one in records if one.identifier == SECTION)
    assert record.source_credit
    text = canonical_xml(record.xml)
    assert text.startswith("§ 45f. ")
    assert "Pub. L." not in text
    assert "Editorial Notes" not in text


def test_distinct_texts_have_distinct_fingerprints(records):
    texts: dict[bytes, str] = {}
    for record in records:
        canonical = canonical_xml(record.xml)
        assert texts.setdefault(record.text_fingerprint, canonical) == canonical


def _script():
    spec = importlib.util.spec_from_file_location(
        "fingerprints_script", REPO_ROOT / "scripts" / "fingerprints.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_fixture_artifact_is_what_the_parser_computes_now():
    """`frontend/tests/verify.test.ts` holds the JavaScript implementation
    equal to this file."""
    module = _script()
    for relative, _schema in module.FIXTURES:
        if not (REPO_ROOT / relative).exists():
            pytest.skip(f"{relative} is not in this checkout")
    assert module.OUT.read_text(encoding="utf-8") == module.render(module.build()), (
        "docs/verification/fingerprints.json is stale: run `uv run python scripts/fingerprints.py`"
    )


@pytest.mark.slow
def test_the_sample_artifact_is_what_the_parser_computes_now():
    module = _script()
    for relative, _schema in module.SAMPLES:
        if not (REPO_ROOT / relative).exists():
            pytest.skip(f"{relative} is not in this checkout")
    assert module.SAMPLES_OUT.read_text(encoding="utf-8") == module.render(
        module.build_samples()
    ), (
        "docs/verification/fingerprints-samples.json is stale: "
        "run `uv run python scripts/fingerprints.py --samples`"
    )


# ------------------------------------------------------------------ the API


@pytest.mark.integration
def test_a_section_answer_carries_its_fingerprint(client):
    body = client.get(f"{API}{SECTION}?release={CURRENT}").json()
    assert FINGERPRINT.match(body["text_fingerprint"])
    assert body["text_fingerprint"] == fingerprint_xml(body["xml"])
    assert body["fingerprint_profile"] == "usc-text-v1"


@pytest.mark.integration
def test_an_unchanged_text_has_one_fingerprint_at_both_release_points(client):
    prior = client.get(f"{API}{SECTION}?release={PRIOR}").json()
    current = client.get(f"{API}{SECTION}?release={CURRENT}").json()
    assert prior["text_fingerprint"] == current["text_fingerprint"]


@pytest.mark.integration
def test_an_amended_text_has_a_new_fingerprint(client):
    prior = client.get(f"{API}{AMENDED}?release={PRIOR}").json()
    current = client.get(f"{API}{AMENDED}?release={CURRENT}").json()
    assert prior["text_fingerprint"] != current["text_fingerprint"]


@pytest.mark.integration
def test_the_lookup_names_the_section_and_its_release_points(client):
    fingerprint = client.get(f"{API}{SECTION}?release={CURRENT}").json()["text_fingerprint"]
    response = client.get(f"{API}/fingerprints/{fingerprint}")
    assert response.status_code == 200
    body = response.json()
    assert body["fingerprint"] == fingerprint
    assert body["profile"] == "usc-text-v1"
    assert body["truncated"] is False
    [match] = [one for one in body["matches"] if one["identifier"] == SECTION]
    assert match["first_release"]["label"] == PRIOR
    assert match["last_release"]["label"] == CURRENT
    assert match["release_count"] == 2
    assert match["url"] == f"{API}{SECTION}?release={CURRENT}"


@pytest.mark.integration
def test_each_text_of_an_amended_section_is_found_at_its_own_release_point(client):
    for label in (PRIOR, CURRENT):
        fingerprint = client.get(f"{API}{AMENDED}?release={label}").json()["text_fingerprint"]
        body = client.get(f"{API}/fingerprints/{fingerprint}").json()
        [match] = [one for one in body["matches"] if one["identifier"] == AMENDED]
        assert match["first_release"]["label"] == label
        assert match["last_release"]["label"] == label


@pytest.mark.integration
def test_the_lookup_takes_bare_and_upper_case_hex(client):
    fingerprint = client.get(f"{API}{SECTION}?release={CURRENT}").json()["text_fingerprint"]
    bare = fingerprint.removeprefix("sha256:").upper()
    body = client.get(f"{API}/fingerprints/{bare}").json()
    assert body["fingerprint"] == fingerprint
    assert any(one["identifier"] == SECTION for one in body["matches"])


@pytest.mark.integration
def test_an_unknown_fingerprint_has_no_matches(client):
    response = client.get(f"{API}/fingerprints/sha256:{'0' * 64}")
    assert response.status_code == 200
    assert response.json()["matches"] == []


@pytest.mark.integration
@pytest.mark.parametrize("bad", ["sha256:abc", "md5:" + "0" * 32, "z" * 64])
def test_a_malformed_fingerprint_is_422(client, bad):
    assert client.get(f"{API}/fingerprints/{bad}").status_code == 422


# ------------------------------------------------------------------ the backfill


@pytest.mark.integration
def test_the_backfill_fills_a_version_that_has_no_fingerprint(loaded_database):
    from sqlalchemy import select, update

    from db.base import SessionLocal
    from db.models import Section, SectionVersion
    from ingest import fingerprints

    with SessionLocal() as session:
        version_id, stored = session.execute(
            select(SectionVersion.id, SectionVersion.text_fingerprint)
            .join(Section, Section.id == SectionVersion.section_id)
            .where(Section.identifier == SECTION)
            .limit(1)
        ).one()
        assert stored is not None
        session.execute(
            update(SectionVersion)
            .where(SectionVersion.id == version_id)
            .values(text_fingerprint=None)
        )
        session.commit()
        try:
            stats = fingerprints.run(session, title="16")
            refilled = session.get(SectionVersion, version_id, populate_existing=True)
            assert refilled.text_fingerprint == stored
        finally:
            session.execute(
                update(SectionVersion)
                .where(SectionVersion.id == version_id)
                .values(text_fingerprint=stored)
            )
            session.commit()
    assert stats.computed == 1
    assert stats.with_fingerprint == stats.versions

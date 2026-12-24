"""Which sections have a layer for the text they have now (ADR-0140).

Three parts. `storage.layers` names the members of the live sets by the
identifier their manifests give. `api/layers.py` compares a title's sections
in force with those members. The first two parts run without a database: the
routes are given a repository that holds four sections. The last part reads
the loaded corpus.
"""

from __future__ import annotations

import copy
import datetime
import json
from pathlib import Path

import fakeredis
import pytest

from provenance import publish
from storage import ReleaseRef, SectionText, TitleInfo, TitleSections, get_repository
from storage import layers as store
from storage.cache import set_cache_for_tests
from storage.layers import DirectoryLayers, LayerMember, NoLayers

REPO_ROOT = Path(__file__).resolve().parent.parent
GOLDEN = REPO_ROOT / "tests" / "fixtures" / "layers" / "t20-s1681.layer.json"

NOW, BEFORE, OTHER = "aa" * 32, "bb" * 32, "cc" * 32


@pytest.fixture(scope="module")
def golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def layer_for(golden: dict, identifier: str, content_hash: str, release: str) -> dict:
    """The golden layer filed under another section, text and release point:
    the store reads a manifest's members and never a layer's content."""
    copied = copy.deepcopy(golden)
    for block in copied["blocks"]:
        block["id"] = block["id"].replace(golden["identifier"], identifier, 1)
    copied.update(identifier=identifier, content_hash=content_hash, release=release)
    return copied


def make_live(root: Path, *records: tuple[str, dict]) -> None:
    listed = [{"id": set_id, "sha256": record["sha256"]} for set_id, record in records]
    (root / "live.json").write_text(json.dumps({"sets": listed}), encoding="utf-8")


@pytest.fixture(autouse=True)
def look_every_time(monkeypatch):
    monkeypatch.setattr(store, "RECHECK_SECONDS", 0.0)


# ---------------------------------------------------------------- the store


def test_the_live_members_are_named_by_identifier(tmp_path, golden):
    first = publish.write_set(
        tmp_path, "t9", "Title 9", [layer_for(golden, "/us/usc/t9/s1", BEFORE, "119-121")]
    )
    second = publish.write_set(
        tmp_path,
        "t9-2",
        "Title 9 again",
        [
            layer_for(golden, "/us/usc/t9/s1", NOW, "119-154"),
            layer_for(golden, "/us/usc/t9/s2", OTHER, "119-154"),
        ],
    )
    publish.write_set(tmp_path, "staged", "Not live", [layer_for(golden, "/us/usc/t9/s3", "dd" * 32, "119-154")])
    make_live(tmp_path, ("t9", first), ("t9-2", second))

    members = DirectoryLayers(tmp_path).members("sources")

    assert set(members) == {"/us/usc/t9/s1", "/us/usc/t9/s2"}
    assert [(member.set_id, member.content_hash, member.release) for member in members["/us/usc/t9/s1"]] == [
        ("t9", BEFORE, "119-121"),
        ("t9-2", NOW, "119-154"),
    ]
    held = members["/us/usc/t9/s2"][0]
    assert isinstance(held, LayerMember)
    assert held.version == DirectoryLayers(tmp_path).available(OTHER)[0].version
    assert DirectoryLayers(tmp_path).members("definitions") == {}


def test_the_state_changes_when_the_live_sets_do(tmp_path, golden):
    first = publish.write_set(tmp_path, "t9", "Title 9", [layer_for(golden, "/us/usc/t9/s1", NOW, "119-154")])
    make_live(tmp_path, ("t9", first))
    layers = DirectoryLayers(tmp_path)
    one = layers.state()
    assert layers.state() == one

    second = publish.write_set(tmp_path, "t9-2", "More", [layer_for(golden, "/us/usc/t9/s2", OTHER, "119-154")])
    make_live(tmp_path, ("t9", first), ("t9-2", second))
    two = layers.state()
    assert two != one

    # The same id published again with other members is another state.
    again = publish.write_set(tmp_path, "t9-2", "More", [layer_for(golden, "/us/usc/t9/s2", BEFORE, "119-121")])
    make_live(tmp_path, ("t9", first), ("t9-2", again))
    assert layers.state() not in (one, two)

    make_live(tmp_path, ("t9", first))
    assert layers.state() == one


def test_a_site_with_no_layers_names_no_member():
    assert NoLayers().members("sources") == {}
    assert NoLayers().state() == "none"
    assert DirectoryLayers("/nonexistent").members("sources") == {}


# ------------------------------------------------- the routes, no database

RELEASE = ReleaseRef(
    label="119-154",
    currency_date=datetime.date(2026, 12, 1),
    seq=400,
    congress=119,
    law_num=154,
)


def section(num: str, content_hash: str, status: str | None = None, first: str | None = "113-21") -> SectionText:
    return SectionText(
        identifier=f"/us/usc/t9/s{num}",
        num=f"§ {num}.",
        heading=f"Section {num}",
        status=status,
        content_hash=content_hash,
        first_release=first,
    )


class FakeRepository:
    """A corpus of two titles: Title 9 with four sections, one repealed, and
    Title 9a, whose one section is repealed."""

    def __init__(self):
        self.generation = 7
        self.asked: list[str] = []
        self.titles = {
            "9": TitleSections(
                num="9",
                name="ARBITRATION",
                is_positive_law=True,
                release=RELEASE,
                sections=(
                    section("1", NOW),
                    section("2", OTHER),
                    section("3", "ee" * 32, status="repealed"),
                    section("4", "ff" * 32, first="119-154"),
                ),
            ),
            "9a": TitleSections(
                num="9a",
                name="AN APPENDIX",
                is_positive_law=False,
                release=RELEASE,
                sections=(section("1", "dd" * 32, status="repealed"),),
            ),
        }

    def corpus_generation(self) -> int:
        return self.generation

    def list_titles(self):
        return [TitleInfo(num=held.num, name=held.name, is_positive_law=held.is_positive_law) for held in self.titles.values()]

    def title_sections(self, title_num: str):
        self.asked.append(title_num)
        return self.titles.get(title_num)


@pytest.fixture()
def site(tmp_path, golden):
    """The app over the fake corpus and a directory in which section 1 has a
    layer for its text, section 2 has one for an earlier text, section 3 has
    one for its repealed text, and section 4 has none."""
    from fastapi.testclient import TestClient

    from main import app

    record = publish.write_set(
        tmp_path,
        "t9",
        "Title 9",
        [
            layer_for(golden, "/us/usc/t9/s1", NOW, "119-154"),
            layer_for(golden, "/us/usc/t9/s2", BEFORE, "119-121"),
            layer_for(golden, "/us/usc/t9/s3", "ee" * 32, "119-154"),
        ],
    )
    make_live(tmp_path, ("t9", record))
    fake = FakeRepository()
    store.set_layers_for_tests(DirectoryLayers(tmp_path))
    app.dependency_overrides[get_repository] = lambda: fake
    try:
        with TestClient(app) as client:
            client.repository = fake
            client.root = tmp_path
            yield client
    finally:
        app.dependency_overrides.pop(get_repository, None)
        store.set_layers_for_tests(None)
        set_cache_for_tests(None)


def test_each_title_is_counted_by_the_state_of_its_sections_in_force(site):
    response = site.get("/api/v1/layers/sources/coverage")

    assert response.status_code == 200
    assert response.json() == {
        "layer": "sources",
        "sections": 3,
        "current": 1,
        "lapsed": 1,
        "none": 1,
        "titles": [
            {
                "title": "9",
                "name": "ARBITRATION",
                "is_positive_law": True,
                "release": "119-154",
                "sections": 3,
                "current": 1,
                "lapsed": 1,
                "none": 1,
                "href": "/api/v1/layers/sources/coverage/9",
            }
        ],
    }
    assert response.headers["x-corpus-generation"] == "7"
    assert response.headers["cache-control"] == "public, max-age=300"


def test_a_titles_sections_in_force_are_listed_with_their_states(site):
    response = site.get("/api/v1/layers/sources/coverage/9")

    assert response.status_code == 200
    body = response.json()
    assert {key: body[key] for key in ("layer", "title", "name", "is_positive_law")} == {
        "layer": "sources",
        "title": "9",
        "name": "ARBITRATION",
        "is_positive_law": True,
    }
    assert body["release"]["label"] == "119-154"
    assert (body["sections"], body["current"], body["lapsed"], body["none"]) == (3, 1, 1, 1)
    assert (body["state"], body["total"], body["limit"], body["offset"]) == (None, 3, 200, 0)
    one, two, four = body["rows"]

    version = DirectoryLayers(site.root).available(NOW)[0].version
    assert one == {
        "identifier": "/us/usc/t9/s1",
        "num": "§ 1.",
        "heading": "Section 1",
        "content_hash": NOW,
        "first_release": "113-21",
        "state": "current",
        "layer": {
            "name": "sources",
            "version": version,
            "href": f"/api/v1/layers/sources/version/{NOW}?v={version}",
        },
        "set": "t9",
        "earlier": [],
    }
    # The layer a current row names is the one the layer route serves.
    assert site.get(one["layer"]["href"]).status_code == 200

    assert (two["identifier"], two["state"], two["layer"], two["set"]) == ("/us/usc/t9/s2", "lapsed", None, None)
    (earlier,) = two["earlier"]
    assert (earlier["set"], earlier["release"], earlier["content_hash"]) == ("t9", "119-121", BEFORE)
    assert site.get(earlier["href"]).status_code == 200

    assert (four["identifier"], four["state"], four["earlier"]) == ("/us/usc/t9/s4", "none", [])
    assert four["first_release"] == "119-154"


@pytest.mark.parametrize(
    ("state", "found"),
    [
        ("current", ["/us/usc/t9/s1"]),
        ("lapsed", ["/us/usc/t9/s2"]),
        ("none", ["/us/usc/t9/s4"]),
        ("without", ["/us/usc/t9/s2", "/us/usc/t9/s4"]),
    ],
)
def test_the_rows_are_filtered_by_state_and_the_counts_are_the_titles(site, state, found):
    body = site.get(f"/api/v1/layers/sources/coverage/9?state={state}").json()

    assert [row["identifier"] for row in body["rows"]] == found
    assert (body["state"], body["total"]) == (state, len(found))
    assert (body["sections"], body["current"], body["lapsed"], body["none"]) == (3, 1, 1, 1)


def test_the_rows_are_paged_in_reading_order(site):
    first = site.get("/api/v1/layers/sources/coverage/9?limit=2").json()
    rest = site.get("/api/v1/layers/sources/coverage/9?limit=2&offset=2").json()

    assert [row["identifier"] for row in first["rows"]] == ["/us/usc/t9/s1", "/us/usc/t9/s2"]
    assert [row["identifier"] for row in rest["rows"]] == ["/us/usc/t9/s4"]
    assert first["total"] == rest["total"] == 3
    assert (rest["limit"], rest["offset"]) == (2, 2)
    assert site.get("/api/v1/layers/sources/coverage/9?limit=2001").status_code == 422
    assert site.get("/api/v1/layers/sources/coverage/9?state=held").status_code == 422


def test_a_title_number_is_read_in_either_case_and_an_unknown_one_is_a_404(site):
    assert site.get("/api/v1/layers/sources/coverage/9A").json()["title"] == "9a"
    assert site.repository.asked[-1] == "9a"

    for title in ("99", "t9", "nine"):
        missing = site.get(f"/api/v1/layers/sources/coverage/{title}")
        assert missing.status_code == 404
        assert "is loaded on this site" in missing.json()["detail"]


def test_a_kind_of_layer_no_live_set_holds_is_a_404(site):
    for path in ("/api/v1/layers/definitions/coverage", "/api/v1/layers/definitions/coverage/9"):
        missing = site.get(path)
        assert missing.status_code == 404
        assert "definitions" in missing.json()["detail"]

    store.set_layers_for_tests(NoLayers())
    assert site.get("/api/v1/layers/sources/coverage").status_code == 404
    assert site.get("/api/v1/layers/sources/coverage/9").status_code == 404


def test_the_counts_are_kept_until_the_corpus_or_the_live_sets_change(site, golden):
    set_cache_for_tests(fakeredis.FakeRedis())
    first = site.get("/api/v1/layers/sources/coverage")
    asked = len(site.repository.asked)
    again = site.get("/api/v1/layers/sources/coverage")

    assert (first.headers["x-corpus-cache"], again.headers["x-corpus-cache"]) == ("miss", "hit")
    assert again.json() == first.json()
    assert len(site.repository.asked) == asked

    # A set published for section 2's text: the next answer counts it.
    more = publish.write_set(site.root, "t9-2", "More", [layer_for(golden, "/us/usc/t9/s2", OTHER, "119-154")])
    record = {"sha256": DirectoryLayers(site.root).sets()[0].sha256}
    make_live(site.root, ("t9", record), ("t9-2", more))
    published = site.get("/api/v1/layers/sources/coverage")
    assert published.headers["x-corpus-cache"] == "miss"
    assert (published.json()["current"], published.json()["lapsed"]) == (2, 0)

    # A load that repeals section 4: the next answer leaves it out.
    held = site.repository.titles["9"]
    site.repository.titles["9"] = TitleSections(
        num=held.num,
        name=held.name,
        is_positive_law=held.is_positive_law,
        release=held.release,
        sections=held.sections[:3] + (section("4", "ff" * 32, status="repealed"),),
    )
    site.repository.generation = 8
    loaded = site.get("/api/v1/layers/sources/coverage")
    assert loaded.headers["x-corpus-cache"] == "miss"
    assert (loaded.json()["sections"], loaded.json()["none"]) == (2, 0)


def test_the_coverage_routes_are_rate_limited_for_a_server(site):
    statuses = [site.get("/api/v1/layers/sources/coverage/9?limit=1").status_code for _ in range(140)]

    assert statuses[:100] == [200] * 100
    assert 429 in statuses


# ------------------------------------------------------ the loaded corpus


def test_a_titles_sections_are_those_of_its_newest_release_point(client):
    from db.base import SessionLocal
    from storage import PostgresRepository

    with SessionLocal() as session:
        held = PostgresRepository(session).title_sections("16")
        absent = PostgresRepository(session).title_sections("99")

    assert absent is None
    assert held is not None
    assert (held.num, held.name, held.release.label) == ("16", "CONSERVATION", "119-102not101")
    assert len(held.sections) == 5095
    assert len({section.identifier for section in held.sections}) == 5095
    assert sum(1 for section in held.sections if section.status is None) == 4452

    # In reading order, each with the hash a section answer gives.
    order = [section.identifier for section in held.sections]
    assert order.index("/us/usc/t16/s1") < order.index("/us/usc/t16/s45f") < order.index("/us/usc/t16/s1241")
    by_identifier = {section.identifier: section for section in held.sections}
    answer = client.get("/api/v1/us/usc/t16/s45f").json()
    row = by_identifier["/us/usc/t16/s45f"]
    assert (row.content_hash, row.heading, row.status) == (answer["content_hash"], answer["heading"], None)
    assert row.num == answer["num"]
    # Both release points hold the section, and the earlier one is 119-99.
    assert row.first_release == "119-99"


def test_a_section_with_a_layer_for_its_newest_text_is_current(client, tmp_path, golden):
    answer = client.get("/api/v1/us/usc/t16/s45f").json()
    older = client.get("/api/v1/us/usc/t16/s2201?release=119-99").json()
    newest = client.get("/api/v1/us/usc/t16/s2201").json()
    assert older["content_hash"] != newest["content_hash"], "119-102not101 changed 16 U.S.C. 2201"
    record = publish.write_set(
        tmp_path,
        "t16-two",
        "Two sections of Title 16",
        [
            layer_for(golden, "/us/usc/t16/s45f", answer["content_hash"], "119-102not101"),
            layer_for(golden, "/us/usc/t16/s2201", older["content_hash"], "119-99"),
        ],
    )
    make_live(tmp_path, ("t16-two", record))
    store.set_layers_for_tests(DirectoryLayers(tmp_path))
    try:
        counts = client.get("/api/v1/layers/sources/coverage").json()
        current = client.get("/api/v1/layers/sources/coverage/16?state=current").json()
        lapsed = client.get("/api/v1/layers/sources/coverage/16?state=lapsed").json()
    finally:
        store.set_layers_for_tests(None)

    (title,) = counts["titles"]
    assert (title["title"], title["release"]) == ("16", "119-102not101")
    assert (title["sections"], title["current"], title["lapsed"], title["none"]) == (4452, 1, 1, 4450)
    assert [row["identifier"] for row in current["rows"]] == ["/us/usc/t16/s45f"]
    assert current["rows"][0]["layer"]["href"] == answer["layers"][0]["href"] if answer["layers"] else True
    (row,) = lapsed["rows"]
    assert (row["identifier"], row["content_hash"]) == ("/us/usc/t16/s2201", newest["content_hash"])
    assert [(earlier["release"], earlier["content_hash"]) for earlier in row["earlier"]] == [
        ("119-99", older["content_hash"])
    ]

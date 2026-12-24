"""Layers kept on the versions the site serves (ADR-0141), offline.

The Code site is a cache directory an offline fetcher reads: the fixture
answers for 20 U.S.C. 1681 and 16 U.S.C. 1241 under `tests/fixtures/layers`,
with the answers each test writes for the release points, the coverage of the
layers and the newer versions of those sections. The store is a directory the
test writes with the publisher.
"""

from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from provenance import batches, check, publish, refresh
from provenance import layer as layer_format
from provenance.collect import CODE_API, read
from provenance.http import Fetcher
from tests.test_provenance import FakeBatches, confirmed

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "layers"
REPO_ROOT = Path(__file__).resolve().parent.parent
NS = 'xmlns="http://xml.house.gov/schemas/uslm/1.0"'

S1681, S1241 = "/us/usc/t20/s1681", "/us/usc/t16/s1241"
SEQS = {"113-21": 0, "119-121": 10, "119-149": 20, "119-154": 30}


class Pages:
    """The Code site as an offline fetcher reads it."""

    def __init__(self, root: Path) -> None:
        shutil.copytree(FIXTURES / "cache", root / "cache")
        self.fetcher = Fetcher(root / "cache", offline=True)
        self.put("/releases", [{"label": label, "seq": seq} for label, seq in SEQS.items()])

    def put(self, path: str, body: object, status: int = 200) -> None:
        url = CODE_API.rstrip("/") + path
        target = self.fetcher.path_for(url)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"url": url, "status": status, "body": body}), encoding="utf-8")

    def section(self, identifier: str) -> dict:
        body: dict = self.fetcher.get(CODE_API.rstrip("/") + identifier).body
        return body

    def version(self, body: dict, *, release: str, xml: str | None = None, at: str | None = None, **also) -> dict:
        """Serve `body` with another XML at `release`: as the newest version,
        and with `at`, also to a request that names that release point."""
        changed = copy.deepcopy(body)
        changed.update(also)
        if xml is not None:
            changed["xml"] = xml
            changed["content_hash"] = hashlib.sha256(xml.encode("utf-8")).hexdigest()
        changed["served_from"] = {**body["served_from"], "label": release}
        self.put(changed["identifier"], changed)
        if at:
            self.put(f"{changed['identifier']}?release={at}", changed)
        return changed

    def coverage(self, titles: dict[str, tuple[str, list[dict]]]) -> None:
        """The two coverage routes for each title: its release point and its
        rows without a live layer."""
        listed = []
        for title, (release, rows) in titles.items():
            lapsed = sum(1 for row in rows if row["state"] == "lapsed")
            listed.append(
                {"title": title, "release": release, "sections": 900, "current": 900 - len(rows), "lapsed": lapsed, "none": len(rows) - lapsed}
            )
            self.put(
                f"/layers/sources/coverage/{title}?state=without&limit={refresh.PAGE}&offset=0",
                {"release": {"label": release}, "state": "without", "total": len(rows), "limit": refresh.PAGE, "offset": 0, "rows": rows},
            )
        self.put("/layers/sources/coverage", {"layer": "sources", "titles": listed})


def row(body: dict, state: str = "lapsed", first: str = "113-21") -> dict:
    return {
        "identifier": body["identifier"],
        "num": body["num"],
        "heading": body["heading"],
        "content_hash": body["content_hash"],
        "first_release": first,
        "state": state,
        "layer": None,
        "set": None,
        "earlier": [],
    }


def golden(name: str) -> dict:
    loaded: dict = json.loads((FIXTURES / f"{name}.layer.json").read_text(encoding="utf-8"))
    return loaded


def published(root: Path, set_id: str, layers: list[dict], **also) -> None:
    """A set in the store under `root`, with the descriptor that publishes it."""
    record = publish.write_set(root / "store", set_id, f"Set {set_id}", layers)
    described = {"id": set_id, "title": f"Set {set_id}", "sections": [layer["identifier"] for layer in layers], **also}
    (root / "sets").mkdir(exist_ok=True)
    (root / "sets" / f"{set_id}.json").write_text(json.dumps({**described, "published": record}), encoding="utf-8")


def holdings(root: Path) -> refresh.Holdings:
    (root / "sets").mkdir(exist_ok=True)
    return refresh.Holdings(root / "store", root / "sets")


def descriptor(root: Path, set_id: str) -> dict:
    loaded: dict = json.loads((root / "sets" / f"{set_id}.json").read_text(encoding="utf-8"))
    return loaded


# ------------------------------------------------------------- the material


def small(*, idref: str = "fn1", word: str = "shall", footnote: str = "So in original.", credit: str = "§ 2",
          amended: str = "substituted", study: str = "Words about a study.", heading: str = "Name") -> str:  # fmt: skip
    return (
        f'<section {NS} identifier="/us/usc/t0/s1"><num value="1">§ 1.</num><heading> {heading}</heading>'
        f'<subsection identifier="/us/usc/t0/s1/a"><num value="a">(a)</num><content>The Secretary {word} act '
        f'<ref class="footnoteRef" idref="{idref}">1</ref><note type="footnote" id="{idref}"><num>1</num> {footnote}</note>'
        " here.</content></subsection>"
        f'<sourceCredit>(<ref href="/us/pl/90/1/s2">Pub. L. 90–1, {credit}</ref>, Jan. 2, 1967, 81 Stat. 3.)</sourceCredit>'
        '<notes type="uscNote">'
        f'<note topic="amendments"><heading>Amendments</heading><p>1970—Subsec. (a). <ref href="/us/pl/91/5/s1">Pub. L. 91–5</ref> {amended} “shall” for “may”.</p></note>'
        f'<note topic="miscellaneous"><heading>Study</heading><p>{study}</p></note>'
        "</notes></section>"
    )


def reading(pages: Pages, xml: str, release: str):
    pages.put(
        f"/us/usc/t0/s1?release={release}",
        {
            "identifier": "/us/usc/t0/s1",
            "title_num": "0",
            "num": "§ 1.",
            "heading": "Name" if "<heading> Name<" in xml else "Another name",
            "status": None,
            "xml": xml,
            "content_hash": hashlib.sha256(xml.encode("utf-8")).hexdigest(),
            "served_from": {"label": release},
        },
    )
    return read("/us/usc/t0/s1", pages.fetcher, release=release)


def test_a_footnotes_id_and_a_note_a_request_gives_by_heading_are_not_material(tmp_path):
    pages = Pages(tmp_path)
    before = reading(pages, small(), "119-121")
    after = reading(pages, small(idref="fn2", study="Other words about the study."), "119-154")

    assert before.content_hash != after.content_hash
    assert before.section.footnotes != after.section.footnotes
    assert before.material() == after.material()
    assert (before.release, after.release) == ("119-121", "119-154")


@pytest.mark.parametrize(
    ("changed", "why"),
    [
        ({"word": "may"}, ["text"]),
        ({"footnote": "Probably should be “may”."}, ["footnotes", "text"]),
        ({"credit": "§ 3"}, ["credit"]),
        ({"amended": "inserted"}, ["notes"]),
        ({"heading": "Another name"}, ["heading", "text"]),
        ({"word": "may", "credit": "§ 3"}, ["credit", "text"]),
    ],
)
def test_a_layer_is_not_carried_to_a_version_with_other_material(tmp_path, changed, why):
    pages = Pages(tmp_path)
    before = reading(pages, small(), "119-121")
    after = reading(pages, small(**changed), "119-154")

    assert refresh.carry({"spans": []}, before, after) == why


def test_a_carried_layer_is_the_layer_with_the_newer_versions_hash_and_release_point(tmp_path):
    pages = Pages(tmp_path)
    before = read(S1681, pages.fetcher)
    body = pages.section(S1681)
    # A short title note is given to a request by its heading alone.
    xml = body["xml"].replace("Short Title</heading>", "Short Title</heading><p>One more paragraph.</p>", 1)
    assert xml != body["xml"]
    pages.version(body, release="119-154", xml=xml)
    after = read(S1681, pages.fetcher)
    layer = golden("t20-s1681")

    carried = refresh.carry(layer, before, after)

    assert isinstance(carried, dict)
    assert carried == {**layer, "content_hash": after.content_hash, "release": "119-154"}
    assert layer_format.validate(carried, after.section.text) == []
    assert layer["content_hash"] == before.content_hash != after.content_hash


# ---------------------------------------------------------------- a survey


@pytest.fixture()
def site(tmp_path):
    """Title 20 built at 119-121 and Title 16 at 119-149, each with one
    layer. At 119-154 section 1681 has a newer version with a note outside
    its request changed, section 1241 has a word of its text changed, and
    Title 20 has a new section 1690 and a new section 1691 with no credit."""
    pages = Pages(tmp_path)
    published(tmp_path, "t20", [golden("t20-s1681")])
    published(tmp_path, "t16", [golden("t16-s1241")])

    s1681 = pages.section(S1681)
    pages.put(f"{S1681}?release=119-121", s1681)
    now_1681 = pages.version(
        s1681,
        release="119-154",
        xml=s1681["xml"].replace("Short Title</heading>", "Short Title</heading><p>One more paragraph.</p>", 1),
    )

    s1241 = pages.section(S1241)
    pages.put(f"{S1241}?release=119-149", s1241)
    assert "ever-increasing outdoor recreation needs" in s1241["xml"]
    now_1241 = pages.version(
        s1241, release="119-154", xml=s1241["xml"].replace("ever-increasing outdoor", "increasing outdoor", 1)
    )

    new = s1681["xml"].replace(S1681, "/us/usc/t20/s1690")
    now_1690 = pages.version({**s1681, "identifier": "/us/usc/t20/s1690", "num": "§ 1690."}, release="119-154", xml=new)
    bare = new.replace("/us/usc/t20/s1690", "/us/usc/t20/s1691")
    bare = bare[: bare.index("<sourceCredit")] + bare[bare.index("</sourceCredit>") + len("</sourceCredit>") :]
    now_1691 = pages.version({**s1681, "identifier": "/us/usc/t20/s1691", "num": "§ 1691."}, release="119-154", xml=bare)
    # A section the title's build left out, which the corpus has held since before it.
    old = pages.version({**s1681, "identifier": "/us/usc/t20/s1692", "num": "§ 1692."}, release="119-154", xml=new.replace("s1690", "s1692"))

    pages.coverage(
        {
            "20": (
                "119-154",
                [row(now_1681), row(now_1690, "none", "119-154"), row(now_1691, "none", "119-154"), row(old, "none")],
            ),
            "16": ("119-154", [row(now_1241)]),
            "9": ("119-154", [row({**now_1690, "identifier": "/us/usc/t9/s1"}, "none", "119-154")]),
        }
    )
    pages.root = tmp_path
    pages.now = {"1681": now_1681, "1241": now_1241, "1690": now_1690}
    return pages


def test_a_survey_lists_the_lapsed_and_the_new_sections_of_the_titles_that_have_layers(site):
    found = refresh.survey(refresh.Site(site.fetcher), holdings(site.root))

    assert [(one.title, one.release) for one in found] == [("20", "119-154"), ("16", "119-154")]
    twenty, sixteen = found
    assert [(entry["identifier"], [m.set_id for m in members]) for entry, members in twenty.lapsed] == [(S1681, ["t20"])]
    # New: first held by the corpus after a release point the title has a layer built at.
    assert [entry["identifier"] for entry in twenty.new] == ["/us/usc/t20/s1690", "/us/usc/t20/s1691"]
    assert [entry["identifier"] for entry, _ in sixteen.lapsed] == [S1241]
    assert not sixteen.new and not twenty.held

    assert [one.title for one in refresh.survey(refresh.Site(site.fetcher), holdings(site.root), ["16"])] == ["16"]


def test_a_title_the_site_reports_whole_is_not_read_row_by_row(tmp_path):
    pages = Pages(tmp_path)
    published(tmp_path, "t20", [golden("t20-s1681")])
    pages.put(
        "/layers/sources/coverage",
        {"titles": [{"title": "20", "release": "119-121", "sections": 900, "current": 900, "lapsed": 0, "none": 0}]},
    )

    (found,) = refresh.survey(refresh.Site(pages.fetcher), holdings(tmp_path))

    assert (found.title, found.lapsed, found.new) == ("20", [], [])


def test_a_site_without_the_coverage_route_stops_the_survey(tmp_path):
    pages = Pages(tmp_path)
    pages.put("/layers/sources/coverage", {"detail": "Not Found"}, status=404)

    with pytest.raises(refresh.RefreshError, match="answered 404"):
        refresh.survey(refresh.Site(pages.fetcher), holdings(tmp_path))


# ------------------------------------------------------- settled and written


def run(site, *titles: str) -> dict:
    held = holdings(site.root)
    found = refresh.survey(refresh.Site(site.fetcher), held, list(titles) or None)
    settled = [refresh.settle(one, held, site.fetcher, say=lambda line: None) for one in found if one.lapsed or one.new or one.held]
    return refresh.write(settled, held, checked=[one.title for one in found])


def test_a_refresh_writes_the_carried_layers_as_a_published_set_and_lists_the_rest(site):
    summary = run(site)

    assert (summary["carried"], summary["waiting"], summary["held"]) == (1, 2, 0)
    twenty, sixteen = summary["titles"]
    assert (twenty["carried_set"], twenty["waiting_sets"]) == ("t20-r119-154", ["t20-r119-154-new"])
    assert twenty["waiting"] == [{"section": "20 U.S.C. 1690", "why": "new"}]
    assert twenty["skipped"] == [{"section": "20 U.S.C. 1691", "why": "it has no source credit"}]
    assert (sixteen["carried_set"], sixteen["waiting_sets"]) == (None, ["t16-r119-154-new"])
    assert sixteen["waiting"] == [{"section": "16 U.S.C. 1241", "why": "text"}]

    # The carried set is published: its descriptor names its manifest by digest.
    carried = descriptor(site.root, "t20-r119-154")
    store = site.root / "store"
    manifest_bytes = (store / "sets" / "t20-r119-154" / "manifest.json.gz").read_bytes()
    assert carried["published"]["sha256"] == hashlib.sha256(manifest_bytes).hexdigest()
    assert carried["sections"] == [S1681]
    assert carried["refresh"] == {"title": "20", "release": "119-154", "carried": True}
    (member,) = publish.read_manifest(store, "t20-r119-154")["members"]
    assert (member["identifier"], member["content_hash"], member["release"]) == (S1681, site.now["1681"]["content_hash"], "119-154")
    layer = json.loads(gzip.decompress((store / member["key"]).read_bytes()))
    was = golden("t20-s1681")
    assert layer == {**was, "content_hash": site.now["1681"]["content_hash"], "release": "119-154"}

    # Its report says which layer each section's was.
    report = publish.read_report(store, "t20-r119-154")
    assert (report["method"], report["sections"], report["passed"], report["held"]) == ("carried", 1, 1, 0)
    built_on = publish.read_manifest(store, "t20")["members"][0]
    assert report["by_section"]["t20-s1681"]["carried_from"] == {
        "set": "t20",
        "release": "119-121",
        "content_hash": was["content_hash"],
        "version": built_on["sha256"][:16],
    }

    # The sets to build are descriptors with no `published`, each section with its version and why.
    waiting = descriptor(site.root, "t16-r119-154-new")
    assert "published" not in waiting and "parts" not in waiting
    assert waiting["sections"] == [S1241]
    assert waiting["refresh"] == {
        "title": "16",
        "release": "119-154",
        "sections": {S1241: {"content_hash": site.now["1241"]["content_hash"], "why": "text"}},
    }
    assert descriptor(site.root, "t20-r119-154-new")["refresh"]["sections"]["/us/usc/t20/s1690"]["why"] == "new"


def test_a_second_refresh_carries_nothing_again_and_writes_the_same_sets_to_build(site):
    run(site)
    before = {path.name: path.read_bytes() for path in (site.root / "sets").iterdir()}
    stored = sorted(path.relative_to(site.root).as_posix() for path in (site.root / "store").rglob("*") if path.is_file())

    summary = run(site)

    assert (summary["carried"], summary["waiting"]) == (0, 2)
    assert {path.name: path.read_bytes() for path in (site.root / "sets").iterdir()} == before
    assert sorted(path.relative_to(site.root).as_posix() for path in (site.root / "store").rglob("*") if path.is_file()) == stored


def test_a_set_to_build_is_written_again_for_what_waits_now_and_removed_when_nothing_does(site):
    run(site)
    assert (site.root / "sets" / "t16-r119-154-new.json").exists()

    # Title 16's section gets a layer for its version from another set.
    layer = {**golden("t16-s1241"), "content_hash": site.now["1241"]["content_hash"], "release": "119-154"}
    layer = {**layer, "text_sha256": layer["text_sha256"]}
    record = publish.write_set(site.root / "store", "by-hand", "By hand", [_relaid(layer, site, S1241)])
    (site.root / "sets" / "by-hand.json").write_text(
        json.dumps({"id": "by-hand", "title": "By hand", "sections": [S1241], "published": record}), encoding="utf-8"
    )
    run(site)

    assert not (site.root / "sets" / "t16-r119-154-new.json").exists()
    assert (site.root / "sets" / "t20-r119-154-new.json").exists()


def _relaid(layer: dict, site, identifier: str) -> dict:
    """`layer` with its spans cut again over the section's text now, as a
    stand-in for a layer built on it."""
    text = read(identifier, site.fetcher).section.text
    span = {key: value for key, value in layer["spans"][0].items() if key not in ("ref", "sic", "orig")}
    blocks = [{**layer["blocks"][0], "o": 0, "n": 0}]
    relaid = {**layer, "spans": [{**span, "t": text}], "blocks": blocks}
    relaid["text_sha256"] = layer_format.text_digest(text)
    relaid["text_length"] = len(text.encode("utf-16-le")) // 2
    assert layer_format.validate(relaid, text) == []
    return relaid


def test_a_later_carry_of_the_same_title_and_release_point_takes_another_id(site):
    run(site, "20")
    # The site serves another version of the section at the same release point.
    body = site.now["1681"]
    again = site.version(body, release="119-154", at="119-154", xml=body["xml"].replace("One more paragraph.", "One more paragraph, changed."))
    site.put(f"{S1681}?release=119-154", body)
    site.put(S1681, again)
    site.coverage({"20": ("119-154", [row(again)])})

    summary = run(site, "20")

    (twenty,) = summary["titles"]
    assert twenty["carried_set"] == "t20-r119-154-2"
    report = publish.read_report(site.root / "store", "t20-r119-154-2")
    assert report["by_section"]["t20-s1681"]["carried_from"]["set"] == "t20-r119-154"
    assert len(publish.read_manifest(site.root / "store", "t20-r119-154")["members"]) == 1


def test_a_layer_is_not_carried_from_a_version_the_site_no_longer_serves(site):
    body = site.section(S1681)
    site.put(f"{S1681}?release=119-121", {**body, "content_hash": "ab" * 32})

    summary = run(site, "20")

    (twenty,) = summary["titles"]
    assert twenty["carried"] == 0
    assert {"section": "20 U.S.C. 1681", "why": refresh.NOT_SERVED} in twenty["waiting"]


def test_a_section_over_the_length_of_one_request_is_listed_in_a_set_asked_in_parts(site, monkeypatch):
    monkeypatch.setattr(refresh, "LONG_WORDS", 50)

    summary = run(site, "16")

    (sixteen,) = summary["titles"]
    assert sixteen["waiting_sets"] == ["t16-r119-154-new-long"]
    described = descriptor(site.root, "t16-r119-154-new-long")
    assert described["parts"] == refresh.PARTS and described["sections"] == [S1241]


def test_a_section_a_built_set_did_not_pass_is_held_and_not_listed_again(site):
    run(site, "16")
    refresh.mark_built(holdings(site.root), "t16-r119-154-new", on="2026-12-25", passed=0, held=["16 U.S.C. 1241"])

    summary = run(site, "16")

    (sixteen,) = summary["titles"]
    assert sixteen["waiting"] == [] and sixteen["waiting_sets"] == []
    assert sixteen["held"] == [{"section": "16 U.S.C. 1241", "set": "t16-r119-154-new"}]
    assert descriptor(site.root, "t16-r119-154-new")["refresh"]["built"] == {"on": "2026-12-25", "passed": 0, "held": ["16 U.S.C. 1241"]}
    assert "held" in refresh.describe(summary) and "t16-r119-154-new" in refresh.describe(summary)


def test_the_summary_reads_as_the_body_of_a_pull_request(site):
    body = refresh.describe(run(site))

    assert body.startswith("1 section takes the layer of the version before, 2 wait to be built, and 0 are held.")
    assert "### Title 20 at 119-154" in body and "- `t20-r119-154`: 1 section carried." in body
    assert "- 1 section changed or is new, listed in `t16-r119-154-new` (1 where the text changed):" in body
    assert "  - 16 U.S.C. 1241" in body
    assert "- 20 U.S.C. 1691 is left out: it has no source credit." in body


# -------------------------------------------------------------- the command


@pytest.fixture()
def cli(site, monkeypatch):
    import provenance.__main__ as cli

    monkeypatch.setattr(cli, "DATA", site.root)
    monkeypatch.setattr(cli, "ROOT", site.root)
    return cli


def arguments(site, **given) -> argparse.Namespace:
    values = dict(
        title=None, store=str(site.root / "store"), offline=True, write=False, build=False, limit=refresh.BUILD_LIMIT,
        session=False, wait=0, summary=str(site.root / "summary.json"), body=str(site.root / "body.md"),
    )  # fmt: skip
    return argparse.Namespace(**{**values, **given})


def test_the_command_prints_what_it_would_write_and_writes_with_write(site, cli, capsys):
    cli.command_refresh(arguments(site))

    assert not list((site.root / "sets").glob("*-r119-154*"))
    assert "1 section takes the layer of the version before, 2 wait to be built" in capsys.readouterr().out
    assert json.loads((site.root / "summary.json").read_text())["carried"] == 1

    cli.command_refresh(arguments(site, write=True))

    assert sorted(path.stem for path in (site.root / "sets").glob("*-r119-154*")) == [
        "t16-r119-154-new",
        "t20-r119-154",
        "t20-r119-154-new",
    ]
    assert (site.root / "body.md").read_text().startswith("1 section takes")


def test_the_command_says_so_where_the_site_serves_no_coverage(site, cli):
    site.put("/layers/sources/coverage", {"detail": "Not Found"}, status=404)

    with pytest.raises(SystemExit, match="does not serve their coverage"):
        cli.command_refresh(arguments(site, write=True))


def answering(site, monkeypatch, *, dispute: bool = False) -> FakeBatches:
    """The Batches API answering 20 U.S.C. 1690 with the hand answer for the
    section it is a copy of, and its review with every entry confirmed or,
    with `dispute`, the first disputed."""
    answer = json.loads((FIXTURES / "t20-s1681.answer.json").read_text(encoding="utf-8"))

    def respond(params):
        said = params["messages"][0]["content"]
        if "\nATTRIBUTION\n" not in said:
            return json.dumps(answer)
        entries = [{"id": line.split(" | ")[0]} for line in said.split("\nATTRIBUTION\n")[-1].splitlines() if " | " in line]
        verdicts = confirmed(entries)
        if dispute:
            verdicts["verdicts"][0].update(verdict="dispute", reason="Another Act.")
        return json.dumps(verdicts)

    api = FakeBatches(respond)
    monkeypatch.setattr(batches, "client", api.client)
    monkeypatch.setattr(batches, "have_key", lambda: True)
    return api


def build(site, cli, api, **given) -> None:
    for _ in range(8):
        try:
            cli.command_refresh(arguments(site, build=True, **given))
            return
        except batches.Pending:
            api.ended.update(api.sent)
    raise AssertionError("the build did not end")


def test_a_build_runs_the_sets_that_wait_and_publishes_what_passes(site, cli, monkeypatch):
    cli.command_refresh(arguments(site, write=True, title=["20"]))
    api = answering(site, monkeypatch)

    build(site, cli, api)

    described = descriptor(site.root, "t20-r119-154-new")
    assert described["refresh"]["built"]["passed"] == 1 and described["refresh"]["built"]["held"] == []
    store = site.root / "store"
    assert described["published"]["sha256"] == hashlib.sha256((store / "sets" / "t20-r119-154-new" / "manifest.json.gz").read_bytes()).hexdigest()
    (member,) = publish.read_manifest(store, "t20-r119-154-new")["members"]
    assert (member["identifier"], member["content_hash"]) == ("/us/usc/t20/s1690", site.now["1690"]["content_hash"])
    report = publish.read_report(store, "t20-r119-154-new")
    assert (report["set"], report["passed"], report["priced_as"]) == ("t20-r119-154-new", 1, "batch")
    summary = json.loads((site.root / "summary.json").read_text())
    (built,) = summary["built"]
    assert (built["set"], built["sections"], built["passed"], built["held"]) == ("t20-r119-154-new", 1, 1, [])
    body = (site.root / "body.md").read_text()
    assert body.startswith("1 section takes the layer of the version before, 0 wait to be built, and 0 are held.")
    assert "- `t20-r119-154-new` was built: 1 of 1 section passed, billed $0.06." in body

    # Nothing waits after it, and a second build sends nothing.
    sent = len(api.sent)
    cli.command_refresh(arguments(site, build=True))
    assert len(api.sent) == sent
    assert run(site, "20")["waiting"] == 0


def test_a_build_that_passes_nothing_is_recorded_and_its_sections_are_held(site, cli, monkeypatch):
    cli.command_refresh(arguments(site, write=True, title=["20"]))
    api = answering(site, monkeypatch, dispute=True)

    build(site, cli, api)

    described = descriptor(site.root, "t20-r119-154-new")
    assert "published" not in described
    assert described["refresh"]["built"]["passed"] == 0 and described["refresh"]["built"]["held"] == ["20 U.S.C. 1690"]
    assert not (site.root / "store" / "sets" / "t20-r119-154-new").exists()
    (twenty,) = run(site, "20")["titles"]
    assert twenty["held"] == [{"section": "20 U.S.C. 1690", "set": "t20-r119-154-new"}] and twenty["waiting"] == []
    # A held section is asked of the model once.
    sent = len(api.sent)
    cli.command_refresh(arguments(site, build=True))
    assert len(api.sent) == sent


def test_a_build_over_the_limit_or_without_a_key_sends_nothing(site, cli, monkeypatch, capsys):
    cli.command_refresh(arguments(site, write=True))
    api = answering(site, monkeypatch)

    cli.command_refresh(arguments(site, build=True, limit=1))

    assert not api.sent
    said = json.loads((site.root / "summary.json").read_text())["not_built"]
    assert said.startswith("2 sections wait in t16-r119-154-new, t20-r119-154-new: more than the 1")
    assert said in (site.root / "body.md").read_text()

    monkeypatch.setattr(batches, "have_key", lambda: False)
    cli.command_refresh(arguments(site, build=True, limit=0))

    assert not api.sent
    assert "No key is set" in json.loads((site.root / "summary.json").read_text())["not_built"]


def test_a_build_in_a_session_writes_the_requests_and_sends_nothing(site, cli, monkeypatch):
    cli.command_refresh(arguments(site, write=True, title=["20"]))
    monkeypatch.setattr(batches, "client", lambda: pytest.fail("a session build sends nothing"))

    with pytest.raises(batches.Pending):
        cli.command_refresh(arguments(site, build=True, session=True))

    (asked,) = json.loads((site.root / "session" / "t20-r119-154-new" / "pending.json").read_text())
    assert asked["step"] == "attribute" and asked["name"] == "t20-s1690"


def test_a_build_refuses_a_layer_of_another_version_than_its_set_lists(site, cli, monkeypatch):
    cli.command_refresh(arguments(site, write=True, title=["20"]))
    path = site.root / "sets" / "t20-r119-154-new.json"
    described = json.loads(path.read_text())
    described["refresh"]["sections"]["/us/usc/t20/s1690"]["content_hash"] = "ab" * 32
    path.write_text(json.dumps(described))
    api = answering(site, monkeypatch)

    with pytest.raises(SystemExit, match="another version"):
        build(site, cli, api)


# ------------------------------------------------- the store the repository holds


def test_the_sets_this_step_wrote_in_the_repository_are_whole():
    """Each carried set the repository's store holds names, for every member,
    a layer another published set holds for the same section; and each set to
    build lists every section with the version it was listed at."""
    held = refresh.Holdings(REPO_ROOT / "provenance" / "store", REPO_ROOT / "provenance" / "sets")
    for set_id, described in held.descriptors.items():
        step = described.get("refresh")
        if not step:
            continue
        if step.get("carried"):
            report = publish.read_report(held.store, set_id)
            assert report is not None and report["method"] == "carried"
            for member in publish.read_manifest(held.store, set_id)["members"]:
                source = report["by_section"][refresh.slug(member["identifier"])]["carried_from"]
                assert any(
                    (other.set_id, other.content_hash) == (source["set"], source["content_hash"])
                    for other in held.members[member["identifier"]]
                )
        else:
            assert sorted(step["sections"]) == sorted(described["sections"])


def test_check_build_is_unchanged_by_the_reading(tmp_path):
    """`collect` builds its packet from `read`: the packet of the fixture
    section builds the golden layer as before."""
    from provenance.collect import collect

    packet = collect("20 U.S.C. 1681", Fetcher(FIXTURES / "cache", offline=True))
    answer = json.loads((FIXTURES / "t20-s1681.answer.json").read_text(encoding="utf-8"))
    built = check.build(packet, answer, built=golden("t20-s1681")["built"] and {"prompt": "hand", "model": "none"})
    assert built.layer == golden("t20-s1681")

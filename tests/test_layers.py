"""Layer files: published, brought to a directory, and served (ADR-0102).

Four parts, in the order a layer travels. `provenance.publish.write_set` writes
a set in the layout it is stored in. `deploy/layers_sync.py` copies the
published sets to a directory and names the live ones. `storage.layers` reads
that directory. `api/layers.py` serves a file from it, and a section answer
names the layers its text has.

Everything but the last part runs without a database. The routes that resolve
an identifier are at the end, against the loaded corpus.
"""

from __future__ import annotations

import copy
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from provenance import layer as layer_format
from provenance import publish
from storage import layers as store
from storage.layers import DirectoryLayers, LayerRef, NoLayers

REPO_ROOT = Path(__file__).resolve().parent.parent
GOLDEN = REPO_ROOT / "tests" / "fixtures" / "layers" / "t20-s1681.layer.json"


def _sync_module():
    spec = importlib.util.spec_from_file_location("layers_sync", REPO_ROOT / "deploy" / "layers_sync.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sync = _sync_module()


@pytest.fixture(scope="module")
def golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def another(layer: dict, content_hash: str) -> dict:
    """The same layer filed under another section version: the store and the
    routes read a layer's name and hash and never its content."""
    copied = copy.deepcopy(layer)
    copied["content_hash"] = content_hash
    return copied


def rebuilt(layer: dict) -> dict:
    """A second build of one section version: other bytes, still valid."""
    copied = copy.deepcopy(layer)
    copied["built"]["prompt"] = copied["built"]["prompt"] + "-b"
    return copied


def make_live(root: Path, *records: tuple[str, dict]) -> None:
    listed = [{"id": set_id, "sha256": record["sha256"]} for set_id, record in records]
    (root / "live.json").write_text(json.dumps({"sets": listed}), encoding="utf-8")


def packed(layer: dict) -> bytes:
    return layer_format.gzip_bytes(layer_format.canonical(layer))


@pytest.fixture(autouse=True)
def look_every_time(monkeypatch):
    """The store trusts its index for a few seconds. A test changes the
    directory and reads it again at once."""
    monkeypatch.setattr(store, "RECHECK_SECONDS", 0.0)


# ------------------------------------------------------------ the publisher


def test_a_set_is_written_as_objects_and_a_manifest(tmp_path, golden):
    record = publish.write_set(tmp_path, "t20-s1681", "20 U.S.C. 1681", [golden])

    data = packed(golden)
    digest = hashlib.sha256(data).hexdigest()
    key = f"objects/sources/{golden['content_hash'][:2]}/{golden['content_hash']}.{digest[:16]}.json.gz"
    assert (tmp_path / key).read_bytes() == data

    manifest_bytes = (tmp_path / "sets/t20-s1681/manifest.json.gz").read_bytes()
    assert record == {
        "manifest": "sets/t20-s1681/manifest.json.gz",
        "sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "sections": 1,
        "bytes": len(data),
        "built": [golden["built"]],
    }
    assert publish.read_manifest(tmp_path, "t20-s1681") == {
        "format": "usc-layer-set/1",
        "id": "t20-s1681",
        "title": "20 U.S.C. 1681",
        "layer": "sources",
        "built": [golden["built"]],
        "members": [
            {
                "layer": "sources",
                "identifier": "/us/usc/t20/s1681",
                "citation": golden["citation"],
                "content_hash": golden["content_hash"],
                "release": golden["release"],
                "key": key,
                "sha256": digest,
                "bytes": len(data),
            }
        ],
    }


def test_a_set_written_with_its_report_names_the_report_in_the_manifest(tmp_path, golden):
    report = {"set": "ch38", "sections": 1, "passed": 1, "held": 0}

    record = publish.write_set(tmp_path, "ch38", "Chapter 38", [golden], report)

    manifest = publish.read_manifest(tmp_path, "ch38")
    data = (tmp_path / "sets" / "ch38" / "report.json.gz").read_bytes()
    assert json.loads(gzip.decompress(data)) == report
    assert manifest["report"] == {
        "key": "sets/ch38/report.json.gz",
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }
    assert manifest["built"] == record["built"] == [golden["built"]]
    # The record is the manifest's own account of itself.
    packed_manifest = (tmp_path / "sets" / "ch38" / "manifest.json.gz").read_bytes()
    assert publish.record_of(manifest, hashlib.sha256(packed_manifest).hexdigest()) == record
    assert "report" not in publish.read_manifest(_written(tmp_path / "plain", golden), "plain")


def _written(root: Path, layer: dict) -> Path:
    publish.write_set(root, "plain", "No report", [layer])
    return root


def test_equal_layers_publish_as_equal_bytes(tmp_path, golden):
    first = publish.write_set(tmp_path / "a", "s", "S", [golden, another(golden, "ab" * 32)])
    second = publish.write_set(tmp_path / "b", "s", "S", [another(golden, "ab" * 32), golden])

    assert first == second
    files = sorted(path.relative_to(tmp_path / "a") for path in (tmp_path / "a").rglob("*.gz"))
    assert len(files) == 3
    for path in files:
        assert (tmp_path / "a" / path).read_bytes() == (tmp_path / "b" / path).read_bytes()


def test_a_layer_that_does_not_validate_is_not_published(tmp_path, golden):
    broken = copy.deepcopy(golden)
    broken["spans"][0]["t"] += "x"

    with pytest.raises(ValueError, match="/us/usc/t20/s1681"):
        publish.write_set(tmp_path, "s", "S", [another(golden, "ab" * 32), broken])

    assert list(tmp_path.rglob("*")) == []


def test_two_layers_for_one_section_version_are_refused(tmp_path, golden):
    with pytest.raises(ValueError, match="two 'sources' layers"):
        publish.write_set(tmp_path, "s", "S", [golden, rebuilt(golden)])


def test_a_set_id_is_a_short_lower_case_name(tmp_path, golden):
    for bad in ("", "T20", "../up", "a/b", "x" * 65):
        with pytest.raises(ValueError, match="set id"):
            publish.write_set(tmp_path, bad, "S", [golden])


def test_the_three_places_that_name_an_object_agree():
    """The publisher, the sync script and the store cannot import each other
    (`tests/test_architecture.py`), so each has the rule."""
    args = ("sources", "c0ffee" + "0" * 58, "f" * 64)
    assert store.object_key(*args) == publish.object_key(*args) == sync.object_key(*args)
    assert store.SET_FORMAT == publish.SET_FORMAT == sync.SET_FORMAT


# ---------------------------------------------------------------- the store


def test_a_site_with_no_layers_directory_has_no_layers(monkeypatch):
    monkeypatch.setattr(store.settings, "layers_dir", None)
    store.set_layers_for_tests(None)
    try:
        layers = store.get_layers()
        assert isinstance(layers, NoLayers)
        assert layers.available("ab" * 32) == ()
        assert layers.get("sources", "ab" * 32) is None
        assert layers.sets() == ()
    finally:
        store.set_layers_for_tests(None)


def test_the_directory_named_in_the_settings_is_the_store(monkeypatch, tmp_path):
    monkeypatch.setattr(store.settings, "layers_dir", str(tmp_path))
    store.set_layers_for_tests(None)
    try:
        layers = store.get_layers()
        assert isinstance(layers, DirectoryLayers) and layers.root == tmp_path
        assert store.get_layers() is layers
    finally:
        store.set_layers_for_tests(None)


def test_an_empty_directory_holds_nothing(tmp_path):
    layers = DirectoryLayers(tmp_path / "absent")

    assert layers.available("ab" * 32) == ()
    assert layers.get("sources", "ab" * 32) is None
    assert layers.sets() == ()


def test_a_set_is_staged_until_live_json_names_it(tmp_path, golden):
    record = publish.write_set(tmp_path, "t20-s1681", "20 U.S.C. 1681", [golden])
    layers = DirectoryLayers(tmp_path)
    held = golden["content_hash"]
    version = hashlib.sha256(packed(golden)).hexdigest()[:16]

    assert layers.available(held) == ()
    assert layers.get("sources", held) is None
    assert [(info.id, info.live) for info in layers.sets()] == [("t20-s1681", False)]
    staged = layers.get("sources", held, set_id="t20-s1681")
    assert staged is not None and staged.data == packed(golden)

    make_live(tmp_path, ("t20-s1681", record))

    assert layers.available(held) == (LayerRef("sources", version, "t20-s1681"),)
    found = layers.get("sources", held)
    assert found is not None
    assert (found.name, found.content_hash, found.version, found.set_id) == (
        "sources",
        held,
        version,
        "t20-s1681",
    )
    assert found.sha256 == hashlib.sha256(found.data).hexdigest()
    assert json.loads(gzip.decompress(found.data)) == golden
    info = layers.sets()[0]
    assert (info.id, info.title, info.layer, info.sections, info.live) == (
        "t20-s1681",
        "20 U.S.C. 1681",
        "sources",
        1,
        True,
    )


def test_a_set_leaves_when_live_json_stops_naming_it(tmp_path, golden):
    record = publish.write_set(tmp_path, "t20-s1681", "S", [golden])
    make_live(tmp_path, ("t20-s1681", record))
    layers = DirectoryLayers(tmp_path)
    assert layers.available(golden["content_hash"])

    (tmp_path / "live.json").write_text('{"sets": []}', encoding="utf-8")

    assert layers.available(golden["content_hash"]) == ()
    assert layers.get("sources", golden["content_hash"]) is None
    assert [info.live for info in layers.sets()] == [False]


def test_live_json_names_a_manifest_by_its_digest(tmp_path, golden):
    record = publish.write_set(tmp_path, "t20-s1681", "S", [golden])
    make_live(tmp_path, ("t20-s1681", {**record, "sha256": "0" * 64}))

    layers = DirectoryLayers(tmp_path)

    assert layers.available(golden["content_hash"]) == ()
    assert layers.get("sources", golden["content_hash"]) is None


@pytest.mark.parametrize(
    "live",
    ["", "not json", "[]", '{"sets": "t20-s1681"}', '{"sets": ["t20-s1681"]}', '{"sets": [{"id": "../x", "sha256": 1}]}'],
)
def test_a_live_json_that_is_not_one_names_no_set(tmp_path, golden, live):
    publish.write_set(tmp_path, "t20-s1681", "S", [golden])
    (tmp_path / "live.json").write_text(live, encoding="utf-8")

    assert DirectoryLayers(tmp_path).available(golden["content_hash"]) == ()


def test_a_file_that_is_not_what_the_manifest_names_is_not_served(tmp_path, golden):
    record = publish.write_set(tmp_path, "t20-s1681", "S", [golden])
    make_live(tmp_path, ("t20-s1681", record))
    layers = DirectoryLayers(tmp_path)
    key = publish.read_manifest(tmp_path, "t20-s1681")["members"][0]["key"]

    (tmp_path / key).write_bytes(packed(rebuilt(golden)))
    assert layers.get("sources", golden["content_hash"]) is None

    (tmp_path / key).unlink()
    assert layers.get("sources", golden["content_hash"]) is None


def test_a_manifest_cannot_name_a_file_outside_the_directory(tmp_path, golden):
    outside = tmp_path / "secret.json.gz"
    outside.write_bytes(packed(golden))
    root = tmp_path / "layers"
    digest = hashlib.sha256(packed(golden)).hexdigest()
    manifest = {
        "format": "usc-layer-set/1",
        "id": "s",
        "title": "S",
        "layer": "sources",
        "members": [
            {
                "layer": "sources",
                "content_hash": golden["content_hash"],
                "key": "../secret.json.gz",
                "sha256": digest,
            }
        ],
    }
    path = root / "sets" / "s" / "manifest.json.gz"
    path.parent.mkdir(parents=True)
    path.write_bytes(packed(manifest))

    layers = DirectoryLayers(root)

    assert layers.get("sources", golden["content_hash"], set_id="s") is None
    assert [info.sections for info in layers.sets()] == [0]


def test_names_that_are_not_names_find_nothing(tmp_path, golden):
    record = publish.write_set(tmp_path, "t20-s1681", "S", [golden])
    make_live(tmp_path, ("t20-s1681", record))
    layers = DirectoryLayers(tmp_path)
    held = golden["content_hash"]

    assert layers.get("../sources", held) is None
    assert layers.get("sources", held.upper()) is None
    assert layers.get("sources", held[:10]) is None
    assert layers.get("sources", held, set_id="../t20-s1681") is None
    assert layers.get("sources", held, set_id="absent") is None
    assert layers.get("definitions", held) is None


def test_a_second_build_of_one_section_version_is_a_second_file(tmp_path, golden):
    """A staged rebuild sits beside the live file and does not replace it."""
    record = publish.write_set(tmp_path, "t20-s1681", "S", [golden])
    make_live(tmp_path, ("t20-s1681", record))
    publish.write_set(tmp_path, "t20-s1681-b", "S, built again", [rebuilt(golden)])
    layers = DirectoryLayers(tmp_path)
    held = golden["content_hash"]

    live = layers.get("sources", held)
    staged = layers.get("sources", held, set_id="t20-s1681-b")

    assert live is not None and staged is not None
    assert json.loads(gzip.decompress(live.data)) == golden
    assert json.loads(gzip.decompress(staged.data)) == rebuilt(golden)
    assert live.version != staged.version
    assert [ref.version for ref in layers.available(held)] == [live.version]
    assert [(info.id, info.live) for info in layers.sets()] == [
        ("t20-s1681", True),
        ("t20-s1681-b", False),
    ]


def test_where_two_live_sets_hold_one_section_version_the_later_id_supplies_it(tmp_path, golden):
    first = publish.write_set(tmp_path, "t20-s1681", "S", [golden])
    second = publish.write_set(tmp_path, "t20-s1681-b", "S", [rebuilt(golden)])
    make_live(tmp_path, ("t20-s1681", first), ("t20-s1681-b", second))

    found = DirectoryLayers(tmp_path).get("sources", golden["content_hash"])

    assert found is not None and found.set_id == "t20-s1681-b"


def test_the_index_is_read_again_only_when_live_json_changes(tmp_path, golden, monkeypatch):
    record = publish.write_set(tmp_path, "t20-s1681", "S", [golden])
    make_live(tmp_path, ("t20-s1681", record))
    layers = DirectoryLayers(tmp_path)
    reads = []
    original = layers._read_live
    monkeypatch.setattr(layers, "_read_live", lambda stamp: reads.append(stamp) or original(stamp))

    for _ in range(3):
        assert layers.available(golden["content_hash"])
    assert len(reads) == 1

    monkeypatch.setattr(store, "RECHECK_SECONDS", 3600.0)
    (tmp_path / "live.json").write_text('{"sets": []}', encoding="utf-8")
    assert layers.available(golden["content_hash"]), "the index is trusted for RECHECK_SECONDS"
    assert len(reads) == 1


# ----------------------------------------------------------------- the sync


def descriptor(directory: Path, set_id: str, record: dict | None) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    body: dict = {"id": set_id, "title": set_id, "sections": []}
    if record is not None:
        body["published"] = record
    (directory / f"{set_id}.json").write_text(json.dumps(body), encoding="utf-8")


def run_sync(root: Path, source: Path, descriptors: Path, *more: str) -> int:
    return sync.main(["--root", str(root), "--from", str(source), "--sets", str(descriptors), *more])


def test_a_published_set_is_copied_and_made_live(tmp_path, golden, capsys):
    source, root, descriptors = tmp_path / "s3", tmp_path / "box", tmp_path / "sets"
    record = publish.write_set(source, "t20-s1681", "20 U.S.C. 1681", [golden])
    descriptor(descriptors, "t20-s1681", record)
    descriptor(descriptors, "pilot", None)

    assert run_sync(root, source, descriptors) == 0

    assert json.loads((root / "live.json").read_text()) == {
        "sets": [{"id": "t20-s1681", "sha256": record["sha256"]}]
    }
    assert "t20-s1681: live, 1 sections, 2 files fetched" in capsys.readouterr().out
    layers = DirectoryLayers(root)
    found = layers.get("sources", golden["content_hash"])
    assert found is not None and found.data == packed(golden)
    assert [(info.id, info.live) for info in layers.sets()] == [("t20-s1681", True)]


def test_a_second_run_fetches_nothing_and_leaves_live_json_alone(tmp_path, golden, capsys):
    source, root, descriptors = tmp_path / "s3", tmp_path / "box", tmp_path / "sets"
    descriptor(descriptors, "t20-s1681", publish.write_set(source, "t20-s1681", "S", [golden]))
    assert run_sync(root, source, descriptors) == 0
    before = (root / "live.json").stat().st_mtime_ns
    capsys.readouterr()

    assert run_sync(root, tmp_path / "gone", descriptors) == 0

    out = capsys.readouterr().out
    assert "t20-s1681: live, 1 sections, 0 files fetched" in out
    assert "live.json: 1 sets, unchanged" in out
    assert (root / "live.json").stat().st_mtime_ns == before


def test_a_damaged_file_is_fetched_again(tmp_path, golden):
    source, root, descriptors = tmp_path / "s3", tmp_path / "box", tmp_path / "sets"
    descriptor(descriptors, "t20-s1681", publish.write_set(source, "t20-s1681", "S", [golden]))
    assert run_sync(root, source, descriptors) == 0
    key = publish.read_manifest(root, "t20-s1681")["members"][0]["key"]
    (root / key).write_bytes(b"damaged")

    assert run_sync(root, source, descriptors) == 0

    assert (root / key).read_bytes() == packed(golden)


def test_a_set_whose_files_are_not_the_published_ones_is_not_live(tmp_path, golden, capsys):
    source, root, descriptors = tmp_path / "s3", tmp_path / "box", tmp_path / "sets"
    good = publish.write_set(source, "a-good", "A", [another(golden, "ab" * 32)])
    bad = publish.write_set(source, "b-bad", "B", [golden])
    key = publish.read_manifest(source, "b-bad")["members"][0]["key"]
    (source / key).write_bytes(b"not the layer")
    worse = publish.write_set(source, "c-worse", "C", [another(golden, "cd" * 32)])
    descriptor(descriptors, "a-good", good)
    descriptor(descriptors, "b-bad", bad)
    descriptor(descriptors, "c-worse", {**worse, "sha256": "0" * 64})

    assert run_sync(root, source, descriptors) == 1

    assert json.loads((root / "live.json").read_text()) == {
        "sets": [{"id": "a-good", "sha256": good["sha256"]}]
    }
    err = capsys.readouterr().err
    assert "b-bad: not live" in err and "c-worse: not live" in err
    assert not (root / key).exists()
    layers = DirectoryLayers(root)
    assert layers.get("sources", "ab" * 32) is not None
    assert layers.get("sources", golden["content_hash"]) is None


def test_a_set_that_was_live_and_is_no_longer_published_leaves_live_json(tmp_path, golden):
    source, root, descriptors = tmp_path / "s3", tmp_path / "box", tmp_path / "sets"
    descriptor(descriptors, "t20-s1681", publish.write_set(source, "t20-s1681", "S", [golden]))
    assert run_sync(root, source, descriptors) == 0

    descriptor(descriptors, "t20-s1681", None)
    assert run_sync(root, source, descriptors) == 0

    assert json.loads((root / "live.json").read_text()) == {"sets": []}
    layers = DirectoryLayers(root)
    assert layers.available(golden["content_hash"]) == ()
    assert layers.get("sources", golden["content_hash"], set_id="t20-s1681") is not None


def test_a_staged_set_is_fetched_by_id_and_is_not_live(tmp_path, golden, capsys):
    source, root, descriptors = tmp_path / "s3", tmp_path / "box", tmp_path / "sets"
    publish.write_set(source, "t20-s1681", "S", [golden])
    descriptors.mkdir()

    assert run_sync(root, source, descriptors, "--stage", "t20-s1681") == 0

    assert json.loads((root / "live.json").read_text()) == {"sets": []}
    assert "t20-s1681: staged, 1 sections, 2 files fetched" in capsys.readouterr().out
    layers = DirectoryLayers(root)
    assert layers.get("sources", golden["content_hash"]) is None
    assert layers.get("sources", golden["content_hash"], set_id="t20-s1681") is not None

    assert run_sync(root, source, descriptors, "--stage", "absent") == 1


def test_the_report_of_a_set_is_copied_with_it_and_checked_like_a_member(tmp_path, golden, capsys):
    source, root, descriptors = tmp_path / "s3", tmp_path / "box", tmp_path / "sets"
    record = publish.write_set(source, "ch38", "Chapter 38", [golden], {"sections": 1})
    descriptor(descriptors, "ch38", record)

    assert run_sync(root, source, descriptors) == 0

    assert "ch38: live, 1 sections, 3 files fetched" in capsys.readouterr().out
    copied = root / "sets" / "ch38" / "report.json.gz"
    assert copied.read_bytes() == (source / "sets" / "ch38" / "report.json.gz").read_bytes()
    found = DirectoryLayers(root).set_file("ch38", "report")
    assert found is not None and json.loads(gzip.decompress(found.data)) == {"sections": 1}
    assert DirectoryLayers(root).set_file("ch38", "manifest").sha256 == record["sha256"]

    # A report that is not the one the manifest names is fetched again, and a
    # set whose report no source holds is not live.
    copied.write_bytes(b"not the report")
    assert run_sync(root, source, descriptors) == 0
    assert DirectoryLayers(root).set_file("ch38", "report") is not None
    (source / "sets" / "ch38" / "report.json.gz").unlink()
    copied.unlink()
    assert run_sync(root, source, descriptors) == 1
    assert json.loads((root / "live.json").read_text()) == {"sets": []}


def test_a_manifest_cannot_name_a_report_outside_its_set(tmp_path, golden):
    publish.write_set(tmp_path, "ch38", "Chapter 38", [golden], {"sections": 1})
    path = tmp_path / "sets" / "ch38" / "manifest.json.gz"
    manifest = json.loads(gzip.decompress(path.read_bytes()))
    manifest["report"]["key"] = "../../live.json"
    path.write_bytes(packed(manifest))

    assert DirectoryLayers(tmp_path).set_file("ch38", "report") is None
    assert [info.report for info in DirectoryLayers(tmp_path).sets()] == [False]
    with pytest.raises(sync.Failed, match="report"):
        sync.members_of(tmp_path, "ch38")


def test_the_descriptors_in_the_repository_are_ones_the_sync_reads(tmp_path):
    """Every committed descriptor parses, and each set it publishes names a
    manifest by a digest."""
    for set_id, sha256 in sync.published(REPO_ROOT / "provenance" / "sets"):
        assert store._SET_ID.fullmatch(set_id) and store._HASH.fullmatch(sha256)


def test_a_source_that_cannot_be_read_leaves_the_set_out(tmp_path, golden, monkeypatch, capsys):
    """An S3 source is read with `aws s3 cp`. With the command failing, or
    absent, the set is not live and the sync says which file it could not get."""
    source, descriptors = tmp_path / "s3", tmp_path / "sets"
    descriptor(descriptors, "t20-s1681", publish.write_set(source, "t20-s1681", "S", [golden]))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    aws = bin_dir / "aws"
    aws.write_text("#!/bin/sh\necho 'fatal error: An error occurred (403)' >&2\nexit 1\n", encoding="utf-8")
    aws.chmod(0o755)

    monkeypatch.setenv("PATH", str(bin_dir))
    assert run_sync(tmp_path / "box", "s3://bucket/usc/layers/v1", descriptors) == 1
    assert "sets/t20-s1681/manifest.json.gz: fatal error: An error occurred (403)" in capsys.readouterr().err
    assert json.loads((tmp_path / "box" / "live.json").read_text()) == {"sets": []}

    monkeypatch.setenv("PATH", str(tmp_path / "nowhere"))
    assert run_sync(tmp_path / "box2", "s3://bucket/usc/layers/v1", descriptors) == 1
    assert "t20-s1681: not live" in capsys.readouterr().err


def test_an_s3_source_is_read_one_key_at_a_time(tmp_path, golden, monkeypatch):
    """A stand-in `aws` that copies from a directory: the sync asks for the
    manifest and each object by its full address under the prefix."""
    source, descriptors = tmp_path / "s3", tmp_path / "sets"
    descriptor(descriptors, "t20-s1681", publish.write_set(source, "t20-s1681", "S", [golden]))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    aws = bin_dir / "aws"
    aws.write_text(
        "#!/bin/sh\n"
        'echo "$@" >> "$CALLS"\n'
        'key="${4#s3://bucket/usc/layers/v1/}"\n'
        'exec /bin/cp "$SOURCE/$key" "$5"\n',
        encoding="utf-8",
    )
    aws.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.setenv("SOURCE", str(source))
    monkeypatch.setenv("CALLS", str(tmp_path / "calls"))

    assert run_sync(tmp_path / "box", "s3://bucket/usc/layers/v1/", descriptors) == 0

    calls = (tmp_path / "calls").read_text().splitlines()
    assert len(calls) == 2
    assert calls[0].startswith("s3 cp --only-show-errors s3://bucket/usc/layers/v1/sets/t20-s1681/manifest.json.gz ")
    assert "s3://bucket/usc/layers/v1/objects/sources/" in calls[1]
    assert DirectoryLayers(tmp_path / "box").get("sources", golden["content_hash"]) is not None


def test_a_file_is_taken_from_the_first_source_that_has_it(tmp_path, golden, capsys):
    """`--from` twice: the repository's store, then the bucket. A set one
    source holds is made live from it, and a set the first lacks comes from
    the second."""
    first, second = tmp_path / "store", tmp_path / "s3"
    root, descriptors = tmp_path / "box", tmp_path / "sets"
    descriptor(descriptors, "in-git", publish.write_set(first, "in-git", "A", [golden]))
    other = another(golden, "ab" * 32)
    descriptor(descriptors, "in-s3", publish.write_set(second, "in-s3", "B", [other]))

    status = sync.main(
        ["--root", str(root), "--from", str(first), "--from", str(second), "--sets", str(descriptors)]
    )

    assert status == 0
    out = capsys.readouterr().out
    assert "in-git: live, 1 sections, 2 files fetched" in out
    assert "in-s3: live, 1 sections, 2 files fetched" in out
    layers = DirectoryLayers(root)
    assert layers.get("sources", golden["content_hash"]) is not None
    assert layers.get("sources", "ab" * 32) is not None


def test_a_source_whose_copy_is_not_the_published_file_is_passed_over(tmp_path, golden):
    first, second = tmp_path / "store", tmp_path / "s3"
    root, descriptors = tmp_path / "box", tmp_path / "sets"
    record = publish.write_set(second, "t20-s1681", "S", [golden])
    descriptor(descriptors, "t20-s1681", record)
    key = publish.read_manifest(second, "t20-s1681")["members"][0]["key"]
    (first / key).parent.mkdir(parents=True)
    (first / key).write_bytes(b"not the layer")

    status = sync.main(
        ["--root", str(root), "--from", str(first), "--from", str(second), "--sets", str(descriptors)]
    )

    assert status == 0
    assert (root / key).read_bytes() == packed(golden)


def held_sets() -> dict[str, dict]:
    """The descriptors with a `published` member whose manifest the repository's store holds."""
    held = REPO_ROOT / "provenance" / "store"
    found = {}
    for path in sorted((REPO_ROOT / "provenance" / "sets").glob("*.json")):
        described = json.loads(path.read_text(encoding="utf-8"))
        if "published" in described and (held / described["published"]["manifest"]).exists():
            found[described["id"]] = described
    return found


def test_the_store_the_repository_holds_is_the_sets_its_descriptors_publish(tmp_path):
    """`provenance/store` holds sets in the published layout (ADR-0103,
    ADR-0106). Each one's descriptor names its manifest by digest, every file
    is the one its manifest names, the store holds no other file, and a sync
    from the store alone makes them live with no bucket read."""
    held = REPO_ROOT / "provenance" / "store"
    described = held_sets()
    assert "demo-hand" in described

    expected: set[str] = set()
    sections: dict[str, int] = {}
    for set_id, descriptor_file in described.items():
        manifest_key = f"sets/{set_id}/manifest.json.gz"
        assert descriptor_file["published"]["manifest"] == manifest_key
        manifest_bytes = (held / manifest_key).read_bytes()
        assert hashlib.sha256(manifest_bytes).hexdigest() == descriptor_file["published"]["sha256"]
        manifest = publish.read_manifest(held, set_id)
        expected.add(manifest_key)
        for member in [*manifest["members"], *([manifest["report"]] if "report" in manifest else [])]:
            data = (held / member["key"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == member["sha256"]
            assert len(data) == member["bytes"]
            expected.add(member["key"])
        for member in manifest["members"]:
            layer = json.loads(gzip.decompress((held / member["key"]).read_bytes()))
            assert layer_format.validate(layer) == []
            assert layer["content_hash"] == member["content_hash"]
        # A descriptor lists a section by its citation, or by its identifier.
        listed = {" ".join(entry.replace("–", "-").split()) for entry in descriptor_file["sections"]}
        for member in manifest["members"]:
            assert member["citation"].replace("–", "-") in listed or member["identifier"] in descriptor_file["sections"]
        sections[set_id] = len(manifest["members"])
    stored = {path.relative_to(held).as_posix() for path in held.rglob("*") if path.is_file()}
    assert stored == expected

    root = tmp_path / "box"
    assert sync.main(["--root", str(root), "--from", str(held)]) == 0
    assert {info.id: (info.live, info.sections) for info in DirectoryLayers(root).sets()} == {
        set_id: (True, count) for set_id, count in sections.items()
    }


def test_the_hand_set_is_the_fixture_layers():
    """`demo-hand` is the fixture layers in their one byte form."""
    held = REPO_ROOT / "provenance" / "store"
    fixtures = REPO_ROOT / "tests" / "fixtures" / "layers"
    layers = {
        layer["content_hash"]: layer
        for layer in (json.loads(path.read_text(encoding="utf-8")) for path in sorted(fixtures.glob("*.layer.json")))
    }
    descriptor_file = json.loads((REPO_ROOT / "provenance" / "sets" / "demo-hand.json").read_text())

    manifest = publish.read_manifest(held, "demo-hand")
    assert {member["content_hash"] for member in manifest["members"]} == set(layers)
    for member in manifest["members"]:
        assert gzip.decompress((held / member["key"]).read_bytes()) == layer_format.canonical(
            layers[member["content_hash"]]
        )
    assert sorted(descriptor_file["sections"]) == sorted(layer["citation"] for layer in layers.values())


def test_a_set_built_in_a_session_says_so_in_its_report():
    """A set the store holds with a report names the transport that answered
    its requests, how many answers each step read, and every section's outcome.
    A section asked in parts has an attribution answer for each part (ADR-0132)."""
    held = REPO_ROOT / "provenance" / "store"
    for set_id, descriptor_file in held_sets().items():
        manifest = publish.read_manifest(held, set_id)
        if "report" not in manifest:
            continue
        report = json.loads(gzip.decompress((held / manifest["report"]["key"]).read_bytes()))
        assert report["set"] == set_id
        assert report["sections"] == len(descriptor_file["sections"])
        assert report["passed"] == len(manifest["members"])
        assert report["passed"] + report["held"] == report["sections"]
        if report.get("method") == "carried":
            # A set of layers carried to a newer version (ADR-0141) asked no
            # model: each section names the layer it was carried from.
            assert report["held"] == 0
            for entry in report["by_section"].values():
                assert entry["status"] == "passed"
                assert entry["carried_from"]["set"] in held_sets()
            continue
        assert report["priced_as"] in {"session", "batch", "standard"}
        asked = sum(entry.get("parts", 1) for entry in report["by_section"].values())
        assert report["answers"]["attribute"] == asked
        held_back = [entry for entry in report["by_section"].values() if entry["status"] != "passed"]
        assert all(entry["held_for"] for entry in held_back)


# ------------------------------------------------- the routes, no database


@pytest.fixture()
def site(tmp_path, golden):
    """The app over a directory holding the golden layer live, a second build
    of it staged, and two more staged sets, one with the report of its build."""
    from fastapi.testclient import TestClient

    from main import app

    record = publish.write_set(tmp_path, "t20-s1681", "20 U.S.C. 1681", [golden])
    publish.write_set(tmp_path, "t20-s1681-b", "20 U.S.C. 1681, built again", [rebuilt(golden)])
    publish.write_set(tmp_path, "staged-only", "Another section", [another(golden, "ab" * 32)])
    publish.write_set(tmp_path, "built-here", "A set with its report", [another(golden, "cd" * 32)], REPORT)
    make_live(tmp_path, ("t20-s1681", record))
    store.set_layers_for_tests(DirectoryLayers(tmp_path))
    try:
        with TestClient(app) as client:
            yield client
    finally:
        store.set_layers_for_tests(None)


REPORT = {"set": "built-here", "sections": 1, "passed": 1, "held": 0, "by_section": {"t20-s1681": {"status": "passed"}}}


def version_of(layer: dict) -> str:
    return hashlib.sha256(packed(layer)).hexdigest()[:16]


def test_the_sets_are_listed(site):
    response = site.get("/api/v1/layers")

    assert response.status_code == 200
    body = response.json()
    assert body["kinds"] == ["sources"]
    assert [(entry["id"], entry["title"], entry["layer"], entry["sections"], entry["live"]) for entry in body["sets"]] == [
        ("t20-s1681", "20 U.S.C. 1681", "sources", 1, True),
        ("built-here", "A set with its report", "sources", 1, False),
        ("staged-only", "Another section", "sources", 1, False),
        ("t20-s1681-b", "20 U.S.C. 1681, built again", "sources", 1, False),
    ]
    assert response.headers["cache-control"] == "public, max-age=300"


def test_a_listed_set_names_its_manifest_by_address_and_digest(site, tmp_path):
    listed = {entry["id"]: entry for entry in site.get("/api/v1/layers").json()["sets"]}

    live = listed["t20-s1681"]
    on_disk = (tmp_path / "sets" / "t20-s1681" / "manifest.json.gz").read_bytes()
    assert live["sha256"] == hashlib.sha256(on_disk).hexdigest()
    assert live["manifest"] == "/api/v1/layers/sets/t20-s1681/manifest"
    assert live["report"] is None
    assert listed["built-here"]["report"] == "/api/v1/layers/sets/built-here/report"


def test_a_sets_manifest_is_served_as_the_bytes_that_were_published(site, tmp_path, golden):
    on_disk = (tmp_path / "sets" / "t20-s1681" / "manifest.json.gz").read_bytes()
    digest = hashlib.sha256(on_disk).hexdigest()

    response = site.get("/api/v1/layers/sets/t20-s1681/manifest")

    assert response.status_code == 200
    assert response.headers["etag"] == f'"{digest}"'
    assert response.headers["cache-control"] == "public, max-age=300"
    manifest = response.json()
    assert manifest["format"] == "usc-layer-set/1" and manifest["built"] == [golden["built"]]
    assert [member["identifier"] for member in manifest["members"]] == ["/us/usc/t20/s1681"]
    raw = site.get("/api/v1/layers/sets/t20-s1681/manifest", headers={"Accept-Encoding": "gzip"})
    assert raw.headers["content-encoding"] == "gzip"
    again = site.get("/api/v1/layers/sets/t20-s1681/manifest", headers={"If-None-Match": f'"{digest}"'})
    assert again.status_code == 304
    # A staged set's manifest is served too: it is how a staged set is recorded.
    assert site.get("/api/v1/layers/sets/staged-only/manifest").status_code == 200


def test_the_report_of_a_sets_build_is_served_when_the_manifest_names_it(site, tmp_path):
    response = site.get("/api/v1/layers/sets/built-here/report")

    assert response.status_code == 200
    assert response.json() == REPORT
    on_disk = (tmp_path / "sets" / "built-here" / "report.json.gz").read_bytes()
    assert response.headers["etag"] == f'"{hashlib.sha256(on_disk).hexdigest()}"'

    # A set written without a report has none, and a file that is not the one
    # the manifest names is not served.
    assert site.get("/api/v1/layers/sets/t20-s1681/report").status_code == 404
    (tmp_path / "sets" / "built-here" / "report.json.gz").write_bytes(packed({"sections": 99}))
    assert site.get("/api/v1/layers/sets/built-here/report").status_code == 404
    assert site.get("/api/v1/layers/sets/built-here/descriptor").status_code == 404
    assert site.get("/api/v1/layers/sets/absent/manifest").status_code == 404


def test_a_layer_is_served_as_the_bytes_that_were_published(site, golden):
    data = packed(golden)
    url = f"/api/v1/layers/sources/version/{golden['content_hash']}"

    with site.stream("GET", url, headers={"Accept-Encoding": "gzip"}) as response:
        raw = b"".join(response.iter_raw())
    assert response.status_code == 200
    assert raw == data
    assert response.headers["content-encoding"] == "gzip"
    assert response.headers["content-type"] == "application/json"
    assert response.headers["etag"] == f'"{hashlib.sha256(data).hexdigest()}"'
    assert response.headers["vary"] == "Accept-Encoding"
    assert response.headers["x-layer-version"] == version_of(golden)
    assert response.headers["x-layer-set"] == "t20-s1681"

    plain = site.get(url, headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers
    assert plain.content == layer_format.canonical(golden)
    assert plain.json() == golden


def test_a_layer_is_immutable_only_at_the_address_that_names_its_version(site, golden):
    url = f"/api/v1/layers/sources/version/{golden['content_hash']}"

    assert site.get(url).headers["cache-control"] == "public, max-age=300"
    assert site.get(f"{url}?v={'0' * 16}").headers["cache-control"] == "public, max-age=300"
    pinned = site.get(f"{url}?v={version_of(golden)}")
    assert pinned.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert pinned.json() == golden


def test_a_layer_a_client_already_holds_is_a_304(site, golden):
    url = f"/api/v1/layers/sources/version/{golden['content_hash']}"
    etag = site.get(url).headers["etag"]

    again = site.get(url, headers={"If-None-Match": etag})

    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["etag"] == etag
    assert site.get(url, headers={"If-None-Match": '"other"'}).status_code == 200


def test_a_staged_set_is_served_only_to_a_request_that_names_it(site, golden):
    url = f"/api/v1/layers/sources/version/{golden['content_hash']}"

    staged = site.get(f"{url}?set=t20-s1681-b")
    assert staged.status_code == 200
    assert staged.json() == rebuilt(golden)
    assert staged.headers["x-layer-set"] == "t20-s1681-b"
    assert staged.headers["x-layer-version"] == version_of(rebuilt(golden))
    assert site.get(url).json() == golden

    only = f"/api/v1/layers/sources/version/{'ab' * 32}"
    assert site.get(only).status_code == 404
    assert site.get(f"{only}?set=staged-only").status_code == 200


@pytest.mark.parametrize(
    "path",
    [
        f"/api/v1/layers/sources/version/{'cd' * 32}",
        "/api/v1/layers/sources/version/not-a-hash",
        f"/api/v1/layers/definitions/version/{'ab' * 32}",
        f"/api/v1/layers/sources/version/{'ab' * 32}?set=absent",
        f"/api/v1/layers/sources/version/{'ab' * 32}?set=../staged-only",
    ],
)
def test_what_is_not_there_is_a_404_that_says_so(site, path):
    response = site.get(path)

    assert response.status_code == 404
    assert response.json()["detail"]


def test_the_layer_routes_are_rate_limited(site, golden):
    url = f"/api/v1/layers/sources/version/{golden['content_hash']}"

    statuses = [site.get(url).status_code for _ in range(80)]

    assert 429 in statuses, "the layer route is not rate limited"
    assert statuses[0] == 200


def test_a_site_with_no_layers_answers_with_none(golden):
    from fastapi.testclient import TestClient

    from main import app

    store.set_layers_for_tests(NoLayers())
    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/layers").json() == {"kinds": [], "sets": []}
            missing = client.get(f"/api/v1/layers/sources/version/{golden['content_hash']}")
            assert missing.status_code == 404
    finally:
        store.set_layers_for_tests(None)


# ---------------------------------------- the routes over the loaded corpus

SECTION = "/us/usc/t16/s45f"


@pytest.fixture()
def with_layer(client, tmp_path, golden):
    """A live layer for 16 U.S.C. 45f's text at 119-99. Returns the section
    answer as it was before, and the layer's file."""
    before = client.get(f"/api/v1{SECTION}?release=119-99")
    assert before.status_code == 200
    layer = another(golden, before.json()["content_hash"])
    record = publish.write_set(tmp_path, "t16-s45f", "16 U.S.C. 45f", [layer])
    make_live(tmp_path, ("t16-s45f", record))
    store.set_layers_for_tests(DirectoryLayers(tmp_path))
    try:
        yield before, layer
    finally:
        store.set_layers_for_tests(None)


def test_a_section_with_no_layer_answers_as_it_did(client):
    store.set_layers_for_tests(NoLayers())
    try:
        response = client.get(f"/api/v1{SECTION}?release=119-99")
    finally:
        store.set_layers_for_tests(None)

    body = response.json()
    assert body["layers"] == []
    assert response.headers["etag"] == f'"{body["content_hash"]}"'


def test_a_section_answer_names_its_layers_and_its_etag_carries_their_versions(client, with_layer):
    before, layer = with_layer
    held = before.json()["content_hash"]
    version = version_of(layer)

    response = client.get(f"/api/v1{SECTION}?release=119-99")

    body = response.json()
    assert body["layers"] == [
        {
            "name": "sources",
            "version": version,
            "href": f"/api/v1/layers/sources/version/{held}?v={version}",
        }
    ]
    assert response.headers["etag"] == f'"{held}.{version}"'
    assert {key: value for key, value in body.items() if key != "layers"} == {
        key: value for key, value in before.json().items() if key != "layers"
    }
    # A client holding the answer from before the layer was published gets the
    # new one, and one holding the new one gets a 304.
    stale = client.get(f"/api/v1{SECTION}?release=119-99", headers={"If-None-Match": before.headers["etag"]})
    assert stale.status_code == 200
    fresh = client.get(f"/api/v1{SECTION}?release=119-99", headers={"If-None-Match": response.headers["etag"]})
    assert fresh.status_code == 304

    fetched = client.get(body["layers"][0]["href"])
    assert fetched.status_code == 200
    assert fetched.json() == layer
    assert fetched.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_the_xml_of_a_section_is_the_same_with_a_layer(client, with_layer):
    before, _layer = with_layer

    xml = client.get(f"/api/v1{SECTION}?release=119-99&format=xml")

    assert xml.status_code == 200
    assert xml.text == before.json()["xml"]
    assert xml.headers["etag"] == f'"{before.json()["content_hash"]}"'


def test_a_layer_is_reached_by_the_identifier_of_its_section(client, with_layer):
    _before, layer = with_layer
    version = version_of(layer)

    pinned = client.get(f"/api/v1/layers/sources{SECTION}?release=119-99&v={version}")
    assert pinned.status_code == 200
    assert pinned.json() == layer
    assert pinned.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert pinned.headers["x-release-point"] == "119-99"
    assert pinned.headers["x-layer-version"] == version

    unversioned = client.get(f"/api/v1/layers/sources{SECTION}?release=119-99")
    assert unversioned.headers["cache-control"] == "public, max-age=300"

    provision = client.get(f"/api/v1/layers/sources{SECTION}/c/5?release=119-99")
    assert provision.status_code == 200
    assert provision.json() == layer


def test_a_section_whose_text_has_no_layer_is_a_404_by_identifier(client, with_layer):
    other = client.get("/api/v1/layers/sources/us/usc/t16/s1?release=119-99")
    assert other.status_code == 404
    assert "/us/usc/t16/s1" in other.json()["detail"]

    assert client.get("/api/v1/layers/sources/us/usc/t16/s999999?release=119-99").status_code == 404
    assert client.get("/api/v1/layers/definitions" + SECTION + "?release=119-99").status_code == 404

"""Rebuild the fixture layers (ADR-0101, ADR-0103).

Each `tests/fixtures/layers/{name}.layer.json` is what `provenance.check.build`
makes of the hand-written answer beside it, over the section and the statute
text in `tests/fixtures/layers/cache`. No network and no model:

    uv run python scripts/layer_fixture.py            # write the layers
    uv run python scripts/layer_fixture.py --refresh  # fetch the cache again first

`t20-s1681` is the golden layer. `t16-s1241` is a section of the corpus the
tests load (Title 16), so the reader's view can be run over it in a browser.

`--refresh` reads the two sites and replaces the cached answers, which is how a
fixture follows a new release point; each hand answer is then checked against
the new text by the same build.

The layers are also the set `demo-hand`, the one set whose files are in the
repository (ADR-0103): `provenance/store` holds them in the layout a set is
published in, and `provenance/sets/demo-hand.json` publishes them. The store is
written again only when a layer's content has changed, since gzip's bytes can
differ between machines and the bytes are the layer's version.
"""

from __future__ import annotations

import gzip
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from provenance import layer as layer_format  # noqa: E402
from provenance import publish  # noqa: E402
from provenance.check import build  # noqa: E402
from provenance.collect import collect  # noqa: E402
from provenance.http import Fetcher  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "layers"
CITATION = "20 U.S.C. 1681"
NAME = "t20-s1681"
LAYERS = {NAME: CITATION, "t16-s1241": "16 U.S.C. 1241"}
BUILT = {"prompt": "hand", "model": "none"}

STORE = ROOT / "provenance" / "store"
SET = "demo-hand"
SET_TITLE = "Demonstration sections attributed by hand"
DESCRIPTOR = ROOT / "provenance" / "sets" / f"{SET}.json"


def render(refresh: bool = False, name: str = NAME) -> str:
    """A fixture layer as the committed file holds it."""
    packet = collect(LAYERS[name], Fetcher(FIXTURES / "cache", offline=not refresh))
    answer = json.loads((FIXTURES / f"{name}.answer.json").read_text(encoding="utf-8"))
    built = build(packet, answer, built=BUILT)
    if built.layer is None:
        raise SystemExit(f"the hand answer for {name} no longer fits the section:\n  " + "\n  ".join(built.faults))
    return json.dumps(built.layer, ensure_ascii=False, indent=1) + "\n"


def stored() -> dict[str, bytes]:
    """The canonical bytes of each layer the store holds, by content hash."""
    try:
        members = publish.read_manifest(STORE, SET)["members"]
        return {
            member["content_hash"]: gzip.decompress((STORE / member["key"]).read_bytes())
            for member in members
        }
    except (OSError, ValueError, KeyError, EOFError):
        return {}


def forget() -> None:
    """Take this set's files out of the store. The other sets the store holds
    keep theirs, and a file another set also names stays."""
    try:
        mine = {member["key"] for member in publish.read_manifest(STORE, SET)["members"]}
    except (OSError, ValueError, KeyError, EOFError):
        mine = set()
    for manifest in (STORE / "sets").glob("*/manifest.json.gz"):
        if manifest.parent.name != SET:
            mine -= {member["key"] for member in publish.read_manifest(STORE, manifest.parent.name)["members"]}
    for key in mine:
        (STORE / key).unlink(missing_ok=True)
    shutil.rmtree(STORE / "sets" / SET, ignore_errors=True)


def publish_store(layers: list[dict]) -> bool:
    """Make the store and the set's descriptor hold these layers. False when
    they already do."""
    wanted = {layer["content_hash"]: layer_format.canonical(layer) for layer in layers}
    descriptor = json.loads(DESCRIPTOR.read_text(encoding="utf-8")) if DESCRIPTOR.exists() else {}
    if stored() == wanted and "published" in descriptor:
        return False
    forget()
    record = publish.write_set(STORE, SET, SET_TITLE, layers)
    descriptor = {
        "id": SET,
        "title": SET_TITLE,
        "sections": sorted(layer["citation"] for layer in layers),
        "published": record,
    }
    DESCRIPTOR.write_text(json.dumps(descriptor, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    refresh = "--refresh" in sys.argv[1:]
    if refresh:
        for stale in (FIXTURES / "cache").rglob("*.json"):
            stale.unlink()
    layers = []
    for name in LAYERS:
        out = FIXTURES / f"{name}.layer.json"
        text = render(refresh=refresh, name=name)
        out.write_text(text, encoding="utf-8")
        layers.append(json.loads(text))
        print(f"wrote {out.relative_to(ROOT)}")
    changed = publish_store(layers)
    print(f"{STORE.relative_to(ROOT)}: {'written' if changed else 'unchanged'}")

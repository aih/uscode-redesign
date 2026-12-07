"""A set of layers in the layout it is published and served in (ADR-0102).

    objects/{layer}/{aa}/{content_hash}.{version}.json.gz   one layer file
    sets/{set-id}/manifest.json.gz                          the set's members
    sets/{set-id}/report.json.gz                            the report of the run that built it

`{version}` is the first 16 hexadecimal digits of the file's SHA-256.

`write_set` writes them under a directory. The same tree is what sits under
the S3 prefix and what `deploy/layers-sync.sh` copies to the site's box, where
the API reads it. The manifest names each member's object and the SHA-256 of
its bytes, and the report's when the set has one; the set's descriptor in Git
names the manifest and the SHA-256 of its bytes, so a commit fixes every byte
of the sets it publishes.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from provenance import layer as layer_format

SET_FORMAT = "usc-layer-set/1"

_SET_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")


def object_key(name: str, content_hash: str, sha256: str) -> str:
    return f"objects/{name}/{content_hash[:2]}/{content_hash}.{sha256[:16]}.json.gz"


def manifest_key(set_id: str) -> str:
    return f"sets/{set_id}/manifest.json.gz"


def report_key(set_id: str) -> str:
    return f"sets/{set_id}/report.json.gz"


def write_set(
    root: Path,
    set_id: str,
    title: str,
    layers: Iterable[dict[str, Any]],
    report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Write the layers and the manifest of one set under `root`, with the
    report of the run that built it when there is one, and return what the
    set's descriptor records as `published`.

    Every layer is validated first, and nothing is written when one fails. Two
    layers for one section version are refused."""
    if not _SET_ID.fullmatch(set_id):
        raise ValueError(f"{set_id!r} is not a set id")
    members: list[dict[str, Any]] = []
    files: list[tuple[str, bytes]] = []
    seen: set[tuple[str, str]] = set()
    built: set[tuple[str, str, str]] = set()
    for layer in layers:
        problems = layer_format.validate(layer)
        if problems:
            raise ValueError(f"{layer.get('identifier')}: {'; '.join(problems)}")
        name, content_hash = layer["layer"], layer["content_hash"]
        if (name, content_hash) in seen:
            raise ValueError(f"two {name!r} layers for {layer['identifier']}")
        seen.add((name, content_hash))
        data = layer_format.gzip_bytes(layer_format.canonical(layer))
        sha256 = hashlib.sha256(data).hexdigest()
        key = object_key(name, content_hash, sha256)
        files.append((key, data))
        members.append(
            {
                "layer": name,
                "identifier": layer["identifier"],
                "citation": layer["citation"],
                "content_hash": content_hash,
                "release": layer["release"],
                "key": key,
                "sha256": sha256,
                "bytes": len(data),
            }
        )
        made = layer["built"]
        built.add((made["pipeline"], made["prompt"], made["model"]))
    members.sort(key=lambda member: (member["layer"], member["identifier"], member["content_hash"]))
    kinds = sorted({member["layer"] for member in members})
    manifest: dict[str, Any] = {
        "format": SET_FORMAT,
        "id": set_id,
        "title": title,
        "layer": kinds[0] if len(kinds) == 1 else "",
        "built": [
            {"pipeline": pipeline, "prompt": prompt, "model": model}
            for pipeline, prompt, model in sorted(built)
        ],
        "members": members,
    }
    extra: list[tuple[str, bytes]] = []
    if report is not None:
        data = layer_format.gzip_bytes(layer_format.canonical(report))
        manifest["report"] = {
            "key": report_key(set_id),
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
        }
        extra.append((report_key(set_id), data))
    packed = layer_format.gzip_bytes(layer_format.canonical(manifest))
    for key, data in [*files, *extra, (manifest_key(set_id), packed)]:
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return record_of(manifest, hashlib.sha256(packed).hexdigest())


def record_of(manifest: dict[str, Any], sha256: str) -> dict[str, Any]:
    """What a set's descriptor records as `published`: the set's manifest and
    the SHA-256 of the manifest's file."""
    if manifest.get("format") != SET_FORMAT:
        raise ValueError(f"not a {SET_FORMAT} manifest")
    return {
        "manifest": manifest_key(manifest["id"]),
        "sha256": sha256,
        "sections": len(manifest["members"]),
        "bytes": sum(member["bytes"] for member in manifest["members"]),
        "built": manifest.get("built", []),
    }


def read_manifest(root: Path, set_id: str) -> dict[str, Any]:
    return json.loads(gzip.decompress((root / manifest_key(set_id)).read_bytes()))


def read_layers(root: Path, set_id: str) -> list[dict[str, Any]]:
    """The layers a set's manifest names, read from their objects under `root`."""
    members = read_manifest(root, set_id)["members"]
    return [json.loads(gzip.decompress((root / member["key"]).read_bytes())) for member in members]


def read_report(root: Path, set_id: str) -> dict[str, Any] | None:
    """The report of the run that built a set, where the set has one."""
    held = read_manifest(root, set_id).get("report")
    return json.loads(gzip.decompress((root / held["key"]).read_bytes())) if held else None


def prune(root: Path) -> list[str]:
    """Delete the objects under `root` that no set's manifest there names, and
    return their keys. A set written again leaves the objects of the layers
    that changed; this is for a store kept in Git, and never for the S3
    prefix, where a staged set's objects are named by no manifest in Git."""
    named = {
        member["key"]
        for manifest in (root / "sets").glob("*/manifest.json.gz")
        for member in read_manifest(root, manifest.parent.name)["members"]
    }
    removed = []
    for held in sorted((root / "objects").rglob("*.json.gz")):
        key = held.relative_to(root).as_posix()
        if key not in named:
            held.unlink()
            removed.append(key)
    return removed

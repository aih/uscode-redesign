"""Layer files: data laid over a section's text (ADR-0101, ADR-0102).

A layer is one gzip-compressed JSON document per section version, named by the
section's `content_hash`. Layers are published in sets. This module answers
three questions from a directory on local disk and nothing else: which layers
exist for a section version, what one layer's bytes are, and which sets the
directory holds.

The directory mirrors the S3 prefix the files are published under:

    live.json                                             the live sets
    sets/{set-id}/manifest.json.gz                        the members of one set
    sets/{set-id}/report.json.gz                          the report of its build, when the manifest names one
    objects/{layer}/{aa}/{content_hash}.{version}.json.gz one layer file

`{version}` is the first 16 hexadecimal digits of the file's SHA-256, so a
second build of one section version is a second file. `live.json` is
`{"sets": [{"id": …, "sha256": …}]}`: each live set and the SHA-256 of its
manifest's bytes. `deploy/layers-sync.sh` fills the directory during a deploy
and writes `live.json` last. A set named there, whose manifest has that
digest, is *live*. A set whose manifest is on disk and which `live.json` does
not name is *staged*: it is served only to a request that names it.

No database, no network, and no parsing of a layer's content: the bytes that
were published are the bytes that are served.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from db.config import settings

SET_FORMAT = "usc-layer-set/1"

#: How long an index is trusted before the directory is looked at again.
RECHECK_SECONDS = 5.0

_SET_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_HASH = re.compile(r"[0-9a-f]{64}")
_LAYER = re.compile(r"[a-z][a-z0-9-]{0,31}")


@dataclass(frozen=True)
class LayerRef:
    """A layer that exists for a section version."""

    name: str
    """The kind of layer: `sources`."""

    version: str
    """The first 16 hexadecimal digits of the file's SHA-256. A different file
    for the same section version has a different version."""

    set_id: str


@dataclass(frozen=True)
class LayerMember:
    """A layer a live set holds, as the set's manifest names it."""

    name: str
    identifier: str
    """The section the layer was built for."""

    content_hash: str
    """The text of that section the layer lies over."""

    version: str
    set_id: str
    release: str
    """The label of the release point whose text the layer was built over."""


@dataclass(frozen=True)
class LayerObject:
    """One layer file, as published."""

    name: str
    content_hash: str
    version: str
    sha256: str
    set_id: str
    data: bytes
    """The gzip-compressed JSON, byte for byte."""


@dataclass(frozen=True)
class LayerSet:
    id: str
    title: str
    layer: str
    sections: int
    live: bool
    sha256: str = ""
    """The SHA-256 of the set's manifest file."""

    report: bool = False
    """Whether the manifest names the report of the set's build."""


@dataclass(frozen=True)
class SetFile:
    """A set's manifest or the report of its build, as published."""

    set_id: str
    kind: str
    sha256: str
    data: bytes
    """The gzip-compressed JSON, byte for byte."""


SET_FILES = ("manifest", "report")


class LayersRepository(Protocol):
    def available(self, content_hash: str) -> tuple[LayerRef, ...]:
        """The layers live sets hold for this section version, by name."""
        ...

    def get(self, name: str, content_hash: str, *, set_id: str | None = None) -> LayerObject | None:
        """One layer's file. From the live sets, or from the set named, live or
        staged. `None` when there is none or its bytes are not what its set's
        manifest says they are."""
        ...

    def sets(self) -> tuple[LayerSet, ...]:
        """Every set on disk, live ones first, each group by id."""
        ...

    def set_file(self, set_id: str, kind: str) -> SetFile | None:
        """A set's `manifest`, or the `report` of its build when the manifest
        names one. `None` when the file is not the one its digest names."""
        ...

    def members(self, name: str) -> Mapping[str, tuple[LayerMember, ...]]:
        """The layers of one kind in the live sets, by the identifier of the
        section each was built for. A section has one member for each text of
        it that has a layer, in the order of the sets that supply them."""
        ...

    def state(self) -> str:
        """A name for the live sets as they are now. It changes when a set
        becomes live, stops being live, or is published again."""
        ...


class NoLayers:
    """What the site has when `LAYERS_DIR` is not set."""

    def available(self, content_hash: str) -> tuple[LayerRef, ...]:
        return ()

    def get(self, name: str, content_hash: str, *, set_id: str | None = None) -> LayerObject | None:
        return None

    def sets(self) -> tuple[LayerSet, ...]:
        return ()

    def set_file(self, set_id: str, kind: str) -> SetFile | None:
        return None

    def members(self, name: str) -> Mapping[str, tuple[LayerMember, ...]]:
        return {}

    def state(self) -> str:
        return "none"


@dataclass(frozen=True)
class _Member:
    name: str
    content_hash: str
    key: str
    sha256: str
    set_id: str
    identifier: str = ""
    release: str = ""

    @property
    def ref(self) -> LayerRef:
        return LayerRef(self.name, self.sha256[:16], self.set_id)

    @property
    def member(self) -> LayerMember:
        return LayerMember(
            self.name, self.identifier, self.content_hash, self.sha256[:16], self.set_id, self.release
        )


@dataclass(frozen=True)
class _Manifest:
    info: LayerSet
    members: dict[tuple[str, str], _Member]
    """By (layer name, content hash)."""

    report: str | None = None
    """The SHA-256 of the report file the manifest names."""


@dataclass(frozen=True)
class _State:
    """The live sets as of one `live.json`."""

    stamp: tuple[int, int] | None
    live: dict[str, _Manifest]
    index: dict[tuple[str, str], _Member]
    by_hash: dict[str, tuple[LayerRef, ...]]
    by_identifier: dict[str, dict[str, tuple[LayerMember, ...]]]
    """By layer name, then by the identifier a manifest gives its member."""

    name: str
    """The digest of the live sets' ids and manifest digests."""


_EMPTY = _State(None, {}, {}, {}, {}, hashlib.sha256(b"").hexdigest()[:16])


class DirectoryLayers:
    """Layers read from a directory. The index of live sets is held in memory
    and rebuilt when `live.json` changes."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._lock = threading.Lock()
        self._checked: float | None = None
        self._state = _EMPTY
        self._staged: dict[str, tuple[tuple[int, int], _Manifest]] = {}

    # ---------------------------------------------------------------- reading

    def available(self, content_hash: str) -> tuple[LayerRef, ...]:
        return self._current().by_hash.get(content_hash, ())

    def get(self, name: str, content_hash: str, *, set_id: str | None = None) -> LayerObject | None:
        if not _LAYER.fullmatch(name) or not _HASH.fullmatch(content_hash):
            return None
        if set_id is None:
            member = self._current().index.get((name, content_hash))
        else:
            manifest = self._set(set_id)
            member = manifest.members.get((name, content_hash)) if manifest else None
        if member is None:
            return None
        try:
            data = (self.root / member.key).read_bytes()
        except OSError:
            return None
        if hashlib.sha256(data).hexdigest() != member.sha256:
            return None
        return LayerObject(name, content_hash, member.sha256[:16], member.sha256, member.set_id, data)

    def sets(self) -> tuple[LayerSet, ...]:
        found = {set_id: manifest.info for set_id, manifest in self._current().live.items()}
        base = self.root / "sets"
        if base.is_dir():
            for entry in sorted(base.iterdir()):
                if entry.name in found or not _SET_ID.fullmatch(entry.name):
                    continue
                manifest = self._set(entry.name)
                if manifest is not None:
                    found[entry.name] = manifest.info
        return tuple(sorted(found.values(), key=lambda info: (not info.live, info.id)))

    def set_file(self, set_id: str, kind: str) -> SetFile | None:
        manifest = self._set(set_id)
        if manifest is None or kind not in SET_FILES:
            return None
        if kind == "manifest":
            path, digest = self._manifest_path(set_id), manifest.info.sha256
        elif manifest.report is not None:
            path, digest = self.root / report_key(set_id), manifest.report
        else:
            return None
        try:
            data = path.read_bytes()
        except OSError:
            return None
        if hashlib.sha256(data).hexdigest() != digest:
            return None
        return SetFile(set_id, kind, digest, data)

    def members(self, name: str) -> Mapping[str, tuple[LayerMember, ...]]:
        return self._current().by_identifier.get(name, {})

    def state(self) -> str:
        return self._current().name

    # ----------------------------------------------------------------- index

    def _current(self) -> _State:
        """The live sets, looked at again at most every `RECHECK_SECONDS`."""
        now = time.monotonic()
        if self._checked is not None and now - self._checked < RECHECK_SECONDS:
            return self._state
        with self._lock:
            stamp = _stamp(self.root / "live.json")
            if self._checked is None or stamp != self._state.stamp:
                self._state = self._read_live(stamp)
                self._staged.clear()
            self._checked = now
            return self._state

    def _read_live(self, stamp: tuple[int, int] | None) -> _State:
        live: dict[str, _Manifest] = {}
        for set_id, sha256 in self._live_sets():
            manifest = self._read_manifest(set_id, live=True, sha256=sha256)
            if manifest is not None:
                live[set_id] = manifest
        index: dict[tuple[str, str], _Member] = {}
        for set_id in sorted(live):
            # Where two live sets hold one section version, the set that sorts
            # last supplies it.
            index.update(live[set_id].members)
        by_hash: dict[str, list[LayerRef]] = {}
        by_identifier: dict[str, dict[str, list[LayerMember]]] = {}
        for (name, content_hash), member in sorted(index.items()):
            by_hash.setdefault(content_hash, []).append(member.ref)
            if member.identifier:
                by_identifier.setdefault(name, {}).setdefault(member.identifier, []).append(member.member)
        digest = hashlib.sha256()
        for set_id in sorted(live):
            digest.update(f"{set_id}:{live[set_id].info.sha256}\n".encode())
        return _State(
            stamp,
            live,
            index,
            {held: tuple(refs) for held, refs in by_hash.items()},
            {
                name: {
                    identifier: tuple(sorted(members, key=lambda member: member.set_id))
                    for identifier, members in found.items()
                }
                for name, found in by_identifier.items()
            },
            digest.hexdigest()[:16],
        )

    def _live_sets(self) -> list[tuple[str, str]]:
        """(set id, manifest digest) for each set `live.json` names."""
        try:
            listed = json.loads((self.root / "live.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        entries = listed.get("sets") if isinstance(listed, dict) else None
        found = []
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict):
                continue
            set_id, sha256 = entry.get("id"), entry.get("sha256")
            if not (isinstance(set_id, str) and _SET_ID.fullmatch(set_id)):
                continue
            if not (isinstance(sha256, str) and _HASH.fullmatch(sha256)):
                continue
            found.append((set_id, sha256))
        return found

    def _set(self, set_id: str) -> _Manifest | None:
        """A set by id, live or staged."""
        if not _SET_ID.fullmatch(set_id):
            return None
        state = self._current()
        if set_id in state.live:
            return state.live[set_id]
        stamp = _stamp(self._manifest_path(set_id))
        if stamp is None:
            return None
        held = self._staged.get(set_id)
        if held is not None and held[0] == stamp:
            return held[1]
        manifest = self._read_manifest(set_id, live=False)
        if manifest is not None:
            self._staged[set_id] = (stamp, manifest)
        return manifest

    def _manifest_path(self, set_id: str) -> Path:
        return self.root / "sets" / set_id / "manifest.json.gz"

    def _read_manifest(self, set_id: str, *, live: bool, sha256: str | None = None) -> _Manifest | None:
        """A set's manifest. With a digest, only the file that has it."""
        try:
            packed = self._manifest_path(set_id).read_bytes()
            digest = hashlib.sha256(packed).hexdigest()
            if sha256 is not None and digest != sha256:
                return None
            document = json.loads(gzip.decompress(packed))
        except (OSError, ValueError, EOFError):
            return None
        if not isinstance(document, dict) or document.get("format") != SET_FORMAT:
            return None
        if document.get("id") != set_id:
            return None
        members: dict[tuple[str, str], _Member] = {}
        for entry in document.get("members") or []:
            member = _member(entry, set_id)
            if member is not None:
                members[(member.name, member.content_hash)] = member
        report = document.get("report")
        named = (
            report["sha256"]
            if isinstance(report, dict)
            # The key is fixed by the set's id, as a member's is by its hashes.
            and report.get("key") == report_key(set_id)
            and isinstance(report.get("sha256"), str)
            and _HASH.fullmatch(report["sha256"])
            else None
        )
        info = LayerSet(
            id=set_id,
            title=str(document.get("title") or set_id),
            layer=str(document.get("layer") or ""),
            sections=len(members),
            live=live,
            sha256=digest,
            report=named is not None,
        )
        return _Manifest(info, members, named)


def _member(entry: object, set_id: str) -> _Member | None:
    if not isinstance(entry, dict):
        return None
    name, content_hash = entry.get("layer"), entry.get("content_hash")
    key, digest = entry.get("key"), entry.get("sha256")
    if not (isinstance(name, str) and _LAYER.fullmatch(name)):
        return None
    if not (isinstance(content_hash, str) and _HASH.fullmatch(content_hash)):
        return None
    if not (isinstance(digest, str) and _HASH.fullmatch(digest)):
        return None
    # The key is fixed by the layer, the hash and the digest, so a manifest
    # cannot name a file outside the directory.
    if key != object_key(name, content_hash, digest):
        return None
    identifier, release = entry.get("identifier"), entry.get("release")
    return _Member(
        name,
        content_hash,
        key,
        digest,
        set_id,
        identifier if isinstance(identifier, str) else "",
        release if isinstance(release, str) else "",
    )


def object_key(name: str, content_hash: str, sha256: str) -> str:
    """Where a layer file sits under the directory and under the S3 prefix."""
    return f"objects/{name}/{content_hash[:2]}/{content_hash}.{sha256[:16]}.json.gz"


def report_key(set_id: str) -> str:
    """Where the report of a set's build sits."""
    return f"sets/{set_id}/report.json.gz"


def _stamp(path: Path) -> tuple[int, int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size)


_layers: LayersRepository | None = None
_layers_lock = threading.Lock()


def get_layers() -> LayersRepository:
    """The process's layer store. Wired into FastAPI as a dependency."""
    global _layers
    if _layers is None:
        with _layers_lock:
            if _layers is None:
                root = settings.layers_dir
                _layers = DirectoryLayers(root) if root else NoLayers()
    return _layers


def set_layers_for_tests(layers: LayersRepository | None) -> None:
    """Install a store, or `None` to build one from the settings again. Tests only."""
    global _layers
    with _layers_lock:
        _layers = layers

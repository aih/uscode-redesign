#!/usr/bin/env python3
"""Bring the published layer sets onto this machine and say which are live.

    python3 -I deploy/layers_sync.py --root /var/lib/uscode/layers \\
        --from s3://uscode-mirror-dreamproit/usc/layers/v1

A set is published by a descriptor in `provenance/sets/` that has a
`published` member: the key of the set's manifest and the SHA-256 of its
bytes. For each such set this checks the manifest under `--root` against that
digest and each object the manifest names against its own, fetches from
`--from` whatever is missing or differs, and checks what it fetched. A
manifest that names the report of the set's build has that file checked and
fetched in the same way. A set whose every file matches is live. `live.json` under `--root` is then replaced
with the live sets, and the API serves those (`storage/layers.py`, ADR-0102).

`--from` is an `s3://bucket/prefix`, read with `aws s3 cp`, or a directory. It
may be given more than once: a file is taken from the first source that has
it. `deploy/layers-sync.sh` names `provenance/store` first, the sets whose
files are in the repository (ADR-0103), and the S3 prefix second. With no
published set nothing is fetched and `live.json` lists none.
`--stage ID` fetches a set by id without a descriptor and leaves it out of
`live.json`: the API serves it to a request that names it.

Exits 1 when a published set could not be made live. The sets that could are
live all the same. Standard library only: it runs on the box's own Python.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SET_FORMAT = "usc-layer-set/1"
_SET_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_HASH = re.compile(r"[0-9a-f]{64}")
_LAYER = re.compile(r"[a-z][a-z0-9-]{0,31}")


class Failed(Exception):
    pass


def digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def copy(source: str, key: str, partial: Path) -> None:
    """Copy `key` from one source to `partial`."""
    if source.startswith("s3://"):
        try:
            done = subprocess.run(
                ["aws", "s3", "cp", "--only-show-errors", f"{source.rstrip('/')}/{key}", str(partial)],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as error:
            raise Failed(f"{key}: {error}") from error
        if done.returncode != 0:
            said = (done.stderr or done.stdout).strip().splitlines()
            raise Failed(f"{key}: {said[-1] if said else 'aws s3 cp failed'}")
        return
    try:
        shutil.copyfile(Path(source) / key, partial)
    except OSError as error:
        raise Failed(f"{key}: {error}") from error


def fetch(sources: list[str], key: str, target: Path, sha256: str | None = None) -> None:
    """Copy `key` to `target` from the first source that has it, by way of a
    file beside it. With a digest, a source's copy counts only when it is the
    file the digest names."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=".fetch-")
    os.close(handle)
    partial = Path(name)
    problem: Failed | None = None
    try:
        for source in sources:
            try:
                copy(source, key, partial)
            except Failed as error:
                problem = error
                continue
            if sha256 is not None and digest(partial) != sha256:
                problem = Failed(f"{key}: what was fetched is not the file its digest names")
                continue
            os.replace(partial, target)
            return
        raise problem or Failed(f"{key}: no source to fetch it from")
    finally:
        partial.unlink(missing_ok=True)


def ensure(root: Path, sources: list[str], key: str, sha256: str | None) -> bool:
    """Make `root/key` the file with this digest. True when it was fetched. A
    file on disk that is not the file its digest names is removed when no
    source has the right one."""
    target = root / key
    if sha256 is not None and digest(target) == sha256:
        return False
    try:
        fetch(sources, key, target, sha256)
    except Failed:
        if sha256 is not None:
            target.unlink(missing_ok=True)
        raise
    return True


def object_key(name: str, content_hash: str, sha256: str) -> str:
    return f"objects/{name}/{content_hash[:2]}/{content_hash}.{sha256[:16]}.json.gz"


def report_key(set_id: str) -> str:
    return f"sets/{set_id}/report.json.gz"


def members_of(root: Path, set_id: str) -> list[dict[str, str]]:
    """The files a set's manifest names: its layer files, and the report of its
    build when it has one."""
    key = f"sets/{set_id}/manifest.json.gz"
    try:
        manifest = json.loads(gzip.decompress((root / key).read_bytes()))
    except (OSError, ValueError, EOFError) as error:
        raise Failed(f"{key}: {error}") from error
    if not isinstance(manifest, dict) or manifest.get("format") != SET_FORMAT or manifest.get("id") != set_id:
        raise Failed(f"{key}: not the manifest of set {set_id!r}")
    report = manifest.get("report")
    if report is not None:
        ok = (
            isinstance(report, dict)
            and report.get("key") == report_key(set_id)
            and _HASH.fullmatch(str(report.get("sha256", "")))
        )
        if not ok:
            raise Failed(f"{key}: the report is not this set's report file")
    members = manifest.get("members")
    if not isinstance(members, list):
        raise Failed(f"{key}: no members")
    for member in members:
        ok = (
            isinstance(member, dict)
            and _LAYER.fullmatch(str(member.get("layer", "")))
            and _HASH.fullmatch(str(member.get("content_hash", "")))
            and _HASH.fullmatch(str(member.get("sha256", "")))
            and member.get("key") == object_key(member["layer"], member["content_hash"], member["sha256"])
        )
        if not ok:
            raise Failed(f"{key}: a member is not a layer file's entry")
    return members + ([{"key": report["key"], "sha256": report["sha256"], "report": True}] if report else [])


def sync_set(root: Path, sources: list[str], set_id: str, sha256: str | None) -> tuple[int, int]:
    """(members, files fetched). Raises `Failed` when the set is not whole."""
    key = f"sets/{set_id}/manifest.json.gz"
    fetched = 0
    if sha256 is None:
        fetch(sources, key, root / key)
        fetched += 1
    else:
        fetched += ensure(root, sources, key, sha256)
    members = members_of(root, set_id)
    for member in members:
        fetched += ensure(root, sources, member["key"], member["sha256"])
    return sum(1 for member in members if not member.get("report")), fetched


def published(descriptors: Path) -> list[tuple[str, str]]:
    """(set id, manifest digest) for each descriptor that publishes a set."""
    found = []
    for path in sorted(descriptors.glob("*.json")):
        try:
            descriptor = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise SystemExit(f"{path}: {error}")
        record = descriptor.get("published") if isinstance(descriptor, dict) else None
        if not isinstance(record, dict):
            continue
        set_id, sha256 = descriptor.get("id"), record.get("sha256")
        if not (isinstance(set_id, str) and _SET_ID.fullmatch(set_id)):
            raise SystemExit(f"{path}: {set_id!r} is not a set id")
        if not (isinstance(sha256, str) and _HASH.fullmatch(sha256)):
            raise SystemExit(f"{path}: published.sha256 is not a digest")
        found.append((set_id, sha256))
    return found


def write_live(root: Path, live: list[tuple[str, str]]) -> bool:
    """Replace `live.json`. True when its content changed."""
    body = json.dumps({"sets": [{"id": set_id, "sha256": sha256} for set_id, sha256 in live]}, indent=1) + "\n"
    target = root / "live.json"
    try:
        if target.read_text(encoding="utf-8") == body:
            return False
    except OSError:
        pass
    partial = root / ".live.json.new"
    partial.write_text(body, encoding="utf-8")
    os.replace(partial, target)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", required=True, type=Path, help="the directory the API reads layers from")
    parser.add_argument(
        "--from",
        dest="sources",
        action="append",
        required=True,
        metavar="SOURCE",
        help="s3://bucket/prefix, or a directory; repeat it to name more, tried in order",
    )
    parser.add_argument(
        "--sets",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "provenance" / "sets",
        help="the directory of set descriptors",
    )
    parser.add_argument("--stage", action="append", default=[], metavar="ID", help="fetch a set without publishing it")
    args = parser.parse_args(argv)

    args.root.mkdir(parents=True, exist_ok=True)
    live: list[tuple[str, str]] = []
    failed = 0
    for set_id, sha256 in published(args.sets):
        try:
            members, fetched = sync_set(args.root, args.sources, set_id, sha256)
        except Failed as error:
            failed += 1
            print(f"{set_id}: not live: {error}", file=sys.stderr)
            continue
        live.append((set_id, sha256))
        print(f"{set_id}: live, {members} sections, {fetched} files fetched")
    for set_id in args.stage:
        if not _SET_ID.fullmatch(set_id):
            raise SystemExit(f"{set_id!r} is not a set id")
        if any(set_id == name for name, _ in live):
            continue
        try:
            members, fetched = sync_set(args.root, args.sources, set_id, None)
        except Failed as error:
            failed += 1
            print(f"{set_id}: not staged: {error}", file=sys.stderr)
            continue
        print(f"{set_id}: staged, {members} sections, {fetched} files fetched")
    changed = write_live(args.root, live)
    print(f"live.json: {len(live)} sets, {'changed' if changed else 'unchanged'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

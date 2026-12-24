"""Replay the refresh of Title 34 at release point 119-154 (ADR-0141).

`t34` was built at 119-121. Release point 119-154 gave 142 of its sections a
newer version, and on 2026-12-09 the answers of 134 were read again from the
store for the newer version (`t34-2`, ADR-0122) and 8 sections were sent to
the model (`t34-3`).

This reads each of those sections from the Code site at the two release
points, carries the layer `t34` holds with `provenance.refresh.carry`, and
compares what comes out with what was built then: a carried layer with the
file `t34-2` holds, and the sections that are not carried with the members of
`t34-3`.

    uv run python scripts/layer_refresh_check.py

Writes `docs/verification/layer-refresh.json`. Both release points are named
in every request, so a later release point does not change the answer. No
model is called.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from provenance import layer as layer_format  # noqa: E402
from provenance import refresh  # noqa: E402
from provenance.collect import read  # noqa: E402
from provenance.http import Fetcher  # noqa: E402

BEFORE, AFTER = "119-121", "119-154"
BUILT, CARRIED, SENT = "t34", "t34-2", "t34-3"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--offline", action="store_true", help="read the Code site from the cache only")
    parser.add_argument("--out", default=str(ROOT / "docs" / "verification" / "layer-refresh.json"))
    args = parser.parse_args()

    work = Path(os.environ.get("LAYERS_WORK_DIR") or ROOT / "data" / "layers")
    fetcher = Fetcher(work / "cache", offline=args.offline)
    holdings = refresh.Holdings(ROOT / "provenance" / "store", ROOT / "provenance" / "sets")
    built = {
        identifier: member
        for identifier, members in holdings.members.items()
        for member in members
        if member.set_id == BUILT
    }
    then = {
        set_id: {
            identifier: member
            for identifier, members in holdings.members.items()
            for member in members
            if member.set_id == set_id
        }
        for set_id in (CARRIED, SENT)
    }

    carried: list[str] = []
    identical = 0
    not_carried: dict[str, str] = {}
    new: list[str] = []
    for identifier in sorted({*then[CARRIED], *then[SENT]}):
        now = read(identifier, fetcher, release=AFTER)
        member = built.get(identifier)
        if member is None:
            new.append(now.citation)
            continue
        earlier = read(identifier, fetcher, release=BEFORE)
        if earlier.content_hash != member.content_hash:
            not_carried[now.citation] = refresh.NOT_SERVED
            continue
        result = refresh.carry(holdings.layer(member), earlier, now)
        if isinstance(result, list):
            not_carried[now.citation] = "+".join(result)
            continue
        carried.append(identifier)
        data = layer_format.gzip_bytes(layer_format.canonical(result))
        held = then[CARRIED].get(identifier)
        identical += held is not None and hashlib.sha256(data).hexdigest() == held.sha256

    sent = sorted(member.citation for member in then[SENT].values())
    report = {
        "title": "34",
        "from": BEFORE,
        "to": AFTER,
        "sections": len(then[CARRIED]) + len(then[SENT]),
        "carried": len(carried),
        "carried_are_the_members_of": CARRIED if sorted(carried) == sorted(then[CARRIED]) else None,
        "carried_layers_identical_to_the_files_built_then": identical,
        "not_carried": dict(sorted(not_carried.items())),
        "new": new,
        "not_carried_and_new_are_the_members_of": SENT if sorted([*not_carried, *new]) == sent else None,
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

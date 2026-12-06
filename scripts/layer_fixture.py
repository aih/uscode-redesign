"""Rebuild the golden layer for 20 U.S.C. 1681 (ADR-0101).

`tests/fixtures/layers/t20-s1681.layer.json` is what `provenance.check.build`
makes of the hand-written answer beside it, over the section and the statute
text in `tests/fixtures/layers/cache`. No network and no model:

    uv run python scripts/layer_fixture.py            # write the layer
    uv run python scripts/layer_fixture.py --refresh  # fetch the cache again first

`--refresh` reads the two sites and replaces the cached answers, which is how
the fixture follows a new release point; the hand answer is then checked
against the new text by the same build.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from provenance.check import build  # noqa: E402
from provenance.collect import collect  # noqa: E402
from provenance.http import Fetcher  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "layers"
CITATION = "20 U.S.C. 1681"
NAME = "t20-s1681"
BUILT = {"prompt": "hand", "model": "none"}


def render(refresh: bool = False) -> str:
    """The golden layer as the committed file holds it."""
    if refresh:
        for stale in (FIXTURES / "cache").rglob("*.json"):
            stale.unlink()
    packet = collect(CITATION, Fetcher(FIXTURES / "cache", offline=not refresh))
    answer = json.loads((FIXTURES / f"{NAME}.answer.json").read_text(encoding="utf-8"))
    built = build(packet, answer, built=BUILT)
    if built.layer is None:
        raise SystemExit("the hand answer no longer fits the section:\n  " + "\n  ".join(built.faults))
    return json.dumps(built.layer, ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    out = FIXTURES / f"{NAME}.layer.json"
    out.write_text(render(refresh="--refresh" in sys.argv[1:]), encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}")

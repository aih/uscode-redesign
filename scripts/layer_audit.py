"""The Act text each packet of a set holds for the section's own law, read
before the set is attributed.

    uv run python scripts/layer_audit.py SET [SET…] [--online] [--out DIR]

For each section of each set it builds the packet through the collector's
fetcher and its cache (`LAYERS_WORK_DIR`; the cache alone unless `--online`),
names the section's own law (the law the credit says added the section, and
the credit's first law otherwise) and gives that law's statute texts one or
more of these flags:

    OK      a text labelled as the section the law sets out, or a provision
            whose words print the section's number
    NONE    the law has no text
    PAGE    the law's text is a printed page
    PLAIN   a provision whose words do not print the section's number
    CUT     a text of the law is cut off
    OPEN    a provision whose text opens a quotation and does not close it

It prints the counts by flag, the laws of the sections that are not `OK`, and
the number of sections with a text of another law missing or cut off, and
with `--out` writes `audit-{set}.json`, one row for each section. It exits 1
when a section is not `OK`. No model, no key.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from provenance import collect  # noqa: E402
from provenance.http import Fetcher, NotCached  # noqa: E402

DATA = Path(os.environ.get("LAYERS_WORK_DIR") or ROOT / "data" / "layers")

_PRINTED_PAGE = re.compile(r"\(\d+[A-Z]? Stat\. [0-9A-Za-z–-]+\)$")


def flags(texts: list[Any], number: str | None) -> list[str]:
    """The flags of the statute texts of a section's own law. `texts` have
    `label`, `kind`, `text` and `truncated`; `number` is the section's number
    in the Code, or the number it was enacted under."""
    real = [text for text in texts if text.kind != "none"]
    found: set[str] = set() if real else {"NONE"}
    good = False
    for text in real:
        set_out = "the section it sets out" in text.label or "as section" in text.label
        if set_out:
            good = True
        elif _PRINTED_PAGE.search(text.label) or "page as printed" in text.label:
            found.add("PAGE")
        elif number and collect._prints_section(text.text, (number,)):
            good = True
        else:
            found.add("PLAIN")
        if text.truncated:
            found.add("CUT")
        if collect._left_open(text.text) and not set_out:
            found.add("OPEN")
    if good:
        found -= {"PLAIN", "PAGE"}
    return sorted(found) or ["OK"]


def audit(identifier: str, fetcher: Fetcher) -> dict[str, Any]:
    """One section's row: its own law, that law's texts and their flags, and
    the texts of other laws that are missing or cut off."""
    try:
        packet = collect.collect(identifier, fetcher)
        apparatus = collect.read(identifier, fetcher).apparatus
    except NotCached:
        return {"identifier": identifier, "flags": ["UNCOLLECTED"]}
    credit = collect._read_credit(
        apparatus.credit, collect._with_laws_in_words(apparatus.credit, apparatus.credit_refs)
    )
    own = credit.added_by or credit.first
    source = next((s for s in packet.sources if s.href == own), None)
    number = credit.enacted_as or identifier.rsplit("/s", 1)[-1]
    return {
        "identifier": identifier,
        "flags": flags(list(source.texts), number) if source else ["NOLAW"],
        "own": own,
        "texts": [
            {"label": t.label, "kind": t.kind, "chars": len(t.text), "cut": t.truncated, "why": t.why}
            for t in (source.texts if source else ())
        ],
        "words": len(packet.section.text.split()),
        "other_gaps": [
            {"source": s.id, "label": t.label, "kind": t.kind, "cut": t.truncated, "why": t.why}
            for s in packet.sources
            if s.href != own
            for t in s.texts
            if t.kind == "none" or t.truncated
        ],
        "warnings": list(packet.warnings),
        "credit": apparatus.credit,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("sets", nargs="+")
    parser.add_argument("--online", action="store_true", help="fetch what the cache does not hold")
    parser.add_argument("--out", type=Path, help="a directory for audit-{set}.json")
    args = parser.parse_args()
    fetcher = Fetcher(DATA / "cache", offline=not args.online)
    failed = False
    for set_id in args.sets:
        sections = json.loads((ROOT / "provenance" / "sets" / f"{set_id}.json").read_text())["sections"]
        with ThreadPoolExecutor(max_workers=4 if args.online else 1) as pool:
            rows = list(pool.map(lambda identifier: audit(identifier, fetcher), sections))
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / f"audit-{set_id}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
        counts = collections.Counter("+".join(row["flags"]) for row in rows)
        print(f"{set_id}: {len(rows)} sections; " + ", ".join(f"{n} {flag}" for flag, n in counts.most_common()))
        laws = collections.Counter((row.get("own"), "+".join(row["flags"])) for row in rows if row["flags"] != ["OK"])
        for (law, flag), n in laws.most_common():
            print(f"  {n:4d} {flag:12s} {law}")
        for row in rows:
            if row["flags"] != ["OK"]:
                print(f"  {row['identifier']}: {'+'.join(row['flags'])}")
        gaps = sum(1 for row in rows if row.get("other_gaps"))
        print(f"  sections with a text of another law missing or cut off: {gaps}")
        failed = failed or any(row["flags"] != ["OK"] for row in rows)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

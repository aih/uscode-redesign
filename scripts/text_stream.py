"""The text stream of every section in the committed fixtures, as digests.

A layer addresses a section's text by offset into its text stream (ADR-0101):
the section's text nodes in document order, outside the source credit and the
notes, with nothing normalized. Two programs build that string from the same
XML, the parser layer (`ingest/base.py`, `text_stream`) and the reader
(`frontend/src/lib/uslm.ts`, `textStream`). This writes the parser layer's
answer for each fixture section, and `frontend/tests/textstream.test.ts`
compares the reader's with it.

    uv run python scripts/text_stream.py

Writes docs/verification/text-stream.json. Reads the committed fixtures, so it
needs no database and no network. `tests/test_text_stream.py` fails when the
file differs from a fresh run.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ingest.parser import parser_for  # noqa: E402
from ingest.records import utf16_length  # noqa: E402

OUT = ROOT / "docs" / "verification" / "text-stream.json"

#: (path from the repository root, USLM generation). The slice is USLM 1.x and
#: every unit test's fixture; Title 1 is the small USLM 2.x sample.
FIXTURES = [
    ("tests/fixtures/usc16_slice.xml", "uslm1"),
    ("samples/uslm2/USLM2/usc01.xml", "uslm2"),
]


def digest(path: Path) -> list[dict[str, Any]]:
    parser = parser_for(str(path))
    rows: list[dict[str, Any]] = []
    for record in parser.iter_sections(str(path)):
        stream = parser.text_stream(record.xml)
        rows.append(
            {
                "identifier": record.identifier,
                "length": utf16_length(stream.text),
                "sha256": hashlib.sha256(stream.text.encode("utf-8")).hexdigest(),
                "blocks": len(stream.blocks),
            }
        )
    return rows


def build() -> dict[str, Any]:
    files = []
    for relative, schema in FIXTURES:
        rows = digest(ROOT / relative)
        files.append(
            {
                "path": relative,
                "schema": schema,
                "sections": len(rows),
                "code_units": sum(row["length"] for row in rows),
                "streams": rows,
            }
        )
    return {
        "generated_by": "scripts/text_stream.py",
        "unit": "UTF-16 code units",
        "files": files,
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=1) + "\n"


def main() -> None:
    report = build()
    OUT.write_text(render(report), encoding="utf-8")
    for entry in report["files"]:
        print(f"{entry['path']}: {entry['sections']} sections, {entry['code_units']} code units")


if __name__ == "__main__":
    main()

"""The `usc-text-v1` fingerprint of every section in the committed fixtures.

A section's fingerprint (ADR-0127) is computed by `verify-law-doc`, which has
a Python and a JavaScript implementation. The loader computes it in Python;
`/app/verify` computes it in the browser. This writes the Python answer for
each fixture section, and `frontend/tests/verify.test.ts` holds the
JavaScript answer equal to it.

    uv run python scripts/fingerprints.py
    uv run python scripts/fingerprints.py --samples

Writes docs/verification/fingerprints.json. Reads the committed fixtures, so
it needs no database and no network. `tests/test_fingerprints.py` fails when
the file differs from a fresh run.

`--samples` does the same for every section of the four whole samples and
writes one digest per file to docs/verification/fingerprints-samples.json,
compared by

    cd frontend && FINGERPRINT_SAMPLES=1 npx vitest run tests/verify.test.ts
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import verify_law_doc  # noqa: E402

from ingest.parser import parser_for  # noqa: E402
from ingest.records import FINGERPRINT_PROFILE  # noqa: E402

OUT = ROOT / "docs" / "verification" / "fingerprints.json"
SAMPLES_OUT = ROOT / "docs" / "verification" / "fingerprints-samples.json"

FIXTURES = [
    ("tests/fixtures/usc16_slice.xml", "uslm1"),
    ("samples/uslm2/USLM2/usc01.xml", "uslm2"),
]

SAMPLES = [
    ("samples/uslm1/usc16.xml", "uslm1"),
    ("samples/uslm2/USLM2/usc16.xml", "uslm2"),
    ("samples/uslm2/USLM2/usc49.xml", "uslm2"),
    ("samples/uslm2/USLM2/usc01.xml", "uslm2"),
]


def fingerprints(path: Path) -> list[dict[str, str]]:
    parser = parser_for(str(path))
    return [
        {
            "identifier": record.identifier,
            "fingerprint": verify_law_doc.PREFIX + record.text_fingerprint.hex(),
        }
        for record in parser.iter_sections(str(path))
    ]


def combined(rows: list[dict[str, str]]) -> str:
    """One digest for a file: SHA-256 over `identifier TAB fingerprint LF`
    for each section, in document order."""
    whole = hashlib.sha256()
    for row in rows:
        whole.update(f"{row['identifier']}\t{row['fingerprint']}\n".encode("utf-8"))
    return whole.hexdigest()


def _header() -> dict[str, Any]:
    return {
        "profile": FINGERPRINT_PROFILE,
        "verify_law_doc": verify_law_doc.__version__,
    }


def build() -> dict[str, Any]:
    files = []
    for relative, schema in FIXTURES:
        rows = fingerprints(ROOT / relative)
        files.append(
            {
                "path": relative,
                "schema": schema,
                "sections": len(rows),
                "distinct": len({row["fingerprint"] for row in rows}),
                "fingerprints": rows,
            }
        )
    return {"generated_by": "scripts/fingerprints.py", **_header(), "files": files}


def across_generations(first: list[dict[str, str]], second: list[dict[str, str]]) -> dict[str, int]:
    """How many identifiers two files share, and how many of those have one
    fingerprint in both."""
    a = {row["identifier"]: row["fingerprint"] for row in first}
    b = {row["identifier"]: row["fingerprint"] for row in second}
    common = a.keys() & b.keys()
    return {"identifiers_in_both": len(common), "same_fingerprint": sum(a[i] == b[i] for i in common)}


def build_samples() -> dict[str, Any]:
    files = []
    by_path: dict[str, list[dict[str, str]]] = {}
    for relative, schema in SAMPLES:
        rows = fingerprints(ROOT / relative)
        by_path[relative] = rows
        files.append(
            {
                "path": relative,
                "schema": schema,
                "sections": len(rows),
                "distinct": len({row["fingerprint"] for row in rows}),
                "sha256": combined(rows),
            }
        )
    return {
        "generated_by": "scripts/fingerprints.py --samples",
        **_header(),
        "digest": "SHA-256 over one line per section, in document order: identifier and fingerprint, tab-separated, each line ended by a line feed",
        "sections": sum(entry["sections"] for entry in files),
        "files": files,
        "title_16_across_generations": {
            "note": "The USLM 1.x and 2.x samples of Title 16 are from different release points, and 2.x writes a subsection heading in title case followed by '.—', where 1.x writes it in sentence case with no separator.",
            **across_generations(
                by_path["samples/uslm1/usc16.xml"], by_path["samples/uslm2/USLM2/usc16.xml"]
            ),
        },
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=1) + "\n"


def main() -> None:
    samples = "--samples" in sys.argv[1:]
    report = build_samples() if samples else build()
    (SAMPLES_OUT if samples else OUT).write_text(render(report), encoding="utf-8")
    for entry in report["files"]:
        print(f"{entry['path']}: {entry['sections']} sections, {entry['distinct']} distinct")


if __name__ == "__main__":
    main()

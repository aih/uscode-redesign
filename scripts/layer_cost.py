"""What a layer build costs a section, fitted to the size of its first request.

Reads the reports of the sets in `provenance/store` that were built through
Message Batches (`priced_as: "batch"`), other than a set of sections that
earlier sets held (a report with `review`, ADR-0121), whose report has no usage
for the answers it read from the store. For each section it takes the input
tokens of the attribution request, which `python -m provenance sizes` counts
with no charge, and the dollars of every request the build made for the
section. It fits dollars to tokens by least squares and writes
`docs/verification/layer-cost.json`.

    uv run python scripts/layer_cost.py
    uv run python scripts/layer_cost.py --sizes SIZES.json [SIZES.json …]

`--sizes` takes files holding the output of `python -m provenance sizes` and
prints what the fit gives for each. No database, no network.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from provenance.cost import Usage  # noqa: E402

STORE = ROOT / "provenance" / "store"
OUT = ROOT / "docs" / "verification" / "layer-cost.json"


def sections(report: dict[str, Any]) -> list[tuple[int, float]]:
    """(input tokens of the attribution request, dollars of every request) per section."""
    rows = []
    for row in report["by_section"].values():
        usage = row["usage"]
        first = Usage()
        first.add(usage["attribute"][0])
        every = Usage()
        for step in usage.values():
            for one in step:
                every.add(one)
        rows.append((first.total_input, every.dollars(batch=True)))
    return rows


def least_squares(rows: list[tuple[int, float]]) -> tuple[float, float, float]:
    """Intercept, slope and R² of dollars on tokens."""
    n = len(rows)
    mean_x = sum(x for x, _ in rows) / n
    mean_y = sum(y for _, y in rows) / n
    slope = sum((x - mean_x) * (y - mean_y) for x, y in rows) / sum((x - mean_x) ** 2 for x, _ in rows)
    intercept = mean_y - slope * mean_x
    residual = sum((y - (intercept + slope * x)) ** 2 for x, y in rows)
    total = sum((y - mean_y) ** 2 for _, y in rows)
    return intercept, slope, 1 - residual / total


def batch_sets(store: Path) -> dict[str, list[tuple[int, float]]]:
    found = {}
    for path in sorted(store.glob("sets/*/report.json.gz")):
        report = json.loads(gzip.decompress(path.read_bytes()))
        if report.get("priced_as") == "batch" and "review" not in report:
            found[path.parent.name] = sections(report)
    return found


def build(store: Path) -> dict[str, Any]:
    sets = batch_sets(store)
    every = [row for rows in sets.values() for row in rows]
    intercept, slope, r2 = least_squares(every)
    out: dict[str, Any] = {
        "fit": {
            "dollars_per_section": round(intercept, 6),
            "dollars_per_1000_input_tokens": round(slope * 1000, 6),
            "r2": round(r2, 4),
            "sections": len(every),
        },
        "sets": {},
    }
    for name, rows in sets.items():
        others = [row for other, held in sets.items() if other != name for row in held]
        tokens = sum(x for x, _ in rows)
        entry = {
            "sections": len(rows),
            "attribution_input_tokens": tokens,
            "dollars": round(sum(y for _, y in rows), 2),
            "fit_dollars": round(intercept * len(rows) + slope * tokens, 2),
        }
        if others:
            a, b, _ = least_squares(others)
            entry["fit_without_this_set_dollars"] = round(a * len(rows) + b * tokens, 2)
        out["sets"][name] = entry
    return out


def render(result: dict[str, Any]) -> str:
    return json.dumps(result, indent=1) + "\n"


def estimate(fit: dict[str, Any], sections_: int, input_tokens: int) -> float:
    """What the fit gives for a set of that many sections and attribution input tokens."""
    return fit["dollars_per_section"] * sections_ + fit["dollars_per_1000_input_tokens"] * input_tokens / 1000


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--store", type=Path, default=STORE)
    parser.add_argument("--sizes", type=Path, nargs="*", default=[])
    args = parser.parse_args()
    result = build(args.store)
    if args.store == STORE:
        OUT.write_text(render(result), encoding="utf-8")
    print(render(result), end="")
    for path in args.sizes:
        summary = json.loads(path.read_text(encoding="utf-8"))["summary"]
        dollars = estimate(result["fit"], summary["sections"], summary["input_tokens"])
        print(f"{path}: {summary['sections']} sections, {summary['input_tokens']} input tokens, ${dollars:.2f}")


if __name__ == "__main__":
    main()

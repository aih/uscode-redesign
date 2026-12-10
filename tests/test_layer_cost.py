"""The fit of a layer build's cost to the size of its requests (`scripts/layer_cost.py`).

ADR-0105's addendum of 2026-12-09 gives the fit; `docs/verification/layer-cost.json`
is what the script writes from the reports in `provenance/store`.
"""

from __future__ import annotations

import gzip
import importlib.util
import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def layer_cost():
    spec = importlib.util.spec_from_file_location("layer_cost_script", REPO_ROOT / "scripts" / "layer_cost.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_section_is_its_attribution_tokens_and_the_dollars_of_every_request(layer_cost):
    report = {
        "by_section": {
            "t0-s1": {
                "usage": {
                    "attribute": [
                        {"input_tokens": 1_000, "cache_read_input_tokens": 4_000, "output_tokens": 500},
                    ],
                    "revise": [{"input_tokens": 2_000, "output_tokens": 300}],
                    "review": [
                        {"input_tokens": 1_500, "cache_creation_input_tokens": 4_000, "output_tokens": 200},
                        {"input_tokens": 1_500, "cache_read_input_tokens": 4_000, "output_tokens": 200},
                    ],
                }
            }
        }
    }
    # Batch prices a million tokens: input $2, output $10, cache read $0.10, cache write $2.50.
    dollars = (6_000 * 2 + 1_200 * 10 + 8_000 * 0.10 + 4_000 * 2.50) / 1_000_000
    assert layer_cost.sections(report) == [(5_000, pytest.approx(dollars))]


def test_the_fit_recovers_a_line_and_prices_a_set_from_it(layer_cost):
    rows = [(tokens, -0.05 + 0.013 * tokens / 1000) for tokens in (4_500, 7_000, 9_000, 30_000)]
    intercept, slope, r2 = layer_cost.least_squares(rows)
    assert intercept == pytest.approx(-0.05)
    assert slope * 1000 == pytest.approx(0.013)
    assert r2 == pytest.approx(1.0)
    fit = {"dollars_per_section": intercept, "dollars_per_1000_input_tokens": slope * 1000}
    assert layer_cost.estimate(fit, 4, 50_500) == pytest.approx(sum(dollars for _, dollars in rows))


def test_a_set_of_sections_that_earlier_sets_held_is_left_out_of_the_fit(layer_cost, tmp_path):
    usage = {"attribute": [{"input_tokens": 1_000, "output_tokens": 500}]}
    reports = {
        "t0": {"priced_as": "batch", "by_section": {"t0-s1": {"usage": usage}}},
        "held-0": {"priced_as": "batch", "review": "informed", "by_section": {"t0-s2": {"usage": {"attribute": [None]}}}},
        "t0-session": {"priced_as": "session", "by_section": {"t0-s3": {"usage": usage}}},
    }
    for name, report in reports.items():
        (tmp_path / "sets" / name).mkdir(parents=True)
        (tmp_path / "sets" / name / "report.json.gz").write_bytes(gzip.compress(json.dumps(report).encode()))
    assert list(layer_cost.batch_sets(tmp_path)) == ["t0"]


def test_the_committed_artifact_is_what_the_store_gives_now(layer_cost):
    committed = layer_cost.OUT.read_text(encoding="utf-8")
    assert committed == layer_cost.render(layer_cost.build(layer_cost.STORE)), (
        "docs/verification/layer-cost.json is stale: run `uv run python scripts/layer_cost.py`"
    )
